"""
Safe Pipeline Reset & Cleanup Engine (--reset).

Discovers and deletes all pipeline-generated artifacts:
  - upscaled/, result/, rejected_qa/, rejected_ai_qa/, rejected_similar/,
    .video_tmp/, .video_qa_frames/, _temp_isolated/, _temp_scene/
  - qa_contact_sheet.jpg, qa_video_contact_sheet.jpg, .pipeline_cache.json, .pipeline.lock
  - .portfolio_index.json
  - Generated prompts (prompts_*.txt, prompts_*.json, prompt_history.json,
    video_prompt_history.json, event_history.json) unless include_prompts=False
  - Run logs (logs/run_*.txt) unless include_logs=False
  - Optional raw/ folders when include_raw=True

Strictly preserves .command/.bat/.sh launchers, .env, config.yaml, source code, and .venv.
"""

import shutil
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from .config import PROJECT_ROOT, PipelineConfig

GENERATED_BATCH_DIRS: Tuple[str, ...] = (
    "upscaled",
    "result",
    "rejected_qa",
    "rejected_ai_qa",
    "rejected_similar",
    ".video_tmp",
    ".video_qa_frames",
    "_temp_isolated",
    "_temp_scene",
)

GENERATED_BATCH_FILES: Tuple[str, ...] = (
    "qa_contact_sheet.jpg",
    "qa_video_contact_sheet.jpg",
    ".pipeline_cache.json",
    ".pipeline.lock",
)

GENERATED_PROMPT_PATTERNS: Tuple[str, ...] = (
    "prompts_*.txt",
    "gemini_illustration_asset_*.txt",
    "flow_isolated_asset_*.txt",
    "flow_banner_background_and_etc_*.txt",
    "flow_video_asset_*.txt",
    "prompts_*.json",
    "prompt_history.json",
    "video_prompt_history.json",
    "event_history.json",
    "prompt_validation_log.jsonl",
)

_PROTECTED_ROOT_NAMES = frozenset({
    "prompts",
    "logs",
    "raw",
    *GENERATED_BATCH_DIRS,
})


def _dir_stats(dir_path: Path) -> Tuple[int, int]:
    file_count = 0
    total_bytes = 0
    try:
        for p in dir_path.rglob("*"):
            if p.is_file():
                file_count += 1
                try:
                    total_bytes += p.stat().st_size
                except OSError:
                    pass
    except (PermissionError, OSError):
        pass
    return file_count, total_bytes


def _collect_batch_targets(
    batch_dir: Path,
    include_raw: bool,
    seen: Set[Path],
    targets: List[Dict[str, Any]],
):
    dir_names = GENERATED_BATCH_DIRS + (("raw",) if include_raw else ())
    for d_name in dir_names:
        cand = batch_dir / d_name
        try:
            if cand.is_dir():
                res = cand.resolve()
                if res not in seen:
                    seen.add(res)
                    fc, sb = _dir_stats(cand)
                    targets.append({
                        "path": cand,
                        "kind": "dir",
                        "category": f"batch/{d_name}",
                        "file_count": fc,
                        "size_bytes": sb,
                    })
        except (PermissionError, OSError):
            continue

    for f_name in GENERATED_BATCH_FILES:
        cand = batch_dir / f_name
        try:
            if cand.is_file():
                res = cand.resolve()
                if res not in seen:
                    seen.add(res)
                    targets.append({
                        "path": cand,
                        "kind": "file",
                        "category": f"batch/{f_name}",
                        "file_count": 1,
                        "size_bytes": cand.stat().st_size,
                    })
        except (PermissionError, OSError):
            continue


