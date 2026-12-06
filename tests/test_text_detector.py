"""Text-in-image gate (task 5)."""

import numpy as np
from PIL import Image

from src.pipeline import text_detector, validator as validator_mod
from src.pipeline.config import PipelineConfig
from src.pipeline.text_detector import detect_text, offending_tokens
from src.pipeline.validator import TechnicalValidator


def test_offending_tokens_rules():
    dets = [("HAPPY 2027", 0.9), ("2026", 0.95), ("x", 0.9), ("Lorem", 0.3), ("A7", 0.8)]
    assert offending_tokens(dets) == ["HAPPY", "A7"]
    assert offending_tokens([("2027", 0.99)]) == []


def test_no_backend_never_rejects(monkeypatch, tmp_path):
    monkeypatch.setattr(text_detector, "_apple_vision", lambda p: None)
    monkeypatch.setattr(text_detector, "_tesseract", lambda p: None)
    res = detect_text(tmp_path / "x.jpg")
    assert res == {"backend": "none", "checked": False, "tokens": [], "has_text": False}


def test_validator_rejects_detected_text(monkeypatch, tmp_path):
    img = tmp_path / "label_01.jpg"
    grad = np.tile(np.linspace(40, 200, 2400, dtype=np.uint8), (2400, 1))
    Image.fromarray(np.stack([grad, grad.T, np.full_like(grad, 120)], axis=-1)).save(img, quality=92)
    fake = {"backend": "tesseract", "checked": True, "tokens": ["ORGANIC"], "has_text": True}
    monkeypatch.setattr(validator_mod, "detect_text", lambda p, min_confidence=0.5: fake)
    cfg = PipelineConfig()
    res = TechnicalValidator(cfg).validate_asset(img, asset_type="scene")
    assert any("text_detected" in e for e in res["errors"])

    cfg.text_reject = False
    res = TechnicalValidator(cfg).validate_asset(img, asset_type="scene")
    assert not any("text_detected" in e for e in res["errors"])
    assert any("text_detected" in w for w in res["warnings"])
