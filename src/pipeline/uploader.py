"""
Step 5: Automated Adobe Stock Contributor SFTP Uploader.

Features:
- Connects to official Adobe Stock SFTP (sftp.contributor.adobestock.com:22)
- Anti-duplicate tracking via SHA-256 + result/manifest.json (never uploads the same asset twice)
- Primary transport: Paramiko (cross-platform Python SFTP)
- Zero-install fallback on macOS/Linux: curl SFTP using a temporary 0600 netrc file (credentials never in CLI args)
- Supports dry-run preview (--upload --dry-run)
- All errors sanitized via redact_secrets() so credentials never leak to stdout or logs/*.txt
"""

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

from .config import PipelineConfig
from .dedup import PortfolioIndex
from .logger import redact_secrets
from .manifest import ManifestManager, calculate_file_hash
from .outcomes import ReviewOutcomes, style_from_prompt
from .sales import event_key
from .semantic_audit import SemanticAuditor

UPLOADABLE_EXTS = {".jpg", ".jpeg", ".png", ".mp4", ".mov"}


def batch_priority(batch_name: str, today: Optional[date] = None, min_lead_days: int = 21) -> Tuple[int, int]:
    """
    Upload priority of a batch folder: (tier, days_until_event); lower sorts first.
      tier 0: seasonal event 'min_lead_days'..120 days ahead (send now or miss the buying window)
      tier 1: evergreen / unknown folders, or events further ahead
      tier 2: event closer than 'min_lead_days' (too late for this year: review + indexing take weeks)
    """
    try:
        from .global_events import find_event_for_folder, next_event_date
    except Exception:  # pragma: no cover
        return (1, 9999)
    ref = today or date.today()
    spec = find_event_for_folder(batch_name)
    nd = next_event_date(spec, ref) if spec else None
    if nd is None:
        return (1, 9999)
    days = (nd - ref).days
    if days < max(0, int(min_lead_days)):
        return (2, days)
    if days <= 120:
        return (0, days)
    return (1, days)


def _batch_name(file_path: Path) -> str:
    return file_path.parent.parent.name if file_path.parent.name == "result" else file_path.parent.name


def split_into_staggered_batches(
    pending: List[Tuple[Path, Path]],
    max_per_day: int = 5,
    priority_by_event_date: bool = False,
    min_lead_days: int = 21,
    today: Optional[date] = None,
    max_per_event: int = 0,
    same_concept: Optional[Callable[[Path, Path], bool]] = None,
    already_today: Optional[List[Tuple[Path, Path]]] = None,
) -> List[List[Tuple[Path, Path]]]:
    """
    Interleave pending files across different batch folders (concept diversification)
    and chunk into daily sub-batches of at most `max_per_day` files.
    With priority_by_event_date, seasonal batches whose event is closest (but still reachable)
    go first; files are interleaved within each priority tier.
    A file moves to a later day when its day already has `max_per_event` files of the same event (0 = off)
    or a file of the `same_concept`. `already_today` (files sent earlier in this window) counts against the
    first day, which is returned empty when nothing more may go out today.
    """
    if not pending:
        return []
    limit = max(1, int(max_per_day))
    by_batch: Dict[str, List[Tuple[Path, Path]]] = {}
    for fp, mp in pending:
        by_batch.setdefault(_batch_name(fp), []).append((fp, mp))

    # Round-robin across batches so every daily sub-batch mixes distinct themes
    interleaved: List[Tuple[Path, Path]] = []
    if priority_by_event_date:
        prio = {k: batch_priority(k, today=today, min_lead_days=min_lead_days) for k in by_batch}
        tiers: Dict[int, List[str]] = {}
        for k in sorted(by_batch.keys(), key=lambda k: (prio[k], k)):
            tiers.setdefault(prio[k][0], []).append(k)
        tier_keys = [tiers[t] for t in sorted(tiers)]
    else:
        tier_keys = [sorted(by_batch.keys())]
    for keys in tier_keys:
        queues = [list(by_batch[k]) for k in keys]
        while any(queues):
            for q in queues:
                if q:
                    interleaved.append(q.pop(0))

    def fits(day: List[Tuple[Path, Path]], fp: Path) -> bool:
        if len(day) >= limit:
            return False
        event = event_key(_batch_name(fp))
        if max_per_event > 0 and sum(event_key(_batch_name(o)) == event for o, _ in day) >= max_per_event:
            return False
        return not (same_concept and any(same_concept(fp, o) for o, _ in day))

    sent = list(already_today or [])
    days: List[List[Tuple[Path, Path]]] = [list(sent)]
    for item in interleaved:
        day = next((d for d in days if fits(d, item[0])), None)
        if day is None:
            days.append([item])
        else:
            day.append(item)
    days[0] = days[0][len(sent):]
    return days