def discover_reset_targets(
    config: PipelineConfig,
    include_raw: bool = False,
    include_prompts: bool = True,
    include_logs: bool = True,
) -> List[Dict[str, Any]]:
    """
    Scan workspace, prompts, logs, and configured output directories for generated files.
    Never touches launchers, .env, config.yaml, source files, or .venv.
    """
    targets: List[Dict[str, Any]] = []
    seen: Set[Path] = set()

    base_dir = config.base_dir
    base_accessible = False
    if base_dir is not None:
        try:
            base_accessible = base_dir.exists()
        except (PermissionError, OSError):
            base_accessible = False

    if base_accessible:
        # 1. Top-level generated dirs/files (if base_dir itself is a direct batch)
        _collect_batch_targets(base_dir, include_raw=include_raw, seen=seen, targets=targets)

        # 2. Portfolio index & staggered upload state at base_dir
        for state_name, cat_label in (
            (".portfolio_index.json", "portfolio_index"),
            (".upload_schedule_state.json", "upload_schedule_state"),
        ):
            idx_file = base_dir / state_name
            try:
                if idx_file.is_file():
                    res = idx_file.resolve()
                    if res not in seen:
                        seen.add(res)
                        targets.append({
                            "path": idx_file,
                            "kind": "file",
                            "category": cat_label,
                            "file_count": 1,
                            "size_bytes": idx_file.stat().st_size,
                        })
            except (PermissionError, OSError):
                pass

        # 3. Every batch subfolder inside base_dir
        try:
            for sub in sorted(base_dir.iterdir()):
                if not sub.is_dir() or sub.name.startswith(".") or sub.name in _PROTECTED_ROOT_NAMES:
                    continue
                _collect_batch_targets(sub, include_raw=include_raw, seen=seen, targets=targets)
        except (PermissionError, OSError):
            pass

    # 4. Explicit custom output_dir / bg_output_dir (when separate from base_dir)
    for opt_dir, cat_label in ((config.output_dir, "custom_output"), (config.bg_output_dir, "bg_output")):
        if opt_dir is None:
            continue
        try:
            if not opt_dir.exists():
                continue
            opt_res = opt_dir.resolve()
            if opt_res == PROJECT_ROOT.resolve() or (base_dir is not None and opt_res == base_dir.resolve()):
                continue
            for item in sorted(opt_dir.iterdir()):
                res = item.resolve()
                if res in seen:
                    continue
                if item.is_dir():
                    seen.add(res)
                    fc, sb = _dir_stats(item)
                    targets.append({
                        "path": item,
                        "kind": "dir",
                        "category": cat_label,
                        "file_count": fc,
                        "size_bytes": sb,
                    })
                elif item.is_file() and item.suffix.lower() in (".jpg", ".jpeg", ".png", ".mp4", ".mov", ".csv", ".json"):
                    seen.add(res)
                    targets.append({
                        "path": item,
                        "kind": "file",
                        "category": cat_label,
                        "file_count": 1,
                        "size_bytes": item.stat().st_size,
                    })
        except (PermissionError, OSError):
            continue

    # 5. Generated prompts & histories
    if include_prompts:
        prompt_dirs: List[Path] = []
        if config.prompts_dir is not None:
            prompt_dirs.append(config.prompts_dir)
        if base_dir is not None:
            prompt_dirs.append(base_dir / "prompts")
        for pdir in prompt_dirs:
            try:
                if not pdir.is_dir():
                    continue
                for pat in GENERATED_PROMPT_PATTERNS:
                    for pf in sorted(pdir.glob(pat)):
                        if pf.is_file():
                            res = pf.resolve()
                            if res not in seen:
                                seen.add(res)
                                targets.append({
                                    "path": pf,
                                    "kind": "file",
                                    "category": "prompts",
                                    "file_count": 1,
                                    "size_bytes": pf.stat().st_size,
                                })
            except (PermissionError, OSError):
                continue

    # 6. Plain-text run logs (logs/run_*.txt only)
    if include_logs and config.logs_dir is not None:
        try:
            if config.logs_dir.is_dir():
                for lf in sorted(config.logs_dir.glob("run_*.txt")):
                    if lf.is_file():
                        res = lf.resolve()
                        if res not in seen:
                            seen.add(res)
                            targets.append({
                                "path": lf,
                                "kind": "file",
                                "category": "logs",
                                "file_count": 1,
                                "size_bytes": lf.stat().st_size,
                            })
        except (PermissionError, OSError):
            pass

    return targets


def execute_reset(
    config: PipelineConfig,
    include_raw: bool = False,
    include_prompts: bool = True,
    include_logs: bool = True,
    dry_run: bool = False,
    log_callback=print,
) -> Dict[str, Any]:
    """
    Delete all discovered generated files/directories (or preview if dry_run=True).
    Returns detailed deletion metrics.
    """
    targets = discover_reset_targets(
        config,
        include_raw=include_raw,
        include_prompts=include_prompts,
        include_logs=include_logs,
    )

    total_files = sum(int(t["file_count"]) for t in targets)
    total_bytes = sum(int(t["size_bytes"]) for t in targets)
    total_mb = round(total_bytes / (1024 * 1024), 2)

    if not targets:
        log_callback("✨ Workspace is already clean — no generated files or folders found.")
        return {
            "dry_run": dry_run,
            "targets_found": 0,
            "total_files": 0,
            "files_removed": 0,
            "dirs_removed": 0,
            "freed_mb": 0.0,
        }

    header = "🔍 RESET DRY-RUN PREVIEW (nothing deleted):" if dry_run else "🧹 RESETTING GENERATED FILES:"
    log_callback(header)
    for t in targets:
        mb = t["size_bytes"] / (1024 * 1024)
        kind_tag = f"DIR ({t['file_count']} files)" if t["kind"] == "dir" else "FILE"
        log_callback(f"  • [{t['category']}] {t['path']}  [{kind_tag}, {mb:.2f} MB]")

    log_callback(f"\n📦 Summary: {len(targets)} target(s), {total_files} file(s), {total_mb:.2f} MB")

    if dry_run:
        return {
            "dry_run": True,
            "targets_found": len(targets),
            "total_files": total_files,
            "files_removed": 0,
            "dirs_removed": 0,
            "freed_mb": 0.0,
        }

    files_removed = 0
    dirs_removed = 0
    freed_bytes = 0

    for t in targets:
        p: Path = t["path"]
        try:
            if t["kind"] == "dir":
                if p.exists():
                    shutil.rmtree(p, ignore_errors=False)
                    dirs_removed += 1
                    files_removed += int(t["file_count"])
                    freed_bytes += int(t["size_bytes"])
            else:
                if p.exists():
                    p.unlink(missing_ok=True)
                    files_removed += 1
                    freed_bytes += int(t["size_bytes"])
        except Exception as e:
            log_callback(f"  ⚠️ Could not remove {p}: {e}")

    freed_mb = round(freed_bytes / (1024 * 1024), 2)
    log_callback(
        f"✅ Reset complete: removed {dirs_removed} folder(s) & {files_removed} file(s) ({freed_mb:.2f} MB freed)."
    )
    return {
        "dry_run": False,
        "targets_found": len(targets),
        "total_files": total_files,
        "files_removed": files_removed,
        "dirs_removed": dirs_removed,
        "freed_mb": freed_mb,
    }
