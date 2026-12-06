"""
Commercial Microstock Video Processor (Google Flow / Veo -> Adobe Stock 35% Royalty).

Handles:
1. Cross-platform FFmpeg / FFprobe discovery (config > PATH > Homebrew > imageio-ffmpeg)
2. Video probing (ffprobe JSON primary, OpenCV VideoCapture fallback)
3. Adobe Stock Video technical validation:
   - Duration: 5.0s - 60.0s
   - Resolution: exact 1920x1080, 3840x2160, 1080x1920, or 2160x3840 (rejects raw 720p)
   - FPS: 24 (23.976), 25, 30 (29.97), or 60 (59.94) — bans 48 fps (auto-conforms or rejects)
   - Audio: Zero audio tracks (-an)
   - Codec: H.264 MP4 (libx264, pix_fmt=yuv420p, crf=18, +faststart) or ProRes MOV
   - File size <= 3.9 GB, filename <= 30 chars
4. Keyframe extraction at Start / 5.0s Adobe Thumbnail / End + labeled 3-frame filmstrip
5. Atomic FFmpeg clean & normalize encode
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import PipelineConfig
from .dedup import compute_phash
from .validator import compute_scientific_iqa

# Broadcast & Adobe Stock valid frame-rate table (canonical integer -> accepted float rates)
_STANDARD_FPS_VARIANTS: Dict[int, Tuple[float, ...]] = {
    24: (23.976, 24.0),
    25: (25.0,),
    30: (29.97, 30.0),
    50: (50.0,),
    60: (59.94, 60.0),
}


def _parse_rate(rate_str: str) -> float:
    """Parse ffprobe rational frame rate strings like '24000/1001' or '30/1'."""
    if not rate_str:
        return 0.0
    s = str(rate_str).strip()
    if "/" in s:
        parts = s.split("/", 1)
        try:
            num = float(parts[0])
            den = float(parts[1])
            return (num / den) if den > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def is_standard_fps(fps: float, allowed_fps: Optional[List[float]] = None, tolerance: float = 0.15) -> bool:
    """Return True if fps matches Adobe Stock's standard 24/25/30/50/60 (including 23.976/29.97/59.94)."""
    if fps <= 0:
        return False
    allowed = allowed_fps or [24.0, 25.0, 30.0, 50.0, 60.0]
    accepted: List[float] = []
    for base in allowed:
        b_int = int(round(base))
        if b_int in _STANDARD_FPS_VARIANTS:
            accepted.extend(_STANDARD_FPS_VARIANTS[b_int])
        else:
            accepted.append(float(base))
    return any(abs(fps - target) <= tolerance for target in accepted)


def nearest_standard_fps(fps: float, allowed_fps: Optional[List[float]] = None) -> int:
    """Conform a non-standard frame rate (e.g. 48 fps) down to the highest allowed FPS <= fps (30 fps) to avoid duplicate-frame stutter."""
    allowed = sorted(int(round(x)) for x in (allowed_fps or [24.0, 25.0, 30.0, 50.0, 60.0]))
    if not allowed:
        allowed = [24, 25, 30, 50, 60]
    if fps <= 0:
        return 30
    le = [target for target in allowed if target <= fps + 0.15]
    if le:
        return max(le)
    return min(allowed, key=lambda target: (abs(target - fps), abs(target - 30)))


def _resolution_label(width: int, height: int) -> str:
    if (width, height) in ((4096, 2160), (4096, 2304), (2160, 4096), (2304, 4096)):
        return "4K DCI"
    if (width, height) in ((3840, 2160), (2160, 3840)):
        return "4K UHD"
    if (width, height) == (2048, 1080):
        return "2K DCI"
    if (width, height) in ((1920, 1080), (1080, 1920)):
        return "1080p HD"
    if (width, height) in ((1280, 720), (720, 1280)):
        return "720p"
    return f"{width}x{height}"


def _orientation(width: int, height: int) -> str:
    if width > height:
        return "horizontal"
    if height > width:
        return "vertical"
    return "square"


