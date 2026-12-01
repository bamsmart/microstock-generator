"""
Dark-Background QA Contact Sheet Generator (Fase 2).
Renders all finished assets in a batch onto a charcoal (#181818) studio grid
with dark checkerboard behind transparent PNGs so white halos, missed pockets,
or soft cutouts stand out within 10 seconds of human review.

Saved OUTSIDE result/ (at <batch>/qa_contact_sheet.jpg) so it is never
uploaded to Adobe Stock or included in adobe_stock_metadata.csv.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
from PIL import Image, ImageDraw, ImageFont, ImageOps

Image.MAX_IMAGE_PIXELS = 250_000_000

_SHEET_EXTS = {".png", ".jpg", ".jpeg"}


def _make_dark_checkerboard(width: int, height: int, cell: int = 16) -> Image.Image:
    """Create a subtle dark studio checkerboard (#181818 / #222222) for transparent PNG QC."""
    tile = Image.new("RGB", (cell * 2, cell * 2), (24, 24, 24))
    draw = ImageDraw.Draw(tile)
    draw.rectangle([0, 0, cell - 1, cell - 1], fill=(34, 34, 34))
    draw.rectangle([cell, cell, cell * 2 - 1, cell * 2 - 1], fill=(34, 34, 34))

    bg = Image.new("RGB", (width, height), (24, 24, 24))
    for y in range(0, height, cell * 2):
        for x in range(0, width, cell * 2):
            bg.paste(tile, (x, y))
    return bg


def generate_qa_contact_sheet(
    result_folder: Path,
    validation_map: Optional[Dict[str, Dict[str, Any]]] = None,
    output_path: Optional[Path] = None,
    tile_size: int = 480,
    cols: int = 4,
) -> Optional[Path]:
    """
    Build a high-contrast dark-background QA contact sheet summarizing all assets in result_folder.
    Returns output Path if written, else None.
    """
    if not result_folder.exists():
        return None

    assets: List[Path] = sorted([
        p for p in result_folder.iterdir()
        if p.is_file()
        and p.suffix.lower() in _SHEET_EXTS
        and not p.name.startswith(".")
        and p.name != "qa_contact_sheet.jpg"
    ])
    if not assets:
        return None

    target_path = output_path or (result_folder.parent / "qa_contact_sheet.jpg")
    validation_map = validation_map or {}

    actual_cols = max(1, min(cols, len(assets)))
    rows = (len(assets) + actual_cols - 1) // actual_cols
    pad = 18
    caption_h = 54
    cell_w = tile_size
    cell_h = tile_size + caption_h

    canvas_w = pad + actual_cols * (cell_w + pad)
    canvas_h = pad + rows * (cell_h + pad) + 46

    sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 18, 18))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    draw.text(
        (pad, 14),
        f"ADOBE STOCK DARK-CANVAS QA SHEET ({len(assets)} assets) | Check halos, edges, gaps & sharpness",
        fill=(225, 225, 225),
        font=font,
    )

    top_offset = 44
    for idx, asset_path in enumerate(assets):
        r = idx // actual_cols
        c = idx % actual_cols
        x0 = pad + c * (cell_w + pad)
        y0 = top_offset + pad + r * (cell_h + pad)

        tile_bg = _make_dark_checkerboard(tile_size, tile_size)
        try:
            with Image.open(asset_path) as raw:
                im = ImageOps.exif_transpose(raw)
                im.thumbnail((tile_size - 16, tile_size - 16), Image.Resampling.LANCZOS)
                px = x0 + (tile_size - im.width) // 2
                py = y0 + (tile_size - im.height) // 2
                sheet.paste(tile_bg, (x0, y0))
                if im.mode == "RGBA":
                    sheet.paste(im, (px, py), mask=im.split()[3])
                else:
                    sheet.paste(im.convert("RGB"), (px, py))
        except Exception:
            sheet.paste(tile_bg, (x0, y0))
            draw.text((x0 + 16, y0 + 16), "ERROR READING IMAGE", fill=(255, 100, 100), font=font)

        val = validation_map.get(asset_path.name, {})
        stats = val.get("stats", {})
        warnings = val.get("warnings", [])
        border_color = (240, 175, 50) if warnings else (60, 185, 110)
        draw.rectangle([x0 - 1, y0 - 1, x0 + cell_w, y0 + cell_h], outline=border_color, width=2)
        draw.rectangle([x0, y0 + tile_size, x0 + cell_w - 1, y0 + cell_h - 1], fill=(28, 28, 30))

        mp = stats.get("megapixels", "?")
        mb = stats.get("file_size_mb", "?")
        blur = stats.get("blur_effect")
        halo = stats.get("halo_score")
        status_label = "WARN" if warnings else "OK"

        line1 = f"{asset_path.name[:28]} [{status_label}]"
        parts2 = [f"{mp}MP", f"{mb}MB"]
        if blur is not None:
            parts2.append(f"blur={blur}")
        if halo is not None:
            parts2.append(f"halo={halo}")
        line2 = " | ".join(parts2)

        draw.text((x0 + 8, y0 + tile_size + 8), line1, fill=(240, 240, 240), font=font)
        draw.text((x0 + 8, y0 + tile_size + 28), line2, fill=(180, 190, 200), font=font)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target_path, format="JPEG", quality=92, optimize=True)
    return target_path


