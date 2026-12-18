"""Generic / file-derived metadata gate ("Generated Image <hash>" from Gemini downloads)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pipeline.metadata_hygiene import (  # noqa: E402
    clean_filename_hint,
    content_filename_stem,
    find_junk_metadata,
    is_junk_title,
    keyword_is_junk,
    repair_metadata,
)


def test_gemini_and_camera_stems_are_ignored():
    assert clean_filename_hint("Gemini_Generated_Image_deba3325c71001c4") == ""
    assert clean_filename_hint("IMG_20261219_101500") == ""
    assert clean_filename_hint("ChatGPT Image Dec 19, 2026, 10_42_30 AM") == ""
    assert clean_filename_hint("watercolor_christmas_cat_01") == "watercolor christmas cat"


def test_junk_title_detected():
    assert is_junk_title("Generated Image Deba3325c71001c4")
    assert is_junk_title("Gemini Generated Image")
    assert is_junk_title("Untitled")
    assert is_junk_title("Stock Asset")
    assert not is_junk_title("Red paper lanterns over night market street")
    assert not is_junk_title("Happy New Year 2027 gold confetti banner")


def test_junk_keywords_detected():
    for kw in ("generated image", "deba3325c71001c4", "img_0001", "image", "photo.jpg", "gemini"):
        assert keyword_is_junk(kw), kw
    for kw in ("red lantern", "3d", "b2b marketing", "2027", "copy space"):
        assert not keyword_is_junk(kw), kw
    issues = find_junk_metadata("Cozy reading nook with warm lamp", ["reading nook", "generated"])
    assert any("generated" in i for i in issues)


def test_repair_rebuilds_title_from_prompt_and_drops_junk_keywords():
    title, kws, ok, warns = repair_metadata(
        "Generated Image Deba3325c71001c4",
        ["generated image", "deba3325c71001c4", "red lantern", "night market", "festival"],
        fallback_texts=["Lunar new year red lanterns over night market street"],
        asset_type="scene",
    )
    assert ok
    assert not is_junk_title(title)
    assert "lantern" in title.lower()
    assert kws == ["red lantern", "night market", "festival"]
    assert warns


def test_repair_blocks_when_nothing_usable():
    title, kws, ok, _ = repair_metadata("Generated Image Deba3325c71001c4", ["image", "generated"], [])
    assert not ok


def test_filename_never_keeps_gemini_stem():
    stem = content_filename_stem("Gemini_Generated_Image_deba3325c71001c4", "Red lanterns over night market")
    assert "gemini" not in stem and "deba3325" not in stem
    assert stem.startswith("red_lanterns")
    assert content_filename_stem("Gemini_Generated_Image_x", "", "lantern_market") == "lantern_market"


def test_offline_auditor_ignores_gemini_filename(tmp_path):
    from PIL import Image
    from src.pipeline.config import PipelineConfig
    from src.pipeline.qa_auditor import VisionQAAuditor

    img = tmp_path / "Gemini_Generated_Image_deba3325c71001c4.png"
    Image.new("RGB", (64, 64), (200, 30, 30)).save(img)
    auditor = VisionQAAuditor(PipelineConfig())
    auditor.llm.available_vision_providers = lambda: []
    res = auditor.audit_and_generate_metadata(
        img, asset_type="scene", prompt_hint="red paper lanterns night market street"
    )
    joined = (res["title"] + " " + " ".join(res["keywords"]) + " " + res["suggested_filename"]).lower()
    assert "generated" not in joined and "deba3325" not in joined and "gemini" not in joined
    assert not is_junk_title(res["title"])


def test_audit_metadata_gate_is_wired_in_coordinator():
    src = (Path(__file__).resolve().parents[1] / "src/pipeline/coordinator.py").read_text()
    assert src.count("repair_metadata(") >= 3
    assert "rejected_metadata" in src
