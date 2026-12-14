#!/usr/bin/env python3
"""
===================================================================
 Microstock Generator (Hybrid Free-Tier Pipeline 2.1)
===================================================================
 Hybrid End-to-End Microstock Automation (Rp 0 / Free-Tier):
   - Step 1 (--research): High-Demand Seasonal & Trend Research ->
     Commercial-Grade Copy-Paste Prompt Pack (.txt & .json)
   - Step 2 & 3 (Manual): Copy-paste prompts & place raw assets in batch/raw/
   - Step 4 (Default): Free-Tier Vision QC + Adobe Stock SEO Metadata +
     4x Upscayl + Anti-Halo Cutout/sRGB JPEG + CSV/IPTC + .txt Run Log
===================================================================
"""

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure UTF-8 output on Windows / multi-platform terminals
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass

from src.pipeline.analytics import generate_portfolio_report
from src.pipeline.cleaner import discover_reset_targets, execute_reset
from src.pipeline.config import PROJECT_ROOT, load_config
from src.pipeline.coordinator import PipelineCoordinator
from src.pipeline.dedup import PortfolioIndex
from src.pipeline.json_importer import import_json_batch
from src.pipeline.llm_router import FreeTierLLMRouter
from src.pipeline.logger import RunLogger
from src.pipeline.market_signals import (
    SUPPORTED_PROVIDERS,
    MarketSignalClient,
    format_quota_report,
)
from src.pipeline.metadata import MetadataEngine
from src.pipeline.outcomes import ReviewOutcomes, format_report, parse_review_text
from src.pipeline.prompt_library import validate_prompt_pack
from src.pipeline.researcher import HighDemandResearcher
from src.pipeline.sales import (
    ADOBE_COUNTS_FILENAME,
    KEYWORD_PERFORMANCE_FILENAME,
    build_keyword_performance,
    counts_opportunity,
    format_sales_report,
    import_sales,
    load_json,
    parse_adobe_counts,
    parse_sales_text,
    save_json,
)
from src.pipeline.semantic_audit import SemanticAuditor
from src.pipeline.uploader import AdobeSFTPUploader


def print_banner(log_fn=print):
    log_fn("""
===================================================================
 🎨 MICROSTOCK GENERATOR (HYBRID FREE-TIER PIPELINE 2.1)
 ⚡ Step 1: High-Demand Research -> Commercial Prompts (.txt)
 ⚡ Step 4: Free-Tier Vision QC + SEO + Upscale + Compliance + .txt Log
===================================================================
""")


def _semantic_auditor(config) -> SemanticAuditor:
    return SemanticAuditor(config.semantic_model_name, config.semantic_pretrained, config.semantic_audit_enabled)


VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}
ALL_RAW_EXTENSIONS = VALID_EXTENSIONS | VIDEO_EXTENSIONS


def get_available_input_folders(base_dir: Path):
    """Finds valid batch subfolders inside base_dir."""
    if not base_dir.exists():
        base_dir.mkdir(parents=True, exist_ok=True)
        return []

    return sorted(
        [
            d for d in base_dir.iterdir()
            if d.is_dir()
            and not d.name.startswith(".")
            and not d.name.endswith("_upscaled")
            and not d.name.endswith("_result")
            and not d.name.endswith("_rejected_qa")
            and not d.name.endswith("_rejected_similar")
            and not d.name.endswith("_temp_in")
            and not d.name.endswith("_temp_isolated")
            and not d.name.endswith("_temp_scene")
            and d.name not in ("result", "raw", "upscaled", "rejected_qa", "rejected_similar", "rejected_ai_qa", "prompts", "logs")
        ],
        key=lambda p: p.name
    )


def ensure_desktop_launchers(base_dir: Path, project_root: Path):
    """Generates 1-click execution shortcuts inside the default desktop working directory."""
    desktop = Path.home() / "Desktop"
    try:
        resolved_base = base_dir.resolve()
        if desktop.exists() and (resolved_base == (desktop / "microstock_generator") or desktop in resolved_base.parents):
            pass
        else:
            return

        base_dir.mkdir(parents=True, exist_ok=True)

        # Clean up legacy / stale launcher filenames on Desktop
        legacy_names = (
            "Run_Microstock_Generator.bat",
            "Run_Microstock_Generator.command",
            "Run_Step1_Research.command",
            "Run_Step2_Microstock_Generator.command",
            "Run_Step5_Upload.command",
            "Run_Upscayl.command",
            "run_microstock_generator.sh",
            "Step2_Open_Raw_Folder.command",
            "Step2_Open_Raw_Folder.bat",
            "Step2_Open_Raw_Folder.sh",
            "Step3_Process_And_Metadata.command",
            "Step3_Process_And_Metadata.bat",
            "Step3_Process_And_Metadata.sh",
            "Step4_QA_Report_And_Preview.command",
            "Step4_QA_Report_And_Preview.bat",
            "Step4_QA_Report_And_Preview.sh",
            "Step5_Upload_SFTP.command",
            "Step5_Upload_SFTP.bat",
            "Step5_Upload_SFTP.sh",
            "Step1b_Research_Video_Prompts.command",
            "Step1b_Research_Video_Prompts.bat",
            "Step1b_Research_Video_Prompts.sh",
        )
        for old_name in legacy_names:
            old_path = base_dir / old_name
            if old_path.is_file():
                old_path.unlink(missing_ok=True)

        if sys.platform == "darwin":
            launchers = [
                (
                    base_dir / "run.command",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.command "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step1_Research_Prompts.command",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./Step1_Research_Prompts.command "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step2_Process_And_Metadata.command",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./Step2_Process_And_Metadata.command "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step3_Upload_SFTP.command",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./Step3_Upload_SFTP.command "$@"\n',
                    True,
                ),
                (
                    base_dir / "Reset_Generated_Files.command",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./Reset_Generated_Files.command "$@"\n',
                    True,
                ),
            ]
        elif sys.platform == "win32":
            launchers = [
                (
                    base_dir / "run.bat",
                    f'@echo off\ncd /d "{project_root}"\ncall run.bat %*\n',
                    False,
                ),
                (
                    base_dir / "Step1_Research_Prompts.bat",
                    f'@echo off\ncd /d "{project_root}"\ncall run.bat --research-all --director %*\n',
                    False,
                ),
                (
                    base_dir / "Step2_Process_And_Metadata.bat",
                    f'@echo off\ncd /d "{project_root}"\ncall run.bat %*\n',
                    False,
                ),
                (
                    base_dir / "Step3_Upload_SFTP.bat",
                    f'@echo off\ncd /d "{project_root}"\ncall run.bat --upload %*\n',
                    False,
                ),
                (
                    base_dir / "Reset_Generated_Files.bat",
                    f'@echo off\ncd /d "{project_root}"\ncall run.bat --reset %*\n',
                    False,
                ),
            ]
        else:
            launchers = [
                (
                    base_dir / "run.sh",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.sh "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step1_Research_Prompts.sh",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.sh --research-all --director "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step2_Process_And_Metadata.sh",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.sh "$@"\n',
                    True,
                ),
                (
                    base_dir / "Step3_Upload_SFTP.sh",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.sh --upload "$@"\n',
                    True,
                ),
                (
                    base_dir / "Reset_Generated_Files.sh",
                    f'#!/usr/bin/env bash\ncd "{project_root}" && ./run.sh --reset "$@"\n',
                    True,
                ),
            ]

        for launcher_path, expected_content, make_exec in launchers:
            current = launcher_path.read_text(encoding="utf-8") if launcher_path.exists() else None
            if current != expected_content:
                launcher_path.write_text(expected_content, encoding="utf-8")
            if make_exec:
                launcher_path.chmod(0o755)
    except Exception:
        pass


