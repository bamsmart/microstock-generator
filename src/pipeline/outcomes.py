"""
Adobe Stock Review Outcomes (feedback loop).

Every uploaded file is logged as 'pending' in <base_dir>/.review_outcomes.json with its asset type,
batch (niche) and style. After Adobe reviews them, copy the result list from the contributor
portal into a text/CSV file and runs:

    python main.py --import-review refused.txt [--review-status refused]
    python main.py --review-report [--days 14]

The report shows acceptance per asset type, batch/niche and style plus the top refusal reasons,
so research can favour what passes (Adobe's weekly upload quota follows the acceptance rate).
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

OUTCOMES_FILENAME = ".review_outcomes.json"
STATUSES = ("pending", "accepted", "refused")

_STATUS_ALIASES = {
    "accepted": "accepted", "approved": "accepted", "approve": "accepted", "accept": "accepted",
    "diterima": "accepted", "lolos": "accepted",
    "refused": "refused", "rejected": "refused", "reject": "refused", "refuse": "refused", "declined": "refused",
    "ditolak": "refused",
    "pending": "pending", "in review": "pending", "in_review": "pending", "submitted": "pending",
}

# Adobe refusal reasons as shown in the contributor portal (normalized label -> regex)
REFUSAL_REASONS = {
    "quality issues": r"quality|technical|focus|noise|artifact|over-?process|soft",
    "similar content": r"similar|duplicate|spam",
    "intellectual property": r"intellectual|property|ip\b|trademark|copyright|logo|brand",
    "low commercial appeal": r"commercial|appeal|aesthetic",
    "metadata": r"metadata|title|keyword",
    "release required": r"release|recogni[sz]able",
    "generative ai": r"generative|gen\s*ai|ai\s*content",
}

_FILE_RE = re.compile(r"[\w\-. ()]+?\.(?:jpe?g|png|mov|mp4|svg|eps|ai|tiff?)\b", re.IGNORECASE)
_STYLE_RE = re.compile(r"Style:\s*([^.\n]+)", re.IGNORECASE)


def normalize_status(raw: str) -> Optional[str]:
    s = " ".join((raw or "").strip().lower().replace("-", " ").split())
    if s in _STATUS_ALIASES:
        return _STATUS_ALIASES[s]
    for alias, status in _STATUS_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", s):
            return status
    return None


def normalize_reason(raw: str) -> str:
    low = (raw or "").strip().lower()
    if not low:
        return ""
    for label, pat in REFUSAL_REASONS.items():
        if re.search(pat, low):
            return label
    return low[:60]


def style_from_prompt(prompt: str) -> str:
    m = _STYLE_RE.search(prompt or "")
    return m.group(1).strip() if m else ""


def parse_review_text(text: str, default_status: Optional[str] = None) -> List[Dict[str, str]]:
    """
    Parse review results pasted from the contributor portal. Accepted shapes, one file per line:
      - CSV/TSV with a header containing filename + status (+ reason)
      - "<filename> <status> [reason]" separated by tabs, commas, pipes, ' - ' or spaces
      - just "<filename> [reason]" when default_status is given (e.g. a copy of the Refused page)
    A reason on its own line right after a filename line is attached to that file.
    """
    rows: List[Dict[str, str]] = []
    text = (text or "").replace("\r\n", "\n")
    first = text.strip().split("\n", 1)[0].lower() if text.strip() else ""
    if "filename" in first or ("file" in first and "status" in first):
        dialect_delim = "\t" if "\t" in first else ","
        for rec in csv.DictReader(io.StringIO(text.strip()), delimiter=dialect_delim):
            low = {str(k).strip().lower(): (v or "").strip() for k, v in rec.items() if k}
            fn = low.get("filename") or low.get("file") or low.get("file name") or ""
            status = normalize_status(low.get("status", "")) or default_status
            if fn and status:
                rows.append({"filename": Path(fn).name, "status": status,
                             "reason": normalize_reason(low.get("reason", "") or low.get("refusal reason", ""))})
        return rows

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        m = _FILE_RE.search(line)
        if not m:
            # reason-only line following a file line
            if rows and not rows[-1]["reason"] and rows[-1]["status"] == "refused":
                rows[-1]["reason"] = normalize_reason(line)
            continue
        fn = Path(m.group(0).strip()).name
        rest = (line[: m.start()] + " " + line[m.end():]).strip(" \t,|;-")
        status = None
        reason = ""
        parts = [p.strip() for p in re.split(r"\t|,|\||;| - ", rest) if p.strip()]
        for i, p in enumerate(parts):
            st = normalize_status(p)
            if st and status is None:
                status = st
                # "refused quality issues" in one space-separated chunk: keep the words after the status
                head = re.match(r"\s*(\S+(?:\s+review)?)\s*(.*)", p)
                tail = head.group(2) if head and normalize_status(head.group(1)) == st else ""
                reason = " ".join([tail] + parts[i + 1:]).strip()
                break
        if status is None:
            status = default_status
            reason = rest
        if not status:
            continue
        rows.append({"filename": fn, "status": status, "reason": normalize_reason(reason) if status == "refused" else ""})
    return rows


class ReviewOutcomes:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: Dict[str, Dict[str, Any]] = self._load()

    @classmethod
    def for_base_dir(cls, base_dir: Path) -> "ReviewOutcomes":
        return cls(Path(base_dir) / OUTCOMES_FILENAME)

    def _load(self) -> Dict[str, Dict[str, Any]]:
        try:
            return dict(json.loads(self.path.read_text(encoding="utf-8")).get("files", {}))
        except Exception:
            return {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"files": self.data}, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def record_upload(self, filename: str, asset_type: str = "", batch: str = "", style: str = "",
                      title: str = "", when: Optional[datetime] = None, keywords: Optional[List[str]] = None) -> None:
        now = (when or datetime.now()).isoformat(timespec="seconds")
        rec = self.data.get(filename, {})
        rec.update({
            "asset_type": asset_type or rec.get("asset_type", ""),
            "batch": batch or rec.get("batch", ""),
            "style": style or rec.get("style", ""),
            "title": title or rec.get("title", ""),
            "keywords": list(keywords or [])[:10] or rec.get("keywords", []),
            "uploaded_at": rec.get("uploaded_at") or now,
        })
        rec.setdefault("status", "pending")
        rec.setdefault("reason", "")
        rec["updated_at"] = now
        self.data[filename] = rec

    def set_status(self, filename: str, status: str, reason: str = "", when: Optional[datetime] = None) -> bool:
        """Update a file's review result. Returns False for an unknown status."""
        if status not in STATUSES:
            return False
        now = (when or datetime.now()).isoformat(timespec="seconds")
        rec = self.data.setdefault(filename, {"asset_type": "", "batch": "", "style": "", "uploaded_at": ""})
        rec["status"] = status
        rec["reason"] = reason if status == "refused" else ""
        rec["reviewed_at"] = now
        rec["updated_at"] = now
        return True

    def import_rows(self, rows: Iterable[Dict[str, str]]) -> Dict[str, int]:
        counts = {"accepted": 0, "refused": 0, "pending": 0, "unknown_file": 0}
        for r in rows:
            if r["filename"] not in self.data:
                counts["unknown_file"] += 1
            if self.set_status(r["filename"], r["status"], r.get("reason", "")):
                counts[r["status"]] += 1
        return counts

    # ------------------------------------------------------------------ report
    def _in_window(self, rec: Dict[str, Any], since: Optional[datetime]) -> bool:
        if since is None:
            return True
        stamp = rec.get("reviewed_at") or rec.get("uploaded_at") or rec.get("updated_at") or ""
        try:
            return datetime.fromisoformat(stamp) >= since
        except Exception:
            return False

    def report(self, days: Optional[int] = 7, now: Optional[datetime] = None) -> Dict[str, Any]:
        since = ((now or datetime.now()) - timedelta(days=days)) if days else None
        recs = [r for r in self.data.values() if self._in_window(r, since)]

        def group(key: str) -> List[Tuple[str, Dict[str, Any]]]:
            out: Dict[str, Dict[str, Any]] = {}
            for r in recs:
                g = out.setdefault(r.get(key) or "(unknown)", {"accepted": 0, "refused": 0, "pending": 0})
                g[r.get("status", "pending")] = g.get(r.get("status", "pending"), 0) + 1
            for g in out.values():
                reviewed = g["accepted"] + g["refused"]
                g["acceptance"] = round(g["accepted"] / reviewed, 3) if reviewed else None
            return sorted(out.items(), key=lambda kv: (-(kv[1]["accepted"] + kv[1]["refused"]), kv[0]))

        reasons: Dict[str, int] = {}
        for r in recs:
            if r.get("status") == "refused":
                k = r.get("reason") or "(no reason)"
                reasons[k] = reasons.get(k, 0) + 1
        acc = sum(1 for r in recs if r.get("status") == "accepted")
        ref = sum(1 for r in recs if r.get("status") == "refused")
        return {
            "days": days,
            "total": len(recs),
            "accepted": acc,
            "refused": ref,
            "pending": sum(1 for r in recs if r.get("status") == "pending"),
            "acceptance": round(acc / (acc + ref), 3) if (acc + ref) else None,
            "by_asset_type": group("asset_type"),
            "by_batch": group("batch"),
            "by_style": group("style"),
            "refusal_reasons": sorted(reasons.items(), key=lambda kv: -kv[1]),
        }