class StaggeredUploadState:
    """Persistent daily upload state (.upload_schedule_state.json) enforcing 24h intervals."""

    def __init__(self, state_path: Path):
        self.path = state_path
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return loaded
            except Exception:
                pass
        return {
            "last_upload_at": None,
            "window_started_at": None,
            "uploaded_in_window": 0,
            "history": [],
        }

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass

    def remaining_quota_now(
        self,
        daily_limit: int = 5,
        interval_hours: int = 24,
        now: Optional[datetime] = None,
    ) -> Tuple[int, Optional[datetime]]:
        """Return (remaining_slots_in_current_window, next_eligible_at_if_zero)."""
        limit = max(1, int(daily_limit))
        win_iso = self.data.get("window_started_at") or self.data.get("last_upload_at")
        if not win_iso or interval_hours <= 0:
            return limit, None
        try:
            win_dt = datetime.fromisoformat(str(win_iso))
        except Exception:
            return limit, None
        ref_now = now or datetime.now()
        eligible_at = win_dt + timedelta(hours=int(interval_hours))
        if ref_now >= eligible_at:
            return limit, None
        used = int(self.data.get("uploaded_in_window", limit))
        remaining = max(0, limit - used)
        if remaining > 0:
            return remaining, None
        return 0, eligible_at

    def files_in_window(self, interval_hours: int = 24, now: Optional[datetime] = None) -> List[str]:
        """Names of the files already uploaded in the current window."""
        try:
            start = datetime.fromisoformat(str(self.data.get("window_started_at")))
        except ValueError:
            return []
        if (now or datetime.now()) >= start + timedelta(hours=int(interval_hours)):
            return []
        return [
            f for h in self.data.get("history", [])
            if str(h.get("uploaded_at", "")) >= start.isoformat(timespec="seconds") for f in h.get("files", [])
        ]

    def can_upload_now(
        self,
        interval_hours: int = 24,
        now: Optional[datetime] = None,
    ) -> Tuple[bool, Optional[datetime]]:
        last_iso = self.data.get("last_upload_at")
        if not last_iso or interval_hours <= 0:
            return True, None
        try:
            last_dt = datetime.fromisoformat(str(last_iso))
        except Exception:
            return True, None
        ref_now = now or datetime.now()
        eligible_at = last_dt + timedelta(hours=int(interval_hours))
        if ref_now >= eligible_at:
            return True, None
        return False, eligible_at

    def record_upload(
        self,
        filenames: List[str],
        interval_hours: int = 24,
        now: Optional[datetime] = None,
    ):
        ref_now = now or datetime.now()
        iso_ts = ref_now.isoformat(timespec="seconds")
        win_iso = self.data.get("window_started_at")
        reset_window = True
        if win_iso and interval_hours > 0:
            try:
                win_dt = datetime.fromisoformat(str(win_iso))
                if ref_now < win_dt + timedelta(hours=int(interval_hours)):
                    reset_window = False
            except Exception:
                reset_window = True
        if reset_window:
            self.data["window_started_at"] = iso_ts
            self.data["uploaded_in_window"] = len(filenames)
        else:
            self.data["uploaded_in_window"] = int(self.data.get("uploaded_in_window", 0)) + len(filenames)
        self.data["last_upload_at"] = iso_ts
        hist = self.data.setdefault("history", [])
        hist.append({"uploaded_at": iso_ts, "count": len(filenames), "files": list(filenames)})
        self.data["history"] = hist[-180:]
        self.save()


