import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from main import run_reset_step
from src.pipeline.cleaner import discover_reset_targets, execute_reset
from src.pipeline.config import PipelineConfig


def _build_populated_workspace(tmp_path: Path) -> PipelineConfig:
    base_dir = tmp_path / "workspace"
    prompts_dir = base_dir / "prompts"
    logs_dir = tmp_path / "logs"
    batch = base_dir / "lunar_new_year"

    for d in (
        batch / "raw",
        batch / "upscaled",
        batch / "result",
        batch / "rejected_qa",
        batch / "rejected_ai_qa",
        batch / "rejected_similar",
        batch / ".video_tmp",
        batch / ".video_qa_frames",
        prompts_dir,
        logs_dir,
    ):
        d.mkdir(parents=True, exist_ok=True)

    # Raw & launcher files that should survive default reset
    (batch / "raw" / "input_clip.mp4").write_bytes(b"raw-video")
    (base_dir / "Step1_Research_Prompts.command").write_text("#!/bin/sh\n", encoding="utf-8")

    # Generated files that MUST be removed
    (batch / "upscaled" / "a_up.png").write_bytes(b"up")
    (batch / "result" / "lunar_01.jpg").write_bytes(b"res")
    (batch / "result" / "adobe_stock_metadata.csv").write_text("Filename,Title\n", encoding="utf-8")
    (batch / "result" / "manifest.json").write_text("{}", encoding="utf-8")
    (batch / "rejected_qa" / "bad.jpg").write_bytes(b"rej")
    (batch / "rejected_ai_qa" / "ai.jpg").write_bytes(b"rej2")
    (batch / "rejected_similar" / "dup.jpg").write_bytes(b"dup")
    (batch / ".video_tmp" / "tmp.jpg").write_bytes(b"tmp")
    (batch / ".video_qa_frames" / "frame.jpg").write_bytes(b"vf")
    (batch / "qa_contact_sheet.jpg").write_bytes(b"sheet")
    (batch / "qa_video_contact_sheet.jpg").write_bytes(b"vsheet")
    (batch / ".pipeline_cache.json").write_text("{}", encoding="utf-8")
    (base_dir / ".portfolio_index.json").write_text("{}", encoding="utf-8")

    (prompts_dir / "prompts_2026-12-01_000000.txt").write_text("prompt", encoding="utf-8")
    (prompts_dir / "prompts_2026-12-01_000000.json").write_text("{}", encoding="utf-8")
    (prompts_dir / "prompt_history.json").write_text("{}", encoding="utf-8")
    (prompts_dir / "video_prompt_history.json").write_text("{}", encoding="utf-8")
    (prompts_dir / "event_history.json").write_text("{}", encoding="utf-8")
    (logs_dir / "run_process_2026-12-01_000000.txt").write_text("log", encoding="utf-8")

    cfg = PipelineConfig()
    cfg.base_dir = base_dir
    cfg.prompts_dir = prompts_dir
    cfg.logs_dir = logs_dir
    return cfg


def test_reset_dry_run_deletes_nothing(tmp_path):
    cfg = _build_populated_workspace(tmp_path)
    targets = discover_reset_targets(cfg)
    assert len(targets) >= 15

    res = execute_reset(cfg, dry_run=True, log_callback=lambda *_: None)
    assert res["dry_run"] is True
    assert res["targets_found"] >= 15
    assert res["files_removed"] == 0
    assert res["dirs_removed"] == 0
    assert (cfg.base_dir / "lunar_new_year" / "upscaled" / "a_up.png").exists()
    assert (cfg.base_dir / "lunar_new_year" / "result" / "lunar_01.jpg").exists()
    assert (cfg.prompts_dir / "prompts_2026-12-01_000000.txt").exists()


def test_reset_default_removes_generated_and_preserves_raw_and_launchers(tmp_path):
    cfg = _build_populated_workspace(tmp_path)
    res = execute_reset(cfg, include_raw=False, include_prompts=True, include_logs=True, log_callback=lambda *_: None)

    assert res["dry_run"] is False
    assert res["dirs_removed"] >= 7
    assert res["files_removed"] >= 15

    batch = cfg.base_dir / "lunar_new_year"
    assert not (batch / "upscaled").exists()
    assert not (batch / "result").exists()
    assert not (batch / "rejected_qa").exists()
    assert not (batch / "rejected_ai_qa").exists()
    assert not (batch / "rejected_similar").exists()
    assert not (batch / ".video_tmp").exists()
    assert not (batch / ".video_qa_frames").exists()
    assert not (batch / "qa_contact_sheet.jpg").exists()
    assert not (batch / "qa_video_contact_sheet.jpg").exists()
    assert not (batch / ".pipeline_cache.json").exists()
    assert not (cfg.base_dir / ".portfolio_index.json").exists()
    assert not (cfg.prompts_dir / "prompts_2026-12-01_000000.txt").exists()
    assert not (cfg.prompts_dir / "event_history.json").exists()
    assert not (cfg.logs_dir / "run_process_2026-12-01_000000.txt").exists()

    # Preserved
    assert (batch / "raw" / "input_clip.mp4").exists()
    assert (cfg.base_dir / "Step1_Research_Prompts.command").exists()


def test_reset_include_raw_and_keep_prompts_flags(tmp_path):
    cfg = _build_populated_workspace(tmp_path)
    # Keep prompts + delete raw
    res = execute_reset(cfg, include_raw=True, include_prompts=False, include_logs=True, log_callback=lambda *_: None)
    assert res["dirs_removed"] >= 8
    assert not (cfg.base_dir / "lunar_new_year" / "raw").exists()
    assert (cfg.prompts_dir / "prompts_2026-12-01_000000.txt").exists()
    assert (cfg.prompts_dir / "event_history.json").exists()
    assert (cfg.base_dir / "Step1_Research_Prompts.command").exists()


def test_reset_interactive_confirmation_cancel_and_yes(tmp_path):
    cfg = _build_populated_workspace(tmp_path)

    with patch("builtins.input", return_value="n"):
        cancelled = run_reset_step(cfg, assume_yes=False)
    assert cancelled.get("cancelled") is True
    assert (cfg.base_dir / "lunar_new_year" / "result" / "lunar_01.jpg").exists()

    confirmed = run_reset_step(cfg, assume_yes=True)
    assert confirmed["files_removed"] >= 15
    assert not (cfg.base_dir / "lunar_new_year" / "result").exists()


def test_reset_command_launcher_valid_and_executable():
    launcher = PROJECT_ROOT / "Reset_Generated_Files.command"
    assert launcher.is_file()
    assert os.access(launcher, os.X_OK)
    assert "--reset" in launcher.read_text(encoding="utf-8")
    chk = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
    assert chk.returncode == 0, chk.stderr
