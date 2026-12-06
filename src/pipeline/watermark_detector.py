"""
Visible generator watermark detector (local, free, no model download).

Gemini / Nano Banana and Google Flow stamp a small semi-transparent white 4-point sparkle in
the bottom-right corner unless the "visible watermark" toggle is switched off (Aug 2026).
Flow/Veo videos can carry the same mark (or a "Veo" text mark, caught by the OCR gate).
Adobe refuses any file with a watermark, so a forgotten toggle costs a whole batch.

Heuristic (bottom-right corner only):
  1. Bright, low-saturation residual above the local median background (a white overlay).
  2. A compact blob 0.8-7% of the image width, roughly square bounding box.
  3. Star-like: 4-fold symmetric (left/right, up/down, 90 deg) but NOT a filled disc
     (fill ratio 0.2-0.68), which rules out round specular highlights and bokeh.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

try:
    import cv2  # opencv-python-headless (already a project dependency)
except Exception:  # pragma: no cover
    cv2 = None  # type: ignore

CORNER_FRACTION = 0.16
MIN_SIZE_FRAC = 0.008
MAX_SIZE_FRAC = 0.07
MIN_SYMMETRY_IOU = 0.6
FILL_RANGE = (0.2, 0.68)


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    return float(inter) / float(union) if union else 0.0


def analyze_corner_rgb(rgb: np.ndarray) -> Dict[str, Any]:
    """Run the corner heuristic on an RGB uint8 array. Returns {"found", "score", "box"}."""
    out: Dict[str, Any] = {"found": False, "score": 0.0, "box": None, "checked": cv2 is not None}
    if cv2 is None or rgb is None or rgb.ndim != 3:
        return out
    h, w = rgb.shape[:2]
    scale = 1536.0 / max(h, w) if max(h, w) > 1536 else 1.0
    if scale != 1.0:
        rgb = cv2.resize(rgb, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        h, w = rgb.shape[:2]
    ch, cw = max(24, int(h * CORNER_FRACTION)), max(24, int(w * CORNER_FRACTION))
    corner = rgb[h - ch:, w - cw:]
    hsv = cv2.cvtColor(corner, cv2.COLOR_RGB2HSV)
    gray = cv2.cvtColor(corner, cv2.COLOR_RGB2GRAY)
    k = max(15, (min(ch, cw) // 3) | 1)
    bg = cv2.medianBlur(gray, k if k % 2 else k + 1)
    resid = gray.astype(np.int16) - bg.astype(np.int16)
    mask = ((resid > 14) & (hsv[..., 1] < 70)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    min_px, max_px = MIN_SIZE_FRAC * w, MAX_SIZE_FRAC * w
    best = 0.0
    best_box = None
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if not (min_px <= max(bw, bh) <= max_px):
            continue
        if not (0.7 <= bw / float(bh) <= 1.4):
            continue
        fill = area / float(bw * bh)
        if not (FILL_RANGE[0] <= fill <= FILL_RANGE[1]):
            continue
        blob = (labels[y:y + bh, x:x + bw] == i).astype(np.uint8)
        side = max(bw, bh)
        sq = cv2.resize(blob, (side, side), interpolation=cv2.INTER_NEAREST).astype(bool)
        sym = min(_iou(sq, np.fliplr(sq)), _iou(sq, np.flipud(sq)), _iou(sq, np.rot90(sq)))
        if sym >= MIN_SYMMETRY_IOU and sym > best:
            best = sym
            inv = 1.0 / scale
            best_box = (
                int((w - cw + x) * inv), int((h - ch + y) * inv),
                int((w - cw + x + bw) * inv), int((h - ch + y + bh) * inv),
            )
    out["score"] = round(best, 3)
    out["found"] = best_box is not None
    out["box"] = best_box
    return out


def analyze_image_rgb(rgb: np.ndarray) -> Dict[str, Any]:
    """
    Bottom-right check plus a control: if star-like blobs also show up in the other corners
    (night sky, starburst lights, sparkle decor), they are image content, not a watermark.
    """
    res = analyze_corner_rgb(rgb)
    if not res.get("found"):
        return res
    for flipped in (rgb[:, ::-1], rgb[::-1, :], rgb[::-1, ::-1]):
        if analyze_corner_rgb(np.ascontiguousarray(flipped)).get("found"):
            return dict(res, found=False, note="star shapes in other corners too: treated as image content")
    return res


def detect_corner_watermark(path: Path) -> Dict[str, Any]:
    """Detect a visible generator sparkle watermark in the bottom-right corner of an image file."""
    try:
        from PIL import Image, ImageOps

        with Image.open(Path(path)) as im:
            rgb = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    except Exception:
        return {"found": False, "score": 0.0, "box": None, "checked": False}
    return analyze_image_rgb(rgb)


def detect_watermark_any(paths) -> Optional[Dict[str, Any]]:
    """First positive watermark hit across several frames (video keyframes), else None."""
    for p in paths or []:
        if p and Path(p).exists():
            res = detect_corner_watermark(Path(p))
            if res.get("found"):
                return dict(res, frame=str(p))
    return None
