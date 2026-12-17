"""
Comprehensive Unit & Integration Tests for Microstock Generator Improvements (v3.2):
T1.1 Global pHash (<10 across batches)
T1.2 ORB Visual Clustering (Max 3 Variations + Batch Diversity)
T1.3 Staggered Upload Scheduler + launchd plist
T2.1 Pre-Upscale Quantitative QC Gate + Vision LLM Context Injection
T2.2 Automatic White Matte Correction (>250 -> #FFFFFF)
T2.3 Pre-Upscale Unsharp Mask (Laplacian < 300)
T2.4 Step 1 Prompt Validation & Log
T3.1-T3.3 SKILL.md v3.2 Synchronization
"""

import io
import json
import os
import plistlib
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageCms

from src.pipeline.config import PROJECT_ROOT, load_config
from src.pipeline.coordinator import PipelineCoordinator
from src.pipeline.dedup import PortfolioIndex
from src.pipeline.postprocess import apply_unsharp_mask_file, flatten_white_matte_background
from src.pipeline.prompt_library import validate_prompt_pack
from src.pipeline.quantitative_qc import (
    compute_laplacian_sharpness,
    detect_outer_contour_halo_intensity,
    run_quantitative_qc,
)
from src.pipeline.researcher import HighDemandResearcher
from src.pipeline.llm_router import FreeTierLLMRouter
from src.pipeline.uploader import (
    AdobeSFTPUploader,
    StaggeredUploadState,
    generate_staggered_launchd_plist,
    split_into_staggered_batches,
)
from src.pipeline.visual_cluster import cluster_and_limit_variations


