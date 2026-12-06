"""
Text-in-image detector (AI fake lettering on labels, books, screens, signs).

Adobe refuses AI images with garbled or readable text; generic Vision QC often misses it.
Backends, first available wins (all free, all local):
  1. Apple Vision (macOS) through PyObjC:  pip install pyobjc-framework-Vision
  2. Tesseract CLI:                         brew install tesseract
If neither is installed the check is skipped (never rejects), and the pipeline logs a hint once.

Rule: any recognised token with letters (or digits that are not a year such as 2027) is flagged.
Single characters are ignored to avoid false positives on textures and patterns.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")
_TOKEN_RE = re.compile(r"[A-Za-z0-9À-ɏЀ-ӿ一-鿿]+")

Detection = Tuple[str, float]  # (text, confidence 0..1)


def offending_tokens(detections: List[Detection], min_confidence: float = 0.5) -> List[str]:
    """Tokens that count as text in the image: letters, or digits other than a year; >= 2 chars."""
    out: List[str] = []
    for text, conf in detections:
        if conf < min_confidence:
            continue
        for tok in _TOKEN_RE.findall(text or ""):
            if len(tok) < 2 or _YEAR_RE.match(tok):
                continue
            if tok not in out:
                out.append(tok)
    return out


def _apple_vision(path: Path) -> Optional[List[Detection]]:
    try:
        import Vision  # type: ignore
        from Foundation import NSURL  # type: ignore
    except Exception:
        return None
    url = NSURL.fileURLWithPath_(str(path))
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(0)  # VNRequestTextRecognitionLevelAccurate
    req.setUsesLanguageCorrection_(False)  # we want garbled AI lettering too
    ok, _err = handler.performRequests_error_([req], None)
    if not ok:
        return []
    found: List[Detection] = []
    for obs in req.results() or []:
        cands = obs.topCandidates_(1)
        if cands:
            found.append((str(cands[0].string()), float(cands[0].confidence())))
    return found


def _tesseract(path: Path, timeout: int = 60) -> Optional[List[Detection]]:
    exe = shutil.which("tesseract")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, str(path), "stdout", "--psm", "11", "tsv"],
            capture_output=True, text=True, timeout=timeout,
        )
    except Exception:
        return []
    found: List[Detection] = []
    for line in proc.stdout.splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) < 12:
            continue
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        text = cols[11].strip()
        if text and conf >= 0:
            found.append((text, conf / 100.0))
    return found


def available_backend() -> str:
    try:
        import Vision  # type: ignore  # noqa: F401

        return "apple_vision"
    except Exception:
        pass
    return "tesseract" if shutil.which("tesseract") else "none"


def detect_text(path: Path, min_confidence: float = 0.5) -> Dict[str, object]:
    """
    Returns {"backend": str, "checked": bool, "tokens": [...], "has_text": bool}.
    checked=False when no OCR backend is installed (caller must not reject).
    """
    p = Path(path)
    for name, fn in (("apple_vision", _apple_vision), ("tesseract", _tesseract)):
        try:
            dets = fn(p)
        except Exception:
            dets = None
        if dets is None:
            continue
        toks = offending_tokens(dets, min_confidence=min_confidence)
        return {"backend": name, "checked": True, "tokens": toks, "has_text": bool(toks)}
    return {"backend": "none", "checked": False, "tokens": [], "has_text": False}
