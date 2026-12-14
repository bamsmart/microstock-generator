"""
Ultimate Post-Processing Engine for Commercial Microstock Assets:
- Isolated PNG (5-Stage Edge-Perfection):
    1. SOTA Segmentation (BiRefNet-General / IS-Net fallback)
    2. Confidence Normalization & Soft-Shadow Killer
    3. RGB-Guided Alpha Matting (Fast O(N) Guided Filter)
    4. Stray Debris & Interior Pinhole Cleanup
    5. Nearest-Foreground RGB Extrapolation (True Anti-Halo) + Tight Crop + 4MP/45MB Guard
- Full-Scene JPEG:
    sRGB IEC61966-2.1 color profile + 95% quality 4:4:4 subsampling
"""

import io
import platform
from pathlib import Path
from typing import Optional, Tuple
import numpy as np
import cv2
from PIL import Image, ImageCms, ImageOps
import rembg

from .config import PipelineConfig

# Safe explicit ceiling above Adobe Stock's 100 MP max to prevent spurious
# DecompressionBomb warnings on 4x-upscaled intermediates before supersampling.
Image.MAX_IMAGE_PIXELS = 250_000_000

_SRGB_PROFILE_BYTES = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def downsample_to_target_mp(img: Image.Image, target_max_mp: float) -> Tuple[Image.Image, bool]:
    """
    Lanczos supersampling cap (sweet spot 12-20 MP):
    Shrinks over-upscaled 4x outputs (e.g., 48-67 MP) down to target_max_mp before
    heavy matting/saving, boosting 100% zoom acutance and cutting peak RAM ~75%.
    """
    if target_max_mp <= 0:
        return img, False
    w, h = img.size
    mp = (w * h) / 1_000_000.0
    if mp <= target_max_mp:
        return img, False
    scale = (target_max_mp / mp) ** 0.5
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    return img.resize((new_w, new_h), Image.Resampling.LANCZOS), True


def flatten_white_matte_background(rgb: np.ndarray, threshold: int = 244) -> np.ndarray:
    """
    Automatic White Matte Correction (T2.2 — Border-Connected Safe):
    Flatten border-connected exterior pixels where R, G, and B are all > threshold
    (default 244) to pure #FFFFFF before segmentation and PyMatting, removing subtle
    studio gradients while preserving bright specular highlights inside the subject.
    """
    if rgb.size == 0:
        return rgb
    out = rgb.copy()
    near_white = (
        (out[:, :, 0] > threshold)
        & (out[:, :, 1] > threshold)
        & (out[:, :, 2] > threshold)
    ).astype(np.uint8)
    if not np.any(near_white):
        return out
    num_labels, labels = cv2.connectedComponents(near_white, connectivity=4)
    if num_labels <= 1:
        return out
    border_labels = set(np.unique(labels[0, :]).tolist())
    border_labels.update(np.unique(labels[-1, :]).tolist())
    border_labels.update(np.unique(labels[:, 0]).tolist())
    border_labels.update(np.unique(labels[:, -1]).tolist())
    border_labels.discard(0)
    if border_labels:
        ext_mask = np.isin(labels, list(border_labels))
        out[ext_mask] = [255, 255, 255]
    return out


def apply_unsharp_mask_file(
    input_path: Path,
    output_path: Path,
    radius: float = 1.0,
    amount: float = 0.5,
) -> bool:
    """
    Pre-upscale Unsharp Mask sharpening (T2.3):
    Applies gentle sharpening to a temporary copy without mutating the raw source file.
    Preserves alpha channel untouched when input is RGBA.
    """
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(input_path) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
            if has_alpha:
                rgba = np.array(img.convert("RGBA"))
                rgb = rgba[:, :, :3]
                alpha = rgba[:, :, 3]
            else:
                rgb = np.array(img.convert("RGB"))
                alpha = None

        sigma = max(0.1, float(radius))
        amt = max(0.0, float(amount))
        blurred = cv2.GaussianBlur(rgb, (0, 0), sigmaX=sigma)
        sharpened_rgb = cv2.addWeighted(rgb, 1.0 + amt, blurred, -amt, 0)

        if alpha is not None:
            out_img = Image.fromarray(np.dstack((sharpened_rgb, alpha)), mode="RGBA")
        else:
            out_img = Image.fromarray(sharpened_rgb, mode="RGB")

        ext = output_path.suffix.lower()
        if ext in (".jpg", ".jpeg"):
            out_img.convert("RGB").save(output_path, format="JPEG", quality=98, subsampling=0)
        else:
            out_img.save(output_path, format="PNG")
        return True
    except Exception:
        return False


