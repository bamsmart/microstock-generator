"""Tests for the Dec 2026 gap fixes (content type, metadata rules, watermark, deferral, upload priority,
moving holidays, review feedback loop, video remux & motion QC)."""

import io
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline.adobe_stock_rules import adobe_content_type, audit_metadata  # noqa: E402
from src.pipeline.config import PipelineConfig, load_config  # noqa: E402
from src.pipeline.coordinator import _prompt_text_of  # noqa: E402
from src.pipeline.global_events import (  # noqa: E402
    EventHistory,
    GLOBAL_EVENTS_CATALOG,
    find_event_for_folder,
    next_event_date,
    select_daily_global_events,
)
from src.pipeline.outcomes import ReviewOutcomes, feedback_prompt_line, learning_summary  # noqa: E402
from src.pipeline.uploader import batch_priority, split_into_staggered_batches  # noqa: E402
from src.pipeline.video_processor import VideoProcessor  # noqa: E402
from src.pipeline.watermark_detector import analyze_corner_rgb, analyze_image_rgb  # noqa: E402


# --------------------------------------------------------------------------- metadata / content type
def test_illustration_keeps_style_keywords_photo_drops_them():
    t, kws, _ = audit_metadata(
        "Watercolor Gemini zodiac sign", ["watercolor", "illustration", "gemini", "3d render", "google gemini", "hd"],
        content_type="illustration",
    )
    assert "gemini" in kws and "illustration" in kws and "3d render" in kws
    assert "google gemini" not in kws and "hd" not in kws
    assert "Gemini" in t

    _, kws_p, _ = audit_metadata("Clay cat", ["3d render", "cgi", "illustration", "cat"], content_type="photo")
    assert kws_p == ["cat"]


def test_content_type_from_prompt_and_design_format():
    assert adobe_content_type("scene", "") == "Photos"
    assert adobe_content_type("scene", "cozy cabin. Style: soft watercolor on textured paper") == "Illustrations"
    assert adobe_content_type("vector_icon", "") == "Illustrations"
    assert adobe_content_type("overlay", "") == "Illustrations"


def test_prompt_text_of_keeps_style_marker():
    assert _prompt_text_of({"prompt": "red lantern", "style": "3D matte clay render"}) == (
        "red lantern. Style: 3D matte clay render"
    )
    assert _prompt_text_of(None) == ""


# --------------------------------------------------------------------------- watermark
def _base(rng):
    img = np.zeros((1536, 2048, 3), np.uint8)
    img[:] = np.linspace(60, 160, 2048)[None, :, None].astype(np.uint8)
    return np.clip(img + rng.normal(0, 6, img.shape), 0, 255).astype(np.uint8)


def test_watermark_sparkle_detected_round_highlight_not():
    cv2 = pytest.importorskip("cv2")
    rng = np.random.default_rng(0)
    img = _base(rng)
    ov = img.copy()
    cx, cy, r = 2048 - 70, 1536 - 70, 32
    pts = []
    for k in range(8):
        a = np.pi / 4 * k - np.pi / 2
        rr = r if k % 2 == 0 else r * 0.28
        pts.append((cx + rr * np.cos(a), cy + rr * np.sin(a)))
    cv2.fillPoly(ov, [np.array(pts, np.int32)], (255, 255, 255))
    star = cv2.addWeighted(ov, 0.55, img, 0.45, 0)
    assert analyze_corner_rgb(star)["found"] is True
    assert analyze_image_rgb(star)["found"] is True
    # same star in every corner (night sky / sparkle decor) = content, not a watermark
    sky = star.copy()
    sky[:200, :200] = star[-200:, -200:][::-1, ::-1]
    assert analyze_image_rgb(sky)["found"] is False

    disc = _base(rng)
    cv2.circle(disc, (2048 - 80, 1536 - 80), 25, (250, 250, 250), -1)
    assert analyze_corner_rgb(disc)["found"] is False
    assert analyze_corner_rgb(_base(rng))["found"] is False


# --------------------------------------------------------------------------- vision QC
def _offline_auditor(cfg):
    from src.pipeline.llm_router import FreeTierLLMRouter
    from src.pipeline.qa_auditor import VisionQAAuditor

    router = FreeTierLLMRouter(min_delay_sec=0)
    return VisionQAAuditor(cfg, llm_router=router), router


def test_vision_outage_defers_instead_of_passing(tmp_path, monkeypatch):
    cfg = PipelineConfig()
    auditor, router = _offline_auditor(cfg)
    monkeypatch.setattr(router, "available_vision_providers", lambda: ["gemini"])
    monkeypatch.setattr(router, "analyze_image_json", lambda **kw: (None, "rate_limited"))
    img = tmp_path / "desk.jpg"
    Image.new("RGB", (600, 400), (200, 180, 160)).save(img)
    res = auditor.audit_and_generate_metadata(img, asset_type="scene", prompt_hint="office desk")
    assert res["deferred"] is True

    cfg.defer_on_vision_outage = False
    res2 = auditor.audit_and_generate_metadata(img, asset_type="scene", prompt_hint="office desk")
    assert res2["deferred"] is False and res2["passed"] is True


