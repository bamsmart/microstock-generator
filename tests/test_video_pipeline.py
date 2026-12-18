import csv
import json
import shutil
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline.analytics import generate_portfolio_report
from src.pipeline.compliance import lint_video_prompt
from src.pipeline.config import PipelineConfig, load_config
from src.pipeline.coordinator import PipelineCoordinator
from src.pipeline.llm_router import FreeTierLLMRouter
from src.pipeline.local_metadata import LocalMetadataEngine
from src.pipeline.qa_auditor import VisionQAAuditor
from src.pipeline.qa_preview import generate_video_qa_contact_sheet
from src.pipeline.researcher import HighDemandResearcher
from src.pipeline.uploader import AdobeSFTPUploader
from src.pipeline.video_processor import (
    VideoProcessor,
    is_standard_fps,
    nearest_standard_fps,
)
from src.pipeline.video_prompt_library import (
    VIDEO_CATEGORIES,
    generate_offline_video_candidates,
)


def _make_test_mp4(
    path: Path,
    width: int = 1920,
    height: int = 1080,
    fps: float = 24.0,
    duration_sec: float = 6.0,
    seed_offset: int = 0,
) -> Path:
    """Create a real playable synthetic .mp4 file using OpenCV VideoWriter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(fps * duration_sec)))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, float(fps), (width, height))
    assert writer.isOpened(), f"VideoWriter failed to open for {path}"

    # Pre-allocate textured base frame so encoding is fast and sharp for IQA/pHash
    base = np.zeros((height, width, 3), dtype=np.uint8)
    base[:, :, 0] = (40 + seed_offset * 37) % 200
    base[:, :, 1] = (80 + seed_offset * 53) % 200
    base[:, :, 2] = (120 + seed_offset * 71) % 200
    # Crisp geometric rectangles + grid lines so blur_effect & pHash are meaningful
    cv2.rectangle(base, (width // 6, height // 6), (width // 2, height // 2), (235, 200, 110), 6)
    cv2.line(base, (0, height // 2), (width, height // 2), (240, 240, 240), 3)

    try:
        for i in range(n_frames):
            frame = base.copy()
            cx = int((width * 0.25) + (i / max(1, n_frames)) * (width * 0.5))
            cy = int(height * 0.5 + (seed_offset * 25))
            cv2.circle(frame, (cx, min(height - 50, cy)), max(20, min(width, height) // 16), (255, 255, 255), -1)
            writer.write(frame)
    finally:
        writer.release()

    assert path.exists() and path.stat().st_size > 0
    return path


def test_video_skill_file_valid_frontmatter_and_sections():
    skill_path = PROJECT_ROOT / ".agent" / "skills" / "microstock-video-flow" / "SKILL.md"
    assert skill_path.exists()
    content = skill_path.read_text(encoding="utf-8")
    assert content.startswith("---\n")
    assert "name: microstock-video-flow" in content
    assert "5th-Second" in content or "5.0s" in content
    assert "Created using generative AI tools" in content
    assert "#000000" in content
    assert "-an" in content


def test_video_config_loads_video_section():
    cfg = load_config(PROJECT_ROOT / "config.yaml")
    assert cfg.video_min_duration_sec == 5.0
    assert cfg.video_max_duration_sec == 60.0
    assert cfg.video_allowed_fps == [24.0, 25.0, 30.0, 50.0, 60.0]
    assert "1920x1080" in cfg.video_allowed_resolutions
    assert "2048x1080" in cfg.video_allowed_resolutions
    assert "3840x2160" in cfg.video_allowed_resolutions
    assert "4096x2160" in cfg.video_allowed_resolutions
    assert "1080x1920" in cfg.video_allowed_resolutions
    assert "2160x3840" in cfg.video_allowed_resolutions
    assert cfg.video_strip_audio is True
    assert cfg.video_codec == "libx264"
    assert cfg.video_pixel_format == "yuv420p"
    assert cfg.video_crf == 18


def test_video_prompt_library_and_linter():
    for cat in VIDEO_CATEGORIES:
        cands = generate_offline_video_candidates(video_category=cat, target_months=[2, 3], rotation_seed=10)
        assert len(cands) >= 1
        assert all(c["video_category"] == cat for c in cands)
        if cat == "vertical_broll":
            assert all(c["aspect_ratio"] == "9:16" for c in cands)

    # Linter strips brands, artist references, AI buzzwords & adds VFX black background
    raw = "8k photorealistic Nike sparks in the style of Banksy"
    cleaned, warns = lint_video_prompt(raw, video_category="vfx_overlay")
    low = cleaned.lower()
    assert "nike" not in low
    assert "banksy" not in low
    assert "8k" not in low
    assert "photorealistic" not in low
    assert "#000000" in low
    assert "no text" in low
    assert "no watermarks" in low
    assert len(warns) >= 3


def test_run_video_research_offline_and_anti_repeat(tmp_path):
    router = FreeTierLLMRouter()
    router.gemini_key = ""
    router.groq_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    res1 = researcher.run_video_research(
        output_dir=tmp_path,
        count=6,
        video_category="all",
        today=date(2026, 11, 30),
        log_callback=lambda *_: None,
    )
    assert res1["count"] == 6
    assert res1["txt_path"].exists()
    assert res1["json_path"].exists()
    assert res1["txt_path"].name.startswith("flow_video_asset_")

    payload = json.loads(res1["json_path"].read_text(encoding="utf-8"))
    assert payload["mode"] == "video"
    assert len(payload["prompts"]) == 6
    for p in payload["prompts"]:
        assert p["suggested_filename"].endswith(".mov")
        assert len(p["suggested_filename"]) <= 30

    # Second run on same day must avoid repeating subjects from first run
    res2 = researcher.run_video_research(
        output_dir=tmp_path,
        count=6,
        video_category="all",
        today=date(2026, 11, 30),
        log_callback=lambda *_: None,
    )
    subj1 = {p["subject"] for p in res1["prompts"]}
    subj2 = {p["subject"] for p in res2["prompts"]}
    assert subj1.isdisjoint(subj2)


def test_fps_helpers_and_raw_validation_rules():
    assert is_standard_fps(23.976) is True
    assert is_standard_fps(24.0) is True
    assert is_standard_fps(25.0) is True
    assert is_standard_fps(29.97) is True
    assert is_standard_fps(30.0) is True
    assert is_standard_fps(50.0, [24.0, 25.0, 30.0, 50.0, 60.0]) is True
    assert is_standard_fps(59.94) is True
    assert is_standard_fps(60.0) is True
    assert is_standard_fps(48.0) is False
    assert nearest_standard_fps(48.0, [24.0, 25.0, 30.0, 50.0, 60.0]) == 30
    assert nearest_standard_fps(23.98) == 24

    cfg = PipelineConfig()
    vp = VideoProcessor(cfg)

    # Reject < 5s
    r_short = vp.validate_raw_video({"readable": True, "duration_sec": 4.2, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": False})
    assert r_short["passed"] is False
    assert any("below Adobe Stock minimum" in e for e in r_short["errors"])

    # Reject > 60s
    r_long = vp.validate_raw_video({"readable": True, "duration_sec": 65.0, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": False})
    assert r_long["passed"] is False
    assert any("exceeds Adobe Stock maximum" in e for e in r_long["errors"])

    # Reject 720p
    r_720 = vp.validate_raw_video({"readable": True, "duration_sec": 8.0, "width": 1280, "height": 720, "fps": 30.0, "has_audio": False})
    assert r_720["passed"] is False
    assert any("1080p" in e for e in r_720["errors"])

    # Accept 4K horizontal & 9:16 vertical, and flag 48 fps for auto-conform
    r_4k_48 = vp.validate_raw_video({"readable": True, "duration_sec": 8.0, "width": 3840, "height": 2160, "fps": 48.0, "has_audio": True})
    assert r_4k_48["passed"] is True
    assert r_4k_48["needs_fps_conform"] is True
    assert r_4k_48["target_fps"] == 30

    r_vert = vp.validate_raw_video({"readable": True, "duration_sec": 8.0, "width": 1080, "height": 1920, "fps": 24.0, "has_audio": False})
    assert r_vert["passed"] is True

    # Verify default prores_hq FFmpeg command enforces -an, Apple ProRes 422 HQ (.mov), yuv422p10le, bt709, +faststart
    vp.ffmpeg_bin = Path("/usr/bin/ffmpeg")
    assert vp.target_output_extension() == ".mov"
    cmd_pro = vp.build_clean_command(Path("in.mp4"), Path("out.mov"), target_fps=30, probe={"width": 1920, "height": 1080})
    assert "-an" in cmd_pro
    assert "prores_ks" in cmd_pro
    assert "-profile:v" in cmd_pro and "3" in cmd_pro
    assert "yuv422p10le" in cmd_pro
    assert "-colorspace" in cmd_pro and "bt709" in cmd_pro
    assert "-color_primaries" in cmd_pro
    assert "-color_trc" in cmd_pro
    assert "+faststart" in cmd_pro
    assert "-r" in cmd_pro and "30" in cmd_pro

    # Verify h264_adobe profile switches extension & enforces 20M CBR (HD) / 45M CBR (4K)
    cfg.video_export_profile = "h264_adobe"
    vp_h264 = VideoProcessor(cfg)
    vp_h264.ffmpeg_bin = Path("/usr/bin/ffmpeg")
    assert vp_h264.target_output_extension() == ".mp4"
    cmd_hd = vp_h264.build_clean_command(Path("in.mp4"), Path("out.mp4"), target_fps=30, probe={"width": 1920, "height": 1080})
    assert "-an" in cmd_hd
    assert "libx264" in cmd_hd
    assert "yuv420p" in cmd_hd
    assert "-profile:v" in cmd_hd and "high" in cmd_hd
    assert "-g" in cmd_hd and "24" in cmd_hd
    assert "-b:v" in cmd_hd and "20M" in cmd_hd
    assert "-minrate" in cmd_hd and "-maxrate" in cmd_hd
    assert "nal-hrd=cbr" in cmd_hd

    cmd_4k = vp_h264.build_clean_command(Path("in.mp4"), Path("out.mp4"), probe={"width": 3840, "height": 2160})
    assert "-b:v" in cmd_4k and "45M" in cmd_4k

    # Verify low-bitrate warning triggers below 14 Mbps on 1080p
    low_br_res = vp.validate_output_video(
        Path("clip_ok.mp4"),
        {
            "readable": True, "probe_backend": "ffmpeg", "duration_sec": 8.0,
            "width": 1920, "height": 1080, "resolution": "1920x1080", "fps": 30.0,
            "has_audio": False, "file_size_mb": 3.0, "video_codec": "h264",
            "pix_fmt": "yuv420p", "bitrate_mbps": 3.0,
        },
    )
    assert low_br_res["is_valid"] is True
    assert any("Low bitrate" in w for w in low_br_res["warnings"])


def test_real_ffmpeg_clean_and_probe_roundtrip(tmp_path):
    import subprocess

    cfg = load_config(PROJECT_ROOT / "config.yaml")
    cfg.video_export_profile = "prores_hq"  # this test covers the ProRes re-encode path
    cfg.video_remux_if_compliant = False
    vp = VideoProcessor(cfg)
    if not vp.verify_ffmpeg():
        pytest.skip("FFmpeg binary not installed on host")

    # Generate realistic textured 1080p clip via testsrc2 so ProRes 422 HQ encodes naturally (~65 Mbps)
    src = tmp_path / "raw_src.mp4"
    subprocess.run(
        [
            str(vp.ffmpeg_bin), "-y", "-f", "lavfi",
            "-i", "testsrc2=size=1920x1080:rate=24:duration=6",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src),
        ],
        check=True,
        capture_output=True,
    )
    src_probe = vp.probe_video(src)

    # 1. Default profile: prores_hq (.mov)
    dst_mov = tmp_path / "cleaned_out.mov"
    ok, msg = vp.clean_video_for_adobe(src, dst_mov, probe=src_probe)
    assert ok is True, msg
    out_probe = vp.probe_video(dst_mov)
    assert out_probe["readable"] is True
    assert out_probe["probe_backend"] in ("ffprobe", "ffmpeg")
    assert out_probe["video_codec"] == "prores"
    assert out_probe["pix_fmt"] == "yuv422p10le"
    assert out_probe["has_audio"] is False
    assert out_probe["bitrate_mbps"] >= 15.0
    val_out = vp.validate_output_video(dst_mov, out_probe)
    assert val_out["is_valid"] is True
    assert val_out["warnings"] == []

    # 2. Optional h264_adobe CBR profile (.mp4)
    cfg.video_export_profile = "h264_adobe"
    vp_h264 = VideoProcessor(cfg)
    dst_mp4 = tmp_path / "cleaned_h264.mp4"
    ok2, msg2 = vp_h264.clean_video_for_adobe(src, dst_mp4, probe=src_probe)
    assert ok2 is True, msg2
    out_probe2 = vp_h264.probe_video(dst_mp4)
    assert out_probe2["video_codec"] == "h264"
    assert out_probe2["pix_fmt"] == "yuv420p"
    assert out_probe2["has_audio"] is False
    assert out_probe2["bitrate_mbps"] >= 15.0
    val_out2 = vp_h264.validate_output_video(dst_mp4, out_probe2)
    assert val_out2["is_valid"] is True
    assert val_out2["warnings"] == []


def test_real_mp4_probe_keyframes_filmstrip_and_qa_sheet(tmp_path):
    mp4_path = _make_test_mp4(tmp_path / "raw_clip.mp4", width=1920, height=1080, fps=24.0, duration_sec=6.0)

    cfg = PipelineConfig()
    vp = VideoProcessor(cfg)
    probe = vp.probe_video(mp4_path)
    assert probe["readable"] is True
    assert probe["width"] == 1920
    assert probe["height"] == 1080
    assert probe["orientation"] == "horizontal"
    assert probe["duration_sec"] >= 5.5

    kf = vp.extract_key_frames(mp4_path, out_dir=tmp_path / "kf", duration_sec=probe["duration_sec"], check_sec=5.0)
    assert kf["ok"] is True
    assert kf["start_path"].exists()
    assert kf["thumb_5s_path"].exists()
    assert kf["end_path"].exists()
    assert kf["filmstrip_path"].exists()
    assert kf["timestamps"]["thumb_5s"] == 5.0
    assert kf["thumb_phash"]
    assert kf["thumb_iqa"]["blur_effect"] is not None

    with Image.open(kf["filmstrip_path"]) as strip_im:
        assert strip_im.width > strip_im.height

    sheet_path = generate_video_qa_contact_sheet(
        [{
            "filename": "navy_silk_loop_01.mp4",
            "start_path": kf["start_path"],
            "thumb_5s_path": kf["thumb_5s_path"],
            "end_path": kf["end_path"],
            "stats": {**probe, "has_audio": False, "blur_effect": kf["thumb_iqa"]["blur_effect"]},
            "warnings": [],
        }],
        output_path=tmp_path / "qa_video_sheet.jpg",
    )
    assert sheet_path is not None and sheet_path.exists()


def test_local_metadata_and_vision_auditor_video_offline(tmp_path):
    title = LocalMetadataEngine.generate_title("navy silk motion background", asset_type="video")
    kws = LocalMetadataEngine.generate_keywords("golden sparks vfx overlay", asset_type="video", max_count=40)
    assert len(title) <= 70
    assert "," not in title
    assert len(kws) >= 25
    assert "4k" not in kws and "hd" not in kws

    cfg = PipelineConfig()
    router = FreeTierLLMRouter()
    router.gemini_key = ""
    router.groq_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    auditor = VisionQAAuditor(cfg, llm_router=router)
    strip = tmp_path / "strip.jpg"
    Image.new("RGB", (600, 200), (40, 60, 80)).save(strip)

    res = auditor.audit_and_generate_video_metadata(
        filmstrip_path=strip,
        video_path=tmp_path / "golden_sparks_overlay.mp4",
        video_stats={"orientation": "horizontal", "resolution": "1920x1080", "duration_sec": 8.0},
    )
    assert res["passed"] is True
    assert res["suggested_filename"].endswith(".mov")
    assert len(res["suggested_filename"]) <= 30


def test_coordinator_video_end_to_end_and_mixed_batch_csv(tmp_path):
    base_dir = tmp_path / "workspace"
    prompts_dir = base_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    batch = base_dir / "corporate_silk_bg"
    raw_dir = batch / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Save a Step-1 video prompt pack to verify prompt-pack auto-naming preserves .mp4
    (prompts_dir / "prompts_video_2026-11-30_120000.json").write_text(
        json.dumps({
            "mode": "video",
            "prompts": [{
                "asset_type": "video",
                "video_category": "motion_bg",
                "subject": "navy blue silk waves corporate",
                "theme": "Corporate Navy Silk Motion Background",
                "folder_slug": "corporate_silk_bg",
                "suggested_filename": "navy_silk_wave_01.mp4",
            }],
        }),
        encoding="utf-8",
    )

    # 1 valid 6s 1080p clip + 1 invalid 2.5s clip + 1 valid >= 4 MP scene image (mixed batch!)
    good_mp4 = _make_test_mp4(raw_dir / "Flow_Veo_Download_01.mp4", width=1920, height=1080, fps=24.0, duration_sec=6.0, seed_offset=1)
    short_mp4 = _make_test_mp4(raw_dir / "too_short_clip.mp4", width=1920, height=1080, fps=24.0, duration_sec=2.5, seed_offset=2)
    scene_img = raw_dir / "silk_backdrop_still.jpg"
    Image.new("RGB", (2400, 1800), (35, 65, 95)).save(scene_img, format="JPEG", quality=95)

    cfg = load_config(PROJECT_ROOT / "config.yaml")
    cfg.video_export_profile = "prores_hq"  # this test covers the ProRes re-encode path
    cfg.video_remux_if_compliant = False
    cfg.base_dir = base_dir
    cfg.prompts_dir = prompts_dir
    cfg.skip_upscale = True
    cfg.remove_bg = False
    cfg.enable_ai_qa = False
    cfg.enable_vision_metadata = False
    cfg.semantic_audit_enabled = False
    cfg.enable_quantitative_qc = False

    coordinator = PipelineCoordinator(cfg)

    def _fake_clean(src_path: Path, dst_path: Path, probe=None, target_fps=None, log_callback=None):
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst_path)
        return True, "ok"

    if coordinator.video_processor.verify_ffmpeg():
        res = coordinator.process_batch_folder(batch, asset_type="scene")
    else:
        with patch.object(coordinator.video_processor, "clean_video_for_adobe", side_effect=_fake_clean):
            res = coordinator.process_batch_folder(batch, asset_type="scene")

    assert res["video_passed"] == 1
    assert res["image_passed"] == 1
    assert res["passed"] == 2
    assert (batch / "rejected_qa" / "too_short_clip.mp4").exists()

    result_dir = batch / "result"
    assert (result_dir / "navy_silk_wave_01.mov").exists()
    assert (batch / "qa_contact_sheet.jpg").exists()
    assert (batch / "qa_video_contact_sheet.jpg").exists()

    # Verify mixed CSV keeps BOTH the scene JPEG and the video MOV
    csv_path = result_dir / "adobe_stock_metadata.csv"
    assert csv_path.exists()
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    filenames = {r["Filename"] for r in rows}
    assert "navy_silk_wave_01.mov" in filenames
    assert "silk_backdrop_still.jpg" in filenames

    # Incremental second run should skip already processed video & image
    if coordinator.video_processor.verify_ffmpeg():
        res2 = coordinator.process_batch_folder(batch, asset_type="scene")
    else:
        with patch.object(coordinator.video_processor, "clean_video_for_adobe", side_effect=_fake_clean):
            res2 = coordinator.process_batch_folder(batch, asset_type="scene")
    assert res2["passed"] == 0
    assert res2["skipped"] == 2

    # Uploader discovers pending .mov/.mp4 as well as .jpg
    uploader = AdobeSFTPUploader(cfg)
    pending = uploader.discover_pending_files(base_dir)
    pending_names = {p.name for p, _ in pending}
    assert "navy_silk_wave_01.mov" in pending_names

    # Analytics report counts video_mp4 accurately
    report = generate_portfolio_report(base_dir, log_callback=lambda *_: None)
    assert report["video_mp4"] == 1
    assert report["scene_jpeg"] == 1
    assert report["total_ready"] == 2


def test_one_click_launchers_and_research_all_unified(tmp_path):
    import subprocess
    from main import run_research_all_step

    assert not (PROJECT_ROOT / "Step1b_Research_Video_Prompts.command").exists()
    step1 = PROJECT_ROOT / "Step1_Research_Prompts.command"
    step2 = PROJECT_ROOT / "Step2_Process_And_Metadata.command"
    assert "--research-all" in step1.read_text(encoding="utf-8")

    for launcher in (step1, step2):
        chk = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
        assert chk.returncode == 0, f"Syntax error in {launcher.name}: {chk.stderr}"

    cfg = load_config(PROJECT_ROOT / "config.yaml")
    cfg.base_dir = tmp_path / "workspace"
    cfg.prompts_dir = tmp_path / "prompts"
    cfg.logs_dir = tmp_path / "logs"

    with patch("main.FreeTierLLMRouter.available_text_providers", return_value=[]):
        res = run_research_all_step(cfg)

    expected_events = cfg.research_events_per_day
    expected_per_type = cfg.research_prompts_per_type
    expected_isolated = cfg.research_isolated_per_event
    expected_design = cfg.research_design_per_event
    expected_video_total = cfg.research_video_prompts_total
    assert res["events_count"] == expected_events
    # Daily runs use weighted allocation (strongest event gets more), so check totals, not per-event counts
    assert res["count"] == expected_events * (expected_per_type + expected_isolated + expected_design) + expected_video_total
    assert sum(len(ev["scene"]) for ev in res["events"]) == expected_events * expected_per_type
    assert sum(len(ev["isolated"]) for ev in res["events"]) == expected_events * expected_isolated
    assert sum(len(ev["design"]) for ev in res["events"]) == expected_events * expected_design
    assert sum(len(ev["video"]) for ev in res["events"]) == expected_video_total
    # The banner sheet always holds banners now (it used to be overlay + texture every day)
    assert all(any(d["design_format"] == "banner_bg" for d in ev["design"]) for ev in res["events"] if ev["design"])
    assert res["scene_txt_path"].exists()
    assert res["isolated_txt_path"].exists()
    assert res["video_txt_path"].exists()
    assert res["design_txt_path"].exists()
    assert res["json_path"].exists()
    # Strictly 4 tool-specific .txt files (gemini_illustration, flow_isolated, flow_banner_background_and_etc, flow_video) and 1 .json
    assert len(list(cfg.prompts_dir.glob("*.txt"))) == 4
    assert len(list(cfg.prompts_dir.glob("prompts_*.json"))) == 1
    for ev in res["events"]:
        assert ev["scene"] and ev["isolated"]
        assert all(p["suggested_filename"].endswith(".jpg") for p in ev["scene"])
        assert all(p["suggested_filename"].endswith(".png") for p in ev["isolated"])
        assert all(p["suggested_filename"].endswith(".mov") for p in ev["video"])


def test_global_events_catalog_edge_safe_and_complete():
    from src.pipeline.global_events import GLOBAL_EVENTS_CATALOG
    from src.pipeline.prompt_library import assess_isolation_risk

    covered_months = set()
    for ev in GLOBAL_EVENTS_CATALOG:
        if not ev.get("evergreen"):
            covered_months.add(ev["month"])
        assert len(ev["scene_seeds"]) == 3
        assert len(ev["isolated_seeds"]) == 3
        assert len(ev["video_seeds"]) == 3
        for iso in ev["isolated_seeds"]:
            assert assess_isolation_risk(iso) == [], f"Edge-risk in {ev['event_id']}: {iso}"

    assert covered_months == set(range(1, 13))


def test_daily_global_events_never_repeat_across_5_days(tmp_path):
    from datetime import timedelta

    router = FreeTierLLMRouter()
    router.gemini_key = ""
    router.groq_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    seen_event_ids = []
    start_day = date(2026, 12, 1)
    for offset in range(5):
        day_dir = tmp_path / f"day_{offset}"
        # Share the same prompts_dir across consecutive days (just like real daily usage)
        res = researcher.run_unified_event_research(
            output_dir=tmp_path,
            events_count=5,
            per_type_count=3,
            today=start_day + timedelta(days=offset),
            log_callback=lambda *_: None,
        )
        assert res["events_count"] == 5
        assert res["count"] == 45 + 25  # + 5 design resources per event
        for ev in res["events"]:
            seen_event_ids.append(ev["event_id"])
            assert len(ev["scene"]) == 3
            assert len(ev["isolated"]) == 3
            assert len(ev["video"]) == 3
        day_dir.mkdir(exist_ok=True)

    assert len(seen_event_ids) == 25
    assert len(set(seen_event_ids)) == 25


def test_niche_spotlight_lunar_new_year_2027_3_3_3(tmp_path):
    router = FreeTierLLMRouter()
    router.gemini_key = ""
    router.groq_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    res = researcher.run_unified_event_research(
        output_dir=tmp_path,
        events_count=1,
        per_type_count=3,
        niche_focus="Lunar Chinese New Year 2027",
        today=date(2026, 12, 1),
        log_callback=lambda *_: None,
    )
    assert res["events_count"] == 1
    assert res["count"] == 9 + 5  # + 5 design resources
    ev = res["events"][0]
    assert "Lunar Chinese New Year 2027" in ev["name"]
    assert "Goat" in ev["name"]
    assert len(ev["scene"]) == 3
    assert len(ev["isolated"]) == 3
    assert len(ev["video"]) == 3

    scene_txt = res["scene_txt_path"].read_text(encoding="utf-8")
    iso_txt = res["isolated_txt_path"].read_text(encoding="utf-8")
    vid_txt = res["video_txt_path"].read_text(encoding="utf-8")
    assert "FOR GEMINI" in scene_txt and "3:2" in scene_txt and ".jpg" in scene_txt
    assert "FOR GOOGLE FLOW" in iso_txt and "#FFFFFF" in iso_txt and ".png" in iso_txt
    assert "FOR GOOGLE FLOW (VEO)" in vid_txt and ".mov" in vid_txt
    for p in res["prompts"]:
        assert len(p["suggested_filename"]) <= 30




# ---------------------------------------------------------------------------
# v3.4 Design-resource formats (overlay / texture / banner / decor PNG / icon)
# ---------------------------------------------------------------------------
def test_design_assets_every_event_has_compliant_seeds():
    from src.pipeline.design_assets import (
        DESIGN_FORMAT_ORDER,
        build_design_prompt,
        design_seeds_for_event,
    )
    from src.pipeline.global_events import GLOBAL_EVENTS_CATALOG
    from src.pipeline.prompt_library import validate_single_prompt

    for ev in GLOBAL_EVENTS_CATALOG:
        seeds = design_seeds_for_event(ev)
        for fmt in DESIGN_FORMAT_ORDER:
            assert seeds.get(fmt), f"{ev['event_id']} missing {fmt} seed"
            for i, subj in enumerate(seeds[fmt]):
                entry = {"asset_type": fmt, "subject": subj, "prompt": build_design_prompt(fmt, subj, style_index=i)}
                assert validate_single_prompt(entry) == [], f"{ev['event_id']} {fmt}: {subj}"


def test_design_assets_prompt_pack_and_fx_routing(tmp_path):
    router = FreeTierLLMRouter()
    router.gemini_key = ""
    router.groq_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    res = researcher.run_unified_event_research(
        output_dir=tmp_path,
        events_count=1,
        per_type_count=1,
        niche_focus="christmas",
        today=date(2026, 12, 4),
        log_callback=lambda *_: None,
    )
    ev = res["events"][0]
    # Backlog mode: Christmas is already in season on Dec 4 -> targets next year
    assert "2027" in ev["name"]
    formats = [d["design_format"] for d in ev["design"]]
    # banner_bg always leads; the other four rotate daily, so 5 slots still cover every format once
    assert formats[0] == "banner_bg"
    assert sorted(formats) == sorted(["overlay", "texture", "banner_bg", "decor_png", "vector_icon"])
    by_fmt = {d["design_format"]: d for d in ev["design"]}
    assert by_fmt["overlay"]["folder_slug"].endswith("_fx")
    assert by_fmt["texture"]["folder_slug"].endswith("_fx")
    assert not by_fmt["banner_bg"]["folder_slug"].endswith("_fx")
    assert "#000000" in by_fmt["overlay"]["prompt"]
    assert by_fmt["decor_png"]["suggested_filename"].endswith(".png")
    assert by_fmt["overlay"]["suggested_filename"].endswith(".jpg")
    for d in ev["design"]:
        assert len(d["suggested_filename"]) <= 30
    txt = res["design_txt_path"].read_text(encoding="utf-8")
    assert "DESIGN RESOURCE ASSETS" in txt and "christmas_holiday_fx/raw/" in txt
    assert res["validation_report"]["flagged_count"] == 0


def test_scene_recipe_outdoor_has_no_window_light():
    from src.pipeline.prompt_library import build_offline_scene_prompt, scene_recipe_for

    assert scene_recipe_for("aerial view of a vast oil palm plantation") == "outdoor"
    assert scene_recipe_for("rooftop solar panels under a clear blue sky") == "outdoor"
    assert scene_recipe_for("minimalist oak desk with a linen notebook") == "tabletop"
    assert scene_recipe_for("crimson background with golden bokeh") == "abstract"
    outdoor = build_offline_scene_prompt("aerial view of green rice terraces", "wide view")
    assert "window" not in outdoor and "50mm" not in outdoor


def test_video_qa_risk_blocks_charts_ui_and_all_catalog_seeds_are_clean():
    from src.pipeline.compliance import lint_video_prompt
    from src.pipeline.global_events import GLOBAL_EVENTS_CATALOG
    from src.pipeline.video_prompt_library import assess_video_qa_risk

    assert assess_video_qa_risk("Dolly shot over glowing financial charts on glass table")
    assert assess_video_qa_risk("Close-up of hands typing on a laptop screen with analytics dashboard")
    assert assess_video_qa_risk("Fast cuts and whip pan across neon signs")
    # Clean prompt with explicit negations must NOT self-trigger
    cleaned, _ = lint_video_prompt("Slow dolly over matte navy silk waves with soft rim light", "motion_bg")
    assert "no numbers, no digits, no labels" in cleaned
    assert assess_video_qa_risk(cleaned) == []

    # Every catalog video seed must be 100% free of QA-killer triggers
    for ev in GLOBAL_EVENTS_CATALOG:
        for v in ev.get("video", []):
            risks = assess_video_qa_risk(f"{v.get('subject', '')} {v.get('prompt', '')}")
            assert risks == [], f"Risky catalog video seed in {ev['event_id']}: {risks}"