def recover_foreground_pymatting(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """
    MIT PyMatting Multi-Level Foreground Estimation on semi-transparent fringe pixels:
    Recovers true subject RGB along anti-aliased boundaries without white matte bleed.
    Runs safely on a bounded-size subject crop and transfers only to transition pixels.
    """
    try:
        from pymatting import estimate_foreground_ml
    except Exception:
        return rgb

    fringe = (alpha > 0) & (alpha < 252)
    if not np.any(fringe):
        return rgb

    ys, xs = np.where(alpha > 5)
    if ys.size == 0 or xs.size == 0:
        return rgb

    h_full, w_full = alpha.shape
    pad = 12
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(h_full, int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(w_full, int(xs.max()) + pad + 1)

    crop_rgb = rgb[y0:y1, x0:x1]
    crop_alpha = alpha[y0:y1, x0:x1]
    ch, cw = crop_alpha.shape
    if ch < 8 or cw < 8:
        return rgb

    # Bound PyMatting working grid to <= 1600px longest side for <1s CPU speed & bounded RAM
    max_dim = 1600
    if max(ch, cw) > max_dim:
        scale = max_dim / float(max(ch, cw))
        wh, ww = max(8, int(round(ch * scale))), max(8, int(round(cw * scale)))
        work_rgb = cv2.resize(crop_rgb, (ww, wh), interpolation=cv2.INTER_AREA)
        work_a = cv2.resize(crop_alpha, (ww, wh), interpolation=cv2.INTER_LINEAR)
    else:
        work_rgb = crop_rgb
        work_a = crop_alpha

    try:
        fg_small = estimate_foreground_ml(
            work_rgb.astype(np.float64) / 255.0,
            work_a.astype(np.float64) / 255.0,
            n_big_iterations=1,
            n_small_iterations=5,
        )
        fg_small_u8 = np.clip(fg_small * 255.0, 0.0, 255.0).round().astype(np.uint8)
        if fg_small_u8.shape[:2] != (ch, cw):
            fg_crop = cv2.resize(fg_small_u8, (cw, ch), interpolation=cv2.INTER_LINEAR)
        else:
            fg_crop = fg_small_u8

        out_rgb = rgb.copy()
        crop_fringe = (crop_alpha > 0) & (crop_alpha < 252)
        out_crop = out_rgb[y0:y1, x0:x1]
        out_crop[crop_fringe] = fg_crop[crop_fringe]
        out_rgb[alpha == 0] = 0
        return out_rgb
    except Exception:
        return rgb


def normalize_alpha_confidence(
    alpha: np.ndarray,
    low_cut: int = 35,
    high_snap: int = 215
) -> np.ndarray:
    """
    Eliminate faint residual floor shadows (<= low_cut -> 0) and lock
    subject interior to 100% solid opacity (>= high_snap -> 255).
    """
    if high_snap <= low_cut:
        return alpha

    a_float = alpha.astype(np.float32)
    stretched = (a_float - low_cut) * (255.0 / (high_snap - low_cut))
    return np.clip(stretched, 0, 255).astype(np.uint8)


def guided_filter_alpha(
    rgb: np.ndarray,
    alpha: np.ndarray,
    radius: int = 3,
    eps: float = 1e-4
) -> np.ndarray:
    """
    Fast O(N) Edge-Aware Guided Filter using the crisp upscaled RGB image as guidance.
    Snaps the alpha boundary onto real object edges (fur, velvet, curves).
    """
    if radius <= 0:
        return alpha

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    p = alpha.astype(np.float32) / 255.0
    ksize = (2 * radius + 1, 2 * radius + 1)

    mean_I = cv2.boxFilter(gray, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(p, cv2.CV_32F, ksize)
    corr_I = cv2.boxFilter(gray * gray, cv2.CV_32F, ksize)
    corr_Ip = cv2.boxFilter(gray * p, cv2.CV_32F, ksize)

    var_I = corr_I - mean_I * mean_I
    cov_Ip = corr_Ip - mean_I * mean_p

    a = cov_Ip / (var_I + eps)
    b = mean_p - a * mean_I

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)

    q = mean_a * gray + mean_b
    q_u8 = np.clip(q * 255.0, 0, 255).astype(np.uint8)

    # Apply guided filter ONLY along the boundary transition band so solid interior stays 255
    edge_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 3, 2 * radius + 3))
    edge_band = cv2.morphologyEx(alpha, cv2.MORPH_GRADIENT, edge_kernel) > 0

    out = alpha.copy()
    out[edge_band] = q_u8[edge_band]
    out[out < 20] = 0
    out[out > 245] = 255
    return out