def test_inspection_sheet_has_native_crops(tmp_path):
    cfg = PipelineConfig()
    auditor, _ = _offline_auditor(cfg)
    rng = np.random.default_rng(1)
    arr = (rng.random((2000, 3000, 3)) * 255).astype(np.uint8)
    p = tmp_path / "big.jpg"
    Image.fromarray(arr).save(p)
    data, used = auditor._prepare_inspection_bytes(p, 2)
    assert used == 2
    with Image.open(io.BytesIO(data)) as sheet:
        assert sheet.height == 683
        assert sheet.width == 1024 + 12 + (683 // 2)


# --------------------------------------------------------------------------- upload priority & events
def test_moving_holiday_dates_and_folder_lookup():
    lny = next(s for s in GLOBAL_EVENTS_CATALOG if s["event_id"] == "lunar_new_year")
    assert next_event_date(lny, date(2027, 6, 1)) == date(2028, 1, 26)
    assert find_event_for_folder("valentine_2027")["event_id"] == "valentines_romance"
    assert find_event_for_folder("christmas_holiday_fx")["event_id"] == "christmas_holiday_botanicals"
    assert find_event_for_folder("random_batch") is None


def test_batch_priority_tiers():
    today = date(2026, 12, 6)
    assert batch_priority("lunar_new_year", today=today)[0] == 0          # ~62 days: send now
    assert batch_priority("christmas_holiday", today=today)[0] == 2       # 9 days: too late
    assert batch_priority("random_batch", today=today)[0] == 1


def test_staggered_split_puts_urgent_event_first():
    today = date(2026, 12, 6)
    pending = []
    for b in ("aaa_evergreen", "christmas_holiday", "lunar_new_year"):
        for i in range(3):
            pending.append((Path(f"/x/{b}/result/{b}_{i}.jpg"), Path(f"/x/{b}/result/manifest.json")))
    days = split_into_staggered_batches(pending, max_per_day=3, priority_by_event_date=True, today=today)
    assert all("lunar_new_year" in str(fp) for fp, _ in days[0])
    assert all("christmas_holiday" in str(fp) for fp, _ in days[-1])
    plain = split_into_staggered_batches(pending, max_per_day=3)
    assert "aaa_evergreen" in str(plain[0][0][0])


def test_demand_niches_fill_before_off_season(tmp_path):
    hist = EventHistory(tmp_path / "eh.json")
    seen = []
    for d in range(6):
        evs = select_daily_global_events(5, history=hist, today=date(2026, 12, 6 + d))
        for e in evs:
            hist.record(e["event_id"], e["name"])
            seen.append(e["event_id"])
    assert any(eid.startswith("niche_") for eid in seen)
    assert len(seen) == len(set(seen))


# --------------------------------------------------------------------------- review feedback loop
def test_learning_summary_and_feedback_line(tmp_path):
    out = ReviewOutcomes(tmp_path / ".review_outcomes.json")
    for i in range(5):
        out.record_upload(f"w{i}.jpg", style="soft watercolor on textured paper", batch="b1")
        out.set_status(f"w{i}.jpg", "accepted")
        out.record_upload(f"c{i}.jpg", style="3D matte clay render", batch="b2")
        out.set_status(f"c{i}.jpg", "refused", "quality issues")
    fb = learning_summary(out)
    assert fb["weak_styles"] == ["3D matte clay render"]
    assert fb["strong_styles"] == ["soft watercolor on textured paper"]
    line = feedback_prompt_line(fb)
    assert "quality issues" in line and "3D matte clay render" in line
    assert feedback_prompt_line(None) == ""


# --------------------------------------------------------------------------- video
def _make_clip(vp, dst: Path, extra_vf: str = "", bitrate: str = "20M"):
    vf = ["-vf", extra_vf] if extra_vf else []
    subprocess.run(
        [str(vp.ffmpeg_bin), "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24:duration=6", *vf,
         "-c:v", "libx264", "-b:v", bitrate, "-pix_fmt", "yuv420p", str(dst)],
        check=True, capture_output=True,
    )


def test_compliant_h264_is_remuxed_not_reencoded(tmp_path):
    cfg = load_config(PROJECT_ROOT / "config.yaml")
    cfg.video_remux_if_compliant = True
    vp = VideoProcessor(cfg)
    if not vp.verify_ffmpeg():
        pytest.skip("FFmpeg not installed")
    src = tmp_path / "src.mp4"
    _make_clip(vp, src, bitrate="20M")
    probe = vp.probe_video(src)
    if probe.get("probe_backend") not in ("ffprobe", "ffmpeg") or float(probe.get("bitrate_mbps") or 0) < 14:
        pytest.skip("encoder did not reach a compliant bitrate on this host")
    assert vp.can_stream_copy(probe) is True
    assert vp.can_stream_copy(probe, target_fps=30) is False
    logs = []
    dst = tmp_path / "out.mp4"
    ok, msg = vp.clean_video_for_adobe(src, dst, probe=probe, log_callback=logs.append)
    assert ok, msg
    assert any("remux" in m for m in logs)
    out = vp.probe_video(dst)
    assert out["video_codec"] == "h264" and out["has_audio"] is False


def test_motion_qc_flags_mid_clip_jump(tmp_path):
    cfg = PipelineConfig()
    vp = VideoProcessor(cfg)
    if not vp.verify_ffmpeg():
        pytest.skip("FFmpeg not installed")
    smooth = tmp_path / "smooth.mp4"
    subprocess.run(
        [str(vp.ffmpeg_bin), "-y", "-f", "lavfi", "-i", "gradients=size=1920x1080:rate=24:duration=6:speed=0.01:c0=0x102030:c1=0xe0f0ff:seed=42",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(smooth)],
        check=True, capture_output=True,
    )
    jump = tmp_path / "jump.mp4"
    subprocess.run(
        [str(vp.ffmpeg_bin), "-y", "-f", "lavfi", "-i", "gradients=size=1920x1080:rate=24:duration=6:speed=0.01:c0=0x102030:c1=0xe0f0ff:seed=42",
         "-vf", "negate=enable='gte(t,3)'", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(jump)],
        check=True, capture_output=True,
    )
    r_smooth = vp.motion_consistency(smooth, duration_sec=6.0)
    r_jump = vp.motion_consistency(jump, duration_sec=6.0)
    assert r_smooth["checked"] and r_jump["checked"]
    assert r_smooth["suspicious"] is False
    assert r_jump["suspicious"] is True


def test_video_watermark_requires_static_multi_frame_hit(tmp_path):
    """A transient 1-frame snowflake in a snowy forest must not trigger a video watermark reject."""
    from PIL import Image
    from src.pipeline.watermark_detector import detect_watermark_any

    def _make_frame(path: Path, with_sparkle: bool = False):
        arr = np.full((360, 640, 3), 25, dtype=np.uint8)
        if with_sparkle:
            # 4-point star in bottom-right corner
            cx, cy = 605, 330
            arr[cy - 10:cy + 11, cx - 2:cx + 3] = 240
            arr[cy - 2:cy + 3, cx - 10:cx + 11] = 240
            arr[cy - 5:cy + 6, cx - 5:cx + 6] = 240
        Image.fromarray(arr, mode="RGB").save(path)

    f1, f2, f3 = tmp_path / "f1.jpg", tmp_path / "f2.jpg", tmp_path / "f3.jpg"
    _make_frame(f1, with_sparkle=False)
    _make_frame(f2, with_sparkle=True)
    _make_frame(f3, with_sparkle=False)
    assert detect_watermark_any([f1, f2, f3]) is None

    # Static watermark in >= 2 frames at the same coordinates MUST still be caught
    _make_frame(f3, with_sparkle=True)
    hit = detect_watermark_any([f1, f2, f3])
    assert hit is not None and hit["found"] is True


def test_daily_prompt_volume_aligned_with_upload_velocity():
    cfg = load_config(PROJECT_ROOT / "config.yaml")
    per_event = cfg.research_prompts_per_type + cfg.research_isolated_per_event + cfg.research_design_per_event
    total_per_day = cfg.research_events_per_day * per_event + cfg.research_video_prompts_total
    assert 8 <= total_per_day <= 20


def test_quant_qc_passes_dark_overlay_and_smooth_isolated_but_rejects_blur(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from src.pipeline.quantitative_qc import run_quantitative_qc

    cfg = PipelineConfig()

    # 1. Dark-canvas particle overlay (#000000 with crisp glowing dots)
    dark = np.zeros((1024, 1536, 3), dtype=np.uint8)
    rng = np.random.default_rng(7)
    for _ in range(180):
        x = int(rng.integers(40, 1496))
        y = int(rng.integers(40, 984))
        cv2.circle(dark, (x, y), int(rng.integers(2, 6)), (180, 235, 255), -1)
    p_dark = tmp_path / "particles.jpg"
    Image.fromarray(dark).save(p_dark, quality=95)
    r_dark = run_quantitative_qc(p_dark, asset_type="scene", config=cfg)
    assert r_dark["passed"] is True
    assert r_dark["metrics"]["laplacian_variance"] >= 100.0

    # 2. Smooth isolated object on slightly off-white (#F3F3F3) backdrop
    iso = np.full((1024, 1024, 3), 243, dtype=np.uint8)
    cv2.rectangle(iso, (300, 380), (724, 644), (35, 95, 115), -1)
    cv2.rectangle(iso, (380, 300), (644, 724), (35, 95, 115), -1)
    p_iso = tmp_path / "smooth_iso.jpg"
    Image.fromarray(iso).save(p_iso, quality=95)
    r_iso = run_quantitative_qc(p_iso, asset_type="isolated", config=cfg)
    assert r_iso["passed"] is True

    # 3. Genuinely blurry image MUST still hard-reject
    blurry = cv2.GaussianBlur(iso, (0, 0), 8.0)
    p_blur = tmp_path / "blurry_iso.jpg"
    Image.fromarray(blurry).save(p_blur, quality=95)
    r_blur = run_quantitative_qc(p_blur, asset_type="isolated", config=cfg)
    assert r_blur["passed"] is False
    assert "blurry" in r_blur["critical_failures"]


