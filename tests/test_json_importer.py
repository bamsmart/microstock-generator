import csv
import json
from pathlib import Path

from src.pipeline.json_importer import import_json_batch


def test_import_json_batch_sanitizes_and_deduplicates(tmp_path: Path):
    src_json = tmp_path / "batch_test.json"
    prompts_dir = tmp_path / "prompts"

    sample = [
        {
            "filename": "cny27_matte_lantern.png",
            "aspect_ratio": "1:1",
            "asset_type": "isolated",
            "prompt": (
                "A matte crimson ceramic lantern, isolated on a seamless pure white background (#FFFFFF), "
                "large softbox key light with a subtle rim light, solid opaque subject, "
                "shot with a 100mm macro lens at f/11 for edge-to-edge sharp focus, "
                "centered and fully in frame, full uncropped silhouette, no drop shadows, no cast shadows, "
                "clean noise-free surfaces, no floating particles, no text, no logos, no watermarks"
            ),
            "title": "Matte Crimson Ceramic Lantern, Isolated",
            "keywords": ["chinese lantern", "softbox light", "poster element", "beautiful", "lunar new year"],
        },
        {
            "filename": "cny27_travertine_scene.jpg",
            "aspect_ratio": "3:2",
            "asset_type": "scene",
            "prompt": (
                "A warm travertine stone surface with crimson bowl and generous clean negative copy space "
                "on the left side, shot on a 50mm prime lens, authentic surface micro-textures, "
                "no people, no text, no logos, no watermarks"
            ),
            "title": "Travertine Stone Festive Background With Left Copy Space",
            "keywords": ["travertine background", "copy space", "branding visual", "lunar new year"],
        },
    ]
    src_json.write_text(json.dumps(sample), encoding="utf-8")

    # First import: approves both, upgrades softbox, cleans keywords, writes outputs + history
    res1 = import_json_batch(src_json, prompts_dir, batch_slug="cny_test", theme="CNY Test")
    assert len(res1["approved"]) == 2
    assert len(res1["skipped"]) == 0
    assert res1["validation_report"]["flagged_count"] == 0

    iso_item = res1["approved"][0]
    assert "softbox" not in iso_item["prompt"].lower()
    assert "flat pure solid white background (#ffffff)" in iso_item["prompt"].lower()
    assert "no contact shadow" in iso_item["prompt"].lower()
    assert "," not in iso_item["title"]
    assert "beautiful" not in iso_item["keywords"]
    assert "high-key light" in iso_item["keywords"]
    assert "poster graphic" in iso_item["keywords"]

    scene_item = res1["approved"][1]
    assert "no hands" in scene_item["prompt"].lower()
    assert "branding graphic" in scene_item["keywords"]

    # Verify Adobe Stock CSV uses numeric Category ID 8
    csv_path = Path(res1["output_files"]["csv"])
    with csv_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert rows[0]["Category"] == "8"
    assert rows[0]["Filename"] == "cny27_matte_lantern.png"

    # Verify native PromptHistory schema preserved
    history_data = json.loads((prompts_dir / "prompt_history.json").read_text(encoding="utf-8"))
    assert history_data["retention_days"] == 120
    assert len(history_data["entries"]) == 2
    assert "subject_tokens" in history_data["entries"][0]
    assert "sig_tokens" in history_data["entries"][0]

    # Second import: both must be blocked as duplicates
    res2 = import_json_batch(src_json, prompts_dir, batch_slug="cny_test", theme="CNY Test")
    assert len(res2["approved"]) == 0
    assert len(res2["skipped"]) == 2


def test_p0_trend_noise_filter_and_isolated_auto_upgrade():
    from src.pipeline.researcher import _clean_prompt_forbidden, is_commercial_trend_signal

    assert not is_commercial_trend_signal("hornets vs celtics")
    assert not is_commercial_trend_signal("température")
    assert not is_commercial_trend_signal("hockey ce soir")
    assert not is_commercial_trend_signal("lightning vs canadiens")
    assert is_commercial_trend_signal("lunar new year lantern")
    assert is_commercial_trend_signal("eco packaging")

    cleaned = _clean_prompt_forbidden(
        "A dark leather embossed book, isolated on a seamless pure white background (#FFFFFF), "
        "large softbox key light, solid opaque subject, 100mm macro f/11, no drop shadows, no cast shadows",
        asset_type="isolated",
    )
    assert "softbox" not in cleaned.lower()
    assert "flat pure solid white background (#ffffff)" in cleaned.lower()
    assert "no contact shadow" in cleaned.lower()

    from src.pipeline.prompt_library import assess_commercial_ai_risk

    # Unicode non-breaking hyphen U+2011 in 'hand‑carved' must NOT trigger false human-hands rejection
    assert assess_commercial_ai_risk(
        "A deep indigo hand\u2011carved meditation stone with hand\u2011hammered brass inlay",
        subject="Deep indigo hand\u2011carved meditation stone",
        asset_type="isolated",
    ) == []


def test_border_connected_white_matte_preserves_interior_highlights():
    import numpy as np
    from src.pipeline.postprocess import flatten_white_matte_background

    # 20x20 near-white studio exterior (RGB=246) surrounding a dark object with a bright interior highlight (RGB=248)
    rgb = np.full((20, 20, 3), 246, dtype=np.uint8)
    rgb[5:15, 5:15] = [40, 30, 25]  # dark leather subject
    rgb[9:11, 9:11] = [248, 248, 248]  # interior specular highlight

    cleaned = flatten_white_matte_background(rgb, threshold=244)
    # Exterior background flattened to pure #FFFFFF
    assert tuple(cleaned[0, 0]) == (255, 255, 255)
    # Interior specular highlight preserved intact (NOT flattened!)
    assert tuple(cleaned[9, 9]) == (248, 248, 248)


def test_vision_qc_strict_passed_and_png_seo_cleanup(tmp_path: Path, monkeypatch):
    from PIL import Image
    from src.pipeline.config import load_config
    from src.pipeline.qa_auditor import VisionQAAuditor

    img_path = tmp_path / "mask.png"
    Image.new("RGB", (512, 512), (20, 30, 60)).save(img_path)

    cfg = load_config()
    auditor = VisionQAAuditor(cfg)
    monkeypatch.setattr(auditor.llm, "available_vision_providers", lambda: ["gemini"])

    # 1. Even if LLM says passed=True, detected_issues or score < 0.78 must fail
    monkeypatch.setattr(
        auditor.llm,
        "analyze_image_json",
        lambda **kwargs: (
            {
                "passed": True,
                "score": 0.90,
                "detected_issues": ["faint halo"],
                "title": "Ornate navy mask isolated on white background",
                "keywords": ["masquerade mask", "white background", "antique gold"],
                "category_id": 8,
            },
            "gemini",
        ),
    )
    res_fail = auditor.audit_and_generate_metadata(img_path, asset_type="isolated")
    assert res_fail["passed"] is False
    assert "white background" not in res_fail["title"].lower()
    assert "white background" not in res_fail["keywords"]
    assert "transparent cutout" in res_fail["keywords"]

    # 2. Clean high-score isolated asset passes
    monkeypatch.setattr(
        auditor.llm,
        "analyze_image_json",
        lambda **kwargs: (
            {
                "passed": True,
                "score": 0.92,
                "detected_issues": [],
                "title": "Ornate navy and antique gold masquerade mask isolated",
                "keywords": ["masquerade mask", "antique gold", "navy blue"],
                "category_id": 8,
            },
            "gemini",
        ),
    )
    res_ok = auditor.audit_and_generate_metadata(img_path, asset_type="isolated")
    assert res_ok["passed"] is True