def _detect_uniform_bg(raw_rgb: np.ndarray) -> Tuple[bool, np.ndarray]:
    """Detect uniform studio background color from the four image corners."""
    corners = np.vstack([
        raw_rgb[0:10, 0:10], raw_rgb[0:10, -10:],
        raw_rgb[-10:, 0:10], raw_rgb[-10:, -10:]
    ]).reshape(-1, 3).astype(np.float32)
    bg_color = np.median(corners, axis=0)
    is_uniform = float(np.mean(np.linalg.norm(corners - bg_color, axis=1) < 25.0)) > 0.80
    return is_uniform, bg_color


def punch_enclosed_background_holes(
    raw_rgb: np.ndarray,
    alpha: np.ndarray,
    scale_ratio: float = 1.0
) -> np.ndarray:
    """
    Punch trapped flat studio-background pockets (e.g. icon frame interiors, table cells,
    gaps between eucalyptus stems/leaves, tag string holes) BEFORE color-projection matting
    so their inner edges also receive sub-pixel alpha and RGB decontamination.
    Uses a specular/bright-cream ring guard so glossy highlights and white tags are preserved.
    """
    is_uniform, bg_color = _detect_uniform_bg(raw_rgb)
    if not is_uniform:
        return alpha

    h, w = alpha.shape
    dist_bg = np.linalg.norm(raw_rgb.astype(np.float32) - bg_color, axis=2)
    chroma = np.max(raw_rgb, axis=2).astype(np.int16) - np.min(raw_rgb, axis=2).astype(np.int16)

    gray = cv2.cvtColor(raw_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # Use a 3x3 window so narrow 3-8px white slivers between stems/leaves still pass local_std
    m = cv2.boxFilter(gray, cv2.CV_32F, (3, 3))
    m2 = cv2.boxFilter(gray * gray, cv2.CV_32F, (3, 3))
    local_std = np.sqrt(np.maximum(0.0, m2 - m * m))

    bg_cand = (alpha > 0) & (dist_bg <= 14.0) & (chroma <= 14) & (local_std <= 5.0)
    if not np.any(bg_cand):
        return alpha

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bg_cand.astype(np.uint8), connectivity=8)
    max_hole_area = int(0.55 * h * w)
    large_window_area = max(2000, int(0.005 * h * w))
    min_hole_area = 10
    punch_mask = np.zeros_like(bg_cand)
    ker_ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))

    for i in range(1, num_labels):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if min_hole_area <= area <= max_hole_area:
            x, y, bw, bh, _ = stats[i]
            pad = 6
            y0, y1 = max(0, y - pad), min(h, y + bh + pad)
            x0, x1 = max(0, x - pad), min(w, x + bw + pad)
            comp = (labels[y0:y1, x0:x1] == i).astype(np.uint8)
            ring = (cv2.dilate(comp, ker_ring) > 0) & (comp == 0)
            if np.any(ring):
                ring_vals = gray[y0:y1, x0:x1][ring]
                ring_dists = dist_bg[y0:y1, x0:x1][ring]
                ring_med = float(np.median(ring_vals))
                ring_p15 = float(np.percentile(ring_vals, 15))
                ring_dist_med = float(np.median(ring_dists))

                is_colored_rim = (ring_med < 205.0 and ring_p15 < 175.0 and ring_dist_med >= 35.0)
                is_large_window = (area >= large_window_area and ring_med < 220.0 and ring_dist_med >= 45.0)
                if is_colored_rim or is_large_window:
                    punch_mask[y0:y1, x0:x1][comp > 0] = True

    if not np.any(punch_mask):
        return alpha

    out_alpha = alpha.copy()
    out_alpha[punch_mask] = 0
    return out_alpha