def _make_crisp_textured_image(size=(600, 600), shift_x=0, bg=(255, 255, 255), fg=(50, 70, 120)):
    """Create an isolated image with sharp geometric/checkerboard texture and clean #FFFFFF margin."""
    w, h = size
    arr = np.full((h, w, 3), bg, dtype=np.uint8)
    x0 = max(20, int(w * 0.18) + shift_x)
    x1 = min(w - 20, int(w * 0.82) + shift_x)
    y0 = max(20, int(h * 0.18))
    y1 = min(h - 20, int(h * 0.82))
    arr[y0:y1, x0:x1] = fg
    step = max(16, min(w, h) // 25)
    block = max(6, step // 2)
    for y in range(y0 + step, y1 - step, step):
        for x in range(x0 + step, x1 - step, step):
            arr[y:y + block, x:x + block] = [210, 160, 60]
    return arr


def test_t11_global_phash_threshold_and_cross_batch_same_filename():
    cfg = load_config()
    assert cfg.portfolio_dedup_threshold == 9  # Hamming distance < 10

    with tempfile.TemporaryDirectory() as tmp_dir:
        base = Path(tmp_dir)
        idx = PortfolioIndex(base / ".portfolio_index.json")
        idx.record_asset("shared_name.png", "batch_a", phash="ff00ff00ff00ff00")
        idx.save()

        # Distance 9 (< 10) across different batch with SAME filename must still be detected!
        # XOR 0x01ff has 9 bits set -> Hamming distance 9
        reloaded = PortfolioIndex(base / ".portfolio_index.json")
        hit = reloaded.find_similar_phash(
            "ff00ff00ff00feff",
            threshold=cfg.portfolio_dedup_threshold,
            exclude_batch="batch_b",
            exclude_filename=None,
        )
        assert hit is not None and hit[1] == 9

        # Distance 10 (>= 10) must NOT be flagged
        # XOR 0x03ff has 10 bits set -> Hamming distance 10
        miss = reloaded.find_similar_phash(
            "ff00ff00ff00fcff",
            threshold=cfg.portfolio_dedup_threshold,
            exclude_batch="batch_b",
            exclude_filename=None,
        )
        assert miss is None

        # Integration check: coordinator blocks near-identical image across batches even if stem matches
        batch_a = base / "batch_a"
        batch_b = base / "batch_b"
        (batch_a / "raw").mkdir(parents=True)
        (batch_b / "raw").mkdir(parents=True)

        img_arr = _make_crisp_textured_image(size=(2100, 2000), shift_x=0)
        Image.fromarray(img_arr, mode="RGB").save(batch_a / "raw" / "shared_item.jpg", format="JPEG", quality=98)
        Image.fromarray(img_arr, mode="RGB").save(batch_b / "raw" / "shared_item.jpg", format="JPEG", quality=98)

        cfg.base_dir = base
        cfg.skip_upscale = True
        cfg.remove_bg = False
        cfg.enable_ai_qa = False
        cfg.enable_vision_metadata = False
        cfg.embed_iptc_metadata = False
        cfg.semantic_audit_enabled = False
        cfg.generate_qa_contact_sheet = False

        coord = PipelineCoordinator(cfg)
        res_a = coord.process_batch_folder(batch_a, asset_type="scene")
        assert res_a["passed"] == 1

        res_b = coord.process_batch_folder(batch_b, asset_type="scene")
        assert res_b["passed"] == 0
        assert (batch_b / "rejected_similar" / "shared_item.jpg").exists()


def test_t12_orb_visual_clustering_max_3_variations_and_diversity():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        # 5 variations of the same textured motif (slightly different edge contrast/crop -> different pHash, high ORB match)
        base_img = np.full((512, 512, 3), 240, dtype=np.uint8)
        rng = np.random.default_rng(7)
        for _ in range(120):
            cx = int(rng.integers(90, 420))
            cy = int(rng.integers(90, 420))
            rad = int(rng.integers(8, 28))
            col = tuple(int(c) for c in rng.integers(20, 170, size=3))
            cv2.rectangle(base_img, (cx - rad, cy - rad), (cx + rad, cy + rad), col, -1)
            cv2.circle(base_img, (cx, cy), max(3, rad // 2), (245, 245, 245), 2)

        similar_paths = []
        scores = {}
        for i in range(5):
            # Subtle scaling/brightness shift keeps ORB keypoints strongly matched
            M = cv2.getRotationMatrix2D((256, 256), angle=(i - 2) * 1.5, scale=1.0)
            var_arr = cv2.warpAffine(base_img, M, (512, 512), borderValue=(240, 240, 240))
            p = tmp / f"var_{i}.png"
            Image.fromarray(var_arr, mode="RGB").save(p)
            similar_paths.append(p)
            scores[p] = 0.2 * (i + 1)  # var_4 highest, var_0 lowest

        # 1 totally distinct motif
        other = np.full((512, 512, 3), 30, dtype=np.uint8)
        for y in range(40, 480, 40):
            cv2.line(other, (40, y), (480, y), (220, 220, 220), 6)
        other_p = tmp / "distinct.png"
        Image.fromarray(other, mode="RGB").save(other_p)
        scores[other_p] = 0.9

        res = cluster_and_limit_variations(
            similar_paths + [other_p],
            quality_scores=scores,
            max_per_cluster=3,
            min_good_matches=20,
            ratio_test=0.75,
            min_match_ratio=0.15,
        )
        assert res["concept_count"] == 2
        assert len(res["excess_rejected"]) == 2
        kept_names = {p.name for p in res["kept"]}
        assert {"var_4.png", "var_3.png", "var_2.png", "distinct.png"}.issubset(kept_names)
        rejected_names = {d["path"].name for d in res["excess_rejected"]}
        assert rejected_names == {"var_0.png", "var_1.png"}

        # Test batch diversity enforcement via coordinator
        batch = tmp / "low_div_batch"
        raw_dir = batch / "raw"
        raw_dir.mkdir(parents=True)
        for idx in range(4):
            M = cv2.getRotationMatrix2D((256, 256), angle=idx * 1.2, scale=1.0)
            var_arr = cv2.warpAffine(base_img, M, (512, 512), borderValue=(240, 240, 240))
            # Make 2050x2000 for 4.1 MP
            big = cv2.resize(var_arr, (2050, 2000), interpolation=cv2.INTER_NEAREST)
            Image.fromarray(big, mode="RGB").save(raw_dir / f"motif_{idx}.jpg", format="JPEG", quality=95)

        cfg = load_config()
        cfg.base_dir = tmp
        cfg.skip_upscale = True
        cfg.remove_bg = False
        cfg.enable_ai_qa = False
        cfg.enable_vision_metadata = False
        cfg.embed_iptc_metadata = False
        cfg.semantic_audit_enabled = False
        cfg.generate_qa_contact_sheet = False
        cfg.dedup_phash_threshold = 0  # Ensure pHash passes all 4 so ORB clustering runs
        cfg.portfolio_dedup_enabled = False
        cfg.enforce_batch_diversity = True
        cfg.min_batch_concepts = 4

        coord = PipelineCoordinator(cfg)
        div_res = coord.process_batch_folder(batch, asset_type="scene")
        assert div_res.get("diversity_blocked") is True
        assert div_res["passed"] == 0


def test_t13_staggered_upload_splitting_cooldown_and_launchd_plist():
    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp_dir:
        base = Path(tmp_dir)
        pending = []
        for b_name in ("batch_a", "batch_b", "batch_c"):
            res_dir = base / b_name / "result"
            res_dir.mkdir(parents=True)
            man = res_dir / "manifest.json"
            for i in range(4):
                fp = res_dir / f"{b_name}_{i}.jpg"
                Image.new("RGB", (64, 64), (100, 120, 140)).save(fp)
                pending.append((fp, man))

        # 12 files across 3 batches, max 5/day -> 3 sub-batches (5, 5, 2) with mixed concepts on Day 1
        sub_batches = split_into_staggered_batches(pending, max_per_day=5)
        assert [len(sb) for sb in sub_batches] == [5, 5, 2]
        day1_batches = {fp.parent.parent.name for fp, _ in sub_batches[0]}
        assert day1_batches == {"batch_a", "batch_b", "batch_c"}

        # Dry-run staggered upload
        uploader = AdobeSFTPUploader(cfg)
        dry_res = uploader.upload_pending(base, dry_run=True, staggered=True, max_per_day=5, log_callback=lambda *_: None)
        assert dry_res["staggered"] is True
        assert dry_res["scheduled_days"] == 3
        assert dry_res["today_batch_size"] == 5

        # Cooldown state blocks immediate second upload within 24h once daily quota (5) is exhausted
        state = StaggeredUploadState(base / ".upload_schedule_state.json")
        now = datetime.now() - timedelta(hours=1)
        state.record_upload([f"batch_a_{i}.jpg" for i in range(5)], interval_hours=24, now=now)
        allowed_12h, _ = state.can_upload_now(interval_hours=24, now=now + timedelta(hours=12))
        allowed_25h, _ = state.can_upload_now(interval_hours=24, now=now + timedelta(hours=25))
        assert allowed_12h is False
        assert allowed_25h is True

        live_deferred = uploader.upload_pending(base, dry_run=False, staggered=True, max_per_day=5, log_callback=lambda *_: None)
        assert live_deferred.get("deferred") is True
        assert live_deferred["uploaded"] == 0

        # Launchd plist XML validity
        plist_xml = generate_staggered_launchd_plist(PROJECT_ROOT, hour=3, minute=15)
        parsed = plistlib.loads(plist_xml.encode("utf-8"))
        assert parsed["Label"] == "com.microstock.generator.staggered_upload"
        assert "--upload --staggered" in " ".join(parsed["ProgramArguments"])
        assert parsed["StartCalendarInterval"] == {"Hour": 3, "Minute": 15}

        # Shell script syntax & executable check
        script_path = PROJECT_ROOT / "scripts" / "install_staggered_upload.sh"
        assert script_path.is_file()
        assert os.access(script_path, os.X_OK)
        chk = subprocess.run(["bash", "-n", str(script_path)], capture_output=True, text=True)
        assert chk.returncode == 0, chk.stderr


def test_t21_quantitative_qc_sharpness_white_bg_noise_halo_icc_and_llm_context():
    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)

        # 1. Blurry image fails Laplacian threshold (< 100)
        crisp = _make_crisp_textured_image(size=(600, 600))
        blurry = cv2.GaussianBlur(crisp, (25, 25), sigmaX=7.0)
        blur_path = tmp / "blurry_scene.jpg"
        Image.fromarray(blurry, mode="RGB").save(blur_path, format="JPEG", quality=95)
        q_blur = run_quantitative_qc(blur_path, asset_type="scene", config=cfg)
        assert q_blur["passed"] is False
        assert "blurry" in q_blur["critical_failures"]

        # 2. Dirty / gradient background fails isolated uniformity
        dirty = crisp.copy()
        grad = np.linspace(195, 255, 600, dtype=np.uint8)[None, :, None]
        bg_mask = np.min(dirty, axis=2) >= 245
        grad_full = np.broadcast_to(grad, dirty.shape)
        dirty[bg_mask] = grad_full[bg_mask]
        dirty_path = tmp / "dirty_iso.png"
        Image.fromarray(dirty, mode="RGB").save(dirty_path)
        q_dirty = run_quantitative_qc(dirty_path, asset_type="isolated", config=cfg)
        assert q_dirty["passed"] is False
        assert "dirty_background" in q_dirty["critical_failures"]

        # 3. Noisy white space fails noise variance (>= 5.0)
        noisy = crisp.copy().astype(np.int16)
        rng = np.random.default_rng(123)
        noise = rng.integers(-16, 17, size=noisy.shape)
        noisy = np.clip(noisy + noise, 0, 255).astype(np.uint8)
        noisy_path = tmp / "noisy_iso.png"
        Image.fromarray(noisy, mode="RGB").save(noisy_path)
        q_noisy = run_quantitative_qc(noisy_path, asset_type="isolated", config=cfg)
        assert q_noisy["passed"] is False
        assert "noisy_white" in q_noisy["critical_failures"]

        # 4. Outer-contour 3px halo detection on RGBA PNG (halo vs clean yellow)
        halo_rgba = np.zeros((300, 300, 4), dtype=np.uint8)
        halo_rgba[60:240, 60:240] = [40, 30, 80, 255]
        # Un-zeroed bright RGB halo outside contour
        halo_rgba[57:60, 60:240] = [245, 245, 245, 0]
        halo_rgba[240:243, 60:240] = [245, 245, 245, 0]
        halo_rgba[60:240, 57:60] = [245, 245, 245, 0]
        halo_rgba[60:240, 240:243] = [245, 245, 245, 0]
        assert detect_outer_contour_halo_intensity(halo_rgba, ring_px=3) >= 0.15

        clean_yellow = np.zeros((300, 300, 4), dtype=np.uint8)
        clean_yellow[60:240, 60:240] = [245, 220, 60, 255]
        assert detect_outer_contour_halo_intensity(clean_yellow, ring_px=3) == 0.0

        # 5. Non-sRGB ICC profile emits non-critical warning while passing crisp image
        crisp_path = tmp / "crisp_lab_icc.png"
        lab_icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
        Image.fromarray(crisp, mode="RGB").save(crisp_path, icc_profile=lab_icc)
        q_clean = run_quantitative_qc(crisp_path, asset_type="isolated", config=cfg)
        assert q_clean["passed"] is True
        assert q_clean["metrics"]["color_profile"] == "non_srgb"
        assert any("Non-sRGB ICC" in w for w in q_clean["warnings"])

        # 6. Coordinator rejects critical quantitative failures BEFORE Vision LLM and injects context for passing
        batch = tmp / "qc_batch"
        (batch / "raw").mkdir(parents=True)
        big_blur = cv2.resize(blurry, (2100, 2000), interpolation=cv2.INTER_LINEAR)
        big_crisp = _make_crisp_textured_image(size=(2100, 2000))
        Image.fromarray(big_blur, mode="RGB").save(batch / "raw" / "soft_bad.jpg", format="JPEG", quality=95)
        Image.fromarray(big_crisp, mode="RGB").save(batch / "raw" / "sharp_good.jpg", format="JPEG", quality=95)

        cfg.base_dir = tmp
        cfg.skip_upscale = True
        cfg.remove_bg = False
        cfg.enable_ai_qa = True
        cfg.enable_vision_metadata = True
        cfg.embed_iptc_metadata = False
        cfg.semantic_audit_enabled = False
        cfg.generate_qa_contact_sheet = False
        cfg.portfolio_dedup_enabled = False

        coord = PipelineCoordinator(cfg)
        seen_calls = []

        def fake_vision(img_path, asset_type="scene", prompt_hint=None, quant_metrics=None, log_callback=None):
            seen_calls.append((img_path.name, quant_metrics))
            return {
                "passed": True,
                "score": 0.95,
                "detected_issues": [],
                "reasons": ["Crisp"],
                "title": "Crisp geometric studio pattern",
                "keywords": ["pattern", "geometric"] + [f"kw{i}" for i in range(25)],
                "category_id": 8,
                "category_name": "Graphic Resources",
                "suggested_filename": f"{img_path.stem}.jpg",
                "provider": "mock",
            }

        with patch.object(coord.qa_auditor, "audit_and_generate_metadata", side_effect=fake_vision):
            batch_res = coord.process_batch_folder(batch, asset_type="scene")

        assert batch_res["passed"] == 1
        assert batch_res["ai_rejected"] == 1
        assert (batch / "rejected_ai_qa" / "soft_bad.jpg").exists()
        assert len(seen_calls) == 1
        assert seen_calls[0][0] == "sharp_good.jpg"
        assert "Sharpness Laplacian=" in seen_calls[0][1]["llm_context_summary"]


def test_t22_automatic_white_matte_flattening():
    rgb = np.array(
        [
            [[251, 252, 253], [255, 255, 255]],
            [[249, 254, 254], [40, 110, 60]],
        ],
        dtype=np.uint8,
    )
    flattened = flatten_white_matte_background(rgb, threshold=250)
    assert list(flattened[0, 0]) == [255, 255, 255]  # All channels > 250 -> #FFFFFF
    assert list(flattened[1, 0]) == [249, 254, 254]  # Channel 0 <= 250 -> preserved
    assert list(flattened[1, 1]) == [40, 110, 60]    # Foreground untouched


def test_t23_pre_upscale_unsharp_mask_preserves_raw_and_sharpens_soft_copy():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        crisp = _make_crisp_textured_image(size=(500, 500))
        soft = cv2.GaussianBlur(crisp, (5, 5), sigmaX=1.2)

        raw_path = tmp / "soft_raw.png"
        staged_path = tmp / "staged.png"
        Image.fromarray(soft, mode="RGB").save(raw_path)
        raw_bytes_before = raw_path.read_bytes()

        lap_before = compute_laplacian_sharpness(soft, asset_type="scene")
        ok = apply_unsharp_mask_file(raw_path, staged_path, radius=1.0, amount=0.5)
        assert ok is True
        assert raw_path.read_bytes() == raw_bytes_before  # Raw image never mutated

        with Image.open(staged_path) as out_im:
            lap_after = compute_laplacian_sharpness(np.array(out_im.convert("RGB")), asset_type="scene")
        assert lap_after > lap_before


def test_t24_step1_prompt_validation_isolated_and_unified_research():
    sample = [
        {
            "asset_type": "isolated",
            "subject": "clear glass coffee cup",
            "prompt": "clear glass coffee cup with drop shadow on white background",
        },
        {
            "asset_type": "isolated",
            "subject": "white ceramic mug",
            "prompt": "white ceramic mug on #FFFFFF pure white background, no drop shadows",
        },
        {
            "asset_type": "isolated",
            "subject": "matte sage green ceramic vase",
            "prompt": "matte sage green ceramic vase, isolated on a seamless pure white background (#FFFFFF), no drop shadows, no cast shadows, no text, no logos, no watermarks",
        },
    ]
    report = validate_prompt_pack(sample)
    assert report["total"] == 3
    assert report["valid"] == 1
    assert report["flagged_count"] == 2
    assert any("glass" in issue for issue in report["issues"][0]["issues"])
    assert any("shadow" in issue for issue in report["issues"][0]["issues"])
    assert any("white/cream" in issue for issue in report["issues"][1]["issues"])

    # Integration with HighDemandResearcher offline mode
    router = FreeTierLLMRouter(min_delay_sec=0)
    router.groq_key = ""
    router.gemini_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)
    with tempfile.TemporaryDirectory() as tmp_dir:
        out = Path(tmp_dir)
        res = researcher.run_unified_event_research(out, events_count=1, per_type_count=2, log_callback=lambda *_: None)
        assert "validation_report" in res
        assert res["validation_report"]["total"] == res["count"]
        log_file = out / "prompt_validation_log.jsonl"
        assert log_file.exists()
        logged = json.loads(log_file.read_text(encoding="utf-8").strip().splitlines()[-1])
        assert logged["mode"] == "research-all"
        assert logged["total"] == res["count"]


def test_t3_skill_md_v32_synced_and_complete():
    root_skill = PROJECT_ROOT / "SKILL.md"
    agent_skill = PROJECT_ROOT / ".agent" / "skills" / "microstock-adobe-stock" / "SKILL.md"
    analyst_skill = PROJECT_ROOT / ".agent" / "skills" / "microstock-analyst-qa" / "SKILL.md"
    assert not root_skill.exists(), "Root SKILL.md duplicate should be consolidated into .agent/skills/"
    assert agent_skill.is_file()
    assert analyst_skill.is_file()
    agent_txt = agent_skill.read_text(encoding="utf-8")
    analyst_txt = analyst_skill.read_text(encoding="utf-8")

    for expected_snippet in (
        "v3.2",
        "Catatan v3.2",
        "Hamming distance < 10",
        "Max 3 Variations",
        "Staggered Auto-Upload",
        "Automated Quantitative QC Pipeline Rules",
        "staggered_max_files_per_day",
        "quant_min_laplacian_var",
    ):
        assert expected_snippet in agent_txt

    for qa_snippet in ("Quantitative QC Pre-Gate", "ORB Visual Clustering", "Pre-Upscale Unsharp Mask"):
        assert qa_snippet in analyst_txt


def test_three_separate_prompt_files_gemini_and_google_flow():
    from src.pipeline.prompt_matcher import load_recent_prompt_entries, match_prompt_filename_stem

    router = FreeTierLLMRouter(min_delay_sec=0)
    router.groq_key = ""
    router.gemini_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    with tempfile.TemporaryDirectory() as tmp_dir:
        out = Path(tmp_dir)
        res = researcher.run_unified_event_research(
            out,
            events_count=2,
            per_type_count=2,
            log_callback=lambda *_: None,
        )
        scene_path = res["scene_txt_path"]
        iso_path = res["isolated_txt_path"]
        vid_path = res["video_txt_path"]

        assert scene_path.name.startswith("gemini_illustration_asset_") and scene_path.exists()
        assert iso_path.name.startswith("flow_isolated_asset_") and iso_path.exists()
        assert vid_path.name.startswith("flow_video_asset_") and vid_path.exists()
        design_path = res.get("design_txt_path")
        assert design_path and design_path.name.startswith("flow_banner_background_and_etc_") and design_path.exists()

        scene_txt = scene_path.read_text(encoding="utf-8")
        iso_txt = iso_path.read_text(encoding="utf-8")
        vid_txt = vid_path.read_text(encoding="utf-8")

        # 1. Scene file -> Gemini + .jpg only + 3:2 aspect ratio hint
        assert "FOR GEMINI" in scene_txt
        assert "3:2 horizontal aspect ratio" in scene_txt
        scene_sugg = [ln for ln in scene_txt.splitlines() if ln.startswith("Suggested File")]
        assert len(scene_sugg) == 4
        assert all(".jpg" in ln and ".png" not in ln and ".mov" not in ln for ln in scene_sugg)

        # 2. Isolated file -> Google Flow + .png only
        assert "FOR GOOGLE FLOW" in iso_txt
        iso_sugg = [ln for ln in iso_txt.splitlines() if ln.startswith("Suggested File")]
        assert len(iso_sugg) == 4
        assert all(".png" in ln and ".jpg" not in ln and ".mov" not in ln for ln in iso_sugg)

        # 3. Video file -> Google Flow (Veo) + .mov only
        assert "FOR GOOGLE FLOW (VEO)" in vid_txt
        vid_sugg = [ln for ln in vid_txt.splitlines() if ln.startswith("Suggested File")]
        assert len(vid_sugg) == 4
        assert all(".mov" in ln and ".jpg" not in ln and ".png" not in ln for ln in vid_sugg)

        # 4. prompt_matcher matches all 3 types from saved prompts_*.json
        entries = load_recent_prompt_entries([out])
        assert len(entries) == 12 + 5 * res["events_count"]  # + design resources per event
        for a_type, pool in (("scene", res["events"][0]["scene"]), ("isolated", res["events"][0]["isolated"]), ("video", res["events"][0]["video"])):
            sample = pool[0]
            matched = match_prompt_filename_stem(
                title=sample["subject"],
                keywords=sample["subject"].split(),
                orig_stem="download_raw_file",
                folder_name=sample["folder_slug"],
                asset_type=a_type,
                prompt_entries=entries,
            )
            assert matched is not None
            assert matched[0] == Path(sample["suggested_filename"]).stem


def test_custom_topic_april_mob_and_two_best_videos():
    """Custom topic like 'april mob' must tailor all 4 asset files to that topic and cap video to 2 best."""
    from src.pipeline.llm_router import FreeTierLLMRouter
    from src.pipeline.researcher import HighDemandResearcher

    router = FreeTierLLMRouter(min_delay_sec=0)
    router.groq_key = ""
    router.gemini_key = ""
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    researcher = HighDemandResearcher(llm_router=router)

    with tempfile.TemporaryDirectory() as tmp_dir:
        out = Path(tmp_dir)
        res = researcher.run_unified_event_research(
            out,
            events_count=1,
            per_type_count=2,
            niche_focus="april mob",
            design_per_event=2,
            video_total_count=2,
            log_callback=lambda *_: None,
        )
        assert res["events_count"] == 1
        assert res["events"][0]["name"].lower() == "april mob"

        scene_path = res["scene_txt_path"]
        iso_path = res["isolated_txt_path"]
        design_path = res["design_txt_path"]
        vid_path = res["video_txt_path"]

        assert scene_path.name.startswith("gemini_illustration_asset_")
        assert iso_path.name.startswith("flow_isolated_asset_")
        assert design_path.name.startswith("flow_banner_background_and_etc_")
        assert vid_path.name.startswith("flow_video_asset_")

        for p in (scene_path, iso_path, design_path, vid_path):
            assert "april mob" in p.read_text(encoding="utf-8").lower()

        vid_sugg = [ln for ln in vid_path.read_text(encoding="utf-8").splitlines() if ln.startswith("Suggested File")]
        assert len(vid_sugg) == 2

    # Multi-event default run with video_total_count=2 must also produce exactly 2 best videos total
    with tempfile.TemporaryDirectory() as tmp_dir2:
        out2 = Path(tmp_dir2)
        res2 = researcher.run_unified_event_research(
            out2,
            events_count=2,
            per_type_count=2,
            design_per_event=2,
            video_total_count=2,
            log_callback=lambda *_: None,
        )
        vid_sugg2 = [
            ln for ln in res2["video_txt_path"].read_text(encoding="utf-8").splitlines()
            if ln.startswith("Suggested File")
        ]
        assert len(vid_sugg2) == 2

    # Known catalog event like 'chinese lunar new year' still matches Lunar New Year
    with tempfile.TemporaryDirectory() as tmp_dir3:
        out3 = Path(tmp_dir3)
        res3 = researcher.run_unified_event_research(
            out3,
            events_count=1,
            per_type_count=2,
            niche_focus="chinese lunar new year",
            design_per_event=2,
            video_total_count=2,
            log_callback=lambda *_: None,
        )
        assert "lunar" in res3["events"][0]["name"].lower()


def test_sanitization_audit_edge_cases_and_zero_catalog_flags():
    from src.pipeline.compliance import lint_commercial_prompt, lint_video_prompt
    from src.pipeline.global_events import GLOBAL_EVENTS_CATALOG
    from src.pipeline.prompt_library import (
        ISOLATED_SUBJECTS,
        SCENE_SUBJECTS,
        build_offline_isolated_prompt,
        build_offline_scene_prompt,
        validate_single_prompt,
    )
    from src.pipeline.video_prompt_library import generate_offline_video_candidates
    from src.pipeline.visual_cluster import extract_orb_features

    # 1. Zero flagged seeds across ALL built-in catalogs (Image + Global Events + Video)
    for item in ISOLATED_SUBJECTS:
        s = item["subject"]
        p, _ = lint_commercial_prompt(build_offline_isolated_prompt(s, "front view"), asset_type="isolated")
        assert p.lower().count("no props") == 1
        assert validate_single_prompt({"asset_type": "isolated", "subject": s, "prompt": p}) == []

    for item in SCENE_SUBJECTS:
        s = item["subject"]
        p, _ = lint_commercial_prompt(build_offline_scene_prompt(s, "45-degree angle"), asset_type="scene")
        assert validate_single_prompt({"asset_type": "scene", "subject": s, "prompt": p}) == []

    for ev in GLOBAL_EVENTS_CATALOG:
        for s in ev["isolated_seeds"]:
            p, _ = lint_commercial_prompt(build_offline_isolated_prompt(s, "front view"), asset_type="isolated")
            assert validate_single_prompt({"asset_type": "isolated", "subject": s, "prompt": p}) == [], ev["event_id"]
        for s in ev["scene_seeds"]:
            p, _ = lint_commercial_prompt(build_offline_scene_prompt(s, "45-degree angle"), asset_type="scene")
            assert validate_single_prompt({"asset_type": "scene", "subject": s, "prompt": p}) == [], ev["event_id"]
        for vs in ev["video_seeds"]:
            p, _ = lint_video_prompt(vs["core_prompt"], video_category=vs["video_category"])
            assert validate_single_prompt({"asset_type": "video", "subject": vs["subject"], "prompt": p}) == [], ev["event_id"]

    for vc in generate_offline_video_candidates("all", list(range(1, 13)), 0):
        p, _ = lint_video_prompt(vc["prompt"], video_category=vc["video_category"])
        assert validate_single_prompt({"asset_type": "video", "subject": vc["subject"], "prompt": p}) == []

    # 2. Fruit "apple" preserved while Apple trademarks ("Apple Watch", "iPhone") remain blocked
    clean_fruit, _ = lint_commercial_prompt("ripe red apple on oak wood", asset_type="scene")
    assert "apple" in clean_fruit.lower()
    clean_brand, _ = lint_commercial_prompt("Apple Watch and iPhone on oak desk", asset_type="scene")
    assert "apple watch" not in clean_brand.lower()
    assert "iphone" not in clean_brand.lower()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)

        # 3. StaggeredUploadState partial daily quota allows remaining slots immediately
        state = StaggeredUploadState(tmp / ".upload_schedule_state.json")
        t0 = datetime(2026, 12, 2, 10, 0, 0)
        state.record_upload(["a.jpg", "b.jpg"], interval_hours=24, now=t0)
        rem1, elig1 = state.remaining_quota_now(daily_limit=5, interval_hours=24, now=t0 + timedelta(minutes=10))
        assert rem1 == 3 and elig1 is None
        state.record_upload(["c.jpg", "d.jpg", "e.jpg"], interval_hours=24, now=t0 + timedelta(minutes=20))
        rem2, elig2 = state.remaining_quota_now(daily_limit=5, interval_hours=24, now=t0 + timedelta(minutes=30))
        assert rem2 == 0 and elig2 is not None

        # 4. Uppercase .WEBP raw image passes Stage 4 with --skip-upscale
        batch = tmp / "webp_batch"
        (batch / "raw").mkdir(parents=True)
        arr = _make_crisp_textured_image(size=(2100, 2000))
        Image.fromarray(arr, mode="RGB").save(batch / "raw" / "UPPER_TEST.WEBP", format="WEBP", quality=95)
        cfg = load_config()
        cfg.base_dir = tmp
        cfg.skip_upscale = True
        cfg.remove_bg = False
        cfg.enable_ai_qa = False
        cfg.enable_vision_metadata = False
        cfg.embed_iptc_metadata = False
        cfg.semantic_audit_enabled = False
        cfg.generate_qa_contact_sheet = False
        cfg.portfolio_dedup_enabled = False
        res = PipelineCoordinator(cfg).process_batch_folder(batch, asset_type="scene")
        assert res["passed"] == 1

        # 5. RGBA alpha compositing in extract_orb_features yields identical ORB features for (0,0,0,0) vs (255,255,255,0)
        rgba_black_bg = np.zeros((300, 300, 4), dtype=np.uint8)
        rgba_white_bg = np.full((300, 300, 4), [255, 255, 255, 0], dtype=np.uint8)
        patch_rgb = _make_crisp_textured_image(size=(180, 180))
        for dst in (rgba_black_bg, rgba_white_bg):
            dst[60:240, 60:240, :3] = patch_rgb
            dst[60:240, 60:240, 3] = 255
        p_b = tmp / "rgba_b.png"
        p_w = tmp / "rgba_w.png"
        Image.fromarray(rgba_black_bg, mode="RGBA").save(p_b)
        Image.fromarray(rgba_white_bg, mode="RGBA").save(p_w)
        kp_b, desc_b = extract_orb_features(p_b)
        kp_w, desc_w = extract_orb_features(p_w)
        assert kp_b == kp_w and kp_b > 0
        assert desc_b is not None and desc_w is not None and np.array_equal(desc_b, desc_w)


def test_free_tier_router_replaces_mistral_with_groq_nvidia_github_and_402_breaker(monkeypatch):
    import os
    import time
    from src.pipeline.llm_router import FreeTierLLMRouter
    from src.pipeline.logger import redact_secrets

    # 1. Retired MISTRAL_API_KEY is completely ignored; new providers + order active
    monkeypatch.setenv("MISTRAL_API_KEY", "legacy_mistral_secret_123")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_key_test_123")
    monkeypatch.setenv("GROQ_API_KEY", "groq_key_test_123")
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-secret-key-999")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret_token_888")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or_key_test_123")

    router = FreeTierLLMRouter(min_delay_sec=0, timeout_sec=5)
    assert router.mistral_key == ""
    assert "mistral" not in router.available_text_providers()
    assert "mistral" not in router.available_vision_providers()
    assert router.available_text_providers() == ["gemini", "groq", "nvidia", "github", "openrouter"]
    assert router.available_vision_providers() == ["gemini", "groq", "nvidia", "github", "openrouter"]

    # 2. HTTP 402 billing error immediately trips permanent circuit breaker
    assert router._is_permanent_or_quota_error(
        'HTTP Error 402: Payment Required | {"code":"2314","type":"billing_no_api_budget_configured"}'
    )
    router._record_failure("openrouter", "HTTP Error 402: Payment Required")
    assert "openrouter" not in router.available_vision_providers()

    # 3. redact_secrets masks NVIDIA_API_KEY and GITHUB_TOKEN
    masked = redact_secrets("failed nvapi-secret-key-999 and ghp_secret_token_888")
    assert "nvapi-secret-key-999" not in masked
    assert "ghp_secret_token_888" not in masked
    assert masked.count("[REDACTED]") == 2

    # 4. Gemini 503 high-demand spike falls back to gemini-3.5-flash-lite cleanly
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    gemini_calls = []

    def fake_call_gemini(system_prompt, user_text, image_bytes=None, mime_type="image/jpeg", expect_json=True, model_override=None):
        gemini_calls.append(model_override)
        if model_override == "gemini-3.5-flash-lite":
            raise RuntimeError("503 UNAVAILABLE: high demand")
        return '{"passed": true, "provider_model": "' + str(model_override) + '"}'

    monkeypatch.setattr(router, "_call_gemini", fake_call_gemini)
    parsed_gem, prov_gem = router.analyze_image_json(b"fakejpeg", "sys", "usr")
    assert prov_gem == "gemini"
    assert parsed_gem["passed"] is True
    assert gemini_calls == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash"]

    # 5. Groq Vision, NVIDIA NIM, and GitHub Models send valid OpenAI multimodal image payloads
    for target_prov, expected_endpoint, expected_model in (
        ("groq", "https://api.groq.com/openai/v1/chat/completions", "qwen/qwen3.8-27b"),
        ("nvidia", "https://integrate.api.nvidia.com/v1/chat/completions", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
        ("github", "https://models.github.ai/inference/chat/completions", "openai/gpt-4o-mini"),
    ):
        r = FreeTierLLMRouter(min_delay_sec=0, timeout_sec=5)
        r.gemini_key = ""
        r.groq_key = "groq_k" if target_prov == "groq" else ""
        r.nvidia_key = "nvapi_k" if target_prov == "nvidia" else ""
        r.github_key = "ghp_k" if target_prov == "github" else ""
        r.openrouter_key = ""

        captured = {}

        def fake_post(url, payload, headers):
            captured["url"] = url
            captured["payload"] = payload
            return {"choices": [{"message": {"content": '{"passed": true, "title": "Clean Studio Shot"}'}}]}

        monkeypatch.setattr(r, "_http_post_json", fake_post)
        res_json, used_prov = r.analyze_image_json(b"\xff\xd8\xff\xe0test", "sys", "audit img", mime_type="image/jpeg")
        assert used_prov == target_prov
        assert res_json["passed"] is True
        assert captured["url"] == expected_endpoint
        assert captured["payload"]["model"] == expected_model
        user_parts = captured["payload"]["messages"][1]["content"]
        assert isinstance(user_parts, list) and user_parts[1]["type"] == "image_url"
        assert user_parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_503_fast_cooldown_jitter_and_smart_vision_cache_retry(monkeypatch):
    import time
    from src.pipeline.coordinator import _is_reusable_vision_cache
    from src.pipeline.llm_router import FreeTierLLMRouter

    # 1. 3 consecutive 503 spikes trip spike_cooldown_sec (180s) immediately
    router = FreeTierLLMRouter(min_delay_sec=0, timeout_sec=5)
    router.gemini_key = "gem_k"
    router.groq_key = "groq_k"
    router.nvidia_key = ""
    router.github_key = ""
    router.openrouter_key = ""
    assert router.spike_cooldown_sec == 180.0

    router._record_failure("gemini", "503 UNAVAILABLE: high demand")
    router._record_failure("gemini", "503 UNAVAILABLE: high demand")
    assert "gemini" in router.available_vision_providers()  # 2 strikes still allowed

    t_before = time.monotonic()
    router._record_failure("gemini", "503 UNAVAILABLE: high demand")
    assert "gemini" not in router.available_vision_providers()  # 3rd strike trips 180s breaker
    assert router.available_vision_providers() == ["groq"]
    assert router._cooldown_until["gemini"] >= t_before + 170.0

    # 2. _throttle applies min_delay_sec + random jitter
    sleeps = []
    monkeypatch.setattr(time, "sleep", lambda sec: sleeps.append(sec))
    r_jit = FreeTierLLMRouter(min_delay_sec=4.0, timeout_sec=5)
    r_jit._last_call_ts = time.monotonic()
    r_jit._throttle()
    assert len(sleeps) == 1
    assert 3.5 <= sleeps[0] <= 5.2

    # 3. Smart Vision cache retry refuses stale fallback_local/offline cache when live Vision is active
    assert _is_reusable_vision_cache({"provider": "gemini", "title": "Leaf"}, has_live_vision=True) is True
    assert _is_reusable_vision_cache({"provider": "groq", "title": "Leaf"}, has_live_vision=True) is True
    assert _is_reusable_vision_cache({"provider": "fallback_local (all_failed)", "title": "Leaf"}, has_live_vision=True) is False
    assert _is_reusable_vision_cache({"provider": "offline_local_metadata", "title": "Leaf"}, has_live_vision=True) is False
    assert _is_reusable_vision_cache({"provider": "offline_local_metadata", "title": "Leaf"}, has_live_vision=False) is True
    assert _is_reusable_vision_cache(None, has_live_vision=True) is False


def test_v33_smooth_white_bg_no_false_noisy_white_and_ultimate_prompt_guards():
    from src.pipeline.prompt_library import build_offline_isolated_prompt, validate_single_prompt

    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        # 1. Smooth noise-free white background with mild studio rolloff (242..255 -> std ~ 3.8, res_var < 0.5)
        #    MUST PASS Quantitative QC (no false-positive noisy_white)
        img = _make_crisp_textured_image(size=(600, 600))
        rolloff = np.linspace(242, 255, 600, dtype=np.uint8)[None, :, None]
        bg_mask = np.min(img, axis=2) >= 245
        img[bg_mask] = np.broadcast_to(rolloff, img.shape)[bg_mask]
        smooth_path = tmp / "smooth_white_iso.jpg"
        Image.fromarray(img, mode="RGB").save(smooth_path, format="JPEG", quality=95)
        q_smooth = run_quantitative_qc(smooth_path, asset_type="isolated", config=cfg)
        assert q_smooth["passed"] is True, f"Smooth studio white should pass: {q_smooth['failure_reasons']}"
        assert q_smooth["metrics"]["white_bg_std"] > 2.5
        assert q_smooth["metrics"]["white_bg_noise_var"] < 5.0

    # 2. Prompt validator flags translucent film & pastel/sugar-cookie isolated traps
    film_issues = validate_single_prompt({
        "asset_type": "isolated",
        "subject": "biodegradable plant-based film roll",
        "prompt": build_offline_isolated_prompt("biodegradable plant-based film roll", "front view"),
    })
    assert any("film" in i for i in film_issues)

    pastel_issues = validate_single_prompt({
        "asset_type": "isolated",
        "subject": "pastel bunny-shaped sugar cookie",
        "prompt": build_offline_isolated_prompt("pastel bunny-shaped sugar cookie", "front view"),
    })
    assert any("low-contrast" in i for i in pastel_issues)

    # 3. Ultimate isolated prompt has zero 'softbox' and passes validator cleanly on richly colored opaque subject
    clean_prompt = build_offline_isolated_prompt("forest green stitched leather wallet", "front view")
    assert "softbox" not in clean_prompt.lower()
    assert "#ffffff" in clean_prompt.lower()
    assert validate_single_prompt({
        "asset_type": "isolated",
        "subject": "forest green stitched leather wallet",
        "prompt": clean_prompt,
    }) == []


def test_v33_cutout_punches_gold_icon_windows_eucalyptus_slivers_and_smooths_edges():
    from src.pipeline.postprocess import (
        color_projection_matting,
        fill_interior_pinholes,
        punch_enclosed_background_holes,
        refine_alpha_boundary,
        remove_white_matte_smart,
    )

    # 1. Gold Tax Form Icon: large enclosed #FFFFFF window (>30% area) + small cells inside bright gold frame
    rgb_gold = np.full((400, 400, 3), 255, dtype=np.uint8)
    alpha_gold = np.zeros((400, 400), dtype=np.uint8)
    # Outer gold frame
    rgb_gold[40:360, 40:360] = [215, 175, 65]
    # Giant enclosed white interior (260x260 = 67,600 px = 42% of image)
    rgb_gold[70:330, 70:330] = [255, 255, 255]
    # Inner horizontal gold bar creating upper & lower white windows
    rgb_gold[180:210, 70:330] = [215, 175, 65]
    # Simulate BiRefNet leaving the entire icon interior opaque (alpha = 255)
    alpha_gold[40:360, 40:360] = 255

    a_punched = punch_enclosed_background_holes(rgb_gold, alpha_gold, scale_ratio=1.0)
    assert a_punched[120, 200] == 0, "Upper giant white window inside gold frame must be punched"
    assert a_punched[270, 200] == 0, "Lower giant white window inside gold frame must be punched"
    assert a_punched[55, 200] == 255, "Gold frame itself must remain opaque"

    # Full edge-smoothing + anti-halo chain on gold frame produces smooth edges with near-zero halo
    a_mat = color_projection_matting(rgb_gold, a_punched, scale_ratio=1.0)
    a_smooth = refine_alpha_boundary(a_mat, feather_radius=0.75)
    clean_rgb, clean_a = remove_white_matte_smart(rgb_gold, a_smooth, alpha_floor=20)
    assert np.any((clean_a > 0) & (clean_a < 255)), "Boundary should have smooth anti-aliased transition pixels"
    rgba_gold = np.dstack((clean_rgb, clean_a))
    assert detect_outer_contour_halo_intensity(rgba_gold, ring_px=3) < 0.05

    # 2. Eucalyptus Branch: narrow 5px white sliver trapped between pale silvery-sage leaves
    rgb_euc = np.full((300, 300, 3), 255, dtype=np.uint8)
    alpha_euc = np.zeros((300, 300), dtype=np.uint8)
    rgb_euc[60:220, 80:220] = [160, 175, 160]  # silvery sage green
    alpha_euc[60:220, 80:220] = 255
    # 5x40 narrow white sliver trapped between leaves (200 px)
    rgb_euc[110:150, 145:150] = [255, 255, 255]
    # 4x4 genuine dark-leaf pinhole crack (16 px)
    alpha_euc[80:84, 100:104] = 0

    a_euc_punched = punch_enclosed_background_holes(rgb_euc, alpha_euc, scale_ratio=1.0)
    assert a_euc_punched[130, 147] == 0, "Narrow white sliver between sage leaves must be punched"

    # fill_interior_pinholes with raw_rgb seals dark-leaf pinhole but preserves real white-bg sliver
    a_euc_sealed = fill_interior_pinholes(a_euc_punched, max_pinhole_area=400, raw_rgb=rgb_euc)
    assert a_euc_sealed[130, 147] == 0, "Real white-bg sliver must NOT be refilled by fill_interior_pinholes"
    assert a_euc_sealed[82, 102] == 255, "Genuine dark-leaf pinhole crack must still be sealed"