def resolve_prompts_dir(config) -> Path:
    """Resolve prompt output directory: explicit prompts_dir > <base_dir>/prompts, with safe fallback."""
    target = config.prompts_dir or (config.base_dir / "prompts")
    try:
        target.mkdir(parents=True, exist_ok=True)
        return target
    except (PermissionError, OSError):
        fallback = PROJECT_ROOT / "output" / "prompts"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _build_market_client(config, provider_override: Optional[str] = None) -> Optional[MarketSignalClient]:
    if not getattr(config, "market_signals_enabled", True):
        return None
    return MarketSignalClient.from_config(config, provider_override=provider_override)


def run_research_step(config, count: int, niche: Optional[str] = None):
    run_logger = RunLogger(config.logs_dir, run_name="research")
    print_banner(run_logger.log)

    ensure_desktop_launchers(config.base_dir, PROJECT_ROOT)
    prompts_dir = resolve_prompts_dir(config)

    router = FreeTierLLMRouter(
        gemini_model=config.gemini_text_model,
        gemini_fallback_models=config.gemini_fallback_models,
        groq_model=config.groq_model,
        groq_vision_model=config.groq_vision_model,
        nvidia_text_model=config.nvidia_text_model,
        nvidia_vision_model=config.nvidia_vision_model,
        github_text_model=config.github_text_model,
        github_vision_model=config.github_vision_model,
        mistral_model=config.mistral_model,
        openrouter_text_model=config.openrouter_text_model,
        openrouter_vision_model=config.openrouter_vision_model,
        min_delay_sec=config.free_tier_delay_sec,
    )
    researcher = HighDemandResearcher(
        llm_router=router,
        market_client=_build_market_client(config),
        market_filter_enabled=config.market_signals_filter_enabled,
        market_min_opportunity=config.market_signals_min_opportunity,
        semantic_auditor=_semantic_auditor(config),
        semantic_prompt_threshold=config.semantic_prompt_threshold,
    )
    result = researcher.run_research(
        output_dir=prompts_dir,
        count=count,
        niche_focus=niche,
        horizon_days_min=config.research_horizon_min_days,
        horizon_days_max=config.research_horizon_max_days,
        history_retention_days=config.research_history_days,
        log_callback=run_logger.log,
    )

    summary_lines = [
        f"Mode            : STEP 1 HIGH-DEMAND RESEARCH",
        f"Buyer Window    : {result['target_window']}",
        f"Provider Used   : {result['provider']}",
        f"Prompts Created : {result['count']}",
        f"History Tracked : {result.get('history_count', 0)} subjects (120-day anti-repeat)",
    ]
    if result.get("scene_txt_path"):
        summary_lines.append(f"Scene JPG TXT   : {result['scene_txt_path']}")
    if result.get("isolated_txt_path"):
        summary_lines.append(f"Isolated PNG TXT: {result['isolated_txt_path']}")
    summary_lines.append(f"Prompt Pack JSON: {result['json_path']}")
    run_logger.write_summary(summary_lines)
    return result


def run_video_research_step(
    config,
    count: int,
    niche: Optional[str] = None,
    video_category: str = "all",
):
    run_logger = RunLogger(config.logs_dir, run_name="research_video")
    print_banner(run_logger.log)

    ensure_desktop_launchers(config.base_dir, PROJECT_ROOT)
    prompts_dir = resolve_prompts_dir(config)

    router = FreeTierLLMRouter(
        gemini_model=config.gemini_text_model,
        gemini_fallback_models=config.gemini_fallback_models,
        groq_model=config.groq_model,
        groq_vision_model=config.groq_vision_model,
        nvidia_text_model=config.nvidia_text_model,
        nvidia_vision_model=config.nvidia_vision_model,
        github_text_model=config.github_text_model,
        github_vision_model=config.github_vision_model,
        mistral_model=config.mistral_model,
        openrouter_text_model=config.openrouter_text_model,
        openrouter_vision_model=config.openrouter_vision_model,
        min_delay_sec=config.free_tier_delay_sec,
    )
    researcher = HighDemandResearcher(
        llm_router=router,
        market_client=_build_market_client(config),
        market_filter_enabled=config.market_signals_filter_enabled,
        market_min_opportunity=config.market_signals_min_opportunity,
        semantic_auditor=_semantic_auditor(config),
        semantic_prompt_threshold=config.semantic_prompt_threshold,
    )
    result = researcher.run_video_research(
        output_dir=prompts_dir,
        count=count,
        niche_focus=niche,
        video_category=video_category,
        horizon_days_min=config.video_horizon_min_days,
        horizon_days_max=config.video_horizon_max_days,
        history_retention_days=config.research_history_days,
        log_callback=run_logger.log,
    )

    run_logger.write_summary([
        f"Mode            : STEP 1B GOOGLE FLOW VIDEO RESEARCH",
        f"Video Category  : {video_category}",
        f"Buyer Window    : {result['target_window']}",
        f"Provider Used   : {result['provider']}",
        f"Prompts Created : {result['count']}",
        f"History Tracked : {result.get('history_count', 0)} video subjects (120-day anti-repeat)",
        f"Prompt Pack TXT : {result['txt_path']}",
        f"Prompt Pack JSON: {result['json_path']}",
    ])
    return result