def color_projection_matting(
    raw_rgb: np.ndarray,
    ai_alpha: np.ndarray,
    scale_ratio: float = 1.0
) -> np.ndarray:
    """
    Sub-Pixel Color-Projection Matting for uniform studio backgrounds:
    1. Detects uniform background color B from image corners.
    2. Builds a narrow Trimap (definite FG, definite BG, unknown boundary band) around the AI mask.
    3. For every pixel I in the unknown band where local foreground F_local is distinct from B,
       computes exact physical coverage: alpha = clip(dot(B - I, B - F_local) / ||B - F_local||^2, 0, 1).
    Eliminates upscaled AI mask overshoot, stair-stepping, and white halos at true sub-pixel precision.
    """
    is_uniform_bg, bg_color = _detect_uniform_bg(raw_rgb)
    if not is_uniform_bg:
        return ai_alpha

    k_erode = max(9, int(round(scale_ratio * 3.5)) | 1)
    k_dilate = max(3, int(round(scale_ratio * 1.0)) | 1)
    ker_e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_erode, k_erode))
    ker_d = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_dilate, k_dilate))

    solid_mask = cv2.erode((ai_alpha >= 242).astype(np.uint8), ker_e) > 0
    outer_mask = cv2.dilate((ai_alpha > 25).astype(np.uint8), ker_d) > 0
    unknown_band = outer_mask & (~solid_mask)

    if not (np.any(solid_mask) and np.any(unknown_band)):
        return ai_alpha

    inv = (~solid_mask).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(
        inv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    zero_coords = np.argwhere(inv == 0)
    nearest_yx = zero_coords[labels[unknown_band] - 1]
    f_local = raw_rgb[nearest_yx[:, 0], nearest_yx[:, 1]].astype(np.float32)
    i_band = raw_rgb[unknown_band].astype(np.float32)

    vec_fb = bg_color - f_local
    norm_sq = np.sum(vec_fb * vec_fb, axis=1)
    distinct = norm_sq > (18.0 ** 2)

    alpha_proj = np.zeros(len(i_band), dtype=np.float32)
    dot_val = np.sum((bg_color - i_band[distinct]) * vec_fb[distinct], axis=1)
    alpha_proj[distinct] = np.clip(dot_val / norm_sq[distinct], 0.0, 1.0)

    # Tighter S-curve fallback for true white-on-white edges
    alpha_ai = ai_alpha[unknown_band].astype(np.float32) / 255.0
    alpha_proj[~distinct] = np.clip((alpha_ai[~distinct] - 0.45) / (0.85 - 0.45), 0.0, 1.0)

    # Clean residual noise floor (< 10% -> 0, > 94% -> 100%)
    alpha_proj = np.clip((alpha_proj - 0.10) / (0.94 - 0.10), 0.0, 1.0)

    out_alpha = np.zeros_like(ai_alpha)
    out_alpha[solid_mask] = 255
    out_alpha[unknown_band] = np.round(alpha_proj * 255.0).astype(np.uint8)
    return out_alpha


def trim_white_background_overshoot(
    rgb: np.ndarray,
    alpha: np.ndarray,
    scale_ratio: float = 1.0
) -> np.ndarray:
    """
    When the image has a white studio background, AI masks upscaled from 1024px
    can overshoot by 5-15px into the white background.
    Uses connected-component flood from the exterior (alpha == 0) restricted to a
    narrow outer safety collar so interior white highlights are NEVER touched.
    """
    is_uniform, bg_color = _detect_uniform_bg(rgb)
    if not is_uniform or float(np.min(bg_color)) < 220.0:
        return alpha

    # Safety collar: only allow trimming within ~4.0 * scale_ratio pixels of the mask edge
    k_collar = max(7, int(round(scale_ratio * 8.0)) | 1)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_collar, k_collar))
    fg_bin = (alpha > 10).astype(np.uint8)
    deep_fg = cv2.erode(fg_bin, ker)
    collar = (fg_bin == 1) & (deep_fg == 0)

    min_rgb = np.min(rgb, axis=2)
    chroma = np.max(rgb, axis=2).astype(np.int16) - min_rgb.astype(np.int16)
    dist_bg = np.linalg.norm(rgb.astype(np.float32) - bg_color, axis=2)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    m = cv2.boxFilter(gray, cv2.CV_32F, (5, 5))
    m2 = cv2.boxFilter(gray * gray, cv2.CV_32F, (5, 5))
    local_std = np.sqrt(np.maximum(0.0, m2 - m * m))
    neutral_white = (min_rgb >= 225) & (chroma <= 16) & (dist_bg <= 32.0) & (local_std <= 8.0)

    # Flood-connect neutral_white pixels in the collar to the exterior (alpha <= 20)
    candidate = ((alpha <= 20) | (collar & neutral_white)).astype(np.uint8)
    num_labels, labels = cv2.connectedComponents(candidate, connectivity=8)

    # Label at (0,0) (or any border pixel with alpha <= 10) is the exterior background
    border_labels = set(np.unique(np.concatenate([
        labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]
    ]))) - {0}

    if not border_labels:
        return alpha

    ext_mask = np.isin(labels, list(border_labels))
    out_alpha = alpha.copy()
    out_alpha[ext_mask & collar] = 0
    return out_alpha


def clean_stray_pixels(alpha: np.ndarray, min_area: int = 50) -> np.ndarray:
    """
    Remove tiny floating debris/islands outside the subject.
    """
    binary = (alpha > 15).astype(np.uint8) * 255
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)

    cleaned = alpha.copy()
    for i in range(1, num_labels):
        if stats[i, cv2.CC_STAT_AREA] < min_area:
            cleaned[labels == i] = 0

    return cleaned