def format_report(rep: Dict[str, Any]) -> List[str]:
    def pct(v: Optional[float]) -> str:
        return "-" if v is None else f"{int(round(v * 100))}%"

    window = f"last {rep['days']} days" if rep.get("days") else "all time"
    lines = [
        f"📊 Adobe Review Report ({window})",
        f"   Files: {rep['total']} | Accepted {rep['accepted']} | Refused {rep['refused']} | Pending {rep['pending']} "
        f"| Acceptance {pct(rep['acceptance'])}",
    ]
    for title, key in (("Asset type", "by_asset_type"), ("Batch / niche", "by_batch"), ("Style", "by_style")):
        rows = [(k, v) for k, v in rep[key] if v["accepted"] + v["refused"] + v["pending"]]
        if not rows:
            continue
        lines.append(f"   {title}:")
        for k, v in rows[:12]:
            lines.append(f"     • {k[:40]:40s} {pct(v['acceptance']):>5s}  (✅{v['accepted']} ❌{v['refused']} ⏳{v['pending']})")
    if rep["refusal_reasons"]:
        lines.append("   Top refusal reasons:")
        for reason, n in rep["refusal_reasons"][:6]:
            lines.append(f"     • {reason}: {n}")
    return lines


# ---------------------------------------------------------------------------- learning loop
REASON_ADVICE = {
    "quality issues": "native 2K/4K only, natural light wording, no fine repeated detail, inspect at 100%",
    "similar content": "fewer variations per concept (max 3), new angles/subjects, spread over days",
    "intellectual property": "no products, logos, landmarks, artworks or branded designs",
    "low commercial appeal": "concrete buyer use case, copy space, atom niche instead of generic subject",
    "metadata": "precise literal title, most relevant 10 keywords first, no AI/tool words",
    "release required": "no recognisable people or private property",
    "generative ai": "tick gen-AI + fictional people/property, never Illustrative Editorial",
}