def run_research_all_step(
    config,
    events_count: Optional[int] = None,
    per_type_count: Optional[int] = None,
    niche: Optional[str] = None,
    video_category: str = "all",
    design_per_event: Optional[int] = None,
) -> Dict[str, Any]:
    """
    1-Click Unified Step 1: Rotate daily Global Events (with 45-day cooldown) and export
    3 tool-specific prompt .txt files (Scene .jpg for Gemini, Isolated .png for Google Flow,
    Video .mov for Google Flow) plus 1 structured .json backup.
    """
    run_logger = RunLogger(config.logs_dir, run_name="research_all")
    print_banner(run_logger.log)

    ensure_desktop_launchers(config.base_dir, PROJECT_ROOT)
    prompts_dir = resolve_prompts_dir(config)

    if events_count is None:
        events_count = 1 if (niche and niche.strip()) else config.research_events_per_day
    # An explicit --per-type is kept as asked; the daily default is shifted towards the strongest event
    weighted_allocation = per_type_count is None
    if per_type_count is None:
        per_type_count = config.research_prompts_per_type
    if design_per_event is None:
        design_per_event = getattr(config, "research_design_per_event", 5)

    router = FreeTierLLMRouter(
        gemini_model=config.gemini_text_model,
        gemini_fallback_models=config.gemini_fallback_models,
        groq_model=config.groq_model,
        groq_vision_model=config.groq_vision_model,
        nvidia_text_model=config.nvidia_text_model,
        nvidia_vision_model=config.nvidia_vision_model,
        github_text_model=config.github_text_model,
        github_vision_model=config.github_vision_model,
        mistral_model=config.mistral_model,
        openrouter_text_model=config.openrouter_text_model,
        openrouter_vision_model=config.openrouter_vision_model,
        min_delay_sec=config.free_tier_delay_sec,
    )
    researcher = HighDemandResearcher(
        llm_router=router,
        market_client=_build_market_client(config),
        market_filter_enabled=config.market_signals_filter_enabled,
        market_min_opportunity=config.market_signals_min_opportunity,
        semantic_auditor=_semantic_auditor(config),
        semantic_prompt_threshold=config.semantic_prompt_threshold,
    )

    result = researcher.run_unified_event_research(
        weighted_allocation=weighted_allocation,
        output_dir=prompts_dir,
        events_count=events_count,
        per_type_count=per_type_count,
        niche_focus=niche,
        video_category=video_category,
        horizon_days_min=config.research_event_horizon_min_days,
        horizon_days_max=config.research_event_horizon_max_days,
        history_retention_days=config.research_history_days,
        event_cooldown_days=config.research_event_cooldown_days,
        log_callback=run_logger.log,
        design_per_event=design_per_event,
    )

    event_names = ", ".join(e["name"] for e in result.get("events", []))
    run_logger.write_summary([
        f"Mode            : STEP 1 UNIFIED GLOBAL EVENT RESEARCH (3 FILES: SCENE/ISOLATED/VIDEO)",
        f"Global Events   : {result['events_count']} ({event_names})",
        f"Structure       : {per_type_count} Scene + {per_type_count} Isolated + {per_type_count} Flow Video per event = {result['count']} prompts",
        f"Buyer Window    : {result['target_window']}",
        f"Trend Regions   : {', '.join(result.get('trend_regions', []))}",
        f"Provider Used   : {result['provider']}",
        f"Scene JPG (Gemini)       : {result['scene_txt_path']}",
        f"Isolated PNG (Flow)      : {result['isolated_txt_path']}",
        f"Video MOV (Flow)         : {result['video_txt_path']}",
        f"Design Assets            : {result.get('design_txt_path') or '-'}",
        f"Unified JSON             : {result['json_path']}",
    ])
    return result


def run_director_step(config, files: List[Path]) -> Dict[str, Any]:
    """Adobe Stock AI Director pass via Claude Code CLI (subscription only, never API billing)."""
    from src.pipeline.stock_director import run_director

    run_logger = RunLogger(config.logs_dir, run_name="director")
    run = run_director(
        files,
        model=config.director_model,
        claude_bin=config.director_claude_bin,
        timeout_sec=config.director_timeout_sec,
        effort=config.director_effort,
        log=run_logger.log,
    )
    done = [r for r in run.results if r.ok]
    lines = [
        "Mode            : ADOBE STOCK AI DIRECTOR (Claude Code, langganan)",
        f"Status          : {'OK' if run.ok else 'BERHENTI'} - {run.message}",
        f"Files refined   : {len(done)}/{len(files)}",
    ]
    for r in run.results:
        lines.append(f"  {'OK ' if r.ok else '-- '} {r.source.name} -> {r.output.name if r.output else r.message}")
    run_logger.write_summary(lines)
    return {"ok": run.ok, "message": run.message, "results": run.results}


def run_upload_step(config, dry_run: bool = False, staggered: Optional[bool] = None, max_per_day: Optional[int] = None):
    run_logger = RunLogger(config.logs_dir, run_name="upload")
    print_banner(run_logger.log)

    ensure_desktop_launchers(config.base_dir, PROJECT_ROOT)
    uploader = AdobeSFTPUploader(config)
    result = uploader.upload_pending(
        base_dir=config.base_dir,
        custom_output=config.output_dir,
        dry_run=dry_run,
        staggered=staggered,
        max_per_day=max_per_day,
        log_callback=run_logger.log,
    )

    run_logger.write_summary([
        f"Mode            : STEP 5 ADOBE STOCK SFTP UPLOAD ({'DRY-RUN' if dry_run else 'LIVE'})",
        f"Staggered       : {result.get('staggered', False)} (days={result.get('scheduled_days', 1)})",
        f"SFTP Host       : {uploader.host}:{uploader.port}",
        f"Transport       : {uploader.available_transport()}",
        f"Pending Found   : {result['pending']}",
        f"Uploaded        : {result['uploaded']}",
        f"Failed          : {result['failed']}",
    ])
    return result