def fill_interior_pinholes(
    alpha: np.ndarray,
    max_pinhole_area: int = 64,
    raw_rgb: Optional[np.ndarray] = None,
) -> np.ndarray:
    """
    Seal tiny enclosed transparent pixel cracks/pinholes inside the solid subject
    (fixes 'celah pixel' / micro-gaps that trigger Adobe Stock Quality Rejections)
    while preserving genuine cutouts and real studio-background gaps between stems/leaves.
    """
    holes = (alpha < 200).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(holes, connectivity=4)
    if num_labels <= 1:
        return alpha

    border_labels = set(np.unique(np.concatenate([
        labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]
    ]))) - {0}

    bg_dist = None
    if raw_rgb is not None and raw_rgb.shape[:2] == alpha.shape:
        is_uniform, bg_color = _detect_uniform_bg(raw_rgb)
        if is_uniform and float(np.min(bg_color)) >= 220.0:
            bg_dist = np.linalg.norm(raw_rgb.astype(np.float32) - bg_color, axis=2)

    out = alpha.copy()
    for i in range(1, num_labels):
        if i in border_labels:
            continue
        if stats[i, cv2.CC_STAT_AREA] <= max_pinhole_area:
            comp_mask = labels == i
            if bg_dist is not None and float(np.median(bg_dist[comp_mask])) <= 22.0:
                # Genuine pure-white background gap (e.g. between leaves/twigs) — keep transparent!
                continue
            out[comp_mask] = 255

    return out


