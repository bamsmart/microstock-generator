"""
Automated Quantitative Quality Control (QC) Engine (v3.2).

Pre-upscale & post-cutout quantitative measurements engineered to prevent
Adobe Stock "Quality Issues" rejections:
  1. Sharpness (Laplacian variance on grayscale / subject ROI)
  2. White Background Uniformity (mean & channel std dev on exterior white space)
  3. White Space Noise Variance (high-frequency noise on #FFFFFF areas)
  4. Outer-Contour Halo Detection (3px dilated ring outside alpha contour)
  5. ICC Color Profile Verification (sRGB vs non-sRGB warning)
"""

import io
from pathlib import Path
from typing import Any, Dict, List, Optional
import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps

from .config import PipelineConfig

Image.MAX_IMAGE_PIXELS = 250_000_000


def compute_laplacian_sharpness(rgb_arr: np.ndarray, asset_type: str = "scene") -> float:
    """
    Compute Laplacian variance sharpness score on grayscale image at <= 4 MP reference scale.
    - For isolated assets on white/light backgrounds, crops to the border-adaptive foreground ROI
      so clean #FFFFFF/#F4F4F4 margins do not dilute subject sharpness.
    - For dark-canvas overlays/scenes (>= 55% near-black pixels, e.g. glowing particles on #000000),
      measures Laplacian variance over the dilated non-black active pixels so pure black zeros do not
      falsely flag sharp overlays as blurry.
    """
    if rgb_arr.size == 0:
        return 0.0
    h, w = rgb_arr.shape[:2]
    mp = (h * w) / 1_000_000.0
    if mp > 6.0:
        scale = (4.0 / mp) ** 0.5
        nw = max(64, int(round(w * scale)))
        nh = max(64, int(round(h * scale)))
        rgb_work = cv2.resize(rgb_arr, (nw, nh), interpolation=cv2.INTER_AREA)
    else:
        rgb_work = rgb_arr

    gray = cv2.cvtColor(rgb_work, cv2.COLOR_RGB2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    full_var = float(lap.var())

    if (asset_type or "").lower() == "isolated":
        # Border-adaptive foreground mask so slightly off-white (#F2F2F2) backdrops are excluded
        border = np.concatenate(
            [rgb_work[0, :], rgb_work[-1, :], rgb_work[:, 0], rgb_work[:, -1]],
            axis=0,
        ).astype(np.float32)
        bg_med = np.median(border, axis=0)
        diff = np.max(np.abs(rgb_work.astype(np.float32) - bg_med), axis=2)
        fg_mask = diff > 22.0
        ys, xs = np.where(fg_mask)
        if ys.size >= 64 and xs.size >= 64:
            gh, gw = gray.shape
            pad = 8
            y0 = max(0, int(ys.min()) - pad)
            y1 = min(gh, int(ys.max()) + pad + 1)
            x0 = max(0, int(xs.min()) - pad)
            x1 = min(gw, int(xs.max()) + pad + 1)
            roi = gray[y0:y1, x0:x1]
            if roi.size >= 64:
                roi_var = float(cv2.Laplacian(roi, cv2.CV_64F).var())
                return round(max(full_var, roi_var), 2)
    else:
        # Dark-canvas / VFX overlay (e.g. glowing particles, light leaks on #000000)
        max_c = np.max(rgb_work, axis=2)
        dark_ratio = float(np.mean(max_c < 25))
        if dark_ratio >= 0.55:
            active = (max_c >= 25).astype(np.uint8)
            ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
            active_band = cv2.dilate(active, ker) > 0
            if int(np.count_nonzero(active_band)) >= 64:
                act_var = float(lap[active_band].var())
                return round(max(full_var, act_var), 2)

        # Commercial copy-space scenes & banners intentionally leave 40-65% smooth empty space.
        # Measure focal-region sharpness via median of the top-4 sharpest tiles in a 4x4 grid
        # so a crisp subject with clean copy space is not falsely flagged as blurry, while
        # globally blurry/out-of-focus images still fail across all tiles.
        gh, gw = lap.shape
        if gh >= 128 and gw >= 128:
            th, tw = gh // 4, gw // 4
            tile_vars = [
                float(lap[r * th:(r + 1) * th, c * tw:(c + 1) * tw].var())
                for r in range(4)
                for c in range(4)
            ]
            tile_vars.sort(reverse=True)
            focal_var = float(np.median(tile_vars[:4]))
            return round(max(full_var, focal_var), 2)

    return round(full_var, 2)


def measure_white_background_metrics(
    rgb_arr: np.ndarray,
    alpha_arr: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """
    Measure white background uniformity (mean luminance & channel std dev)
    and high-frequency white-space noise variance on isolated assets.
    """
    if rgb_arr.size == 0:
        return {
            "white_bg_mean": 0.0,
            "white_bg_std": 0.0,
            "white_bg_noise_var": 0.0,
            "bg_pixel_count": 0,
            "is_transparent": False,
        }

    if alpha_arr is not None:
        trans = alpha_arr <= 10
        trans_count = int(np.count_nonzero(trans))
        if trans_count >= max(64, int(0.01 * alpha_arr.size)):
            return {
                "white_bg_mean": 255.0,
                "white_bg_std": 0.0,
                "white_bg_noise_var": 0.0,
                "bg_pixel_count": trans_count,
                "is_transparent": True,
            }

    h, w = rgb_arr.shape[:2]
    min_rgb = np.min(rgb_arr, axis=2)
    max_rgb = np.max(rgb_arr, axis=2)
    chroma = max_rgb.astype(np.int16) - min_rgb.astype(np.int16)

    # Border-connected bright neutral exterior background
    cand = ((min_rgb >= 180) & (chroma <= 35)).astype(np.uint8)
    num_labels, labels = cv2.connectedComponents(cand, connectivity=8)
    border_labels = set(
        np.unique(
            np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]])
        ).tolist()
    ) - {0}

    if border_labels:
        bg_mask = np.isin(labels, list(border_labels))
    else:
        bg_mask = np.zeros((h, w), dtype=bool)

    if int(np.count_nonzero(bg_mask)) < 64:
        # Fallback to outer 5% border ring when background is dark/dirty
        ring = np.zeros((h, w), dtype=bool)
        pad_y = max(2, int(round(h * 0.05)))
        pad_x = max(2, int(round(w * 0.05)))
        ring[:pad_y, :] = True
        ring[-pad_y:, :] = True
        ring[:, :pad_x] = True
        ring[:, -pad_x:] = True
        bg_mask = ring

    bg_pixels = rgb_arr[bg_mask].astype(np.float32)
    luma = 0.299 * bg_pixels[:, 0] + 0.587 * bg_pixels[:, 1] + 0.114 * bg_pixels[:, 2]
    white_bg_mean = round(float(np.mean(luma)), 2)
    white_bg_std = round(float(np.mean(np.std(bg_pixels, axis=0))), 2)

    gray_f = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2GRAY).astype(np.float32)
    residual = gray_f - cv2.GaussianBlur(gray_f, (3, 3), 0)

    # Erode bg_mask by 2px so high-contrast foreground boundaries never bleed into the 3x3 blur residual
    eroded_bg = cv2.erode(bg_mask.astype(np.uint8), np.ones((5, 5), dtype=np.uint8)) > 0
    noise_eval_mask = eroded_bg if int(np.count_nonzero(eroded_bg)) >= 64 else bg_mask

    # Measure ONLY true high-frequency noise (3x3 Gaussian residual), NOT low-frequency
    # shading variance (bright_channel_var == std^2), which is already governed by white_bg_std < 10.0.
    bright_mask = noise_eval_mask & (min_rgb >= 235)
    if int(np.count_nonzero(bright_mask)) >= 64:
        noise_var = round(float(np.var(residual[bright_mask])), 2)
    else:
        noise_var = round(float(np.var(residual[noise_eval_mask])), 2)

    return {
        "white_bg_mean": white_bg_mean,
        "white_bg_std": white_bg_std,
        "white_bg_noise_var": noise_var,
        "bg_pixel_count": int(np.count_nonzero(bg_mask)),
        "is_transparent": False,
    }