def generate_video_qa_contact_sheet(
    video_items: List[Dict[str, Any]],
    output_path: Path,
    frame_width: int = 320,
) -> Optional[Path]:
    """
    Build a dark-background (#181818) Video QA Contact Sheet showing Start,
    highlighted 5.0s Adobe Stock Thumbnail, and End frames for every finished clip.
    Each item dict expects:
      - filename: str
      - start_path, thumb_5s_path, end_path: Path
      - stats: Dict (width, height, resolution_label, fps, duration_sec, has_audio, file_size_mb, blur_effect)
      - warnings: List[str] (optional)
    """
    if not video_items:
        return None

    frame_h = int(round(frame_width * 9 / 16))
    pad = 16
    inner_gap = 10
    caption_h = 46
    top_header_h = 44

    row_w = 3 * frame_width + 2 * inner_gap
    row_h = frame_h + caption_h + 22
    canvas_w = pad * 2 + row_w
    canvas_h = top_header_h + pad + len(video_items) * (row_h + pad)

    sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 18, 18))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    draw.text(
        (pad, 14),
        f"ADOBE STOCK VIDEO QA SHEET ({len(video_items)} clips) | Verify 5s Thumbnail, Zero Audio & Motion Continuity",
        fill=(225, 225, 225),
        font=font,
    )

    for r_idx, item in enumerate(video_items):
        x_row = pad
        y_row = top_header_h + pad + r_idx * (row_h + pad)
        stats = item.get("stats", {})
        warnings = item.get("warnings", [])
        border_col = (240, 175, 50) if warnings else (60, 185, 110)

        draw.rectangle(
            [x_row - 2, y_row - 2, x_row + row_w + 2, y_row + row_h],
            fill=(24, 24, 26),
            outline=border_col,
            width=2,
        )

        frame_specs = [
            ("START", item.get("start_path"), False),
            ("5s THUMBNAIL (ADOBE)", item.get("thumb_5s_path"), True),
            ("END", item.get("end_path"), False),
        ]
        for f_idx, (lbl, fpath, is_thumb) in enumerate(frame_specs):
            fx = x_row + f_idx * (frame_width + inner_gap)
            fy = y_row + 20
            draw.text(
                (fx + 4, y_row + 4),
                lbl,
                fill=(245, 215, 100) if is_thumb else (190, 195, 205),
                font=font,
            )
            box_bg = Image.new("RGB", (frame_width, frame_h), (12, 12, 14))
            try:
                if fpath and Path(fpath).exists():
                    with Image.open(fpath) as raw:
                        im = ImageOps.exif_transpose(raw).convert("RGB")
                        im.thumbnail((frame_width - 4, frame_h - 4), Image.Resampling.LANCZOS)
                        px = (frame_width - im.width) // 2
                        py = (frame_h - im.height) // 2
                        box_bg.paste(im, (px, py))
            except Exception:
                pass
            sheet.paste(box_bg, (fx, fy))
            if is_thumb:
                draw.rectangle([fx - 1, fy - 1, fx + frame_width, fy + frame_h], outline=(245, 200, 65), width=2)

        cap_y = y_row + 20 + frame_h
        draw.rectangle([x_row, cap_y, x_row + row_w, y_row + row_h - 1], fill=(30, 30, 34))

        fname = str(item.get("filename", "video.mp4"))
        status_label = "WARN" if warnings else "OK"
        res_str = stats.get("resolution", "?")
        res_lbl = stats.get("resolution_label", "")
        fps = stats.get("fps", "?")
        dur = stats.get("duration_sec", "?")
        mb = stats.get("file_size_mb", "?")
        audio_lbl = "AUDIO!" if stats.get("has_audio") is True else "NO AUDIO"
        blur = stats.get("blur_effect")
        br = stats.get("bitrate_mbps")

        line1 = f"{fname[:30]} [{status_label}]  |  {res_str} ({res_lbl})  |  {fps} fps  |  {dur}s  |  {audio_lbl}  |  {mb} MB"
        if br is not None:
            line1 += f"  |  {br} Mbps"
        if blur is not None:
            line1 += f"  |  5s blur={blur}"
        line2 = (
            f"Note: {warnings[0][:110]}"
            if warnings
            else "Ready for Adobe Stock Video (check 'Created using generative AI tools' on upload)"
        )
        draw.text((x_row + 8, cap_y + 6), line1, fill=(240, 240, 240), font=font)
        draw.text((x_row + 8, cap_y + 24), line2, fill=(235, 195, 110) if warnings else (150, 205, 165), font=font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="JPEG", quality=92, optimize=True)
    return output_path