def generate_staggered_launchd_plist(
    project_root: Path,
    hour: int = 2,
    minute: int = 0,
) -> str:
    """Generate a valid macOS launchd plist running staggered SFTP uploads every 24h."""
    label = "com.microstock.generator.staggered_upload"
    root_escaped = xml_escape(str(Path(project_root).resolve()))
    hour_val = max(0, min(23, int(hour)))
    min_val = max(0, min(59, int(minute)))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        '<dict>\n'
        '    <key>Label</key>\n'
        f'    <string>{label}</string>\n'
        '    <key>ProgramArguments</key>\n'
        '    <array>\n'
        '        <string>/bin/bash</string>\n'
        '        <string>-lc</string>\n'
        f'        <string>cd &quot;{root_escaped}&quot; &amp;&amp; ./run.sh --upload --staggered</string>\n'
        '    </array>\n'
        '    <key>StartCalendarInterval</key>\n'
        '    <dict>\n'
        '        <key>Hour</key>\n'
        f'        <integer>{hour_val}</integer>\n'
        '        <key>Minute</key>\n'
        f'        <integer>{min_val}</integer>\n'
        '    </dict>\n'
        '    <key>StandardOutPath</key>\n'
        f'    <string>{root_escaped}/logs/staggered_upload_stdout.txt</string>\n'
        '    <key>StandardErrorPath</key>\n'
        f'    <string>{root_escaped}/logs/staggered_upload_stderr.txt</string>\n'
        '    <key>RunAtLoad</key>\n'
        '    <false/>\n'
        '</dict>\n'
        '</plist>\n'
    )