def run_reset_step(
    config,
    include_raw: bool = False,
    keep_prompts: bool = False,
    dry_run: bool = False,
    assume_yes: bool = False,
) -> Dict[str, Any]:
    """Safely preview and delete all pipeline-generated artifacts (upscaled, result, rejected, prompts, logs)."""
    print_banner()
    ensure_desktop_launchers(config.base_dir, PROJECT_ROOT)

    include_prompts = not keep_prompts
    if dry_run:
        return execute_reset(
            config,
            include_raw=include_raw,
            include_prompts=include_prompts,
            include_logs=True,
            dry_run=True,
            log_callback=print,
        )

    targets = discover_reset_targets(
        config,
        include_raw=include_raw,
        include_prompts=include_prompts,
        include_logs=True,
    )
    if not targets:
        print("✨ Workspace is already clean — no generated files or folders found.")
        return {
            "dry_run": False,
            "targets_found": 0,
            "total_files": 0,
            "files_removed": 0,
            "dirs_removed": 0,
            "freed_mb": 0.0,
        }

    # Show preview before asking for confirmation
    execute_reset(
        config,
        include_raw=include_raw,
        include_prompts=include_prompts,
        include_logs=True,
        dry_run=True,
        log_callback=print,
    )

    if not assume_yes:
        raw_note = " (INCLUDING raw/)" if include_raw else " (raw/ preserved)"
        try:
            ans = input(f"\n⚠️  Delete ALL listed generated files{raw_note}? [y/N]: ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("y", "yes"):
            print("❎ Reset cancelled. No files were deleted.")
            return {
                "dry_run": False,
                "cancelled": True,
                "targets_found": len(targets),
                "total_files": sum(int(t["file_count"]) for t in targets),
                "files_removed": 0,
                "dirs_removed": 0,
                "freed_mb": 0.0,
            }

    print("")
    return execute_reset(
        config,
        include_raw=include_raw,
        include_prompts=include_prompts,
        include_logs=True,
        dry_run=False,
        log_callback=print,
    )


def _log_staggered_upload_preview(config, log_fn):
    uploader = AdobeSFTPUploader(config)
    pending = uploader.discover_pending_files(config.base_dir, custom_output=config.output_dir)
    if not pending:
        return
    sub_batches = uploader.plan_days(
        config.base_dir, pending, config.staggered_max_files_per_day, custom_output=config.output_dir
    )
    log_fn(
        f"🗓️  STAGGERED UPLOAD SCHEDULE ({len(pending)} pending -> {len(sub_batches)} day(s), "
        f"max {config.staggered_max_files_per_day}/day, {config.staggered_interval_hours}h interval):"
    )
    for d_idx, sb in enumerate(sub_batches, start=1):
        log_fn(f"   • Day {d_idx}: {', '.join(fp.name for fp, _ in sb)}")
    log_fn("   Tip: Run `./scripts/install_staggered_upload.sh` or `./run.sh --upload --staggered` to execute.\n")


def run_auto_pipeline(
    coordinator: PipelineCoordinator,
    asset_type: str = "auto",
    custom_output: Optional[Path] = None,
    skip_video: bool = False,
    only_video: bool = False,
):
    log = coordinator.log
    print_banner(log)
    cfg = coordinator.config
    base_dir = cfg.base_dir

    ensure_desktop_launchers(base_dir, PROJECT_ROOT)

    log(f"📁 Source Folder      : {base_dir}")
    if custom_output:
        log(f"📂 Output Folder      : {custom_output}")
    elif cfg.output_dir:
        log(f"📂 Output Folder      : {cfg.output_dir}")
    else:
        log(f"📂 Output Folder      : <batch>/result/ (default)")

    log(f"✂️  Remove Background  : {'ENABLED ✅' if cfg.remove_bg else 'DISABLED (Original Background Preserved) ⚪'}")
    if cfg.bg_output_dir:
        log(f"🖼️  Cutouts Output     : {cfg.bg_output_dir}")
    log(f"🤖 Upscayl Binary     : {'OK ✅' if coordinator.upscaler.verify_binary() else 'MISSING ❌ (Skipped/Passthrough)'}")
    log(f"🎬 FFmpeg / FFprobe   : {'OK ✅' if coordinator.video_processor.verify_ffmpeg() else 'MISSING ❌'} / {'OK ✅' if coordinator.video_processor.verify_ffprobe() else ('FFmpeg probe ✅' if coordinator.video_processor.verify_ffmpeg() else 'OpenCV fallback ⚪')}")
    log(f"🧠 Free-Tier Vision   : {', '.join(coordinator.qa_auditor.llm.available_vision_providers()) or 'OFFLINE (LocalMetadataEngine)'}")
    xmp_mode = "ExifTool (System)" if MetadataEngine.has_exiftool() else "Pure-Python XMP/EXIF ✅"
    log(f"🏷️  Metadata Embed     : {xmp_mode if cfg.embed_iptc_metadata else 'DISABLED ⚪'}")
    clip_mode = "ENABLED (OpenCLIP ViT-B-32) ✅" if (cfg.semantic_audit_enabled and SemanticAuditor.packages_installed()) else "SKIPPED/OFFLINE ⚪"
    log(f"🧬 Semantic Audit     : {clip_mode}")
    log(f"🎨 Mode               : {asset_type.upper()} | Video: {'ONLY' if only_video else ('SKIPPED' if skip_video else 'AUTO')}")

    try:
        if not base_dir.exists():
            base_dir.mkdir(parents=True, exist_ok=True)
            log(f"\n📁 Created new input directory at: {base_dir}")
            log("   Please place raw images or videos inside and re-run.")
            return
    except (PermissionError, OSError):
        base_dir = PROJECT_ROOT / "input"
        base_dir.mkdir(parents=True, exist_ok=True)
        cfg.base_dir = base_dir
        log(f"\n📁 Desktop directory was inaccessible. Falling back to: {base_dir}")

    direct_assets = [
        f for f in base_dir.iterdir()
        if f.is_file() and f.suffix.lower() in ALL_RAW_EXTENSIONS and not f.name.startswith(".")
    ]
    raw_subfolder = base_dir / "raw"
    if not direct_assets and raw_subfolder.exists():
        direct_assets = [
            f for f in raw_subfolder.iterdir()
            if f.is_file() and f.suffix.lower() in ALL_RAW_EXTENSIONS and not f.name.startswith(".")
        ]

    folders = get_available_input_folders(base_dir)
    batch_summaries: List[str] = []

    if direct_assets and not folders:
        log(f"\n📦 Found {len(direct_assets)} raw asset(s) directly in: {base_dir}")
        res_dir = custom_output or cfg.output_dir or (base_dir / "result")
        res = coordinator.process_batch_folder(
            base_dir,
            asset_type=asset_type,
            custom_output_folder=res_dir,
            skip_video=skip_video,
            only_video=only_video,
        )
        batch_summaries.append(
            f"{res['folder']}: passed={res['passed']}, skipped={res.get('skipped', 0)}, "
            f"reconciled={res.get('reconciled', 0)}, failed={res['failed']}, ai_rejected={res.get('ai_rejected', 0)}"
        )
        if res["passed"] > 0 or res.get("reconciled", 0) > 0:
            coordinator.print_submission_checklist()
            if cfg.staggered_upload_enabled:
                _log_staggered_upload_preview(cfg, log)
        if coordinator.run_logger:
            coordinator.run_logger.write_summary(batch_summaries)
        return

    top_result_dir = custom_output or cfg.output_dir or (base_dir / "result")
    has_top_results = top_result_dir.exists() and bool(
        list(top_result_dir.glob("*.png"))
        + list(top_result_dir.glob("*.jpg"))
        + list(top_result_dir.glob("*.mp4"))
        + list(top_result_dir.glob("*.mov"))
    )

    if not folders and not direct_assets:
        if has_top_results:
            res = coordinator.process_batch_folder(
                base_dir,
                asset_type=asset_type,
                custom_output_folder=top_result_dir,
                skip_video=skip_video,
                only_video=only_video,
            )
            batch_summaries.append(
                f"{res['folder']}: passed={res['passed']}, skipped={res.get('skipped', 0)}, "
                f"reconciled={res.get('reconciled', 0)}, failed={res['failed']}, ai_rejected={res.get('ai_rejected', 0)}"
            )
            if res.get("reconciled", 0) > 0:
                coordinator.print_submission_checklist()
                if cfg.staggered_upload_enabled:
                    _log_staggered_upload_preview(cfg, log)
            if coordinator.run_logger:
                coordinator.run_logger.write_summary(batch_summaries)
            return
        log(f"\n⚠️ No input folders or raw assets found in: {base_dir}")
        log(f"   Place raw images/videos directly in '{base_dir}' or create batch subfolders (e.g. '{base_dir}/batch1/raw'), then re-run.")
        return

    processed_any = False
    for f in folders:
        result_folder = (custom_output / f.name) if custom_output else ((cfg.output_dir / f.name) if cfg.output_dir else (f / "result"))
        raw_folder = f / "raw"

        assets = [x for x in f.iterdir() if x.is_file() and x.suffix.lower() in ALL_RAW_EXTENSIONS and not x.name.startswith(".")]
        if not assets and raw_folder.exists():
            assets = [x for x in raw_folder.iterdir() if x.is_file() and x.suffix.lower() in ALL_RAW_EXTENSIONS and not x.name.startswith(".")]

        has_existing_results = result_folder.exists() and bool(
            list(result_folder.glob("*.png"))
            + list(result_folder.glob("*.jpg"))
            + list(result_folder.glob("*.mp4"))
            + list(result_folder.glob("*.mov"))
        )
        if not assets and not has_existing_results:
            log(f"⏭️  Skipping '{f.name}': no images or videos found in '{f.name}/' or '{f.name}/raw/'.")
            continue

        res = coordinator.process_batch_folder(
            f,
            asset_type=asset_type,
            custom_output_folder=result_folder,
            skip_video=skip_video,
            only_video=only_video,
        )
        if res["passed"] > 0 or res.get("reconciled", 0) > 0:
            processed_any = True
        batch_summaries.append(
            f"{res['folder']}: passed={res['passed']}, skipped={res.get('skipped', 0)}, "
            f"reconciled={res.get('reconciled', 0)}, failed={res['failed']}, ai_rejected={res.get('ai_rejected', 0)}"
        )

    if processed_any:
        coordinator.print_submission_checklist()
        if cfg.staggered_upload_enabled:
            _log_staggered_upload_preview(cfg, log)
        if coordinator.run_logger:
            coordinator.run_logger.write_summary(batch_summaries)
    else:
        log("\n✅ All folders have already been processed. No new assets to process.")


def main():
    parser = argparse.ArgumentParser(
        description="Microstock Generator - Hybrid Free-Tier Asset Pipeline (Step 1 Research + Step 4 Processing)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )

    # Step 1: High-Demand Research
    parser.add_argument(
        "--research",
        action="store_true",
        help="Run Step 1: High-Demand Research & generate copy-paste commercial-grade image prompts (.txt & .json)"
    )
    parser.add_argument(
        "--research-video",
        action="store_true",
        help="Run Step 1 (Video only): Generate commercial-grade Google Flow (Veo) Video AI prompts (.txt & .json)"
    )
    parser.add_argument(
        "--research-all",
        action="store_true",
        help="Run 1-Click Step 1 exporting 3 separate prompt files (Scene .jpg for Gemini, Isolated .png for Google Flow, Video .mov for Google Flow)"
    )
    parser.add_argument(
        "--video-category",
        choices=["all", "motion_bg", "vfx_overlay", "seasonal_video", "podium_video", "macro_aerial", "vertical_broll"],
        default="all",
        help="Filter Google Flow video prompt category when running --research-video or --research-all"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Number of prompts to generate when running --research / --research-video (or image count for --research-all)"
    )
    parser.add_argument(
        "--video-count",
        type=int,
        default=None,
        help="Optional override for video prompts count (deprecated when using unified --events/--per-type)"
    )
    parser.add_argument(
        "--events",
        type=int,
        default=None,
        help="Number of distinct Global Events to generate in --research-all (default: 5, or 1 when --niche is given)"
    )
    parser.add_argument(
        "--per-type",
        type=int,
        default=None,
        help="Prompts per asset type (Scene + Isolated + Video) for each event in --research-all (default: 3)"
    )
    parser.add_argument(
        "--design",
        type=int,
        default=None,
        help="Design-resource prompts per event in --research-all: overlay, texture, banner, decor PNG, icon (default: 5, 0 = off)"
    )
    parser.add_argument(
        "--director",
        dest="director",
        action="store_true",
        default=None,
        help="After --research-all, refine the prompt .txt files with the Adobe Stock AI Director (Claude Opus via Claude Code subscription)"
    )
    parser.add_argument(
        "--no-director",
        dest="director",
        action="store_false",
        help="Disable the AI Director pass even if director.enabled is true in config.yaml"
    )
    parser.add_argument(
        "--director-files",
        nargs="+",
        default=None,
        help="Run only the AI Director on existing prompt .txt files (writes <file>_director.txt)"
    )
    parser.add_argument(
        "--niche",
        type=str,
        default=None,
        help="Optional niche focus for --research / --research-video (e.g. 'Ramadan lantern', 'corporate silk', 'minimalist skincare')"
    )

    # Step 5: Adobe Stock SFTP Upload
    parser.add_argument(
        "--upload",
        action="store_true",
        help="Run Step 5: Upload pending production-ready assets from result/ folders to Adobe Stock SFTP"
    )
    parser.add_argument(
        "--staggered",
        action="store_true",
        help="Enable staggered upload scheduling (max N files per 24h) or print staggered upload plan after Step 2"
    )
    parser.add_argument(
        "--max-per-day",
        type=int,
        default=None,
        help="Override upload.staggered_max_files_per_day (default: 5)"
    )
    parser.add_argument(
        "--validate-prompts",
        type=str,
        default=None,
        help="Validate a Step 1 prompts JSON file against SKILL v3.2 compliance rules"
    )
    parser.add_argument(
        "--import-json",
        type=str,
        default=None,
        help="Import, sanitize (v3.3 anti-vignette), deduplicate against prompt_history.json, and export a custom Gemini JSON batch"
    )
    parser.add_argument(
        "--batch-slug",
        type=str,
        default=None,
        help="Optional folder/output slug when using --import-json (e.g. 'cny_2027')"
    )
    parser.add_argument(
        "--theme",
        type=str,
        default=None,
        help="Optional human-readable batch theme when using --import-json (e.g. 'Chinese New Year 2027')"
    )

    # Input & Output Directory Options (Step 4)
    parser.add_argument(
        "--input", "-i", "--source", "-s",
        type=str,
        default=None,
        help="Source directory containing raw images or batch subfolders (default: '~/Desktop/microstock_generator')"
    )
    parser.add_argument(
        "--output", "-o", "--result", "-r",
        type=str,
        default=None,
        help="Destination directory for processed assets (default: '<batch>/result/')"
    )

    # Background Removal Options
    bg_group = parser.add_mutually_exclusive_group()
    bg_group.add_argument(
        "--remove-bg",
        dest="remove_bg",
        action="store_true",
        default=None,
        help="Enable AI background removal for isolated studio assets (default)"
    )
    bg_group.add_argument(
        "--no-remove-bg", "--skip-bg-remove",
        dest="remove_bg",
        action="store_false",
        help="Disable background removal; preserve original backgrounds"
    )

    parser.add_argument(
        "--bg-output", "--bg-output-dir",
        type=str,
        default=None,
        help="Optional separate directory to save an extra copy of transparent PNG cutouts"
    )

    # Upscaling & AI QA Options
    parser.add_argument(
        "--skip-upscale", "--no-upscale",
        action="store_true",
        help="Skip AI upscaling (use images at their current resolution)"
    )
    parser.add_argument(
        "--skip-ai-qa",
        action="store_true",
        help="Skip Free-Tier Vision QC & Vision SEO metadata (use offline LocalMetadataEngine)"
    )
    parser.add_argument(
        "--skip-quant-qc",
        action="store_true",
        help="Skip pre-upscale Quantitative Quality Control checks (sharpness, white bg, halo, noise)"
    )

    # Portfolio Health Report
    parser.add_argument(
        "--import-review",
        metavar="FILE",
        default=None,
        help="Import Adobe review results copied from the contributor portal (CSV or one '<filename> <status> [reason]' per line)"
    )
    parser.add_argument(
        "--review-status",
        choices=["accepted", "refused", "pending"],
        default=None,
        help="Status for lines in --import-review that only contain a filename (e.g. a copy of the Refused page)"
    )
    parser.add_argument(
        "--import-sales",
        metavar="FILE",
        default=None,
        help="Import all-time downloads/earnings per file from the contributor portal (CSV/TSV or pasted table); "
             "a new import replaces each file's earlier totals"
    )
    parser.add_argument(
        "--import-adobe-counts",
        metavar="FILE",
        default=None,
        help="Import Adobe Stock search result counts you noted by hand ('keyword, results, gen-AI results' per line)"
    )
    parser.add_argument(
        "--review-report",
        action="store_true",
        help="Show Adobe acceptance rate per asset type, batch/niche and style, plus top refusal reasons"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Window in days for --review-report (0 = all time)"
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Print offline portfolio analytics dashboard (pass rate, MP avg, categories, pending uploads)"
    )

    # Market Signals & Niche Filter (Tasks 2-3, Adobe Stock API alternatives with hard quota caps)
    parser.add_argument(
        "--market-check",
        metavar="QUERIES",
        default=None,
        help="Check demand/competition & opportunity score for comma-separated keywords (e.g. 'solar panel,eco kitchen')"
    )
    parser.add_argument(
        "--market-media",
        choices=["photo", "video"],
        default="photo",
        help="Media type for --market-check (default: photo)"
    )
    parser.add_argument(
        "--market-quota",
        action="store_true",
        help="Show current market API quota usage and remaining limits per provider"
    )
    parser.add_argument(
        "--market-provider",
        choices=["auto", *SUPPORTED_PROVIDERS],
        default=None,
        help="Override market signal provider (auto | pixabay | shutterstock | pexels | apify)"
    )
    parser.add_argument(
        "--no-market-signals",
        action="store_true",
        help="Disable market signal API calls during --research / --research-all / --research-video"
    )

    # Full Reset / Cleanup
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all pipeline-generated outputs (upscaled, result, rejected, QA sheets, caches, prompts, run logs)"
    )
    parser.add_argument(
        "--include-raw",
        action="store_true",
        help="When running --reset, also delete raw/ folders inside batches"
    )
    parser.add_argument(
        "--keep-prompts",
        action="store_true",
        help="When running --reset, keep prompts/ and prompt/event history files"
    )
    parser.add_argument(
        "--yes", "-y",
        action="store_true",
        help="Skip confirmation prompt when running --reset"
    )

    # Mode and Dry-run
    vid_group = parser.add_mutually_exclusive_group()
    vid_group.add_argument(
        "--skip-video",
        action="store_true",
        help="Skip processing video clips (.mp4/.mov) in batch folders"
    )
    vid_group.add_argument(
        "--only-video",
        action="store_true",
        help="Process only video clips (.mp4/.mov) and skip image processing"
    )
    parser.add_argument(
        "--skip-clip",
        action="store_true",
        help="Skip OpenCLIP semantic duplicate & keyword relevance audit for faster processing"
    )
    parser.add_argument(
        "--type", "-t",
        choices=["auto", "isolated", "scene"],
        default="auto",
        help="Asset type mode: auto (automatic detection), isolated (transparent PNG), or scene (sRGB JPEG)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect environment, free-tier API status, binary detection, and configuration without executing"
    )

    args = parser.parse_args()
    config = load_config()

    if args.input:
        config.base_dir = Path(args.input).resolve()
    if args.output:
        config.output_dir = Path(args.output).resolve()
    if args.remove_bg is not None:
        config.remove_bg = args.remove_bg
    if args.bg_output:
        config.bg_output_dir = Path(args.bg_output).resolve()
    if args.skip_upscale:
        config.skip_upscale = True
    if args.skip_ai_qa:
        config.enable_ai_qa = False
        config.enable_vision_metadata = False
    if args.skip_clip:
        config.semantic_audit_enabled = False
    if args.skip_quant_qc:
        config.enable_quantitative_qc = False
    if args.max_per_day is not None:
        config.staggered_max_files_per_day = max(1, int(args.max_per_day))
    if args.staggered:
        config.staggered_upload_enabled = True
    if args.no_market_signals:
        config.market_signals_enabled = False
    if args.market_provider:
        config.market_signals_provider = args.market_provider
        if args.market_provider == "apify":
            config.market_apify_enabled = True

    if args.import_json:
        prompts_dir = config.prompts_dir or (PROJECT_ROOT / "output" / "prompts")
        res = import_json_batch(
            json_path=Path(args.import_json),
            prompts_dir=prompts_dir,
            batch_slug=args.batch_slug,
            theme=args.theme,
            dry_run=args.dry_run,
            embed_text=_semantic_auditor(config).embed_text,
            semantic_threshold=config.semantic_prompt_threshold,
        )
        print_banner()
        mode_tag = " [DRY RUN]" if res["dry_run"] else ""
        print(f"📥 JSON Batch Import{mode_tag}: {args.import_json}")
        print(f" • Theme / Slug      : {res['theme']} ({res['batch_slug']})")
        print(f" • Approved          : {len(res['approved'])} | Skipped (Duplicate): {len(res['skipped'])}")
        vrep = res["validation_report"]
        print(f" • Prompt Validation : {vrep['valid']}/{vrep['total']} valid | Flagged: {vrep['flagged_count']}")
        print(f" • History Total     : {res['history_total']} entries (120-day rolling memory)")
        if res["sanitization_notes"]:
            print(f" • Auto-Sanitized    : {len(res['sanitization_notes'])} asset(s) upgraded to v3.3 compliance")
        for skip in res["skipped"]:
            print(f"   ⏭️ Skipped {skip['filename']}: {skip['reason']}")
        for item in vrep["issues"]:
            print(f"   ⚠️ [{item['asset_type'].upper()}] {item['subject']}: {', '.join(item['issues'])}")
        for label, fpath in res["output_files"].items():
            print(f"   ✅ {label:12s} -> {fpath}")
        return

    if args.validate_prompts:
        import json
        p_path = Path(args.validate_prompts).expanduser().resolve()
        payload = json.loads(p_path.read_text(encoding="utf-8"))
        prompts = payload.get("prompts", payload if isinstance(payload, list) else [])
        report = validate_prompt_pack(prompts)
        print_banner()
        print(f"🔎 Prompt Validation: {p_path}")
        print(f"   Valid: {report['valid']}/{report['total']} | Flagged: {report['flagged_count']}")
        for item in report["issues"]:
            print(f"   • [{item['asset_type'].upper()}] {item['subject']}: {', '.join(item['issues'])}")
        return

    if args.import_adobe_counts:
        print_banner()
        src = Path(args.import_adobe_counts).expanduser().resolve()
        new = parse_adobe_counts(src.read_text(encoding="utf-8", errors="replace"))
        counts_path = config.base_dir / ADOBE_COUNTS_FILENAME
        save_json(counts_path, {**load_json(counts_path), **new})
        print(f"📥 Adobe counts import: {src.name} -> {len(new)} keyword(s)")
        for kw, c in sorted(new.items(), key=lambda kv: -counts_opportunity(kv[0], {kv[0]: kv[1]})):
            print(f"   • {kw:32s} {c['results']:>10,} results | {c['genai']:>9,} gen-AI | "
                  f"opportunity {counts_opportunity(kw, {kw: c}):.0f}/100")
        if not new:
            print("   ⚠️ No rows recognised. Use 'keyword, results, gen-AI results' per line.")
        return

    if args.import_sales:
        print_banner()
        src = Path(args.import_sales).expanduser().resolve()
        rows = parse_sales_text(src.read_text(encoding="utf-8", errors="replace"))
        outcomes = ReviewOutcomes.for_base_dir(config.base_dir)
        res = import_sales(outcomes, rows, PortfolioIndex(config.base_dir / ".portfolio_index.json").entries)
        outcomes.save()
        save_json(config.base_dir / KEYWORD_PERFORMANCE_FILENAME, build_keyword_performance(outcomes))
        print(f"📥 Sales import: {src.name} -> {len(rows)} file(s), {res['matched']} matched")
        if res["unmatched"]:
            print(f"   ⚠️ Not found in the upload log or portfolio (skipped): {', '.join(res['unmatched'][:10])}"
                  + (f" and {len(res['unmatched']) - 10} more" if len(res["unmatched"]) > 10 else ""))
        if not rows:
            print("   ⚠️ No rows recognised. Needs a header with filename or title, plus downloads and/or earnings.")
        for line in format_sales_report(outcomes):
            print(line)
        return

    if args.import_review or args.review_report:
        print_banner()
        outcomes = ReviewOutcomes.for_base_dir(config.base_dir)
        if args.import_review:
            src = Path(args.import_review).expanduser().resolve()
            rows = parse_review_text(src.read_text(encoding="utf-8", errors="replace"), default_status=args.review_status)
            counts = outcomes.import_rows(rows)
            outcomes.save()
            print(f"📥 Review import: {src.name} -> {len(rows)} row(s) | ✅ {counts['accepted']} accepted | "
                  f"❌ {counts['refused']} refused | ⏳ {counts['pending']} pending")
            if counts["unknown_file"]:
                print(f"   ℹ️ {counts['unknown_file']} file(s) were not in the upload log (added anyway).")
            if not rows:
                print("   ⚠️ No rows recognised. Use '<filename> <accepted|refused> [reason]' per line, or --review-status.")
        for line in format_report(outcomes.report(days=args.days or None)) + format_sales_report(outcomes):
            print(line)
        return

    if args.market_quota or args.market_check:
        print_banner()
        client = MarketSignalClient.from_config(config, provider_override=args.market_provider)
        if args.market_check:
            queries = [q.strip() for q in str(args.market_check).split(",") if q.strip()]
            if not client.is_available():
                print("⚠️  No market signal API key configured.")
                print("   Set PIXABAY_API_KEY (100% free), SHUTTERSTOCK_API_TOKEN, or PEXELS_API_KEY in .env")
            else:
                print(f"📈 Market Signal Check ({args.market_media}, providers={', '.join(client.configured_providers())}):")
                results = []
                for q in queries:
                    sig = client.query_signal(q, media_type=args.market_media)
                    if sig is not None:
                        results.append(sig)
                results.sort(key=lambda s: -s.opportunity_score)
                for s in results:
                    cache_tag = " [cache]" if s.cached else ""
                    dl_txt = f" | avg_dl={s.avg_downloads:,.0f}" if s.avg_downloads is not None else ""
                    vw_txt = f" | avg_views={s.avg_views:,.0f}" if s.avg_views is not None else ""
                    tags_txt = f" | tags={', '.join(s.top_tags[:5])}" if s.top_tags else ""
                    print(
                        f"   • {s.query:28s} | {s.provider:12s} | supply={s.total_results:>8,} ({s.competition_level:9s})"
                        f"{dl_txt}{vw_txt} | opp={s.opportunity_score:>4.0f}/100 ({s.verdict}){cache_tag}{tags_txt}"
                    )
                for warn in client.limit_warnings:
                    print(f"   🛡️  Quota Guard: {warn}")
                print(
                    f"   📊 Usage this run: {client.live_queries_this_run}/{client.max_queries_per_run} live | "
                    f"{client.cache_hits_this_run} cache hit(s)"
                )
        for line in format_quota_report(client):
            print(line)
        return

    if args.report:
        print_banner()
        generate_portfolio_report(config.base_dir, custom_output=config.output_dir, log_callback=print)
        return

    if args.director_files:
        print_banner()
        run_director_step(config, [Path(f).expanduser().resolve() for f in args.director_files])
        return

    if args.research_all:
        result = run_research_all_step(
            config,
            events_count=args.events,
            per_type_count=args.per_type,
            niche=args.niche,
            video_category=args.video_category,
            design_per_event=args.design,
        )
        use_director = config.director_enabled if args.director is None else args.director
        if use_director:
            files = [
                Path(result[k]) for k in ("scene_txt_path", "isolated_txt_path", "video_txt_path", "design_txt_path")
                if result.get(k)
            ]
            run_director_step(config, files)
        return

    if args.research:
        prompt_count = args.count or config.default_prompt_count
        run_research_step(config, count=prompt_count, niche=args.niche)
        return

    if args.research_video:
        prompt_count = args.count or config.default_video_prompt_count
        run_video_research_step(
            config,
            count=prompt_count,
            niche=args.niche,
            video_category=args.video_category,
        )
        return

    if args.upload:
        run_upload_step(
            config,
            dry_run=args.dry_run,
            staggered=True if args.staggered else None,
            max_per_day=args.max_per_day,
        )
        return

    if args.reset:
        run_reset_step(
            config,
            include_raw=args.include_raw,
            keep_prompts=args.keep_prompts,
            dry_run=args.dry_run,
            assume_yes=args.yes,
        )
        return

    if args.dry_run:
        coordinator = PipelineCoordinator(config)
        uploader = AdobeSFTPUploader(config)
        print_banner()
        print("🔍 DRY RUN ENVIRONMENT CHECK:")
        print(f" • Platform          : {sys.platform} ({'macOS' if sys.platform == 'darwin' else 'Windows' if sys.platform == 'win32' else 'Linux'})")
        print(f" • Project Root      : {PROJECT_ROOT}")
        print(f" • Source Folder     : {config.base_dir}")
        print(f" • Output Folder     : {config.output_dir or '<batch>/result/'}")
        print(f" • Prompts Folder    : {config.prompts_dir or (config.base_dir / 'prompts')}")
        print(f" • Logs Folder (.txt): {config.logs_dir}")
        print(f" • Free-Tier Text    : {', '.join(coordinator.qa_auditor.llm.available_text_providers()) or 'NONE (will use offline blueprints)'}")
        print(f" • Free-Tier Vision  : {', '.join(coordinator.qa_auditor.llm.available_vision_providers()) or 'NONE (will use offline LocalMetadataEngine)'}")
        mkt_client = MarketSignalClient.from_config(config)
        mkt_provs = ", ".join(mkt_client.configured_providers()) or "NONE (set PIXABAY_API_KEY / SHUTTERSTOCK_API_TOKEN / PEXELS_API_KEY in .env)"
        print(f" • Market Signals    : {'ENABLED ✅' if config.market_signals_enabled else 'DISABLED ⚪'} | Providers: {mkt_provs} | Cap: {config.market_signals_max_queries_per_run}/run")
        print(f" • Adobe SFTP Upload : {'CONFIGURED ✅' if uploader.is_configured() else 'NOT CONFIGURED (set ADOBE_SFTP_USER & PASS in .env)'} | Transport: {uploader.available_transport()}")
        xmp_status = "ExifTool (System) ✅" if MetadataEngine.has_exiftool() else "Pure-Python XMP/EXIF Fallback ✅"
        print(f" • Metadata Embed    : {xmp_status if config.embed_iptc_metadata else 'DISABLED ⚪'}")
        clip_status = f"OpenCLIP ({config.semantic_model_name}) ✅" if (config.semantic_audit_enabled and SemanticAuditor.packages_installed()) else "DISABLED/UNAVAILABLE ⚪"
        print(f" • Semantic Audit    : {clip_status}")
        print(f" • Quantitative QC   : {'ENABLED ✅' if config.enable_quantitative_qc else 'DISABLED ⚪'} (Laplacian >= {config.quant_min_laplacian_var:.0f}, WhiteStd < {config.quant_max_white_bg_std:.0f}, Halo < {config.quant_max_halo_intensity:.2f})")
        print(f" • Visual Clustering : {'ENABLED ✅' if config.enable_visual_clustering else 'DISABLED ⚪'} (max {config.max_variations_per_cluster}/cluster, pHash global <= {config.portfolio_dedup_threshold})")
        print(f" • White Matte / USM : Flatten>{config.white_matte_threshold}={'ON ✅' if config.flatten_white_matte else 'OFF'} | Pre-Upscale USM<{config.pre_upscale_sharpen_laplacian_threshold:.0f}={'ON ✅' if config.pre_upscale_sharpen_enabled else 'OFF'}")
        print(f" • Staggered Upload  : {'ENABLED ✅' if config.staggered_upload_enabled else 'OFF (use --staggered)'} (max {config.staggered_max_files_per_day}/day, {config.staggered_interval_hours}h interval)")
        print(f" • Supersampling Cap : >= {config.skip_upscale_if_above_mp} MP skip upscale | max {config.target_max_megapixels} MP output")
        print(f" • Export Adobe CSV  : {'ENABLED ✅' if config.export_csv else 'DISABLED ⚪'}")
        print(f" • Remove Background : {'ENABLED ✅' if config.remove_bg else 'DISABLED ⚪'}")
        print(f" • Upscayl Binary    : {'OK ✅' if coordinator.upscaler.verify_binary() else 'MISSING ❌'}")
        if coordinator.upscaler.bin_path:
            print(f"   - Executable      : {coordinator.upscaler.bin_path}")
            print(f"   - Models Dir      : {coordinator.upscaler.models_dir}")
        else:
            print(f"   {coordinator.upscaler.get_installation_instructions()}")
        ffmpeg_ok = coordinator.video_processor.verify_ffmpeg()
        ffprobe_ok = coordinator.video_processor.verify_ffprobe()
        print(f" • FFmpeg (Video)    : {'OK ✅' if ffmpeg_ok else 'MISSING ❌'} ({coordinator.video_processor.ffmpeg_bin or coordinator.video_processor.get_installation_instructions()})")
        print(f" • FFprobe (Video)   : {'OK ✅' if ffprobe_ok else ('FFmpeg probe ✅' if ffmpeg_ok else 'OpenCV fallback ⚪')}")
        if config.video_export_profile == "prores_hq":
            prof_desc = "prores_hq (Apple ProRes 422 HQ .mov)"
        elif config.video_export_profile == "h264_crf":
            prof_desc = f"h264_crf ({config.video_codec} crf={config.video_crf})"
        else:
            prof_desc = f"h264_adobe ({config.video_target_bitrate_hd_mbps}M HD / {config.video_target_bitrate_4k_mbps}M 4K CBR, GOP={config.video_gop_size})"
        pix_fmt_disp = "yuv422p10le" if config.video_export_profile == "prores_hq" else config.video_pixel_format
        print(f" • Video Export      : {prof_desc}")
        print(f" • Video Rules       : {config.video_min_duration_sec:.0f}-{config.video_max_duration_sec:.0f}s | FPS {config.video_allowed_fps} | -an={config.video_strip_audio} | {pix_fmt_disp} bt709")
        print(f" • Skip Upscale      : {'YES ⏭️' if config.skip_upscale else 'NO'}")
        print(f" • Mode              : {args.type.upper()}")
        return

    run_logger = RunLogger(config.logs_dir, run_name="process")
    coordinator = PipelineCoordinator(config, run_logger=run_logger)
    run_auto_pipeline(
        coordinator,
        asset_type=args.type,
        custom_output=config.output_dir,
        skip_video=args.skip_video,
        only_video=args.only_video,
    )


if __name__ == "__main__":
    main()