def detect_outer_contour_halo_intensity(rgba_arr: np.ndarray, ring_px: int = 3) -> float:
    """
    Measure bright/white halo intensity in a `ring_px` (default 3px) outer band
    dilated outside the solid foreground contour (`alpha > 128`).
    Returns scale 0.0 (no halo) to 1.0 (heavy white halo/un-zeroed spill).
    """
    if rgba_arr.ndim != 3 or rgba_arr.shape[2] < 4:
        return 0.0

    alpha = rgba_arr[:, :, 3]
    solid = (alpha > 128).astype(np.uint8)
    if np.count_nonzero(solid) == 0 or np.count_nonzero(solid == 0) == 0:
        return 0.0

    k = 2 * max(1, int(ring_px)) + 1
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    dilated = cv2.dilate(solid, ker)
    outer_ring = (dilated > 0) & (solid == 0)
    if not np.any(outer_ring):
        return 0.0

    rgb = rgba_arr[:, :, :3].astype(np.float32)
    ker_core = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    core = cv2.erode(solid, ker_core) > 0
    if np.count_nonzero(core) < 16:
        core = solid > 0

    inv_core = (~core).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv_core, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    zero_coords = np.argwhere(inv_core == 0)
    if len(zero_coords) == 0:
        return 0.0

    ring_a = alpha[outer_ring]
    ring_rgb = rgb[outer_ring]
    ring_luma = 0.299 * ring_rgb[:, 0] + 0.587 * ring_rgb[:, 1] + 0.114 * ring_rgb[:, 2]

    nearest_yx = zero_coords[labels[outer_ring] - 1]
    core_rgb = rgb[nearest_yx[:, 0], nearest_yx[:, 1]]
    core_luma = 0.299 * core_rgb[:, 0] + 0.587 * core_rgb[:, 1] + 0.114 * core_rgb[:, 2]

    scores = np.zeros(len(ring_a), dtype=np.float32)
    trans_mask = ring_a <= 10
    semi_mask = ~trans_mask

    # Un-zeroed RGB on transparent exterior pixels causes white halos during downsampling
    if np.any(trans_mask):
        scores[trans_mask] = ring_luma[trans_mask] / 255.0
    # Semi-transparent boundary pixels brighter than core foreground indicate white matte fringe
    if np.any(semi_mask):
        scores[semi_mask] = np.maximum(0.0, ring_luma[semi_mask] - core_luma[semi_mask]) / 255.0

    return round(float(np.mean(scores)), 4)