def learning_summary(
    outcomes: "ReviewOutcomes",
    days: Optional[int] = 90,
    min_reviewed: int = 4,
    weak_below: float = 0.4,
    strong_above: float = 0.75,
) -> Dict[str, Any]:
    """Turn review results into research guidance: weak/strong styles & batches and top refusal reasons."""
    rep = outcomes.report(days=days)

    def split(rows):
        weak, strong = [], []
        for name, g in rows:
            reviewed = g["accepted"] + g["refused"]
            if name == "(unknown)" or reviewed < min_reviewed or g["acceptance"] is None:
                continue
            if g["acceptance"] < weak_below:
                weak.append(name)
            elif g["acceptance"] >= strong_above:
                strong.append(name)
        return weak, strong

    weak_styles, strong_styles = split(rep["by_style"])
    weak_batches, strong_batches = split(rep["by_batch"])
    return {
        "acceptance": rep["acceptance"],
        "reviewed": rep["accepted"] + rep["refused"],
        "weak_styles": weak_styles,
        "strong_styles": strong_styles,
        "weak_batches": weak_batches,
        "strong_batches": strong_batches,
        "top_reasons": [r for r, _ in rep["refusal_reasons"][:3]],
    }


def load_feedback_for_dirs(dirs: Iterable[Path], days: Optional[int] = 90) -> Optional[Dict[str, Any]]:
    """Find .review_outcomes.json in any of `dirs` (base dir, prompts dir or its parent) and summarise it."""
    for d in dirs:
        if not d:
            continue
        p = Path(d) / OUTCOMES_FILENAME
        if p.is_file():
            try:
                fb = learning_summary(ReviewOutcomes(p), days=days)
            except Exception:
                return None
            return fb if fb.get("reviewed") else None
    return None


def feedback_prompt_line(fb: Optional[Dict[str, Any]]) -> str:
    """One prompt line for the research LLM built from your own Adobe review results ('' when no data)."""
    if not fb or not fb.get("reviewed"):
        return ""
    parts = [f"YOUR ADOBE REVIEW RESULTS (last 90 days, acceptance {int(round((fb.get('acceptance') or 0) * 100))}%):"]
    for r in fb.get("top_reasons", []):
        parts.append(f"most refused for '{r}' -> {REASON_ADVICE.get(r, 'avoid what caused it')}.")
    if fb.get("weak_styles"):
        parts.append("Do NOT use these styles (low acceptance): " + "; ".join(fb["weak_styles"][:5]) + ".")
    if fb.get("strong_styles"):
        parts.append("Styles that pass review well: " + "; ".join(fb["strong_styles"][:5]) + ".")
    if fb.get("weak_batches"):
        parts.append("Themes with low acceptance (change angle or skip): " + "; ".join(fb["weak_batches"][:5]) + ".")
    return " ".join(parts) + "\n"