class AdobeSFTPUploader:
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.host = os.getenv("ADOBE_SFTP_HOST", config.sftp_host).strip() or "sftp.contributor.adobestock.com"
        self.port = int(os.getenv("ADOBE_SFTP_PORT", str(config.sftp_port)))
        self.username = os.getenv("ADOBE_SFTP_USER", "").strip()
        self.password = os.getenv("ADOBE_SFTP_PASS", "").strip()
        self.max_retries = max(1, int(config.sftp_max_retries))

    def is_configured(self) -> bool:
        return bool(self.host and self.username and self.password)

    @staticmethod
    def available_transport() -> str:
        try:
            import paramiko  # noqa: F401
            return "paramiko"
        except ImportError:
            if shutil.which("curl"):
                return "curl_sftp"
            return "none"

    def discover_pending_files(self, base_dir: Path, custom_output: Optional[Path] = None) -> List[Tuple[Path, Path]]:
        """
        Scan result folders and return list of (file_path, manifest_path) for assets
        not yet marked uploaded_sftp in manifest.json.
        """
        result_dirs: List[Path] = []
        try:
            if custom_output and custom_output.exists():
                direct = [p for p in custom_output.iterdir() if p.is_file() and p.suffix.lower() in UPLOADABLE_EXTS]
                if direct:
                    result_dirs.append(custom_output)
                for sub in sorted(custom_output.iterdir()):
                    if sub.is_dir() and not sub.name.startswith("."):
                        result_dirs.append(sub)
            elif base_dir.exists():
                top_result = base_dir / "result"
                if top_result.is_dir():
                    result_dirs.append(top_result)
                for sub in sorted(base_dir.iterdir()):
                    if sub.is_dir() and not sub.name.startswith(".") and sub.name not in ("prompts", "logs", "result"):
                        cand = sub / "result"
                        if cand.is_dir():
                            result_dirs.append(cand)
        except (PermissionError, OSError):
            return []

        pending: List[Tuple[Path, Path]] = []
        seen_paths = set()

        for res_dir in result_dirs:
            manifest_path = res_dir / "manifest.json"
            manifest = ManifestManager(manifest_path)
            for img in sorted(res_dir.iterdir()):
                if not img.is_file() or img.suffix.lower() not in UPLOADABLE_EXTS or img.name.startswith("."):
                    continue
                resolved = img.resolve()
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                try:
                    f_hash = calculate_file_hash(img)
                    if not manifest.is_uploaded(f_hash):
                        pending.append((img, manifest_path))
                except Exception:
                    continue

        return pending

    def _upload_batch_paramiko(
        self,
        pending: List[Tuple[Path, Path]],
        log_callback=print,
    ) -> Tuple[int, int, List[str]]:
        import paramiko

        uploaded = 0
        failed = 0
        uploaded_names: List[str] = []
        manifests_cache: Dict[Path, ManifestManager] = {}

        transport = None
        sftp = None
        sock = None
        try:
            sock = socket.create_connection((self.host, self.port), timeout=20)
            transport = paramiko.Transport(sock)
            transport.connect(username=self.username, password=self.password)
            sftp = paramiko.SFTPClient.from_transport(transport)
            log_callback(f"🔌 Connected to {self.host}:{self.port} via Paramiko SFTP ✅")

            for idx, (file_path, manifest_path) in enumerate(pending, start=1):
                if not file_path.exists():
                    log_callback(f"  ⏭️  [{idx}/{len(pending)}] Skipping missing file: {file_path.name}")
                    continue
                ok = False
                last_err = ""
                for attempt in range(1, self.max_retries + 1):
                    if not file_path.exists():
                        last_err = "file removed before upload"
                        break
                    try:
                        sftp.put(str(file_path), file_path.name)
                        ok = True
                        break
                    except FileNotFoundError:
                        last_err = "file removed during upload"
                        break
                    except Exception as e:
                        last_err = redact_secrets(str(e))
                        if attempt < self.max_retries:
                            time.sleep(2 * attempt)

                if ok:
                    uploaded += 1
                    uploaded_names.append(file_path.name)
                    manifest = manifests_cache.setdefault(manifest_path, ManifestManager(manifest_path))
                    manifest.mark_uploaded(calculate_file_hash(file_path), file_path.name, remote_host=self.host)
                    log_callback(f"  ✅ [{idx}/{len(pending)}] Uploaded: {file_path.name}")
                else:
                    failed += 1
                    log_callback(f"  ❌ [{idx}/{len(pending)}] Failed: {file_path.name} ({last_err})")
        finally:
            if sftp is not None:
                try:
                    sftp.close()
                except Exception:
                    pass
            if transport is not None:
                try:
                    transport.close()
                except Exception:
                    pass

        return uploaded, failed, uploaded_names

    def _upload_batch_curl(
        self,
        pending: List[Tuple[Path, Path]],
        log_callback=print,
    ) -> Tuple[int, int, List[str]]:
        """Fallback SFTP upload using system curl + temporary 0600 netrc file (no credentials in argv)."""
        curl_bin = shutil.which("curl")
        if not curl_bin:
            raise RuntimeError("Neither 'paramiko' nor system 'curl' is available for SFTP upload.")

        uploaded = 0
        failed = 0
        uploaded_names: List[str] = []
        manifests_cache: Dict[Path, ManifestManager] = {}

        netrc_fd, netrc_path_str = tempfile.mkstemp(prefix="ms_sftp_", suffix=".netrc")
        netrc_path = Path(netrc_path_str)
        try:
            os.chmod(netrc_path, 0o600)
            with os.fdopen(netrc_fd, "w", encoding="utf-8") as f:
                f.write(f"machine {self.host} login {self.username} password {self.password}\n")

            log_callback(f"🔌 Uploading to {self.host}:{self.port} via system curl SFTP fallback...")

            for idx, (file_path, manifest_path) in enumerate(pending, start=1):
                if not file_path.exists():
                    log_callback(f"  ⏭️  [{idx}/{len(pending)}] Skipping missing file: {file_path.name}")
                    continue
                remote_url = f"sftp://{self.host}:{self.port}/{file_path.name}"
                ok = False
                last_err = ""
                for attempt in range(1, self.max_retries + 1):
                    if not file_path.exists():
                        last_err = "file removed before upload"
                        break
                    proc = subprocess.run(
                        [
                            curl_bin,
                            "-sS",
                            "--fail",
                            "--connect-timeout",
                            "20",
                            "--netrc-file",
                            str(netrc_path),
                            "-T",
                            str(file_path),
                            remote_url,
                        ],
                        capture_output=True,
                        text=True,
                        # >= 600 s, plus ~2 s per MB (4 Mbps uplink) so large video files are not cut off
                        timeout=max(600, int(file_path.stat().st_size / (1024 * 1024) * 2)),
                    )
                    if proc.returncode == 0:
                        ok = True
                        break
                    last_err = redact_secrets(proc.stderr.strip() or f"exit {proc.returncode}")
                    if attempt < self.max_retries:
                        time.sleep(2 * attempt)

                if ok:
                    uploaded += 1
                    uploaded_names.append(file_path.name)
                    manifest = manifests_cache.setdefault(manifest_path, ManifestManager(manifest_path))
                    manifest.mark_uploaded(calculate_file_hash(file_path), file_path.name, remote_host=self.host)
                    log_callback(f"  ✅ [{idx}/{len(pending)}] Uploaded: {file_path.name}")
                else:
                    failed += 1
                    log_callback(f"  ❌ [{idx}/{len(pending)}] Failed: {file_path.name} ({last_err})")
        finally:
            try:
                netrc_path.unlink(missing_ok=True)
            except Exception:
                pass

        return uploaded, failed, uploaded_names

    def _log_queue_health(self, pending, sub_batches, daily_limit: int, log_callback=print) -> None:
        """Warn when the backlog outgrows upload capacity, and list seasonal batches already too late."""
        if len(sub_batches) > 14:
            log_callback(
                f"⚠️ Upload backlog = {len(sub_batches)} days at {daily_limit}/day. Production outpaces upload: "
                "lower research.events_per_day / design_assets_per_event, or raise upload.staggered_max_files_per_day "
                "(Adobe's weekly submit limit also drops when the acceptance rate is low)."
            )
        min_lead = int(getattr(self.config, "upload_min_lead_days", 21))
        late = set()
        for fp, _ in pending:
            bk = fp.parent.parent.name if fp.parent.name == "result" else fp.parent.name
            tier, days = batch_priority(bk, min_lead_days=min_lead)
            if tier == 2:
                late.add(f"{bk} ({days}d)")
        if late:
            log_callback(
                f"⚠️ Too close to their event (< {min_lead} days, sent last; they will sell next season): "
                + ", ".join(sorted(late))
            )

    @staticmethod
    def _log_pending_reviews(
        base_dir: Path,
        sent: List[Tuple[Path, Path]],
        uploaded_names: List[str],
        log_callback=print,
    ) -> None:
        """Feedback loop: mark each uploaded file 'pending' in .review_outcomes.json (see --import-review)."""
        try:
            outcomes = ReviewOutcomes.for_base_dir(Path(base_dir))
            done = set(uploaded_names)
            manifests: Dict[Path, ManifestManager] = {}
            for file_path, manifest_path in sent:
                if file_path.name not in done:
                    continue
                man = manifests.setdefault(manifest_path, ManifestManager(manifest_path))
                rec = man.get_record_by_output_name(file_path.name) or {}
                batch = manifest_path.parent.parent.name if manifest_path.parent.name == "result" else manifest_path.parent.name
                outcomes.record_upload(
                    file_path.name,
                    asset_type=str(rec.get("asset_type", "")),
                    batch=batch,
                    style=style_from_prompt(str(rec.get("prompt", ""))),
                    title=str(rec.get("title", "")),
                    keywords=list(rec.get("keywords") or []),
                )
            outcomes.save()
        except Exception as e:  # never break an upload because of the log
            log_callback(f"⚠️ Could not log pending reviews: {redact_secrets(str(e))}")

    def plan_days(
        self,
        base_dir: Path,
        pending: List[Tuple[Path, Path]],
        max_per_day: int,
        custom_output: Optional[Path] = None,
        sent_names: Optional[List[str]] = None,
    ) -> List[List[Tuple[Path, Path]]]:
        """Daily sub-batches under the anti-similar rules (per-event cap, one file per concept per day)."""
        entries = {
            (e.get("batch"), e.get("filename")): e
            for e in PortfolioIndex(Path(base_dir) / ".portfolio_index.json").entries
        }
        threshold = float(self.config.semantic_concept_threshold)

        def same_concept(a: Path, b: Path) -> bool:
            ea, eb = entries.get((_batch_name(a), a.name)), entries.get((_batch_name(b), b.name))
            if not ea or not eb:
                return False
            if ea.get("clip_vec") and eb.get("clip_vec"):
                return SemanticAuditor.cosine_similarity(ea["clip_vec"], eb["clip_vec"]) >= threshold
            # Without OpenCLIP: titles sharing most of their words
            ta, tb = (PortfolioIndex._title_words(e.get("title", "")) for e in (ea, eb))
            return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.6

        root = custom_output or Path(base_dir)
        sent = [
            (p, p.parent / "manifest.json")
            for name in sent_names or []
            for p in [next((c for pat in ("*/result", "result", "*", ".") for c in root.glob(f"{pat}/{name}")), None)]
            if p
        ]
        return split_into_staggered_batches(
            pending,
            max_per_day=max_per_day,
            priority_by_event_date=bool(self.config.upload_priority_by_event_date),
            min_lead_days=int(self.config.upload_min_lead_days),
            max_per_event=int(self.config.staggered_max_per_event_per_day),
            same_concept=same_concept,
            already_today=sent,
        )

    def upload_pending(
        self,
        base_dir: Path,
        custom_output: Optional[Path] = None,
        dry_run: bool = False,
        staggered: Optional[bool] = None,
        max_per_day: Optional[int] = None,
        force_now: bool = False,
        log_callback=print,
    ) -> Dict[str, Any]:
        """Discover and upload pending assets to Adobe Stock SFTP (supports daily staggered sub-batches)."""
        pending = self.discover_pending_files(base_dir, custom_output=custom_output)
        log_callback(f"📦 Pending assets ready for Adobe Stock SFTP: {len(pending)}")

        if not pending:
            log_callback("✅ Nothing new to upload (all assets already uploaded or no result/ files found).")
            return {"pending": 0, "uploaded": 0, "failed": 0, "dry_run": dry_run, "staggered": False}

        use_staggered = bool(
            getattr(self.config, "staggered_upload_enabled", False) if staggered is None else staggered
        )
        daily_limit = max(1, int(max_per_day or getattr(self.config, "staggered_max_files_per_day", 5)))
        interval_hours = max(1, int(getattr(self.config, "staggered_interval_hours", 24)))

        batch_to_send = pending
        sub_batches: List[List[Tuple[Path, Path]]] = [pending]
        state: Optional[StaggeredUploadState] = None

        if use_staggered:
            state = StaggeredUploadState(Path(base_dir) / ".upload_schedule_state.json")
            sub_batches = self.plan_days(
                base_dir, pending, daily_limit, custom_output=custom_output,
                sent_names=[] if force_now else state.files_in_window(interval_hours),
            )
            batch_to_send = sub_batches[0]
            log_callback(
                f"🗓️  Staggered Upload Mode: {len(pending)} pending file(s) split into "
                f"{len(sub_batches)} daily sub-batch(es) (max {daily_limit}/day, {interval_hours}h interval)"
            )
            self._log_queue_health(pending, sub_batches, daily_limit, log_callback)

        if dry_run:
            log_callback("🔍 UPLOAD DRY-RUN (no files transferred):")
            if use_staggered:
                for day_idx, sb in enumerate(sub_batches, start=1):
                    names = ", ".join(fp.name for fp, _ in sb)
                    log_callback(f"  • Day {day_idx} ({len(sb)} file(s)): {names}")
                return {
                    "pending": len(pending),
                    "uploaded": 0,
                    "failed": 0,
                    "dry_run": True,
                    "staggered": True,
                    "scheduled_days": len(sub_batches),
                    "today_batch_size": len(batch_to_send),
                }
            for idx, (fp, _) in enumerate(pending, start=1):
                if not fp.exists():
                    continue
                size_mb = fp.stat().st_size / (1024 * 1024)
                log_callback(f"  • [{idx}/{len(pending)}] {fp.parent.parent.name}/{fp.parent.name}/{fp.name} ({size_mb:.2f} MB)")
            return {"pending": len(pending), "uploaded": 0, "failed": 0, "dry_run": True, "staggered": False}

        if state is not None:
            if not force_now:
                remaining_quota, eligible_at = state.remaining_quota_now(
                    daily_limit=daily_limit, interval_hours=interval_hours
                )
                if remaining_quota <= 0 and eligible_at is not None:
                    eligible_str = eligible_at.strftime("%Y-%m-%d %H:%M:%S")
                    log_callback(
                        f"⏳ Staggered upload cooldown active ({interval_hours}h interval). "
                        f"Next sub-batch ({len(batch_to_send)} file(s)) eligible at {eligible_str}."
                    )
                    return {
                        "pending": len(pending),
                        "uploaded": 0,
                        "failed": 0,
                        "dry_run": False,
                        "staggered": True,
                        "deferred": True,
                        "next_eligible_at": eligible_at.isoformat(timespec="seconds"),
                        "scheduled_days": len(sub_batches),
                        "today_batch_size": len(batch_to_send),
                    }
                if remaining_quota < len(batch_to_send):
                    batch_to_send = batch_to_send[:remaining_quota]
                if not batch_to_send:
                    log_callback(
                        "⏳ Nothing more today: the remaining files share an event or concept with today's uploads "
                        "(Adobe 'Similar content' guard). They go out in the next window."
                    )
                    return {
                        "pending": len(pending), "uploaded": 0, "failed": 0, "dry_run": False,
                        "staggered": True, "deferred": True,
                        "scheduled_days": len(sub_batches), "today_batch_size": 0,
                    }

        if not self.is_configured():
            log_callback(
                "❌ Adobe Stock SFTP credentials not configured.\n"
                "   Add ADOBE_SFTP_USER and ADOBE_SFTP_PASS to your local .env file (see .env.example),\n"
                "   retrieved from https://contributor.stock.adobe.com/ -> Upload -> Learn more about SFTP."
            )
            return {
                "pending": len(pending),
                "uploaded": 0,
                "failed": len(batch_to_send),
                "dry_run": False,
                "staggered": use_staggered,
            }

        transport = self.available_transport()
        if transport == "paramiko":
            uploaded, failed, uploaded_names = self._upload_batch_paramiko(batch_to_send, log_callback=log_callback)
        elif transport == "curl_sftp":
            uploaded, failed, uploaded_names = self._upload_batch_curl(batch_to_send, log_callback=log_callback)
        else:
            log_callback("❌ No SFTP transport available. Install paramiko: pip install paramiko")
            return {
                "pending": len(pending),
                "uploaded": 0,
                "failed": len(batch_to_send),
                "dry_run": False,
                "staggered": use_staggered,
            }

        if uploaded > 0:
            self._log_pending_reviews(base_dir, batch_to_send, uploaded_names, log_callback=log_callback)

        if use_staggered and state is not None and uploaded > 0:
            state.record_upload(uploaded_names, interval_hours=interval_hours)
            remaining = len(pending) - uploaded
            if remaining > 0:
                log_callback(
                    f"🗓️  Remaining {remaining} file(s) scheduled across next {max(1, len(sub_batches) - 1)} day(s) "
                    f"(use ./scripts/install_staggered_upload.sh for automatic 24h launchd uploads)."
                )

        log_callback(f"\n🎉 SFTP Upload Complete: {uploaded} uploaded, {failed} failed.")
        if uploaded > 0:
            log_callback(
                "\n📋 NEXT (1-MINUTE HYBRID FINALIZATION ON ADOBE STOCK PORTAL):\n"
                "  1. Open https://contributor.stock.adobe.com/ -> Uploaded Files (New)\n"
                "  2. Upload 'adobe_stock_metadata.csv' from each batch's result/ folder (if ExifTool wasn't used)\n"
                "  3. Select All -> Check 'Created using generative AI tools'. Tick 'People and Property are fictional'\n"
                "     only on files that show people or recognizable property (not on plain objects or textures)\n"
                "     -> File type: Photos only for camera-plausible photoreal, otherwise Illustrations -> 'Submit for Review'"
            )

        return {
            "pending": len(pending),
            "uploaded": uploaded,
            "failed": failed,
            "dry_run": False,
            "staggered": use_staggered,
            "scheduled_days": len(sub_batches) if use_staggered else 1,
            "today_batch_size": len(batch_to_send),
        }
