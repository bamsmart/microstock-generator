"""Adobe review outcome log (task 4: feedback loop)."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from src.pipeline.outcomes import (
    ReviewOutcomes,
    format_report,
    normalize_reason,
    parse_review_text,
    style_from_prompt,
)
from src.pipeline.uploader import AdobeSFTPUploader


def test_parse_lines_with_status_and_reason():
    rows = parse_review_text(
        "brass_bowl_01.jpg\tRefused\tQuality issues\n"
        "mug_02.png, accepted\n"
        "noise line without a file\n"
        "kimchi_03.jpg - ditolak - Similar content\n"
    )
    assert rows == [
        {"filename": "brass_bowl_01.jpg", "status": "refused", "reason": "quality issues"},
        {"filename": "mug_02.png", "status": "accepted", "reason": ""},
        {"filename": "kimchi_03.jpg", "status": "refused", "reason": "similar content"},
    ]


def test_parse_refused_page_copy_with_default_status():
    text = "solar_panel_01.jpg\nIntellectual property refusal\nwater_pump_02.jpg\n"
    rows = parse_review_text(text, default_status="refused")
    assert [r["filename"] for r in rows] == ["solar_panel_01.jpg", "water_pump_02.jpg"]
    assert rows[0]["reason"] == "intellectual property"


def test_parse_csv_header():
    rows = parse_review_text("filename,status,reason\na.jpg,Approved,\nb.jpg,Rejected,Similar\n")
    assert rows[0]["status"] == "accepted" and rows[1] == {"filename": "b.jpg", "status": "refused", "reason": "similar content"}


def test_report_groups_and_window(tmp_path):
    o = ReviewOutcomes(tmp_path / ".review_outcomes.json")
    old = datetime.now() - timedelta(days=30)
    o.record_upload("a.jpg", asset_type="scene", batch="diwali", style="moody low-key photo")
    o.record_upload("b.png", asset_type="isolated", batch="diwali")
    o.record_upload("c.png", asset_type="isolated", batch="xmas")
    o.record_upload("old.jpg", asset_type="scene", batch="xmas", when=old)
    counts = o.import_rows(parse_review_text("a.jpg accepted\nb.png refused quality\nghost.jpg accepted"))
    assert counts == {"accepted": 2, "refused": 1, "pending": 0, "unknown_file": 1}
    o.set_status("old.jpg", "refused", "similar content", when=old)
    o.save()

    rep = ReviewOutcomes(o.path).report(days=7)
    assert rep["accepted"] == 2 and rep["refused"] == 1 and rep["pending"] == 1
    by_type = dict(rep["by_asset_type"])
    assert by_type["scene"]["acceptance"] == 1.0 and by_type["isolated"]["acceptance"] == 0.0
    assert dict(rep["by_style"])["moody low-key photo"]["accepted"] == 1
    assert rep["refusal_reasons"] == [("quality issues", 1)]
    assert ReviewOutcomes(o.path).report(days=None)["refused"] == 2
    assert any("Acceptance 67%" in line for line in format_report(rep))


def test_style_and_reason_helpers():
    assert style_from_prompt("brass bowl on oak. Style: top-down flat lay with copy space") == "top-down flat lay with copy space"
    assert normalize_reason("Your content was refused due to trademark") == "intellectual property"


def test_uploader_logs_pending(tmp_path):
    batch = tmp_path / "diwali_batch" / "result"
    batch.mkdir(parents=True)
    f = batch / "lamp_01.jpg"
    f.write_bytes(b"x")
    manifest = batch / "manifest.json"
    manifest.write_text(json.dumps({"records": {"h": {
        "output_name": "lamp_01.jpg", "asset_type": "scene", "title": "Clay lamp",
        "prompt": "clay lamp on brass tray. Style: moody low-key photo with a single soft light"}}}))
    AdobeSFTPUploader._log_pending_reviews(tmp_path, [(f, manifest)], ["lamp_01.jpg"])
    rec = ReviewOutcomes.for_base_dir(tmp_path).data["lamp_01.jpg"]
    assert rec["status"] == "pending" and rec["batch"] == "diwali_batch" and rec["asset_type"] == "scene"
    assert rec["style"].startswith("moody low-key")