def check_icc_color_profile(img: Image.Image) -> Dict[str, Any]:
    """
    Inspect embedded ICC profile. Non-critical check: accepts sRGB or absent profile,
    warns when a non-sRGB profile (e.g. AdobeRGB / Display P3 / ProPhoto) is embedded.
    """
    icc_bytes = img.info.get("icc_profile")
    if not icc_bytes:
        return {"status": "none", "profile_name": "none", "warning": None}

    desc = "unknown"
    try:
        prof = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
        raw_desc = ImageCms.getProfileDescription(prof)
        if raw_desc:
            desc = str(raw_desc).strip()
    except Exception:
        desc = "unreadable_icc"

    low = desc.lower()
    if "srgb" in low or "iec61966" in low or "iec 61966" in low:
        return {"status": "srgb", "profile_name": desc, "warning": None}

    return {
        "status": "non_srgb",
        "profile_name": desc,
        "warning": f"Non-sRGB ICC profile embedded ({desc}); sRGB IEC61966-2.1 recommended.",
    }


def run_quantitative_qc(
    image_path: Path,
    asset_type: str = "scene",
    config: Optional[PipelineConfig] = None,
) -> Dict[str, Any]:
    """
    Run all v3.2 Quantitative Quality Checks on an image BEFORE Vision LLM / upscaling.
    Returns pass/fail decision, failure labels ('blurry', 'dirty_background', 'noisy_white',
    'halo_detected'), warnings, raw metrics, composite quality_score, and LLM context string.
    """
    cfg = config or PipelineConfig()
    from .validator import compute_scientific_iqa

    critical_failures: List[str] = []
    failure_reasons: List[str] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    with Image.open(image_path) as raw_img:
        icc_info = check_icc_color_profile(raw_img)
        metrics["color_profile"] = icc_info["status"]
        metrics["color_profile_name"] = icc_info["profile_name"]
        if icc_info["warning"]:
            warnings.append(icc_info["warning"])

        img = ImageOps.exif_transpose(raw_img)
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        if has_alpha:
            rgba_arr = np.array(img.convert("RGBA"))
            rgb_arr = rgba_arr[:, :, :3]
            alpha_arr: Optional[np.ndarray] = rgba_arr[:, :, 3]
        else:
            rgba_arr = None
            rgb_arr = np.array(img.convert("RGB"))
            alpha_arr = None

    # 1. Sharpness (Laplacian variance + scale-invariant perceptual blur_effect)
    lap_var = compute_laplacian_sharpness(rgb_arr, asset_type=asset_type)
    metrics["laplacian_variance"] = lap_var
    min_lap = float(getattr(cfg, "quant_min_laplacian_var", 100.0))

    gray_arr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2GRAY)
    sci = compute_scientific_iqa(rgb_arr, gray_arr)
    blur_eff = sci.get("blur_effect")
    if blur_eff is not None:
        metrics["blur_effect"] = blur_eff
        if blur_eff > float(getattr(cfg, "max_blur_effect", 0.45)):
            warnings.append(f"blur_effect={blur_eff:.2f} > {cfg.max_blur_effect:.2f}")
    if sci.get("noise_sigma") is not None:
        metrics["noise_sigma"] = sci["noise_sigma"]
        if sci["noise_sigma"] > float(getattr(cfg, "max_noise_sigma", 12.0)):
            warnings.append(f"noise_sigma={sci['noise_sigma']:.1f} > {cfg.max_noise_sigma:.1f}")

    perceptually_sharp_smooth = False
    if lap_var < min_lap:
        # Smooth minimalist subjects (e.g. matte 3D clay, terracotta, ceramic) naturally have modest
        # interior Laplacian variance (40..99) despite crisp edges (low blur_effect <= 0.38).
        # Let 100%-zoom Vision QC inspect actual edges instead of false-rejecting.
        perceptually_sharp_smooth = (lap_var >= 40.0) and (blur_eff is not None) and (blur_eff <= 0.38)
        if perceptually_sharp_smooth:
            warnings.append(
                f"smooth_surface: Laplacian {lap_var:.1f} < {min_lap:.1f} but blur_effect={blur_eff:.2f} (sharp edges)"
            )
        else:
            critical_failures.append("blurry")
            failure_reasons.append(f"blurry: Laplacian variance {lap_var:.1f} < {min_lap:.1f}")

    # 2. Isolated-specific quantitative checks
    if (asset_type or "").lower() == "isolated":
        bg_metrics = measure_white_background_metrics(rgb_arr, alpha_arr=alpha_arr)
        metrics.update(bg_metrics)

        if not bg_metrics["is_transparent"]:
            max_bg_std = float(getattr(cfg, "quant_max_white_bg_std", 10.0))
            min_bg_mean = float(getattr(cfg, "quant_min_white_bg_mean", 235.0))
            max_noise_var = float(getattr(cfg, "quant_max_white_bg_noise_var", 5.0))

            if bg_metrics["white_bg_std"] >= max_bg_std or bg_metrics["white_bg_mean"] < min_bg_mean:
                critical_failures.append("dirty_background")
                failure_reasons.append(
                    f"dirty_background: white bg mean={bg_metrics['white_bg_mean']:.1f} "
                    f"(min {min_bg_mean:.0f}), std={bg_metrics['white_bg_std']:.1f} (max {max_bg_std:.1f})"
                )

            if bg_metrics["white_bg_noise_var"] >= max_noise_var:
                critical_failures.append("noisy_white")
                failure_reasons.append(
                    f"noisy_white: white noise variance {bg_metrics['white_bg_noise_var']:.2f} >= {max_noise_var:.1f}"
                )

        if rgba_arr is not None:
            halo_int = detect_outer_contour_halo_intensity(rgba_arr, ring_px=3)
            metrics["halo_outer_intensity"] = halo_int
            max_halo_int = float(getattr(cfg, "quant_max_halo_intensity", 0.15))
            if halo_int >= max_halo_int:
                critical_failures.append("halo_detected")
                failure_reasons.append(
                    f"halo_detected: outer 3px halo intensity {halo_int:.3f} >= {max_halo_int:.2f}"
                )

    reject_on_crit = bool(getattr(cfg, "quant_reject_on_critical", True))
    passed = True if not reject_on_crit else (len(critical_failures) == 0)

    # Composite quality score for clustering tie-breaking (higher = cleaner & sharper)
    sharp_norm = min(1.0, lap_var / 400.0)
    blur_pen = float(metrics.get("blur_effect") or 0.25)
    noise_pen = min(1.0, float(metrics.get("noise_sigma") or 2.0) / 20.0)
    bg_pen = min(1.0, float(metrics.get("white_bg_std") or 0.0) / 20.0)
    quality_score = round(
        max(0.0, 0.55 * sharp_norm + 0.25 * (1.0 - blur_pen) + 0.10 * (1.0 - noise_pen) + 0.10 * (1.0 - bg_pen)),
        4,
    )

    # Concise quantitative summary for Vision LLM prompt injection
    if lap_var >= min_lap:
        sharp_label = "pass"
    elif perceptually_sharp_smooth:
        sharp_label = f"pass: matte surface with crisp edges, blur_effect={blur_eff:.2f}"
    else:
        sharp_label = "BELOW THRESHOLD"
    parts = [f"Sharpness Laplacian={lap_var:.1f} ({sharp_label})"]
    if "white_bg_std" in metrics and not metrics.get("is_transparent"):
        parts.append(
            f"WhiteBG mean={metrics['white_bg_mean']:.1f}, std={metrics['white_bg_std']:.1f} "
            f"({'pass' if 'dirty_background' not in critical_failures else 'DIRTY/GRADIENT'})"
        )
        parts.append(
            f"WhiteNoise var={metrics['white_bg_noise_var']:.2f} "
            f"({'pass' if 'noisy_white' not in critical_failures else 'NOISY'})"
        )
    if "halo_outer_intensity" in metrics:
        parts.append(
            f"OuterHalo={metrics['halo_outer_intensity']:.3f} "
            f"({'pass' if 'halo_detected' not in critical_failures else 'HALO'})"
        )
    parts.append(f"ICC={metrics['color_profile']}")
    if warnings:
        parts.append(f"Warnings: {'; '.join(warnings)}")

    return {
        "passed": passed,
        "critical_failures": critical_failures,
        "failure_reasons": failure_reasons,
        "warnings": warnings,
        "metrics": metrics,
        "quality_score": quality_score,
        "llm_context_summary": " | ".join(parts),
    }