def decontaminate_rgb_fringes(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """
    True Anti-Halo: Extrapolates the nearest solid foreground pixel RGB into
    every semi-transparent border pixel using C++ distanceTransformWithLabels.
    Also zeroes RGB on fully transparent pixels for cleaner compression.
    """
    solid_mask = alpha >= 253
    if not np.any(solid_mask):
        return rgb

    fringe = (alpha > 0) & (~solid_mask)
    out_rgb = rgb.copy()

    if np.any(fringe):
        inv = (~solid_mask).astype(np.uint8)
        _, labels = cv2.distanceTransformWithLabels(
            inv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        zero_coords = np.argwhere(inv == 0)
        nearest_idx = labels[fringe] - 1
        nearest_yx = zero_coords[nearest_idx]
        out_rgb[fringe] = rgb[nearest_yx[:, 0], nearest_yx[:, 1]]

    # Zero out completely transparent pixels (prevents halo during buyer downsampling)
    out_rgb[alpha == 0] = 0
    return out_rgb


def remove_white_matte_smart(
    rgb: np.ndarray,
    alpha: np.ndarray,
    bg_color: np.ndarray = np.array([255.0, 255.0, 255.0], dtype=np.float32),
    alpha_floor: int = 25
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Studio-grade white matte un-premultiplication and deep-core color decontamination:
    1. Zeroes low alpha noise floor (< alpha_floor -> 0) and smoothly stretches the transition.
    2. Mathematically un-premultiplies white studio matte from semi-transparent edge pixels:
       F = clip((I - (1 - a) * B) / a, 0, 255)
    3. Identifies deep core foreground (alpha >= 245, eroded by 2px) to detect true local colors.
    4. For any edge pixel bordering white background where the subject is colored/dark,
       extrapolates local core color to guarantee ZERO white halo.
    5. Preserves genuine white objects (e.g. white paper, snow, white clothing) without color distortion.
    6. Zeroes out completely transparent pixels.
    """
    a_f = alpha.astype(np.float32) / 255.0
    floor_f = float(alpha_floor) / 255.0

    # 1. Floor threshold & stretch
    clean_a = np.where(a_f < floor_f, 0.0, a_f)
    clean_a = np.clip((clean_a - floor_f) / max(1e-5, 1.0 - floor_f), 0.0, 1.0)
    out_alpha = (clean_a * 255.0).round().astype(np.uint8)

    # 2. Mathematical un-premultiplication of white matte
    out_rgb = rgb.astype(np.float32).copy()
    valid_fringe = (clean_a > 0.01) & (clean_a < 0.99)
    if np.any(valid_fringe):
        a_v = clean_a[valid_fringe, None]
        unmatted = (out_rgb[valid_fringe] - (1.0 - a_v) * bg_color) / np.maximum(a_v, 0.05)
        out_rgb[valid_fringe] = np.clip(unmatted, 0.0, 255.0)

    # 3. Identify Core Solid Foreground (alpha >= 245, eroded by 2px)
    ker_core = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    deep_core = cv2.erode((out_alpha >= 245).astype(np.uint8), ker_core) > 0

    if np.any(deep_core):
        inv_core = (~deep_core).astype(np.uint8)
        _, labels = cv2.distanceTransformWithLabels(
            inv_core, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        zero_coords = np.argwhere(inv_core == 0)

        # Look at the transition border (0 < alpha < 255)
        fringe_mask = (out_alpha > 0) & (~deep_core)
        if np.any(fringe_mask):
            nearest_idx = labels[fringe_mask] - 1
            nearest_yx = zero_coords[nearest_idx]
            local_core_rgb = out_rgb[nearest_yx[:, 0], nearest_yx[:, 1]]

            # Check if local core foreground is DISTINCT from white background
            dist_to_bg = np.linalg.norm(local_core_rgb - bg_color, axis=1)
            is_colored_subject = dist_to_bg > 30.0

            # For colored subjects, if the fringe pixel is contaminated with white,
            # extrapolate local core color!
            fringe_indices = np.argwhere(fringe_mask)
            replace_mask = is_colored_subject
            replace_coords = fringe_indices[replace_mask]
            replace_core_rgb = local_core_rgb[replace_mask]

            out_rgb[replace_coords[:, 0], replace_coords[:, 1]] = replace_core_rgb

    out_rgb_u8 = np.clip(out_rgb, 0.0, 255.0).round().astype(np.uint8)
    out_rgb_u8[out_alpha == 0] = 0

    return out_rgb_u8, out_alpha


def refine_alpha_boundary(alpha: np.ndarray, feather_radius: float = 0.8) -> np.ndarray:
    """Apply subtle anti-aliasing ONLY on the 1-2px transition border."""
    if feather_radius <= 0:
        return alpha

    ksize = max(3, int(round(feather_radius * 2)) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    edge_zone = cv2.morphologyEx(alpha, cv2.MORPH_GRADIENT, kernel)
    edge_mask = edge_zone > 10

    blurred = cv2.GaussianBlur(alpha, (ksize, ksize), sigmaX=feather_radius)
    refined = alpha.copy()
    refined[edge_mask] = blurred[edge_mask]
    return refined


def tight_crop_rgba(
    img_rgba: Image.Image,
    margin_pct: float = 0.03,
    min_megapixels: float = 0.0,
) -> Image.Image:
    """
    Crop excess empty transparent canvas with a clean breathing margin.
    If the tight crop would fall below `min_megapixels`, the crop box is grown evenly around the
    subject (extra transparent margin, still inside the canvas) instead of shrinking the file and
    re-enlarging it later: enlarging a small crop softens edges and creates halo fringes.
    """
    alpha = img_rgba.split()[3]
    bbox = alpha.getbbox()
    if not bbox:
        return img_rgba

    left, top, right, bottom = bbox
    w, h = img_rgba.size
    margin = int(max(w, h) * margin_pct)

    new_left = max(0, left - margin)
    new_top = max(0, top - margin)
    new_right = min(w, right + margin)
    new_bottom = min(h, bottom + margin)

    target_px = float(min_megapixels) * 1_000_000.0
    if target_px > 0 and (new_right - new_left) * (new_bottom - new_top) < target_px:
        if w * h <= target_px:
            return img_rgba  # whole canvas is the largest crop available
        cw, ch = new_right - new_left, new_bottom - new_top
        grow = (target_px / max(1.0, cw * ch)) ** 0.5
        tw, th = min(w, int(round(cw * grow)) + 2), min(h, int(round(ch * grow)) + 2)
        # If one side hits the canvas edge, spend the remaining area on the other side
        if tw * th < target_px:
            if tw >= w:
                th = min(h, int(target_px / w) + 2)
            elif th >= h:
                tw = min(w, int(target_px / h) + 2)
        cx, cy = (new_left + new_right) / 2.0, (new_top + new_bottom) / 2.0
        new_left = int(max(0, min(w - tw, round(cx - tw / 2.0))))
        new_top = int(max(0, min(h - th, round(cy - th / 2.0))))
        new_right, new_bottom = new_left + tw, new_top + th

    return img_rgba.crop((new_left, new_top, new_right, new_bottom))


class PostProcessor:
    def __init__(self, config: PipelineConfig):
        self.config = config
        self._bg_session = None

    def get_bg_session(self, log_callback=print):
        if self._bg_session is None:
            providers = ["CPUExecutionProvider"]
            # CoreMLExecutionProvider leaks contexts & hangs on Intel Macs (x86_64)
            if platform.machine() == "arm64":
                try:
                    import onnxruntime as ort
                    if "CoreMLExecutionProvider" in ort.get_available_providers():
                        providers.insert(0, "CoreMLExecutionProvider")
                except Exception:
                    pass

            try:
                self._bg_session = rembg.new_session(self.config.bg_model, providers=providers)
            except Exception as e:
                fallback = getattr(self.config, "fallback_bg_model", "isnet-general-use")
                log_callback(f"  ⚠️ Model '{self.config.bg_model}' unavailable ({e}). Falling back to '{fallback}'.")
                self._bg_session = rembg.new_session(fallback, providers=providers)
        return self._bg_session

    def process_isolated_png(
        self,
        input_image_path: Path,
        output_image_path: Path,
        log_callback=print,
        target_max_mp: Optional[float] = None,
    ) -> Tuple[bool, str]:
        """
        5-Stage Ultimate Isolated PNG Pipeline:
        1. SOTA Background Removal (BiRefNet / IS-Net)
        2. Confidence Stretch & Shadow Killer
        3. Guided Filter Edge Alignment to 4K RGB
        4. Stray Debris & Pinhole Cleanup
        5. Nearest-Foreground RGB Decontamination + Tight Crop + 4MP/45MB Guard
        """
        try:
            with Image.open(input_image_path) as raw_img_file:
                raw_img = ImageOps.exif_transpose(raw_img_file)
                if target_max_mp is None:
                    target_max_mp = float(getattr(self.config, "target_max_megapixels", 20.0))
                raw_img, was_supersampled = downsample_to_target_mp(raw_img, target_max_mp)
                if was_supersampled:
                    sw, sh = raw_img.size
                    log_callback(f"  🎯 Lanczos supersampling -> {sw}x{sh} ({(sw * sh) / 1e6:.2f} MP crisp 100% zoom)")
                raw_rgb = np.array(raw_img.convert("RGB"))
                if getattr(self.config, "flatten_white_matte", True):
                    raw_rgb = flatten_white_matte_background(
                        raw_rgb,
                        threshold=int(getattr(self.config, "white_matte_threshold", 250)),
                    )
                    raw_img = Image.fromarray(raw_rgb, mode="RGB")
                session = self.get_bg_session(log_callback=log_callback)
                res = rembg.remove(raw_img, session=session, alpha_matting=False)
                if isinstance(res, Image.Image):
                    rgba_img = res.convert("RGBA")
                else:
                    rgba_img = Image.open(io.BytesIO(bytes(res))).convert("RGBA")

                alpha = np.array(rgba_img)[:, :, 3]
                rgb = raw_rgb.copy()
                h, w = alpha.shape
                scale_ratio = max(1.0, max(h, w) / 1024.0)

                # Stage 1: Guided Filter Edge-Snap onto 4K RGB (adaptive radius, sharp)
                alpha = guided_filter_alpha(raw_rgb, alpha, radius=max(2, int(round(scale_ratio * 0.75))), eps=1e-4)

                # Stage 2: Punch Enclosed Studio-Background Pockets (before matting)
                alpha = punch_enclosed_background_holes(raw_rgb, alpha, scale_ratio=scale_ratio)

                # Stage 3: Sub-Pixel Color-Projection Matting (uses true raw_rgb vs AI trimap)
                alpha = color_projection_matting(raw_rgb, alpha, scale_ratio=scale_ratio)

                # Stage 4: Exterior White/Shadow Collar Flood Trimmer
                alpha = trim_white_background_overshoot(raw_rgb, alpha, scale_ratio=scale_ratio)

                # Stage 5: Stray Debris Cleanup & Interior Pixel-Gap (Pinhole) Sealing (preserving real white-bg gaps)
                if self.config.cleanup_stray_pixels:
                    alpha = clean_stray_pixels(alpha, min_area=self.config.stray_pixel_min_area)
                alpha = fill_interior_pinholes(
                    alpha,
                    max_pinhole_area=max(64, int(36 * scale_ratio * scale_ratio)),
                    raw_rgb=raw_rgb,
                )

                # Stage 5b: Subtle Anti-Aliased Boundary Smoothing (respects config.feather_radius)
                alpha = refine_alpha_boundary(
                    alpha,
                    feather_radius=float(getattr(self.config, "feather_radius", 0.5)),
                )

                # Stage 6: Studio-Grade White Matte Removal & Deep-Core Anti-Halo Decontamination
                if self.config.color_decontaminate:
                    is_uniform, bg_color = _detect_uniform_bg(raw_rgb)
                    if is_uniform and float(np.min(bg_color)) >= 210.0:
                        rgb, alpha = remove_white_matte_smart(
                            rgb, alpha,
                            bg_color=bg_color,
                            alpha_floor=max(20, self.config.alpha_low_cut // 2)
                        )
                    else:
                        rgb = decontaminate_rgb_fringes(rgb, alpha)
                    if getattr(self.config, "use_pymatting_foreground", True):
                        rgb = recover_foreground_pymatting(rgb, alpha)

                # Near-invisible fringe (alpha <= 10) that keeps its RGB is what the halo validator rejects
                faint = alpha <= 10
                rgb[faint] = 0
                alpha[faint] = 0
                clean_np = np.dstack((rgb, alpha))
                clean_pil = Image.fromarray(clean_np, mode="RGBA")

                # Tight crop (keeps >= min MP by widening the transparent margin, never by enlarging)
                if self.config.tight_crop:
                    clean_pil = tight_crop_rgba(
                        clean_pil,
                        margin_pct=self.config.tight_crop_margin_pct,
                        min_megapixels=float(self.config.min_megapixels) + 0.05,
                    )

                # 4.0 MP Guard: only when the whole canvas is below the floor. Limited to a gentle
                # <= 1.25x linear enlargement; larger gaps are left for the validator to reject.
                w, h = clean_pil.size
                mp = (w * h) / 1_000_000.0
                if mp < self.config.min_megapixels and self.config.auto_reupscale_if_under_4mp:
                    scale_up = (4.05 / max(mp, 0.1)) ** 0.5
                    max_lin = float(self.config.max_post_crop_enlarge)
                    if scale_up <= max_lin:
                        new_w = int(round(w * scale_up))
                        new_h = int(round(h * scale_up))
                        log_callback(f"  ℹ️ Canvas was {mp:.2f} MP (<4.0 MP). Gentle {scale_up:.2f}x enlarge to {new_w}x{new_h} px...")
                        clean_pil = clean_pil.resize((new_w, new_h), Image.Resampling.LANCZOS)
                        w, h = clean_pil.size
                    else:
                        log_callback(
                            f"  ⚠️ Canvas only {mp:.2f} MP: needs {scale_up:.2f}x enlargement (> {max_lin:.2f}x). "
                            "Not enlarging (soft edges/halo). Download the source at 2K/4K instead."
                        )

                # Save with maximum lossless compression + mandatory sRGB IEC61966-2.1 ICC profile
                output_image_path.parent.mkdir(parents=True, exist_ok=True)
                clean_pil.save(
                    output_image_path,
                    format="PNG",
                    optimize=True,
                    compress_level=9,
                    icc_profile=_SRGB_PROFILE_BYTES,
                )

                # 45 MB File Size Guard
                file_size_mb = output_image_path.stat().st_size / (1024 * 1024)
                if file_size_mb > self.config.max_file_size_mb:
                    log_callback(f"  ⚠️ File size ({file_size_mb:.1f} MB) > 45 MB. Optimizing dimensions...")
                    new_w = int(w * 0.85)
                    new_h = int(h * 0.85)
                    clean_pil = clean_pil.resize((new_w, new_h), Image.Resampling.LANCZOS)
                    clean_pil.save(
                        output_image_path,
                        format="PNG",
                        optimize=True,
                        compress_level=9,
                        icc_profile=_SRGB_PROFILE_BYTES,
                    )

                return True, "Success"

        except Exception as e:
            return False, str(e)

    def process_scene_jpeg(
        self,
        input_image_path: Path,
        output_image_path: Path,
        log_callback=print,
        target_max_mp: Optional[float] = None,
    ) -> Tuple[bool, str]:
        """
        Processes a full-scene asset into a compliant high-quality sRGB JPEG:
        1. Convert to RGB (no transparency removal)
        2. Attach sRGB ICC Profile
        3. Save with quality=95, optimize=True, subsampling=0 (4:4:4)
        """
        try:
            with Image.open(input_image_path) as raw_img_file:
                raw_img = ImageOps.exif_transpose(raw_img_file)
                if target_max_mp is None:
                    target_max_mp = float(getattr(self.config, "target_max_megapixels", 20.0))
                raw_img, was_supersampled = downsample_to_target_mp(raw_img, target_max_mp)
                if was_supersampled:
                    sw, sh = raw_img.size
                    log_callback(f"  🎯 Lanczos supersampling -> {sw}x{sh} ({(sw * sh) / 1e6:.2f} MP crisp 100% zoom)")
                rgb_img = raw_img.convert("RGB")
                output_image_path.parent.mkdir(parents=True, exist_ok=True)

                rgb_img.save(
                    output_image_path,
                    format="JPEG",
                    quality=self.config.jpeg_quality,
                    optimize=True,
                    subsampling=0,
                    icc_profile=_SRGB_PROFILE_BYTES
                )

                file_size_mb = output_image_path.stat().st_size / (1024 * 1024)
                if file_size_mb > self.config.max_file_size_mb:
                    rgb_img.save(
                        output_image_path,
                        format="JPEG",
                        quality=90,
                        optimize=True,
                        subsampling=0,
                        icc_profile=_SRGB_PROFILE_BYTES
                    )

                return True, "Success"

        except Exception as e:
            return False, str(e)