class VideoProcessor:
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.ffmpeg_bin = self.find_ffmpeg(config)
        self.ffprobe_bin = self.find_ffprobe(config, ffmpeg_bin=self.ffmpeg_bin)

    @staticmethod
    def find_ffmpeg(config: Optional[PipelineConfig] = None) -> Optional[Path]:
        if config and config.ffmpeg_bin:
            p = Path(config.ffmpeg_bin)
            if p.is_file():
                return p

        which_hit = shutil.which("ffmpeg")
        if which_hit:
            return Path(which_hit)

        for candidate in (
            Path("/opt/homebrew/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/usr/bin/ffmpeg"),
        ):
            if candidate.is_file():
                return candidate

        try:
            import imageio_ffmpeg  # type: ignore
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).is_file():
                return Path(exe)
        except Exception:
            pass
        return None

    @staticmethod
    def find_ffprobe(
        config: Optional[PipelineConfig] = None,
        ffmpeg_bin: Optional[Path] = None,
    ) -> Optional[Path]:
        if config and config.ffprobe_bin:
            p = Path(config.ffprobe_bin)
            if p.is_file():
                return p

        which_hit = shutil.which("ffprobe")
        if which_hit:
            return Path(which_hit)

        if ffmpeg_bin:
            sibling = ffmpeg_bin.with_name("ffprobe" + ffmpeg_bin.suffix)
            if sibling.is_file():
                return sibling

        for candidate in (
            Path("/opt/homebrew/bin/ffprobe"),
            Path("/usr/local/bin/ffprobe"),
            Path("/usr/bin/ffprobe"),
        ):
            if candidate.is_file():
                return candidate
        return None

    def verify_ffmpeg(self) -> bool:
        return self.ffmpeg_bin is not None and self.ffmpeg_bin.is_file()

    def verify_ffprobe(self) -> bool:
        return self.ffprobe_bin is not None and self.ffprobe_bin.is_file()

    @staticmethod
    def get_installation_instructions() -> str:
        if sys.platform == "darwin":
            return "FFmpeg not found. Install via Homebrew: brew install ffmpeg"
        if sys.platform == "win32":
            return "FFmpeg not found. Install via winget: winget install Gyan.FFmpeg"
        return "FFmpeg not found. Install via package manager: sudo apt install ffmpeg"

    def target_output_extension(self) -> str:
        """Return '.mov' for Apple ProRes HQ export profile or '.mp4' for H.264 profiles."""
        if str(getattr(self.config, "video_export_profile", "prores_hq")).lower() == "prores_hq":
            return ".mov"
        return ".mp4"

    def resolve_target_bitrate_mbps(self, probe: Optional[Dict[str, Any]] = None) -> int:
        """Return Adobe Stock target bitrate: 45 Mbps for 4K/UHD, 20 Mbps for 1080p/2K."""
        w = int((probe or {}).get("width") or 0)
        h = int((probe or {}).get("height") or 0)
        if max(w, h) >= 3840:
            return int(getattr(self.config, "video_target_bitrate_4k_mbps", 45))
        return int(getattr(self.config, "video_target_bitrate_hd_mbps", 20))

    @staticmethod
    def _estimate_bitrate_mbps(size_bytes: int, duration_sec: float) -> float:
        if size_bytes <= 0 or duration_sec <= 0:
            return 0.0
        return round((size_bytes * 8.0) / (duration_sec * 1_000_000.0), 2)

    def probe_video(self, video_path: Path) -> Dict[str, Any]:
        """Inspect video stream metadata via ffprobe (primary), ffmpeg -i, or OpenCV VideoCapture."""
        if not video_path.exists() or not video_path.is_file():
            return {"readable": False, "error": f"File not found: {video_path}"}

        size_bytes = video_path.stat().st_size
        file_size_mb = round(size_bytes / (1024 * 1024), 2)

        if self.verify_ffprobe():
            try:
                proc = subprocess.run(
                    [
                        str(self.ffprobe_bin),
                        "-v", "quiet",
                        "-print_format", "json",
                        "-show_format",
                        "-show_streams",
                        str(video_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    info = json.loads(proc.stdout)
                    streams = info.get("streams", [])
                    fmt = info.get("format", {})
                    v_streams = [s for s in streams if s.get("codec_type") == "video"]
                    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
                    if not v_streams:
                        return {"readable": False, "error": "No video stream found in file."}
                    vs = v_streams[0]
                    w = int(vs.get("width") or 0)
                    h = int(vs.get("height") or 0)
                    fps = _parse_rate(vs.get("avg_frame_rate")) or _parse_rate(vs.get("r_frame_rate"))
                    dur_raw = vs.get("duration") or fmt.get("duration") or 0.0
                    duration_sec = round(float(dur_raw), 2)
                    raw_br = vs.get("bit_rate") or fmt.get("bit_rate")
                    bitrate_mbps = (
                        round(float(raw_br) / 1_000_000.0, 2)
                        if raw_br
                        else self._estimate_bitrate_mbps(size_bytes, duration_sec)
                    )
                    return {
                        "readable": w > 0 and h > 0 and duration_sec > 0,
                        "probe_backend": "ffprobe",
                        "width": w,
                        "height": h,
                        "resolution": f"{w}x{h}",
                        "resolution_label": _resolution_label(w, h),
                        "orientation": _orientation(w, h),
                        "fps": round(fps, 3),
                        "duration_sec": duration_sec,
                        "bitrate_mbps": bitrate_mbps,
                        "video_codec": str(vs.get("codec_name", "")).lower(),
                        "pix_fmt": str(vs.get("pix_fmt", "")).lower(),
                        "audio_streams": len(a_streams),
                        "has_audio": len(a_streams) > 0,
                        "file_size_mb": file_size_mb,
                    }
            except Exception:
                pass

        if self.verify_ffmpeg():
            ffmpeg_probe = self._probe_with_ffmpeg(
                video_path, file_size_mb=file_size_mb, size_bytes=size_bytes
            )
            if ffmpeg_probe is not None:
                return ffmpeg_probe

        # Fallback to OpenCV VideoCapture when ffprobe & ffmpeg probing are unavailable
        cap = cv2.VideoCapture(str(video_path))
        try:
            if not cap.isOpened():
                return {"readable": False, "error": "Could not open video file."}
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            duration_sec = round(frame_count / fps, 2) if (fps > 0 and frame_count > 0) else 0.0
            if w <= 0 or h <= 0 or duration_sec <= 0:
                return {"readable": False, "error": "Invalid video dimensions or zero duration."}
            return {
                "readable": True,
                "probe_backend": "opencv",
                "width": w,
                "height": h,
                "resolution": f"{w}x{h}",
                "resolution_label": _resolution_label(w, h),
                "orientation": _orientation(w, h),
                "fps": round(fps, 3),
                "duration_sec": duration_sec,
                "bitrate_mbps": self._estimate_bitrate_mbps(size_bytes, duration_sec),
                "video_codec": video_path.suffix.lstrip(".").lower(),
                "pix_fmt": None,
                "audio_streams": None,
                "has_audio": None,
                "file_size_mb": file_size_mb,
            }
        finally:
            cap.release()

    def _probe_with_ffmpeg(
        self,
        video_path: Path,
        file_size_mb: float,
        size_bytes: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """Parse stream metadata from `ffmpeg -hide_banner -i` when ffprobe is unavailable."""
        try:
            proc = subprocess.run(
                [str(self.ffmpeg_bin), "-hide_banner", "-i", str(video_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            stderr = proc.stderr or ""
            dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
            if not dur_match:
                return None
            hh, mm, ss = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
            duration_sec = round((hh * 3600) + (mm * 60) + ss, 2)

            v_match = re.search(r"Stream\s+#[^\n]*?\bVideo:\s*([^\n]+)", stderr)
            if not v_match:
                return None
            v_desc = v_match.group(1)

            # Split comma-separated tokens outside parentheses
            tokens = [t.strip() for t in re.split(r",\s*(?![^()]*\))", v_desc) if t.strip()]
            video_codec = tokens[0].split()[0].lower() if tokens else ""
            pix_fmt = ""
            if len(tokens) > 1:
                pix_cand = tokens[1].split("(")[0].strip().split()[0].lower()
                if re.match(r"^[a-z0-9_]+$", pix_cand):
                    pix_fmt = pix_cand

            dim_match = re.search(r"\b(\d{3,5})x(\d{3,5})\b", v_desc)
            if not dim_match:
                return None
            w, h = int(dim_match.group(1)), int(dim_match.group(2))

            fps_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:fps|tbr)\b", v_desc)
            fps = float(fps_match.group(1)) if fps_match else 0.0
            if w <= 0 or h <= 0 or duration_sec <= 0:
                return None

            br_match = re.search(r"(\d+)\s*kb/s\b", v_desc)
            if br_match:
                bitrate_mbps = round(float(br_match.group(1)) / 1000.0, 2)
            else:
                dur_br = re.search(r"bitrate:\s*(\d+)\s*kb/s", stderr)
                bitrate_mbps = (
                    round(float(dur_br.group(1)) / 1000.0, 2)
                    if dur_br
                    else self._estimate_bitrate_mbps(size_bytes, duration_sec)
                )

            audio_streams = len(re.findall(r"Stream\s+#[^\n]*?\bAudio:", stderr))
            return {
                "readable": True,
                "probe_backend": "ffmpeg",
                "width": w,
                "height": h,
                "resolution": f"{w}x{h}",
                "resolution_label": _resolution_label(w, h),
                "orientation": _orientation(w, h),
                "fps": round(fps, 3),
                "duration_sec": duration_sec,
                "bitrate_mbps": bitrate_mbps,
                "video_codec": video_codec,
                "pix_fmt": pix_fmt,
                "audio_streams": audio_streams,
                "has_audio": audio_streams > 0,
                "file_size_mb": file_size_mb,
            }
        except Exception:
            return None

    def validate_raw_video(self, probe: Dict[str, Any]) -> Dict[str, Any]:
        """Validate a raw downloaded Flow/Veo clip before keyframe extraction & cleaning."""
        errors: List[str] = []
        warnings: List[str] = []
        needs_fps_conform = False
        target_fps: Optional[int] = None

        if not probe.get("readable"):
            return {
                "passed": False,
                "errors": [probe.get("error", "Unreadable video file.")],
                "warnings": [],
                "needs_fps_conform": False,
                "target_fps": None,
            }

        dur = float(probe.get("duration_sec") or 0.0)
        if dur < self.config.video_min_duration_sec:
            errors.append(
                f"Duration {dur:.2f}s is below Adobe Stock minimum ({self.config.video_min_duration_sec:.1f}s)."
            )
        elif dur > self.config.video_max_duration_sec:
            errors.append(
                f"Duration {dur:.2f}s exceeds Adobe Stock maximum ({self.config.video_max_duration_sec:.1f}s)."
            )

        w = int(probe.get("width") or 0)
        h = int(probe.get("height") or 0)
        res = f"{w}x{h}"
        allowed_res = set(self.config.video_allowed_resolutions or [])
        if res not in allowed_res:
            if min(w, h) < self.config.video_min_height_px:
                errors.append(
                    f"Resolution {res} is below 1080p minimum. Upscale to 1080p/4K in Google Flow first."
                )
            else:
                errors.append(
                    f"Non-standard resolution {res}. Adobe Stock requires {', '.join(sorted(allowed_res))}."
                )

        fps = float(probe.get("fps") or 0.0)
        if not is_standard_fps(fps, self.config.video_allowed_fps):
            snapped = nearest_standard_fps(fps, self.config.video_allowed_fps)
            if self.config.video_conform_nonstandard_fps:
                needs_fps_conform = True
                target_fps = snapped
                warnings.append(
                    f"Non-standard FPS ({fps:.2f}) will be conformed to {snapped} fps."
                )
            else:
                errors.append(
                    f"FPS {fps:.2f} is not in Adobe Stock allowed rates ({self.config.video_allowed_fps})."
                )

        if probe.get("has_audio") is True:
            warnings.append("Native audio stream detected — will be stripped cleanly with FFmpeg -an.")

        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "needs_fps_conform": needs_fps_conform,
            "target_fps": target_fps,
        }

    def validate_output_video(
        self,
        video_path: Path,
        probe: Dict[str, Any],
        thumb_iqa: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Final Adobe Stock technical compliance audit on cleaned output .mp4/.mov."""
        errors: List[str] = []
        warnings: List[str] = []

        if not probe.get("readable"):
            return {
                "is_valid": False,
                "errors": [probe.get("error", "Output video is unreadable.")],
                "warnings": [],
                "stats": probe,
            }

        dur = float(probe.get("duration_sec") or 0.0)
        if dur < self.config.video_min_duration_sec or dur > self.config.video_max_duration_sec:
            errors.append(
                f"Output duration {dur:.2f}s outside {self.config.video_min_duration_sec:.1f}-{self.config.video_max_duration_sec:.1f}s."
            )

        res = str(probe.get("resolution") or "")
        allowed_res = set(self.config.video_allowed_resolutions or [])
        if res not in allowed_res:
            errors.append(f"Output resolution {res} is not Adobe Stock standard.")

        fps = float(probe.get("fps") or 0.0)
        if not is_standard_fps(fps, self.config.video_allowed_fps):
            errors.append(f"Output FPS {fps:.2f} is non-standard (must be 24/25/30/50/60).")

        if self.config.video_strip_audio and probe.get("has_audio") is True:
            errors.append("Audio stream still present in output video (Adobe Stock requires silent video).")

        size_mb = float(probe.get("file_size_mb") or 0.0)
        if size_mb > self.config.video_max_file_size_mb:
            errors.append(f"File size {size_mb:.2f} MB exceeds {self.config.video_max_file_size_mb:.0f} MB limit.")

        if len(video_path.name) > self.config.max_filename_chars:
            errors.append(
                f"Filename '{video_path.name}' ({len(video_path.name)} chars) exceeds {self.config.max_filename_chars} chars."
            )

        codec = str(probe.get("video_codec") or "").lower()
        pix_fmt = str(probe.get("pix_fmt") or "").lower()
        if probe.get("probe_backend") in ("ffprobe", "ffmpeg"):
            if codec not in ("h264", "prores"):
                errors.append(f"Codec '{codec}' unsupported; use H.264 MP4 or ProRes MOV.")
            if codec == "h264" and pix_fmt and pix_fmt != self.config.video_pixel_format:
                warnings.append(f"Pixel format is '{pix_fmt}' (expected '{self.config.video_pixel_format}').")

        bitrate_mbps = probe.get("bitrate_mbps")
        if bitrate_mbps is not None and float(bitrate_mbps) > 0:
            w = int(probe.get("width") or 0)
            h = int(probe.get("height") or 0)
            min_br = (
                float(getattr(self.config, "video_min_bitrate_4k_mbps", 30.0))
                if max(w, h) >= 3840
                else float(getattr(self.config, "video_min_bitrate_hd_mbps", 14.0))
            )
            if float(bitrate_mbps) < min_br:
                warnings.append(
                    f"Low bitrate ({float(bitrate_mbps):.1f} Mbps < {min_br:.0f} Mbps recommended) — risk of compression/low-size rejection."
                )

        stats = dict(probe)
        if thumb_iqa:
            blur_val = thumb_iqa.get("blur_effect")
            noise_val = thumb_iqa.get("noise_sigma")
            stats["blur_effect"] = blur_val
            stats["noise_sigma"] = noise_val
            if blur_val is not None and blur_val > self.config.max_blur_effect:
                warnings.append(
                    f"5s thumbnail frame is soft (blur_effect={blur_val} > {self.config.max_blur_effect})."
                )
            if noise_val is not None and noise_val > self.config.max_noise_sigma:
                warnings.append(
                    f"5s thumbnail frame has elevated noise (sigma={noise_val} > {self.config.max_noise_sigma})."
                )

        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "stats": stats,
        }

    def _extract_single_frame(self, video_path: Path, timestamp_sec: float, dst_jpg: Path) -> bool:
        dst_jpg.parent.mkdir(parents=True, exist_ok=True)
        if self.verify_ffmpeg():
            try:
                proc = subprocess.run(
                    [
                        str(self.ffmpeg_bin),
                        "-y",
                        "-ss", f"{max(0.0, timestamp_sec):.3f}",
                        "-i", str(video_path),
                        "-frames:v", "1",
                        "-q:v", "2",
                        str(dst_jpg),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode == 0 and dst_jpg.exists() and dst_jpg.stat().st_size > 0:
                    return True
            except Exception:
                pass

        # Fallback to OpenCV VideoCapture seek
        cap = cv2.VideoCapture(str(video_path))
        try:
            if not cap.isOpened():
                return False
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            target_idx = int(round(max(0.0, timestamp_sec) * fps))
            if total_frames > 0:
                target_idx = min(target_idx, total_frames - 1)
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if not ok or frame is None:
                return False
            return bool(cv2.imwrite(str(dst_jpg), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92]))
        finally:
            cap.release()

    def extract_key_frames(
        self,
        video_path: Path,
        out_dir: Path,
        duration_sec: Optional[float] = None,
        check_sec: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Extract Start, Adobe 5th-Second Thumbnail, and End frames + build a labeled
        3-frame horizontal JPEG filmstrip for single-call Vision QC & QA contact sheet.
        """
        out_dir.mkdir(parents=True, exist_ok=True)
        if duration_sec is None:
            probe = self.probe_video(video_path)
            duration_sec = float(probe.get("duration_sec") or 8.0)

        target_check = self.config.video_thumbnail_check_sec if check_sec is None else check_sec
        t_start = round(min(1.0, max(0.0, duration_sec * 0.15)), 2)
        t_thumb = round(min(target_check, max(0.0, duration_sec - 0.1)), 2)
        t_end = round(max(0.0, duration_sec - 1.0), 2)

        start_path = out_dir / "frame_start.jpg"
        thumb_5s_path = out_dir / "frame_thumb_5s.jpg"
        end_path = out_dir / "frame_end.jpg"
        filmstrip_path = out_dir / "filmstrip_3frames.jpg"

        ok_s = self._extract_single_frame(video_path, t_start, start_path)
        ok_m = self._extract_single_frame(video_path, t_thumb, thumb_5s_path)
        ok_e = self._extract_single_frame(video_path, t_end, end_path)

        if not (ok_s and ok_m and ok_e):
            return {"ok": False, "error": "Failed to extract key frames from video."}

        # Build labeled 3-frame horizontal filmstrip for Vision QC
        labels = [
            f"START ({t_start:.1f}s)",
            f"ADOBE 5s THUMB ({t_thumb:.1f}s)",
            f"END ({t_end:.1f}s)",
        ]
        paths = [start_path, thumb_5s_path, end_path]
        panels: List[Image.Image] = []
        panel_w = 512
        panel_h = 288
        for p in paths:
            with Image.open(p) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((panel_w, panel_h), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (panel_w, panel_h), (18, 18, 18))
                px = (panel_w - rgb.width) // 2
                py = (panel_h - rgb.height) // 2
                canvas.paste(rgb, (px, py))
                panels.append(canvas)

        pad = 10
        header_h = 28
        strip_w = pad + len(panels) * (panel_w + pad)
        strip_h = header_h + panel_h + pad
        strip = Image.new("RGB", (strip_w, strip_h), (20, 20, 22))
        draw = ImageDraw.Draw(strip)
        font = ImageFont.load_default()
        for idx, (panel, lbl) in enumerate(zip(panels, labels)):
            x0 = pad + idx * (panel_w + pad)
            strip.paste(panel, (x0, header_h))
            border = (240, 185, 60) if idx == 1 else (90, 95, 105)
            draw.rectangle([x0 - 1, header_h - 1, x0 + panel_w, header_h + panel_h], outline=border, width=2)
            draw.text((x0 + 6, 8), lbl, fill=(245, 220, 120) if idx == 1 else (220, 220, 220), font=font)

        strip.save(filmstrip_path, format="JPEG", quality=90, optimize=True)

        # Scientific IQA & pHash on the exact 5.0s thumbnail frame
        thumb_bgr = cv2.imread(str(thumb_5s_path))
        thumb_iqa: Dict[str, Optional[float]] = {"blur_effect": None, "noise_sigma": None}
        if thumb_bgr is not None and thumb_bgr.size > 0:
            thumb_rgb = cv2.cvtColor(thumb_bgr, cv2.COLOR_BGR2RGB)
            thumb_gray = cv2.cvtColor(thumb_bgr, cv2.COLOR_BGR2GRAY)
            thumb_iqa = compute_scientific_iqa(thumb_rgb, thumb_gray)

        thumb_phash = compute_phash(thumb_5s_path)

        return {
            "ok": True,
            "timestamps": {"start": t_start, "thumb_5s": t_thumb, "end": t_end},
            "start_path": start_path,
            "thumb_5s_path": thumb_5s_path,
            "end_path": end_path,
            "filmstrip_path": filmstrip_path,
            "thumb_iqa": thumb_iqa,
            "thumb_phash": thumb_phash,
        }

    def motion_consistency(
        self,
        video_path: Path,
        duration_sec: Optional[float] = None,
        samples: int = 12,
        max_spike_ratio: float = 4.0,
        min_spike_level: float = 18.0,
    ) -> Dict[str, Any]:
        """
        Cheap temporal QC (no model): sample `samples` frames evenly, measure mean absolute change
        between consecutive 160 px grey frames. A single jump far above the clip's typical change
        means a morph pop, flicker, jump cut or melting object mid-clip, which the 3-frame
        filmstrip Vision QC cannot see. Returns {"checked", "suspicious", "spike_ratio", "spike_at_sec"}.
        """
        res: Dict[str, Any] = {"checked": False, "suspicious": False, "spike_ratio": 0.0, "spike_at_sec": None}
        if not self.ffmpeg_bin or not duration_sec or duration_sec <= 0:
            return res
        w, h = 160, 90
        fps = max(0.5, samples / float(duration_sec))
        cmd = [
            str(self.ffmpeg_bin), "-v", "error", "-i", str(video_path),
            "-vf", f"fps={fps:.4f},scale={w}:{h},format=gray",
            "-f", "rawvideo", "-",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=120)
        except Exception:
            return res
        data = proc.stdout or b""
        n = len(data) // (w * h)
        if proc.returncode != 0 or n < 4:
            return res

        frames = np.frombuffer(data[: n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)
        diffs = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
        typical = float(np.median(diffs))
        peak_idx = int(np.argmax(diffs))
        peak = float(diffs[peak_idx])
        ratio = peak / max(typical, 1.0)
        res.update({
            "checked": True,
            "spike_ratio": round(ratio, 2),
            "spike_level": round(peak, 1),
            "spike_at_sec": round((peak_idx + 1) / fps, 2),
            "suspicious": bool(ratio >= max_spike_ratio and peak >= min_spike_level),
        })
        return res

    def can_stream_copy(self, probe: Dict[str, Any], target_fps: Optional[int] = None) -> bool:
        """True when the raw clip already meets Adobe specs as H.264 yuv420p (no re-encode needed)."""
        if target_fps:
            return False
        codec = str(probe.get("video_codec") or "").lower()
        pix = str(probe.get("pix_fmt") or "").lower()
        if codec != "h264" or pix != "yuv420p":
            return False
        w, h = int(probe.get("width") or 0), int(probe.get("height") or 0)
        allowed = {str(r).lower() for r in getattr(self.config, "video_allowed_resolutions", [])}
        if allowed and f"{w}x{h}" not in allowed:
            return False
        if not is_standard_fps(float(probe.get("fps") or 0.0), getattr(self.config, "video_allowed_fps", None)):
            return False
        br = float(probe.get("bitrate_mbps") or 0.0)
        min_br = (
            float(getattr(self.config, "video_min_bitrate_4k_mbps", 30.0))
            if max(w, h) >= 3840
            else float(getattr(self.config, "video_min_bitrate_hd_mbps", 14.0))
        )
        return br >= min_br

    def build_clean_command(
        self,
        src_path: Path,
        tmp_dst_path: Path,
        target_fps: Optional[int] = None,
        probe: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """
        Build the deterministic FFmpeg clean command:
          - prores_hq (default): -an, Apple ProRes 422 HQ yuv422p10le bt709 (.mov), +faststart
          - h264_adobe: -an, H.264 High yuv420p bt709 CBR 20M (HD) / 45M (4K), short GOP, +faststart
          - h264_crf: -an, H.264 yuv420p bt709 CRF mode
        """
        if not self.ffmpeg_bin:
            raise RuntimeError(self.get_installation_instructions())
        cmd = [
            str(self.ffmpeg_bin),
            "-y",
            "-i", str(src_path),
            "-map", "0:v:0",
        ]
        if self.config.video_strip_audio:
            cmd.append("-an")

        profile = str(getattr(self.config, "video_export_profile", "prores_hq")).lower()
        if profile == "prores_hq":
            cmd.extend([
                "-c:v", "prores_ks",
                "-profile:v", "3",
                "-vendor", "apl0",
                "-pix_fmt", "yuv422p10le",
                "-colorspace", "bt709",
                "-color_primaries", "bt709",
                "-color_trc", "bt709",
                "-movflags", "+faststart",
                "-map_metadata", "-1",
            ])
        elif profile == "h264_crf":
            cmd.extend([
                "-c:v", self.config.video_codec,
                "-pix_fmt", self.config.video_pixel_format,
                "-colorspace", "bt709",
                "-color_primaries", "bt709",
                "-color_trc", "bt709",
                "-crf", str(self.config.video_crf),
                "-preset", self.config.video_preset,
                "-movflags", "+faststart",
                "-map_metadata", "-1",
            ])
        else:
            mbps = self.resolve_target_bitrate_mbps(probe)
            br = f"{mbps}M"
            buf = f"{mbps * 2}M"
            gop = int(getattr(self.config, "video_gop_size", 24))
            cmd.extend([
                "-c:v", self.config.video_codec,
                "-profile:v", "high",
                "-pix_fmt", self.config.video_pixel_format,
                "-colorspace", "bt709",
                "-color_primaries", "bt709",
                "-color_trc", "bt709",
                "-g", str(gop),
                "-b:v", br,
                "-minrate", br,
                "-maxrate", br,
                "-bufsize", buf,
                "-x264-params", "nal-hrd=cbr",
                "-preset", self.config.video_preset,
                "-movflags", "+faststart",
                "-map_metadata", "-1",
            ])

        if target_fps:
            cmd.extend(["-r", str(int(target_fps))])
        cmd.append(str(tmp_dst_path))
        return cmd

    def clean_video_for_adobe(
        self,
        src_path: Path,
        dst_path: Path,
        probe: Optional[Dict[str, Any]] = None,
        target_fps: Optional[int] = None,
        log_callback=None,
    ) -> Tuple[bool, str]:
        """
        Strip audio (-an), encode with Adobe Stock bitrate/profile, and atomically write dst_path.
        Returns (success, message).
        """
        if not self.verify_ffmpeg():
            return False, self.get_installation_instructions()

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dst_path.with_name(f".{dst_path.stem}.tmp{dst_path.suffix}")
        remux = bool(
            getattr(self.config, "video_remux_if_compliant", False)
            and probe
            and self.can_stream_copy(probe, target_fps=target_fps)
        )
        if remux:
            # Lossless: already-compliant H.264 is only stripped of audio/metadata (no generation loss)
            cmd = [
                str(self.ffmpeg_bin), "-y", "-i", str(src_path), "-map", "0:v:0", "-an",
                "-c:v", "copy", "-map_metadata", "-1", "-movflags", "+faststart", str(tmp_path),
            ]
        else:
            cmd = self.build_clean_command(src_path, tmp_path, target_fps=target_fps, probe=probe)

        if log_callback and remux:
            log_callback("  🎬 FFmpeg lossless remux (-an, -c:v copy): source already Adobe-compliant H.264")
        elif log_callback:
            fps_note = f" + conform {target_fps}fps" if target_fps else ""
            profile = str(getattr(self.config, "video_export_profile", "prores_hq")).lower()
            if profile == "prores_hq":
                enc_note = "ProRes 422 HQ yuv422p10le bt709"
            elif profile == "h264_crf":
                enc_note = f"{self.config.video_codec} {self.config.video_pixel_format} crf={self.config.video_crf} bt709"
            else:
                mbps = self.resolve_target_bitrate_mbps(probe)
                enc_note = f"{self.config.video_codec} {self.config.video_pixel_format} {mbps}Mbps CBR bt709"
            log_callback(f"  🎬 FFmpeg cleaning (-an, {enc_note}{fps_note})...")

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size == 0:
                err_tail = (proc.stderr or "").strip().splitlines()[-3:]
                return False, f"FFmpeg encode failed: {' | '.join(err_tail) or f'exit {proc.returncode}'}"
            tmp_path.replace(dst_path)
            return True, "ok"
        except subprocess.TimeoutExpired:
            return False, "FFmpeg encode timed out (>600s)."
        except Exception as e:
            return False, f"FFmpeg error: {e}"
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass
