"""
Pipeline Coordinator for Microstock Generator Automation (Hybrid Free-Tier Workflow).
Step 4 Production Pipeline (Resilient & Stage-Resumable):
- [1/5] pHash Deduplication (Local)
- [2/5] Free-Tier Vision QC & Adobe Stock SEO Metadata (cached per asset in .pipeline_cache.json)
- [3/5] AI Super-Resolution (Upscayl 4x / skips already-upscaled files on retry)
- [4/5] High-Precision Post-Processing (Isolated Anti-Halo PNG vs Full-Scene sRGB JPEG)
- [5/5] Technical Validation + IPTC/XMP ExifTool Embed + Incremental Adobe Stock CSV + Manifest + Reconciliation
"""

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import numpy as np
from PIL import Image, ImageOps

try:
    import fcntl
except ImportError:
    fcntl = None

from .design_assets import is_fx_folder
from .global_events import find_event_for_folder
from .local_metadata import LocalMetadataEngine
from .compliance import sanitize_filename
from .adobe_stock_rules import (
    adobe_content_type,
    audit_metadata,
    upscale_risk,
    upscaled_output_target_mp,
    video_upscale_risk,
)
from .config import PipelineConfig, load_config
from .dedup import (
    PortfolioIndex,
    compute_phash,
    filter_near_duplicates,
    hamming_distance,
    validate_raw_image_readable,
)
from .logger import RunLogger
from .manifest import ManifestManager, calculate_file_hash
from .metadata import MetadataEngine
from .metadata_hygiene import content_filename_stem, is_junk_title, repair_metadata
from .postprocess import PostProcessor, apply_unsharp_mask_file
from .prompt_matcher import load_recent_prompt_entries, match_prompt_filename_stem
from .qa_auditor import VisionQAAuditor
from .qa_preview import generate_qa_contact_sheet, generate_video_qa_contact_sheet
from .quantitative_qc import compute_laplacian_sharpness, run_quantitative_qc
from .sales import KEYWORD_PERFORMANCE_FILENAME, load_json, prioritize_keywords
from .semantic_audit import SemanticAuditor
from .upscaler import UpscaylEngine
from .text_detector import detect_text
from .validator import TechnicalValidator
from .video_processor import VideoProcessor
from .visual_cluster import cluster_and_limit_variations
from .watermark_detector import detect_corner_watermark, detect_watermark_any

Image.MAX_IMAGE_PIXELS = 250_000_000
IMAGE_INPUT_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
IMAGE_RESULT_EXTS = (".png", ".jpg", ".jpeg")
VIDEO_RESULT_EXTS = (".mp4", ".mov")
RESULT_EXTS = IMAGE_RESULT_EXTS + VIDEO_RESULT_EXTS
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}


def _safe_quarantine(src: Path, dest_dir: Path) -> bool:
    """Safely move a rejected file into dest_dir, avoiding shutil.Error if target exists."""
    try:
        if not src.exists():
            return False
        dest_dir.mkdir(parents=True, exist_ok=True)
        dst = dest_dir / src.name
        if dst.exists():
            dst.unlink(missing_ok=True)
        shutil.move(str(src), str(dst))
        return True
    except (FileNotFoundError, OSError):
        return False


class _BatchLock:
    """Non-blocking atomic POSIX flock guard preventing concurrent runs on the same batch."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self._fd: Optional[int] = None
        self.acquired: bool = False

    def __enter__(self) -> "_BatchLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        if fcntl is None:
            self.acquired = True
            return self
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.ftruncate(fd, 0)
            os.write(fd, str(os.getpid()).encode("ascii"))
            self._fd = fd
            self.acquired = True
        except BlockingIOError:
            os.close(fd)
            self.acquired = False
        except Exception:
            os.close(fd)
            self.acquired = True
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._fd is not None:
            try:
                if fcntl is not None:
                    fcntl.flock(self._fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                os.close(self._fd)
            except Exception:
                pass
            try:
                self.lock_path.unlink(missing_ok=True)
            except Exception:
                pass
            self._fd = None


def classify_asset_type(image_path: Path) -> str:
    """
    Inspect the outer 2% border ring of an image to determine whether it is:
    - 'isolated': Subject on a clean near-white studio background -> Transparent PNG
    - 'scene': Full-scene / dark / textured / environmental background -> sRGB JPEG
    """
    try:
        with Image.open(image_path) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            rgb = img.convert("RGB")
            rgb.thumbnail((256, 256))
            arr = np.array(rgb)
            h, w, _ = arr.shape
            pad_y = max(2, int(h * 0.02))
            pad_x = max(2, int(w * 0.02))

            top = arr[:pad_y, :, :].reshape(-1, 3)
            bottom = arr[h - pad_y:, :, :].reshape(-1, 3)
            left = arr[:, :pad_x, :].reshape(-1, 3)
            right = arr[:, w - pad_x:, :].reshape(-1, 3)

            border = np.vstack([top, bottom, left, right])
            near_white = np.all(border >= 232, axis=1)
            white_ratio = float(np.mean(near_white))
            return "isolated" if white_ratio >= 0.75 else "scene"
    except Exception:
        return "isolated"


def _prompt_text_of(entry: Any) -> str:
    """Step-1 prompt text (+ style/design format) of a matched prompt entry, for content type & review stats."""
    if not isinstance(entry, dict):
        return ""
    prompt = str(entry.get("prompt", "")).strip()
    style = str(entry.get("style", "")).strip()
    if style and style.lower() not in prompt.lower():
        prompt = f"{prompt.rstrip(' .')}. Style: {style}"
    return prompt


def _load_stage_cache(cache_path: Path) -> Dict[str, Any]:
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"meta_by_stem": {}}


def _save_stage_cache(cache_path: Path, data: Dict[str, Any]):
    temp_file = cache_path.with_suffix(".tmp")
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        temp_file.replace(cache_path)
    except Exception:
        if temp_file.exists():
            temp_file.unlink(missing_ok=True)


def _is_reusable_vision_cache(
    cached_entry: Optional[Dict[str, Any]],
    has_live_vision: bool,
) -> bool:
    """Reuse cached QC+SEO only if it wasn't an offline/local fallback when live Vision APIs are active."""
    if not cached_entry:
        return False
    # Never reuse a generic / file-derived title ("Generated Image <hash>") from an older run
    if is_junk_title(str(cached_entry.get("title", ""))):
        return False
    if has_live_vision:
        provider = str(cached_entry.get("provider", "")).strip().lower()
        if provider.startswith(("fallback_local", "offline_local_metadata")):
            return False
    return True


class PipelineCoordinator:
    def __init__(self, config: Optional[PipelineConfig] = None, run_logger: Optional[RunLogger] = None):
        self.config = config or load_config()
        self.run_logger = run_logger
        self.upscaler = UpscaylEngine(self.config)
        self.postprocessor = PostProcessor(self.config)
        self.validator = TechnicalValidator(self.config)
        self.qa_auditor = VisionQAAuditor(self.config)
        self.metadata_engine = MetadataEngine(self.config)
        self.video_processor = VideoProcessor(self.config)
        self.semantic_auditor = SemanticAuditor(
            model_name=self.config.semantic_model_name,
            pretrained=self.config.semantic_pretrained,
            enabled=self.config.semantic_audit_enabled,
        )

    def log(self, msg: str = ""):
        if self.run_logger is not None:
            self.run_logger.log(msg)
        else:
            print(msg, flush=True)

    def _load_prompt_entries_for_folder(self, folder: Path) -> List[Dict[str, Any]]:
        """Discover saved Step-1 prompt JSON entries relevant to this workspace without leaking across sandboxes."""
        search_dirs: List[Path] = [folder / "prompts", folder.parent / "prompts"]
        if self.config.base_dir is not None:
            try:
                base_res = self.config.base_dir.resolve()
                fld_res = folder.resolve()
                if fld_res == base_res or base_res in fld_res.parents:
                    if self.config.prompts_dir is not None:
                        search_dirs.append(self.config.prompts_dir)
                    search_dirs.append(self.config.base_dir / "prompts")
            except (PermissionError, OSError):
                pass
        return load_recent_prompt_entries(search_dirs)

    def _find_cached_meta_for_result(
        self,
        res_file: Path,
        stage_cache: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        meta_by_stem = stage_cache.get("meta_by_stem", {})
        ext = res_file.suffix.lower()
        for stem, entry in meta_by_stem.items():
            if entry.get("suggested_filename") == res_file.name:
                return entry
            if sanitize_filename(stem, ext=ext, max_len=self.config.max_filename_chars) == res_file.name:
                return entry
        return None

    def _reconcile_result_metadata_and_csv(
        self,
        folder: Path,
        result_folder: Path,
        manifest: ManifestManager,
        stage_cache: Dict[str, Any],
        prompt_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ensure every existing asset in result_folder has complete metadata, IPTC/XMP,
        manifest entry, and row in adobe_stock_metadata.csv — without re-upscaling or
        re-postprocessing. Also prunes stale CSV rows for files deleted by the user.
        """
        csv_path = result_folder / "adobe_stock_metadata.csv"
        if not result_folder.exists():
            return {"reconciled": 0, "csv_path": None}

        existing_result_files = sorted([
            f for f in result_folder.iterdir()
            if f.is_file() and f.suffix.lower() in RESULT_EXTS and not f.name.startswith(".")
        ])
        valid_filenames = {f.name for f in existing_result_files}
        existing_csv = MetadataEngine.load_csv_filenames(csv_path)
        stale_csv_rows = [fn for fn in existing_csv if fn not in valid_filenames]

        if not existing_result_files:
            if self.config.export_csv and csv_path.exists() and stale_csv_rows:
                MetadataEngine.export_adobe_csv([], csv_path, valid_filenames=set())
            return {"reconciled": 0, "csv_path": csv_path if csv_path.exists() else None}

        embed_enabled = self.config.embed_iptc_metadata
        rows_to_export: List[Dict[str, Any]] = []
        reconciled_count = 0

        for res_file in existing_result_files:
            if not res_file.exists():
                self.log(f"  ⏭️  Skipping missing result asset during recovery: {res_file.name}")
                continue

            is_video = res_file.suffix.lower() in VIDEO_RESULT_EXTS
            img_type = "video" if is_video else ("isolated" if res_file.suffix.lower() == ".png" else "scene")
            csv_row = existing_csv.get(res_file.name, {})
            man_rec = manifest.get_record_by_output_name(res_file.name)
            has_csv = bool(str(csv_row.get("Title", "")).strip() and str(csv_row.get("Keywords", "")).strip())
            has_man = bool(man_rec and man_rec.get("title") and man_rec.get("keywords"))
            # Generic / file-derived titles ("Generated Image <hash>") are rebuilt, never kept
            if has_csv and is_junk_title(str(csv_row.get("Title", ""))):
                has_csv = False
            if has_man and is_junk_title(str(man_rec.get("title", ""))):
                has_man = False

            if has_csv and has_man:
                continue

            try:
                title = ""
                keywords: List[str] = []
                category_id = 8
                orig_stem = res_file.stem
                raw_hash = ""

                if has_man and man_rec:
                    title = str(man_rec.get("title", "")).strip()
                    keywords = list(man_rec.get("keywords", []))
                    category_id = int(man_rec.get("category_id", 8))
                    orig_stem = str(man_rec.get("original_name", res_file.stem))
                    raw_hash = str(man_rec.get("raw_hash", ""))
                else:
                    cached = self._find_cached_meta_for_result(res_file, stage_cache)
                    if cached and cached.get("title") and cached.get("keywords") and not is_junk_title(str(cached["title"])):
                        title = str(cached["title"]).strip()
                        keywords = list(cached["keywords"])
                        category_id = int(cached.get("category_id", 8))
                        raw_hash = str(cached.get("raw_hash", ""))
                    elif is_video:
                        self.log(f"  🔧 Recovering offline metadata for existing video result: {res_file.name}...")
                        local_meta = self.metadata_engine.generate_metadata_for_image(
                            res_file,
                            prompt_hint=prompt_hint or folder.name,
                            asset_type="video",
                        )
                        title = str(local_meta.get("title", "")).strip()
                        keywords = list(local_meta.get("keywords", []))
                        category_id = int(local_meta.get("category_id", 8))
                    elif self.config.enable_vision_metadata:
                        self.log(f"  🔧 Recovering Vision SEO metadata for existing result: {res_file.name}...")
                        meta_res = self.qa_auditor.audit_and_generate_metadata(
                            res_file,
                            asset_type=img_type,
                            prompt_hint=prompt_hint or folder.name,
                            log_callback=self.log,
                        )
                        title = str(meta_res.get("title", "")).strip()
                        keywords = list(meta_res.get("keywords", []))
                        category_id = int(meta_res.get("category_id", 8))
                    else:
                        self.log(f"  🔧 Recovering offline metadata for existing result: {res_file.name}...")
                        local_meta = self.metadata_engine.generate_metadata_for_image(
                            res_file,
                            prompt_hint=prompt_hint or folder.name,
                            asset_type=img_type,
                        )
                        title = str(local_meta.get("title", "")).strip()
                        keywords = list(local_meta.get("keywords", []))
                        category_id = int(local_meta.get("category_id", 8))

                # Same Adobe gen-AI metadata rulebook as fresh assets (IP terms, tool words, 49 cap)
                if is_video:
                    _ct_r = "video"
                else:
                    _ct_r_asset = "overlay" if is_fx_folder(folder.name) else img_type
                    _ct_r = (
                        "photo"
                        if adobe_content_type(_ct_r_asset, f"{prompt_hint or ''} {title}") == "Photos"
                        else "illustration"
                    )
                title, keywords, _ = audit_metadata(
                    title, keywords, content_type=_ct_r, max_keywords=self.config.max_keywords
                )
                title, keywords, md_ok, _ = repair_metadata(
                    title, keywords, fallback_texts=[prompt_hint or "", folder.name],
                    asset_type=_ct_r if _ct_r == "video" else img_type,
                    max_title_chars=self.config.max_title_chars,
                )
                if not md_ok:
                    self.log(
                        f"  ❌ Generic metadata ('{title}') for existing result {res_file.name} — not exported to CSV; "
                        "re-run with Vision metadata or a matching Step-1 prompt."
                    )
                    continue

                if not res_file.exists():
                    self.log(f"  ⏭️  Skipping missing result asset during recovery: {res_file.name}")
                    continue

                if is_video:
                    v_probe = self.video_processor.probe_video(res_file)
                    if not v_probe.get("readable"):
                        continue
                    if not has_man:
                        f_hash = calculate_file_hash(res_file)
                        manifest.record_asset(
                            file_hash=f_hash,
                            original_name=orig_stem,
                            output_name=res_file.name,
                            asset_type="video",
                            dimensions=(v_probe.get("width", 0), v_probe.get("height", 0)),
                            megapixels=round((v_probe.get("width", 0) * v_probe.get("height", 0)) / 1_000_000, 2),
                            file_size_mb=v_probe.get("file_size_mb", 0.0),
                            prompt=prompt_hint or folder.name,
                            title=title,
                            keywords=keywords,
                            category_id=category_id,
                            raw_hash=raw_hash,
                            extra={
                                "duration_sec": v_probe.get("duration_sec"),
                                "fps": v_probe.get("fps"),
                                "video_codec": v_probe.get("video_codec"),
                                "has_audio": v_probe.get("has_audio"),
                                "orientation": v_probe.get("orientation"),
                            },
                        )
                else:
                    if embed_enabled and title and not has_man:
                        MetadataEngine.embed_metadata(
                            res_file, title=title, keywords=keywords, log_callback=self.log
                        )

                    val_res = self.validator.validate_asset(res_file, asset_type=img_type)
                    if val_res.get("missing"):
                        self.log(f"  ⏭️  Skipping missing result asset during recovery: {res_file.name}")
                        continue

                    if not has_man:
                        f_hash = calculate_file_hash(res_file)
                        manifest.record_asset(
                            file_hash=f_hash,
                            original_name=orig_stem,
                            output_name=res_file.name,
                            asset_type=img_type,
                            dimensions=(val_res["stats"].get("width", 0), val_res["stats"].get("height", 0)),
                            megapixels=val_res["stats"].get("megapixels", 0.0),
                            file_size_mb=val_res["stats"].get("file_size_mb", 0.0),
                            prompt=prompt_hint or folder.name,
                            title=title,
                            keywords=keywords,
                            category_id=category_id,
                            raw_hash=raw_hash,
                        )

                rows_to_export.append({
                    "filename": res_file.name,
                    "title": title,
                    "keywords": keywords,
                    "category_id": category_id,
                    "releases": "",
                })
                reconciled_count += 1
                self.log(f"  🔧 Reconciled metadata/CSV for existing result: {res_file.name} ✅")

            except FileNotFoundError:
                self.log(f"  ⏭️  Skipping missing result asset during recovery: {res_file.name}")
                continue

        # Recompute active valid filenames after any removals during recovery
        valid_filenames = {
            f.name for f in existing_result_files
            if f.exists()
        }

        if self.config.export_csv and (rows_to_export or stale_csv_rows or (valid_filenames and not csv_path.exists())):
            MetadataEngine.export_adobe_csv(rows_to_export, csv_path, valid_filenames=valid_filenames)
            self.log(f"\n📄 Adobe Stock Metadata CSV synced ({len(valid_filenames)} active asset(s)): {csv_path}")

        return {
            "reconciled": reconciled_count,
            "csv_path": csv_path if csv_path.exists() else None,
        }

    def process_batch_folder(
        self,
        folder: Path,
        asset_type: str = "auto",
        prompt_hint: Optional[str] = None,
        custom_output_folder: Optional[Path] = None,
        skip_video: bool = False,
        only_video: bool = False,
    ) -> Dict[str, Any]:
        """
        Process a single batch folder through the full Step 4 pipeline (Images + Videos).
        Outputs production-ready assets, adobe_stock_metadata.csv, manifest.json,
        qa_contact_sheet.jpg, and .txt run log. Guarded by atomic .pipeline.lock.
        """
        with _BatchLock(folder / ".pipeline.lock") as lock:
            if not lock.acquired:
                self.log(
                    f"⚠️ Another pipeline instance is already processing '{folder.name}'. "
                    f"Skipping to prevent file corruption."
                )
                return {
                    "folder": folder.name,
                    "passed": 0,
                    "skipped": 0,
                    "reconciled": 0,
                    "failed": 0,
                    "ai_rejected": 0,
                    "locked": True,
                    "result_folder": custom_output_folder or (folder / "result"),
                    "csv_path": None,
                }
            return self._process_batch_folder_locked(
                folder=folder,
                asset_type=asset_type,
                prompt_hint=prompt_hint,
                custom_output_folder=custom_output_folder,
                skip_video=skip_video,
                only_video=only_video,
            )

    def _resolve_portfolio_index(self, folder: Path) -> PortfolioIndex:
        portfolio_dir = folder.parent
        if self.config.base_dir is not None:
            try:
                base_res = self.config.base_dir.resolve()
                fld_res = folder.resolve()
                if (fld_res == base_res or base_res in fld_res.parents) and self.config.base_dir.exists():
                    portfolio_dir = self.config.base_dir
            except (PermissionError, OSError):
                portfolio_dir = folder.parent
        return PortfolioIndex(portfolio_dir / ".portfolio_index.json")

    def _process_batch_folder_locked(
        self,
        folder: Path,
        asset_type: str = "auto",
        prompt_hint: Optional[str] = None,
        custom_output_folder: Optional[Path] = None,
        skip_video: bool = False,
        only_video: bool = False,
    ) -> Dict[str, Any]:
        self.log(f"\n==================================================")
        self.log(f"🔄 Processing Folder: [{folder.name}] (Mode: {asset_type.upper()})")
        self.log(f"   Background Removal: {'ENABLED ✅' if self.config.remove_bg else 'DISABLED (Original Background Preserved) ⚪'}")
        self.log(f"   Free-Tier Vision  : {', '.join(self.qa_auditor.llm.available_vision_providers()) or 'OFFLINE FALLBACK (LocalMetadataEngine)'}")
        if self.config.bg_output_dir:
            self.log(f"   Cutouts Output    : {self.config.bg_output_dir}")
        self.log(f"==================================================")

        valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
        all_raw_exts = valid_exts | VIDEO_EXTENSIONS
        raw_folder = folder / "raw"

        # Resolve result folder & load manifest/cache early for per-file incremental skipping & recovery
        if custom_output_folder:
            result_folder = custom_output_folder
        elif self.config.output_dir:
            result_folder = self.config.output_dir / folder.name
        else:
            result_folder = folder / "result"

        manifest = ManifestManager(result_folder / "manifest.json")
        cache_path = folder / ".pipeline_cache.json"
        stage_cache = _load_stage_cache(cache_path)

        # Organize loose images/videos into raw/ if needed
        if not raw_folder.exists():
            loose_assets = [
                f for f in folder.iterdir()
                if f.is_file() and f.suffix.lower() in all_raw_exts and not f.name.startswith(".")
            ]
            if loose_assets:
                raw_folder.mkdir(parents=True, exist_ok=True)
                for item in loose_assets:
                    if item.exists():
                        shutil.move(item, raw_folder / item.name)

        raw_images = sorted([
            f for f in raw_folder.iterdir()
            if f.is_file() and f.suffix.lower() in valid_exts and not f.name.startswith(".")
        ]) if (raw_folder.exists() and not only_video) else []

        raw_videos = sorted([
            f for f in raw_folder.iterdir()
            if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS and not f.name.startswith(".")
        ]) if (raw_folder.exists() and not skip_video) else []

        if not raw_images and not raw_videos:
            rec_res = self._reconcile_result_metadata_and_csv(
                folder, result_folder, manifest, stage_cache, prompt_hint
            )
            if rec_res["reconciled"] == 0:
                self.log(f"⚠️ No raw images or videos found in '{folder.name}/raw'. Skipping.")
            return {
                "folder": folder.name,
                "passed": 0,
                "skipped": 0,
                "reconciled": rec_res["reconciled"],
                "failed": 0,
                "ai_rejected": 0,
                "result_folder": result_folder,
                "csv_path": rec_res["csv_path"],
            }

        img_res: Dict[str, Any] = {
            "passed": 0,
            "skipped": 0,
            "failed": 0,
            "ai_rejected": 0,
            "validation_by_name": {},
        }
        if raw_images:
            img_res = self._process_images_in_batch(
                folder=folder,
                raw_images=raw_images,
                result_folder=result_folder,
                manifest=manifest,
                cache_path=cache_path,
                stage_cache=stage_cache,
                asset_type=asset_type,
                prompt_hint=prompt_hint,
            )

        vid_res: Dict[str, Any] = {
            "passed": 0,
            "skipped": 0,
            "failed": 0,
            "ai_rejected": 0,
            "sheet_items": [],
        }
        if raw_videos:
            vid_res = self._process_videos_in_batch(
                folder=folder,
                raw_videos=raw_videos,
                result_folder=result_folder,
                manifest=manifest,
                cache_path=cache_path,
                stage_cache=stage_cache,
                prompt_hint=prompt_hint,
            )

        rec_res = self._reconcile_result_metadata_and_csv(
            folder, result_folder, manifest, stage_cache, prompt_hint
        )
        csv_path = result_folder / "adobe_stock_metadata.csv"
        final_csv = rec_res["csv_path"] if rec_res["csv_path"] else (csv_path if csv_path.exists() else None)

        total_passed = img_res["passed"] + vid_res["passed"]
        total_skipped = img_res["skipped"] + vid_res["skipped"]
        total_failed = img_res["failed"] + vid_res["failed"]
        total_ai_rejected = img_res["ai_rejected"] + vid_res["ai_rejected"]

        if getattr(self.config, "generate_qa_contact_sheet", True):
            has_img_results = result_folder.exists() and any(
                f.is_file() and f.suffix.lower() in IMAGE_RESULT_EXTS
                for f in result_folder.iterdir()
            )
            if has_img_results and (img_res["passed"] or rec_res["reconciled"]):
                qa_sheet_path = generate_qa_contact_sheet(
                    result_folder,
                    validation_map=img_res["validation_by_name"],
                    output_path=folder / "qa_contact_sheet.jpg",
                )
                if qa_sheet_path:
                    self.log(f"🖼️  Dark-Canvas QA Contact Sheet saved: {qa_sheet_path}")

            if vid_res["sheet_items"]:
                vid_sheet_name = "qa_video_contact_sheet.jpg" if has_img_results else "qa_contact_sheet.jpg"
                vid_sheet_path = generate_video_qa_contact_sheet(
                    vid_res["sheet_items"],
                    output_path=folder / vid_sheet_name,
                )
                if vid_sheet_path:
                    self.log(f"🎬 Video QA Contact Sheet saved: {vid_sheet_path}")
        shutil.rmtree(folder / ".video_qa_frames", ignore_errors=True)

        self.log(
            f"\n🎉 Finished! {total_passed} new + {rec_res['reconciled']} recovered asset(s) "
            f"(Images: {img_res['passed']}, Videos: {vid_res['passed']}) ready in: {result_folder}"
        )

        return {
            "folder": folder.name,
            "passed": total_passed,
            "skipped": total_skipped,
            "reconciled": rec_res["reconciled"],
            "failed": total_failed,
            "ai_rejected": total_ai_rejected,
            "diversity_blocked": bool(img_res.get("diversity_blocked", False)),
            "concept_count": img_res.get("concept_count"),
            "video_passed": vid_res["passed"],
            "image_passed": img_res["passed"],
            "result_folder": result_folder,
            "csv_path": final_csv,
        }

    def _process_images_in_batch(
        self,
        folder: Path,
        raw_images: List[Path],
        result_folder: Path,
        manifest: ManifestManager,
        cache_path: Path,
        stage_cache: Dict[str, Any],
        asset_type: str = "auto",
        prompt_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        raw_hashes: Dict[str, str] = {}
        pending_raw_images: List[Path] = []
        skipped_count = 0

        for img in raw_images:
            if not img.exists():
                continue
            try:
                r_hash = calculate_file_hash(img)
            except FileNotFoundError:
                self.log(f"  ⏭️  Skipping missing raw asset: {img.name}")
                continue
            except Exception:
                r_hash = ""
            raw_hashes[img.stem] = r_hash

            existing_out = manifest.is_raw_already_processed(r_hash, img.stem, result_folder)
            if not existing_out and result_folder.exists():
                for ext in (".png", ".jpg"):
                    cand_name = sanitize_filename(img.stem, ext=ext, max_len=self.config.max_filename_chars)
                    if (result_folder / cand_name).exists():
                        existing_out = cand_name
                        break

            if existing_out:
                skipped_count += 1
                self.log(f"  ⏭️  Already in result/: {img.name} -> {existing_out} (skipping)")
            else:
                pending_raw_images.append(img)

        if not pending_raw_images:
            self.log(f"✅ All {skipped_count} raw image(s) in '{folder.name}' are already in '{result_folder.name}/'.")
            return {
                "passed": 0,
                "skipped": skipped_count,
                "failed": 0,
                "ai_rejected": 0,
                "validation_by_name": {},
            }

        # 1. Corrupt Image Preflight + pHash Deduplication (within batch & cross-batch portfolio)
        pending_raw_images = [p for p in pending_raw_images if p.exists()]
        healthy_raw_images: List[Path] = []
        corrupt_rejected_folder = folder / "rejected_qa"
        for p in pending_raw_images:
            ok_img, reason = validate_raw_image_readable(p)
            if not ok_img:
                self.log(f"  ❌ Corrupt/unreadable raw image quarantined: {p.name} ({reason})")
                _safe_quarantine(p, corrupt_rejected_folder)
            else:
                healthy_raw_images.append(p)
        pending_raw_images = healthy_raw_images

        if not pending_raw_images:
            return {
                "passed": 0,
                "skipped": skipped_count,
                "failed": len(raw_images) - skipped_count,
                "ai_rejected": 0,
                "validation_by_name": {},
            }

        self.log(f"\n[1/5] Perceptual Hash Deduplication ({len(pending_raw_images)} new image(s), {skipped_count} skipped)...")
        kept_images, rejected_dups = filter_near_duplicates(
            pending_raw_images,
            threshold=self.config.dedup_phash_threshold
        )
        if rejected_dups:
            self.log(f"  ⚠️ Filtered out {len(rejected_dups)} duplicate/very similar images.")
            dup_folder = folder / "rejected_similar"
            for dup_img, original, dist in rejected_dups:
                if _safe_quarantine(dup_img, dup_folder):
                    self.log(f"   -> Moved {dup_img.name} (Hamming dist: {dist} to {original.name})")

        # Cross-batch Portfolio Dedup Index (outside batch so it covers all past batches)
        portfolio_index = self._resolve_portfolio_index(folder)
        raw_phashes: Dict[str, str] = {}
        for img_path in kept_images:
            if not img_path.exists():
                continue
            try:
                raw_phashes[img_path.stem] = compute_phash(img_path)
            except Exception:
                raw_phashes[img_path.stem] = ""

        if getattr(self.config, "portfolio_dedup_enabled", True) and kept_images:
            cross_kept: List[Path] = []
            for img_path in kept_images:
                if not img_path.exists():
                    continue
                ph = raw_phashes.get(img_path.stem, "")
                match = portfolio_index.find_similar_phash(
                    ph,
                    threshold=int(getattr(self.config, "portfolio_dedup_threshold", 9)),
                    exclude_batch=folder.name,
                    exclude_filename=None,
                )
                if match is not None:
                    prev_entry, dist = match
                    _safe_quarantine(img_path, folder / "rejected_similar")
                    self.log(
                        f"  ⚠️ Portfolio duplicate blocked: {img_path.name} closely matches "
                        f"'{prev_entry.get('batch')}/{prev_entry.get('filename')}' (Hamming dist={dist})"
                    )
                    continue
                cross_kept.append(img_path)
            kept_images = cross_kept

        # Determine per-image asset type (stem -> 'isolated' or 'scene')
        # Design-resource folders (<event>_fx: overlays & textures) are always JPG scenes with relaxed grain/blur QC.
        fx_folder = is_fx_folder(folder.name)
        if fx_folder:
            self.log("  🎨 Design FX folder detected (overlay/texture): forcing JPG output, grain/bokeh treated as intentional.")
        image_types: Dict[str, str] = {}
        existing_kept: List[Path] = []
        for img_path in kept_images:
            if not img_path.exists():
                self.log(f"  ⏭️  Skipping missing raw asset: {img_path.name}")
                continue
            if not self.config.remove_bg or fx_folder:
                detected = "scene"
            else:
                detected = classify_asset_type(img_path) if asset_type == "auto" else asset_type
            image_types[img_path.stem] = detected
            existing_kept.append(img_path)
            self.log(f"  • {img_path.name} -> {detected.upper()}")
        kept_images = existing_kept

        # 1b. Quantitative Quality Control Gate (Sharpness, White BG, Halo, Noise, ICC) BEFORE Vision LLM & Upscaling
        rejected_ai_folder = folder / "rejected_ai_qa"
        ai_rejected_count = 0

        # 1a+. Source resolution gate: a ~1 MP generator output needs a 4x GAN upscale that invents
        # "painted" texture, the main cause of Adobe "Quality issues". Reject before spending Vision quota.
        # Illustrations (icons, flat art) survive upscaling, so they are exempt like FX overlays.
        pre_prompt_entries = self._load_prompt_entries_for_folder(folder)

        def _is_illustration(path: Path) -> bool:
            kind = image_types.get(path.stem, "scene")
            match = match_prompt_filename_stem(
                title="", keywords=[], orig_stem=path.stem, folder_name=folder.name,
                asset_type=kind, prompt_entries=pre_prompt_entries,
            )
            entry = match[1] if match else {}
            text = f"{_prompt_text_of(entry)} {prompt_hint or ''}"
            return adobe_content_type(str(entry.get("design_format") or kind), text) != "Photos"

        min_src_mp = float(self.config.min_source_mp)
        if min_src_mp > 0 and kept_images and not fx_folder:
            kept_after_src: List[Path] = []
            for img_path in kept_images:
                try:
                    with Image.open(img_path) as _im_src:
                        src_mp = (_im_src.size[0] * _im_src.size[1]) / 1_000_000.0
                except Exception:
                    kept_after_src.append(img_path)
                    continue
                if src_mp < min_src_mp and not _is_illustration(img_path):
                    msg = (
                        f"source only {src_mp:.2f} MP (< {min_src_mp:.1f} MP): re-download at 2K/4K "
                        "(Gemini 'Download full size' / Flow 2K) instead of AI-upscaling"
                    )
                    if self.config.source_mp_reject:
                        ai_rejected_count += 1
                        _safe_quarantine(img_path, rejected_ai_folder)
                        self.log(f"  ❌ Source resolution REJECTED: {img_path.name} -> {msg}")
                        continue
                    self.log(f"  ⚠️ {img_path.name}: {msg}")
                kept_after_src.append(img_path)
            kept_images = kept_after_src

        quant_results_by_stem: Dict[str, Dict[str, Any]] = {}
        if getattr(self.config, "enable_quantitative_qc", True) and kept_images:
            self.log(f"\n[1b/5] Automated Quantitative QC Gate ({len(kept_images)} image(s))...")
            kept_after_quant: List[Path] = []
            for img_path in kept_images:
                if not img_path.exists():
                    continue
                img_type = image_types.get(img_path.stem, "scene")
                try:
                    q_res = run_quantitative_qc(img_path, asset_type=img_type, config=self.config)
                except Exception as e:
                    self.log(f"  ⚠️ Quantitative QC skipped on {img_path.name}: {e}")
                    kept_after_quant.append(img_path)
                    continue

                if not q_res["passed"] and fx_folder and set(q_res.get("critical_failures", [])) <= {"blurry"}:
                    q_res = dict(q_res, passed=True)
                    q_res.setdefault("warnings", []).append("Low Laplacian accepted: intentional soft texture/overlay (FX folder).")
                if not q_res["passed"]:
                    ai_rejected_count += 1
                    _safe_quarantine(img_path, rejected_ai_folder)
                    labels = ", ".join(q_res.get("critical_failures", [])) or "quality_fail"
                    reasons = "; ".join(q_res.get("failure_reasons", []))
                    self.log(f"  ❌ Quantitative QC REJECTED [{labels}]: {img_path.name} -> {reasons}")
                    continue

                quant_results_by_stem[img_path.stem] = q_res
                kept_after_quant.append(img_path)
                self.log(f"  ✅ Quantitative QC PASS: {img_path.name} ({q_res['llm_context_summary']})")
                for w in q_res.get("warnings", []):
                    self.log(f"     ⚠️ {w}")
            kept_images = kept_after_quant

        # 1b+. Content gate on RAW (before Vision API calls & Upscayl): OCR fake lettering + visible generator watermark
        text_gate_done = False
        if kept_images and (
            getattr(self.config, "text_detection_enabled", True) or getattr(self.config, "watermark_check_enabled", True)
        ):
            kept_after_gate: List[Path] = []
            ocr_backend = None
            for img_path in kept_images:
                if not img_path.exists():
                    continue
                problems: List[str] = []
                hard = False
                if getattr(self.config, "watermark_check_enabled", True):
                    wm = detect_corner_watermark(img_path)
                    if wm.get("found"):
                        problems.append(f"visible generator watermark bottom-right (score={wm.get('score')})")
                        hard = hard or bool(getattr(self.config, "watermark_reject", True))
                if getattr(self.config, "text_detection_enabled", True) and not fx_folder:
                    td = detect_text(img_path, min_confidence=float(getattr(self.config, "text_min_confidence", 0.5)))
                    ocr_backend = td.get("backend")
                    if td.get("checked"):
                        text_gate_done = True
                    if td.get("has_text"):
                        problems.append(f"text detected: {', '.join(td['tokens'][:6])}")
                        hard = hard or bool(getattr(self.config, "text_reject", True))
                if problems and hard:
                    ai_rejected_count += 1
                    _safe_quarantine(img_path, rejected_ai_folder)
                    self.log(f"  ❌ Content gate REJECTED: {img_path.name} -> {'; '.join(problems)}")
                    continue
                for pr in problems:
                    self.log(f"  ⚠️ {img_path.name}: {pr}")
                kept_after_gate.append(img_path)
            if ocr_backend == "none":
                self.log("  ℹ️  OCR text gate inactive: pip install pyobjc-framework-Vision (macOS) or brew install tesseract.")
            kept_images = kept_after_gate

        if not kept_images:
            self.log("⚠️ No images passed Quantitative Quality Control. Skipping Vision QC, upscaling and export.")
            return {
                "passed": 0,
                "skipped": skipped_count,
                "failed": len(pending_raw_images),
                "ai_rejected": ai_rejected_count,
                "validation_by_name": {},
            }

        # 1c. ORB Visual Clustering & Max 3 Variations per Concept + Batch Diversity Check
        if getattr(self.config, "enable_visual_clustering", True) and len(kept_images) > 1:
            pre_cluster_count = len(kept_images)
            quality_scores = {
                p: float(quant_results_by_stem.get(p.stem, {}).get("quality_score", 0.0))
                for p in kept_images
            }
            cluster_res = cluster_and_limit_variations(
                kept_images,
                quality_scores=quality_scores,
                max_per_cluster=int(getattr(self.config, "max_variations_per_cluster", 3)),
                min_good_matches=int(getattr(self.config, "orb_min_good_matches", 25)),
                ratio_test=float(getattr(self.config, "orb_ratio_test", 0.75)),
                min_match_ratio=float(getattr(self.config, "orb_min_match_ratio", 0.18)),
            )
            excess = cluster_res.get("excess_rejected", [])
            if excess:
                dup_folder = folder / "rejected_similar"
                max_var = int(getattr(self.config, "max_variations_per_cluster", 3))
                self.log(
                    f"\n[1c/5] ORB Visual Clustering: {len(excess)} excess variation(s) exceeded max {max_var}/concept..."
                )
                for item in excess:
                    ex_path: Path = item["path"]
                    _safe_quarantine(ex_path, dup_folder)
                    self.log(
                        f"  ⚠️ Max {max_var} variations exceeded (cluster #{item['cluster_id']}, "
                        f"size={item['cluster_size']}): skipped {ex_path.name} -> kept top {max_var}: {item['kept_names']}"
                    )
            kept_images = cluster_res["kept"]

            min_concepts = int(getattr(self.config, "min_batch_concepts", 4))
            concept_count = int(cluster_res.get("concept_count", len(kept_images)))
            if pre_cluster_count >= min_concepts and concept_count < min_concepts:
                self.log(
                    f"  ⚠️ Low batch concept diversity: detected {concept_count} distinct visual cluster(s) "
                    f"(< {min_concepts} recommended). Mix >= {min_concepts} concepts or merge batches to avoid Similar Content flags."
                )
                if getattr(self.config, "enforce_batch_diversity", False):
                    self.log("  ❌ Batch blocked by enforce_batch_diversity=True.")
                    return {
                        "passed": 0,
                        "skipped": skipped_count,
                        "failed": len(pending_raw_images),
                        "ai_rejected": ai_rejected_count,
                        "diversity_blocked": True,
                        "concept_count": concept_count,
                        "validation_by_name": {},
                    }

        # 2. Free-Tier Vision QC + Adobe Stock SEO Metadata (cached per stem for stage-resumable retry)
        metadata_by_stem: Dict[str, Dict[str, Any]] = {}
        cached_meta = stage_cache.setdefault("meta_by_stem", {})
        qa_passed_images: List[Path] = []
        deferred_count = 0

        if self.config.enable_ai_qa or self.config.enable_vision_metadata:
            self.log(f"\n[2/5] Free-Tier Vision QC & SEO Metadata ({len(kept_images)} images)...")
            for idx, img_path in enumerate(kept_images, start=1):
                if not img_path.exists():
                    self.log(f"  ⏭️  Skipping missing raw asset [{idx}/{len(kept_images)}]: {img_path.name}")
                    continue

                img_type = image_types.get(img_path.stem, "scene")
                r_hash = raw_hashes.get(img_path.stem, "")
                cached_entry = cached_meta.get(img_path.stem)

                has_live_vision = bool(self.qa_auditor.llm.available_vision_providers())
                if (
                    _is_reusable_vision_cache(cached_entry, has_live_vision=has_live_vision)
                    and cached_entry.get("raw_hash") == r_hash
                    and cached_entry.get("title")
                    and cached_entry.get("asset_type") == img_type
                ):
                    meta_res = dict(cached_entry)
                    self.log(f"  ♻️  Reusing cached QC+SEO [{idx}/{len(kept_images)}]: {img_path.name} ✅")
                else:
                    self.log(f"  🔎 [{idx}/{len(kept_images)}] Inspecting '{img_path.name}' ({img_type.upper()})...")
                    effective_hint = prompt_hint or folder.name
                    if fx_folder:
                        effective_hint = (
                            f"{effective_hint} | DESIGN RESOURCE: seamless texture or Screen-blend overlay on black; "
                            "grain, particles, bokeh and the lack of a main subject are intentional"
                        )
                    if pre_prompt_entries:
                        pre_match = match_prompt_filename_stem(
                            title="",
                            keywords=[],
                            orig_stem=img_path.stem,
                            folder_name=folder.name,
                            asset_type=img_type,
                            prompt_entries=pre_prompt_entries,
                        )
                        if pre_match is not None:
                            _, matched_entry, _ = pre_match
                            if isinstance(matched_entry, dict):
                                parts = [
                                    str(matched_entry.get("theme", "")).strip(),
                                    str(matched_entry.get("subject", "")).strip(),
                                    str(matched_entry.get("buyer", "")).strip(),
                                ]
                                enriched = " | ".join(p for p in parts if p)
                                if enriched:
                                    effective_hint = enriched
                    try:
                        meta_res = self.qa_auditor.audit_and_generate_metadata(
                            img_path,
                            asset_type=img_type,
                            prompt_hint=effective_hint,
                            quant_metrics=quant_results_by_stem.get(img_path.stem),
                            log_callback=self.log,
                        )
                    except FileNotFoundError:
                        self.log(f"  ⏭️  Skipping missing raw asset: {img_path.name}")
                        continue

                    new_is_fallback = str(meta_res.get("provider", "")).lower().startswith("fallback_local")
                    old_is_real = _is_reusable_vision_cache(cached_entry, has_live_vision=True) and (
                        cached_entry.get("raw_hash") == r_hash
                    )
                    if not (new_is_fallback and old_is_real):
                        cached_meta[img_path.stem] = {
                            **meta_res,
                            "asset_type": img_type,
                            "raw_hash": r_hash,
                        }
                        _save_stage_cache(cache_path, stage_cache)

                if meta_res.get("deferred"):
                    deferred_count += 1
                    self.log(
                        f"  ⏸️  Vision QC unavailable (rate limit/outage) [{idx}/{len(kept_images)}]: {img_path.name} "
                        "kept in raw/ for the next run (no unchecked image is exported)."
                    )
                    continue

                if self.config.enable_ai_qa and not meta_res.get("passed", True):
                    ai_rejected_count += 1
                    _safe_quarantine(img_path, rejected_ai_folder)
                    self.log(
                        f"  ❌ AI QC REJECTED [{idx}/{len(kept_images)}]: {img_path.name} "
                        f"(score={meta_res['score']}, provider={meta_res['provider']}) -> {meta_res['detected_issues'] or meta_res['reasons']}"
                    )
                    continue

                metadata_by_stem[img_path.stem] = meta_res
                qa_passed_images.append(img_path)
                self.log(
                    f"  ✅ QC+SEO [{idx}/{len(kept_images)}]: {img_path.name} "
                    f"(score={meta_res['score']}, provider={meta_res['provider']}, "
                    f"cat=#{meta_res.get('category_id', 8)}, kw={len(meta_res.get('keywords', []))}) "
                    f"| Title: \"{meta_res['title']}\""
                )
        else:
            self.log("\n[2/5] Vision QC & SEO Metadata skipped (--skip-ai-qa). Using offline LocalMetadataEngine...")
            for img_path in kept_images:
                if not img_path.exists():
                    self.log(f"  ⏭️  Skipping missing raw asset: {img_path.name}")
                    continue
                img_type = image_types.get(img_path.stem, "scene")
                local_meta = self.metadata_engine.generate_metadata_for_image(
                    img_path, prompt_hint=prompt_hint or folder.name, asset_type=img_type
                )
                out_ext = ".png" if img_type == "isolated" else ".jpg"
                local_meta["suggested_filename"] = sanitize_filename(
                    content_filename_stem(img_path.stem, str(local_meta.get("title", ""))),
                    ext=out_ext, max_len=self.config.max_filename_chars,
                )
                local_meta["provider"] = "offline_local_metadata"
                metadata_by_stem[img_path.stem] = local_meta
                cached_meta[img_path.stem] = {
                    **local_meta,
                    "asset_type": img_type,
                    "raw_hash": raw_hashes.get(img_path.stem, ""),
                }
                qa_passed_images.append(img_path)
            _save_stage_cache(cache_path, stage_cache)

        qa_passed_images = [p for p in qa_passed_images if p.exists()]
        if not qa_passed_images:
            self.log("⚠️ No images passed AI Quality Control. Skipping upscaling and export.")
            return {
                "passed": 0,
                "skipped": skipped_count,
                "failed": len(pending_raw_images),
                "ai_rejected": ai_rejected_count,
                "validation_by_name": {},
            }

        # 3. Smart Adaptive Upscale (Upscayl CLI) — skips already-upscaled OR raw >= skip_upscale_if_above_mp
        upscaled_folder = folder / "upscaled"
        upscaled_folder.mkdir(parents=True, exist_ok=True)

        can_upscale = self.upscaler.verify_binary() and not self.config.skip_upscale
        skip_above_mp = float(getattr(self.config, "skip_upscale_if_above_mp", 12.0))
        imgs_needing_upscale: List[Path] = []
        upscale_scale_by_stem: Dict[str, int] = {}
        raw_mp_by_stem: Dict[str, float] = {}

        for img in qa_passed_images:
            if not img.exists():
                self.log(f"  ⏭️  Skipping missing raw asset before upscale: {img.name}")
                continue
            try:
                with Image.open(img) as _im_mp:
                    raw_mp_by_stem[img.stem] = (_im_mp.size[0] * _im_mp.size[1]) / 1_000_000.0
            except Exception:
                pass
            existing_up = None
            for cand in (upscaled_folder / f"{img.stem}.png", upscaled_folder / img.name):
                if cand.is_file() and cand.stat().st_size > 0:
                    existing_up = cand
                    break
            if existing_up is not None:
                self.log(f"  ♻️  Reusing existing upscaled file: {existing_up.name}")
                continue

            # Smart Adaptive check: avoid 4x blow-up to 48-67 MP if raw image is already high-res
            raw_mp = 0.0
            try:
                with Image.open(img) as im_sz:
                    rw, rh = im_sz.size
                    raw_mp = (rw * rh) / 1_000_000.0
            except Exception:
                raw_mp = 0.0

            if skip_above_mp > 0 and raw_mp >= skip_above_mp:
                self.log(f"  ⏭️  Raw already {raw_mp:.2f} MP (>= {skip_above_mp:.1f} MP) — skipping 4x upscale: {img.name}")
                shutil.copy2(img, upscaled_folder / img.name)
            else:
                if raw_mp > 0:
                    _sc = int(getattr(self.config, "upscale_scale", 4) or 4)
                    # Use 2x whenever 2x already clears Adobe's 4 MP floor (a 1024x1024 source gives 4.19 MP):
                    # a 4x GAN pass invents texture that reviewers refuse as "Quality issues" at 100% zoom.
                    _min_mp = float(getattr(self.config, "min_megapixels", 4.0))
                    if (
                        getattr(self.config, "adaptive_upscale_scale", True)
                        and _sc > 2
                        and raw_mp * 4.0 >= _min_mp + 0.1
                    ):
                        _sc = 2
                    upscale_scale_by_stem[img.stem] = _sc
                    for _uw in upscale_risk(rw, rh, rw * _sc, rh * _sc):
                        self.log(f"  ⚠️ {img.name}: {_uw} (main cause of Adobe 'Quality Issues' rejects)")
                imgs_needing_upscale.append(img)

        if not imgs_needing_upscale:
            self.log(f"\n[3/5] No images require Upscayl 4x (all reused or already >= {skip_above_mp:.1f} MP)...")
        elif not can_upscale:
            if self.config.skip_upscale:
                self.log("\n[3/5] Upscaling skipped (--skip-upscale). Passing images directly to post-processing...")
            else:
                self.log("\n[3/5] ⚠️ Upscayl binary not found. Passing images directly to post-processing...")
            for img in imgs_needing_upscale:
                if img.exists():
                    shutil.copy2(img, upscaled_folder / img.name)
        else:
            default_scale = int(self.config.upscale_scale or 4)
            groups = []
            for group_type in ("isolated", "scene"):
                g_imgs = [p for p in imgs_needing_upscale if image_types.get(p.stem) == group_type and p.exists()]
                for sc in sorted({upscale_scale_by_stem.get(p.stem, default_scale) for p in g_imgs}):
                    groups.append((group_type, sc, [p for p in g_imgs if upscale_scale_by_stem.get(p.stem, default_scale) == sc]))
            for group_type, group_scale, group_imgs in groups:
                if not group_imgs:
                    continue

                model_name = self.upscaler.get_model_for_type(group_type)
                self.log(f"\n[3/5] AI Super-Resolution {group_scale}x [{group_type.upper()}] ({len(group_imgs)} images via {model_name})...")

                temp_upscale_in = folder / f"_temp_{group_type}_{group_scale}x"
                upscale_ok = False
                try:
                    temp_upscale_in.mkdir(parents=True, exist_ok=True)
                    sharpen_enabled = bool(getattr(self.config, "pre_upscale_sharpen_enabled", True))
                    sharpen_thresh = float(getattr(self.config, "pre_upscale_sharpen_laplacian_threshold", 300.0))
                    sharpen_radius = float(getattr(self.config, "pre_upscale_sharpen_radius", 1.0))
                    sharpen_amount = float(getattr(self.config, "pre_upscale_sharpen_amount", 0.5))

                    for img in group_imgs:
                        if not img.exists():
                            continue
                        staged_dst = temp_upscale_in / img.name
                        lap_var = quant_results_by_stem.get(img.stem, {}).get("metrics", {}).get("laplacian_variance")
                        if lap_var is None and sharpen_enabled:
                            try:
                                with Image.open(img) as im_lap:
                                    rgb_lap = np.array(ImageOps.exif_transpose(im_lap).convert("RGB"))
                                lap_var = compute_laplacian_sharpness(rgb_lap, asset_type=group_type)
                            except Exception:
                                lap_var = None

                        if sharpen_enabled and lap_var is not None and lap_var < sharpen_thresh:
                            if apply_unsharp_mask_file(img, staged_dst, radius=sharpen_radius, amount=sharpen_amount):
                                self.log(
                                    f"  🔪 Pre-upscale Unsharp Mask applied "
                                    f"(Laplacian={lap_var:.1f} < {sharpen_thresh:.0f}): {img.name}"
                                )
                            else:
                                shutil.copy2(img, staged_dst)
                        else:
                            shutil.copy2(img, staged_dst)

                    upscale_ok = self.upscaler.upscale_folder(
                        temp_upscale_in,
                        upscaled_folder,
                        model_name=model_name,
                        scale=group_scale,
                        log_callback=self.log
                    )
                finally:
                    shutil.rmtree(temp_upscale_in, ignore_errors=True)

                if not upscale_ok:
                    self.log(f"⚠️ Upscaling incomplete/failed for {group_type} group. Falling back ONLY for missing outputs.")
                    for img in group_imgs:
                        if not img.exists():
                            continue
                        already_done = any(
                            cand.is_file() and cand.stat().st_size > 0
                            for cand in (upscaled_folder / f"{img.stem}.png", upscaled_folder / img.name)
                        )
                        if not already_done:
                            shutil.copy2(img, upscaled_folder / img.name)

        # 4. Post-Processing
        result_folder.mkdir(parents=True, exist_ok=True)
        if self.config.bg_output_dir:
            self.config.bg_output_dir.mkdir(parents=True, exist_ok=True)

        self.log(f"\n[4/5] High-Precision Post-Processing -> {result_folder}...")

        active_stems = {p.stem for p in qa_passed_images}
        # Deduplicate upscaled_files by stem across all valid image extensions (case-insensitive, preferring .png)
        raw_up_candidates = [
            f for f in upscaled_folder.iterdir()
            if f.is_file() and f.suffix.lower() in IMAGE_INPUT_EXTS and not f.name.startswith(".")
        ]
        by_stem: Dict[str, Path] = {}
        for f in raw_up_candidates:
            if f.stem not in active_stems:
                continue
            prev = by_stem.get(f.stem)
            if prev is None or (f.suffix.lower() == ".png" and prev.suffix.lower() != ".png"):
                by_stem[f.stem] = f
        upscaled_files = sorted(by_stem.values(), key=lambda p: p.name)
        prompt_entries = self._load_prompt_entries_for_folder(folder)
        processed_items: List[tuple] = []
        claimed_filenames: Set[str] = set()
        prompt_text_by_stem: Dict[str, str] = {}
        design_fmt_by_stem: Dict[str, str] = {}

        for idx, up_file in enumerate(upscaled_files, start=1):
            if not up_file.exists():
                self.log(f"  ⏭️  Skipping missing upscaled file [{idx}/{len(upscaled_files)}]: {up_file.name}")
                continue

            orig_stem = up_file.stem
            if not self.config.remove_bg:
                img_type = "scene"
            else:
                img_type = image_types.get(orig_stem, "isolated" if asset_type == "auto" else asset_type)

            # Strictly preserve asset type extension (.png for isolated RGBA, .jpg for scene sRGB)
            out_ext = ".png" if img_type == "isolated" else ".jpg"
            meta = metadata_by_stem.get(orig_stem, {})
            preferred_name = meta.get("suggested_filename") or sanitize_filename(
                content_filename_stem(orig_stem, str(meta.get("title", ""))),
                ext=out_ext, max_len=self.config.max_filename_chars,
            )
            preferred_stem = Path(preferred_name).stem

            matched_prompt = match_prompt_filename_stem(
                title=str(meta.get("title", "")),
                keywords=list(meta.get("keywords", [])),
                orig_stem=orig_stem,
                folder_name=folder.name,
                asset_type=img_type,
                prompt_entries=prompt_entries,
                vision_slug=preferred_stem,
            )
            if matched_prompt is not None:
                matched_stem, matched_entry, match_score = matched_prompt
                prompt_text_by_stem[orig_stem] = _prompt_text_of(matched_entry)
                if isinstance(matched_entry, dict) and matched_entry.get("design_format"):
                    design_fmt_by_stem[orig_stem] = str(matched_entry["design_format"]).lower()
                preferred_stem = matched_stem
                matched_filename = sanitize_filename(
                    preferred_stem, ext=out_ext, max_len=self.config.max_filename_chars
                )
                meta["suggested_filename"] = matched_filename
                if orig_stem in cached_meta:
                    cached_meta[orig_stem]["suggested_filename"] = matched_filename
                    _save_stage_cache(cache_path, stage_cache)
                self.log(f"  🎯 Matched Step-1 prompt naming: '{orig_stem}' -> '{matched_filename}' (score={match_score})")

            clean_filename = sanitize_filename(preferred_stem, ext=out_ext, max_len=self.config.max_filename_chars)
            target_out = result_folder / clean_filename

            # Reuse existing unrecorded result asset only if not already claimed in this run
            if (
                target_out.name not in claimed_filenames
                and target_out.exists()
                and target_out.stat().st_size > 0
                and manifest.get_record_by_output_name(target_out.name) is None
            ):
                claimed_filenames.add(target_out.name)
                processed_items.append((target_out, img_type, orig_stem, meta))
                self.log(f"  ♻️  Reusing existing result asset [{idx}/{len(upscaled_files)}]: {target_out.name} ✅")
                continue

            # Handle name collisions if multiple distinct files sanitize to identical stems
            collision_idx = 1
            while target_out.exists() or target_out.name in claimed_filenames:
                suffix = f"_{collision_idx}"
                stem_len = self.config.max_filename_chars - len(out_ext) - len(suffix)
                safe_stem = sanitize_filename(preferred_stem, ext="", max_len=stem_len).rstrip("_-")
                target_out = result_folder / f"{safe_stem}{suffix}{out_ext}"
                collision_idx += 1
            claimed_filenames.add(target_out.name)

            # Keep GAN-upscaled files close to the 4 MP floor instead of 9 MP: a bigger file only
            # magnifies invented texture at 100% zoom (Adobe "Quality issues"). Native >= 4 MP keeps the target.
            _out_mp = upscaled_output_target_mp(
                raw_mp_by_stem.get(orig_stem, 0.0),
                asset_type=img_type,
                target_max_mp=float(getattr(self.config, "target_max_megapixels", 9.0)),
                min_mp=float(getattr(self.config, "min_megapixels", 4.0)),
            )
            try:
                if img_type == "isolated":
                    ok, err = self.postprocessor.process_isolated_png(
                        up_file, target_out, log_callback=self.log, target_max_mp=_out_mp
                    )
                    if ok and self.config.bg_output_dir and target_out.exists():
                        shutil.copy2(target_out, self.config.bg_output_dir / target_out.name)
                else:
                    ok, err = self.postprocessor.process_scene_jpeg(
                        up_file, target_out, log_callback=self.log, target_max_mp=_out_mp
                    )
            except FileNotFoundError:
                self.log(f"  ⏭️  Skipping missing upscaled file during post-processing: {up_file.name}")
                continue

            if ok:
                processed_items.append((target_out, img_type, orig_stem, meta))
                self.log(f"  • Processed [{idx}/{len(upscaled_files)}] ({img_type.upper()}): {target_out.name} ✅")
            else:
                self.log(f"  ❌ Post-processing failed on {up_file.name}: {err}")

        # 5. Technical Validation + Metadata Embedding + Keyword/Semantic Audit + CSV + Dark QA Sheet
        self.log(f"\n[5/5] Technical Validation, Metadata Embedding & CSV Export...")
        passed_records: List[Dict[str, Any]] = []
        validation_by_name: Dict[str, Dict[str, Any]] = {}
        rejected_qa_folder = folder / "rejected_qa"
        embed_enabled = self.config.embed_iptc_metadata
        csv_path: Optional[Path] = result_folder / "adobe_stock_metadata.csv"

        for final_path, img_type, orig_stem, meta in processed_items:
            if not final_path.exists():
                self.log(f"  ⏭️  Skipping missing result asset (removed during run): {final_path.name}")
                manifest.mark_raw_removed(raw_hashes.get(orig_stem, ""), orig_stem, final_path.name)
                continue

            try:
                val_res = self.validator.validate_asset(
                    final_path, asset_type=img_type, intentional_texture=fx_folder,
                    text_checked=text_gate_done or fx_folder,
                )
                if val_res.get("missing"):
                    self.log(f"  ⏭️  Skipping missing result asset (removed during run): {final_path.name}")
                    manifest.mark_raw_removed(raw_hashes.get(orig_stem, ""), orig_stem, final_path.name)
                    continue

                if not val_res["is_valid"]:
                    self.log(f"  ❌ Validation FAILED for {final_path.name}: {val_res['errors']}")
                    _safe_quarantine(final_path, rejected_qa_folder)
                    continue

                title = meta.get("title", "")
                keywords = meta.get("keywords", [])
                category_id = meta.get("category_id", 8)

                # Adobe Stock gen-AI rulebook: drop IP / gen-AI label terms, cap keywords, short title
                # Content type from the real Step-1 prompt (+ Vision title); FX overlays/textures are graphics
                _ct_text = " ".join(
                    x for x in (prompt_text_by_stem.get(orig_stem, ""), prompt_hint or "", str(meta.get("title", ""))) if x
                )
                _ct_asset = "overlay" if fx_folder else (design_fmt_by_stem.get(orig_stem) or img_type)
                _ct = "photo" if adobe_content_type(_ct_asset, _ct_text) == "Photos" else "illustration"
                title, keywords, md_warn = audit_metadata(
                    title, keywords, content_type=_ct, max_keywords=self.config.max_keywords
                )
                val_res["warnings"].extend(md_warn)
                # Generic metadata gate: "Generated Image <hash>", file names, ids never reach Adobe Stock
                title, keywords, md_ok, junk_warn = repair_metadata(
                    title, keywords,
                    fallback_texts=[prompt_text_by_stem.get(orig_stem, ""), prompt_hint or ""],
                    asset_type=img_type, max_title_chars=self.config.max_title_chars,
                )
                val_res["warnings"].extend(junk_warn)
                if not md_ok:
                    self.log(
                        f"  ❌ Generic metadata BLOCKED for {final_path.name} (title '{title}'): "
                        "moved to rejected_metadata/ — re-run with Vision metadata or a matching Step-1 prompt."
                    )
                    _safe_quarantine(final_path, folder / "rejected_metadata")
                    continue
                category_id = LocalMetadataEngine.reconcile_category(
                    category_id, title, _ct_asset, (find_event_for_folder(folder.name) or {}).get("category", "")
                )
                keywords = prioritize_keywords(
                    keywords, load_json(portfolio_index.path.parent / KEYWORD_PERFORMANCE_FILENAME)
                )

                # Keyword Cannibalization Audit + Auto-Diversification (before embedding & CSV)
                kw_match = portfolio_index.find_keyword_overlap(
                    keywords,
                    threshold=float(getattr(self.config, "max_keyword_overlap_ratio", 0.65)),
                    exclude_filename=final_path.name,
                )
                if kw_match is not None:
                    prev_entry, ratio = kw_match
                    prev_kws = {str(k).strip().lower() for k in (prev_entry.get("keywords") or []) if str(k).strip()}
                    unique_first = [k for k in keywords if k.strip().lower() not in prev_kws]
                    shared_tail = [k for k in keywords if k.strip().lower() in prev_kws]
                    if len(unique_first) >= 8:
                        # The 5 most relevant keywords (Vision order) keep the top slots (Adobe weighs the
                        # first 10 most); unique tags fill the rest of the top 10, excess shared tail is trimmed.
                        head = keywords[:5]
                        rest_unique = [k for k in unique_first if k not in head]
                        rest_shared = [k for k in shared_tail if k not in head]
                        keep_shared_cap = max(8, self.config.min_keywords - len(head) - len(rest_unique))
                        keywords = (head + rest_unique + rest_shared[:keep_shared_cap])[: self.config.max_keywords]
                        self.log(
                            f"     🔀 Auto-diversified keywords ({int(ratio * 100)}% overlap with '{prev_entry.get('filename')}') -> {len(unique_first)} unique tags promoted to top slots."
                        )
                    else:
                        val_res["warnings"].append(
                            f"High keyword overlap ({int(ratio * 100)}%) with '{prev_entry.get('batch')}/{prev_entry.get('filename')}' — diversify SEO keywords."
                        )

                # Top-10 keyword overlap (the slots Adobe weighs most): push unique tags up
                top_match = portfolio_index.find_top_keyword_overlap(
                    keywords,
                    top_n=10,
                    min_shared=int(getattr(self.config, "max_shared_top_keywords", 6)),
                    exclude_filename=final_path.name,
                )
                if top_match is not None:
                    prev_entry, shared = top_match
                    shared_set = set(shared)
                    head = keywords[:3]
                    uniques = [k for k in keywords[3:] if k.strip().lower() not in shared_set]
                    rest = [k for k in keywords[3:] if k.strip().lower() in shared_set]
                    if len(uniques) >= 3:
                        keywords = (head + uniques + rest)[: self.config.max_keywords]
                        self.log(
                            f"     🔀 Top-10 keywords shared {len(shared)} tags with '{prev_entry.get('filename')}' -> unique tags moved up."
                        )
                    else:
                        val_res["warnings"].append(
                            f"Top-10 keywords share {len(shared)} tags with '{prev_entry.get('batch')}/{prev_entry.get('filename')}' — add subject-specific keywords."
                        )

                title_match = portfolio_index.find_title_overlap(
                    title,
                    threshold=float(getattr(self.config, "max_title_overlap_ratio", 0.8)),
                    exclude_filename=final_path.name,
                )
                if title_match is not None:
                    prev_entry, t_ratio = title_match
                    val_res["warnings"].append(
                        f"Title nearly identical ({int(t_ratio * 100)}%) to '{prev_entry.get('batch')}/{prev_entry.get('filename')}' "
                        f"(\"{prev_entry.get('title', '')}\") — rewrite it with this file's own subject (Adobe flags overused titles as similar content)."
                    )

                if embed_enabled and title and final_path.exists():
                    embedded, method = MetadataEngine.embed_metadata(
                        final_path, title=title, keywords=keywords, log_callback=self.log
                    )
                    if embedded:
                        self.log(f"     🏷️  Metadata embedded ({method}) into {final_path.name}")

                if not final_path.exists():
                    self.log(f"  ⏭️  Skipping missing result asset (removed before metadata save): {final_path.name}")
                    manifest.mark_raw_removed(raw_hashes.get(orig_stem, ""), orig_stem, final_path.name)
                    continue

                # Optional OpenCLIP Semantic Audit (cross-angle dup + top-10 keyword alignment)
                clip_vec: Optional[List[float]] = None
                if self.config.semantic_audit_enabled and final_path.exists():
                    clip_vec = self.semantic_auditor.embed_image(final_path)
                    if clip_vec is not None:
                        # Siblings in this batch are limited by the per-concept cap below, not rejected outright
                        sem_dup = self.semantic_auditor.find_semantic_duplicate(
                            clip_vec,
                            portfolio_index.entries,
                            threshold=float(self.config.semantic_dup_threshold),
                            exclude_batch=folder.name,
                        )
                        same_concept = self.semantic_auditor.count_recent_concept(
                            clip_vec,
                            portfolio_index.entries,
                            threshold=float(self.config.semantic_concept_threshold),
                            exclude=(folder.name, final_path.name),
                        )
                        reason = ""
                        if sem_dup is not None:
                            dup_entry, sim = sem_dup
                            reason = f"CLIP similarity {sim:.2f} with '{dup_entry.get('batch')}/{dup_entry.get('filename')}'"
                        elif same_concept >= self.config.max_assets_per_concept:
                            reason = f"{same_concept} files of this concept in the last 30 days"
                        if reason:
                            _safe_quarantine(final_path, folder / "rejected_similar")
                            self.log(f"  ❌ Similar content REJECTED: {final_path.name} -> {reason}")
                            continue
                        kw_scores = self.semantic_auditor.score_keywords_relevance(clip_vec, keywords, top_k=10)
                        min_rel = float(getattr(self.config, "min_keyword_relevance", 0.16))
                        weak_kws = [k for k, sc in kw_scores if sc < min_rel]
                        if weak_kws:
                            val_res["warnings"].append(
                                f"Low CLIP alignment on Top-10 keywords: {', '.join(weak_kws[:4])}"
                            )

                row = {
                    "filename": final_path.name,
                    "title": title,
                    "keywords": keywords,
                    "category_id": category_id,
                    "releases": "",
                }

                f_hash = calculate_file_hash(final_path)
                manifest.record_asset(
                    file_hash=f_hash,
                    original_name=orig_stem,
                    output_name=final_path.name,
                    asset_type=img_type,
                    dimensions=(val_res["stats"].get("width", 0), val_res["stats"].get("height", 0)),
                    megapixels=val_res["stats"].get("megapixels", 0.0),
                    file_size_mb=val_res["stats"].get("file_size_mb", 0.0),
                    prompt=prompt_text_by_stem.get(orig_stem) or prompt_hint or folder.name,
                    title=title,
                    keywords=keywords,
                    category_id=category_id,
                    raw_hash=raw_hashes.get(orig_stem, ""),
                )

                portfolio_index.record_asset(
                    filename=final_path.name,
                    batch=folder.name,
                    phash=raw_phashes.get(orig_stem, ""),
                    keywords=keywords,
                    clip_vec=clip_vec,
                    title=title,
                )

                if self.config.export_csv:
                    MetadataEngine.export_adobe_csv([row], csv_path)

                stats = val_res["stats"]
                blur_txt = f" | blur={stats['blur_effect']}" if stats.get("blur_effect") is not None else ""
                halo_txt = f" | halo={stats['halo_score']}" if stats.get("halo_score") is not None else ""
                self.log(
                    f"  ✅ READY: {final_path.name} ({stats.get('megapixels')} MP, "
                    f"{stats.get('file_size_mb')} MB{blur_txt}{halo_txt}) | Cat #{category_id} | {len(keywords)} kw"
                )
                if val_res["warnings"]:
                    for w in val_res["warnings"]:
                        self.log(f"     ⚠️ {w}")

                validation_by_name[final_path.name] = val_res
                passed_records.append(val_res)

            except FileNotFoundError:
                self.log(f"  ⏭️  Skipping missing result asset (removed during run): {final_path.name}")
                manifest.mark_raw_removed(raw_hashes.get(orig_stem, ""), orig_stem, final_path.name)
                continue

        if passed_records:
            portfolio_index.save()

        return {
            "passed": len(passed_records),
            "skipped": skipped_count,
            "failed": max(0, len(pending_raw_images) - len(passed_records)),
            "ai_rejected": ai_rejected_count,
            "validation_by_name": validation_by_name,
        }

    def _process_videos_in_batch(
        self,
        folder: Path,
        raw_videos: List[Path],
        result_folder: Path,
        manifest: ManifestManager,
        cache_path: Path,
        stage_cache: Dict[str, Any],
        prompt_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process raw Google Flow (Veo) video clips through Adobe Stock's 5-stage video pipeline:
        [1/5] ffprobe/OpenCV preflight (5-60s, 1080p/4K exact res, FPS check)
        [2/5] Keyframe extraction (Start, t=5.0s Adobe thumbnail, End) + pHash dedup
        [3/5] 3-frame filmstrip Vision QC + 3-tier Video SEO + Step-1 prompt-pack naming (.mov/.mp4)
        [4/5] FFmpeg clean (-an strip audio, ProRes 422 HQ .mov / H.264 CBR, +faststart, optional FPS conform)
        [5/5] Final video validation, manifest, portfolio index, CSV & sheet items
        """
        self.log(f"\n🎬 Video Pipeline: Detected {len(raw_videos)} raw video clip(s) in '{folder.name}/raw'")

        raw_hashes: Dict[str, str] = {}
        pending_videos: List[Path] = []
        skipped_count = 0

        vid_ext = self.video_processor.target_output_extension()
        for vid in raw_videos:
            if not vid.exists():
                continue
            try:
                r_hash = calculate_file_hash(vid)
            except FileNotFoundError:
                continue
            except Exception:
                r_hash = ""
            raw_hashes[vid.stem] = r_hash

            existing_out = manifest.is_raw_already_processed(r_hash, vid.stem, result_folder)
            if not existing_out and result_folder.exists():
                for cand_ext in (vid_ext, ".mp4", ".mov"):
                    cand_name = sanitize_filename(vid.stem, ext=cand_ext, max_len=self.config.max_filename_chars)
                    if (result_folder / cand_name).exists():
                        existing_out = cand_name
                        break

            if existing_out:
                skipped_count += 1
                self.log(f"  ⏭️  Video already in result/: {vid.name} -> {existing_out} (skipping)")
            else:
                pending_videos.append(vid)

        if not pending_videos:
            self.log(f"✅ All {skipped_count} raw video(s) in '{folder.name}' are already in '{result_folder.name}/'.")
            return {"passed": 0, "skipped": skipped_count, "failed": 0, "ai_rejected": 0, "sheet_items": []}

        # [1/5] Raw Video Preflight (Duration, 1080p/4K Resolution, FPS)
        self.log(f"\n[1/5] Video Technical Preflight ({len(pending_videos)} new clip(s), {skipped_count} skipped)...")
        rejected_qa_folder = folder / "rejected_qa"
        preflight_passed: List[tuple] = []
        failed_count = 0

        for vid in pending_videos:
            probe = self.video_processor.probe_video(vid)
            vcheck = self.video_processor.validate_raw_video(probe)
            if not vcheck["passed"]:
                failed_count += 1
                self.log(f"  ❌ Video preflight FAILED for {vid.name}: {vcheck['errors']}")
                rejected_qa_folder.mkdir(parents=True, exist_ok=True)
                if vid.exists():
                    shutil.move(vid, rejected_qa_folder / vid.name)
                continue
            for w in vcheck["warnings"]:
                self.log(f"  ⚠️ {vid.name}: {w}")
            preflight_passed.append((vid, probe, vcheck))

        if not preflight_passed:
            return {"passed": 0, "skipped": skipped_count, "failed": failed_count, "ai_rejected": 0, "sheet_items": []}

        # [2/5] Keyframe Extraction (t=5.0s Adobe Thumbnail) + pHash Deduplication
        self.log(f"\n[2/5] Keyframe Extraction (Start / 5s Thumbnail / End) & Dedup...")
        tmp_root = folder / ".video_tmp"
        dup_folder = folder / "rejected_similar"
        portfolio_index = self._resolve_portfolio_index(folder)

        batch_phashes: List[tuple] = []
        dedup_passed: List[tuple] = []
        gate_rejected = 0

        try:
            for vid, probe, vcheck in preflight_passed:
                clip_tmp = tmp_root / vid.stem
                kf = self.video_processor.extract_key_frames(
                    vid,
                    out_dir=clip_tmp,
                    duration_sec=probe.get("duration_sec"),
                    check_sec=self.config.video_thumbnail_check_sec,
                )
                if not kf.get("ok"):
                    failed_count += 1
                    self.log(f"  ❌ Keyframe extraction failed for {vid.name}: {kf.get('error')}")
                    rejected_qa_folder.mkdir(parents=True, exist_ok=True)
                    if vid.exists():
                        shutil.move(vid, rejected_qa_folder / vid.name)
                    continue

                ph = str(kf.get("thumb_phash") or "")
                is_dup = False
                for prev_vid, prev_ph in batch_phashes:
                    dist = hamming_distance(ph, prev_ph)
                    if dist <= self.config.dedup_phash_threshold:
                        is_dup = True
                        failed_count += 1
                        dup_folder.mkdir(parents=True, exist_ok=True)
                        if vid.exists():
                            shutil.move(vid, dup_folder / vid.name)
                        self.log(f"  ⚠️ Video duplicate blocked: {vid.name} (5s thumb dist={dist} to {prev_vid.name})")
                        break
                if is_dup:
                    continue

                if getattr(self.config, "portfolio_dedup_enabled", True) and ph:
                    match = portfolio_index.find_similar_phash(
                        ph,
                        threshold=int(getattr(self.config, "portfolio_dedup_threshold", 9)),
                        exclude_batch=folder.name,
                        exclude_filename=None,
                    )
                    if match is not None:
                        prev_entry, dist = match
                        failed_count += 1
                        dup_folder.mkdir(parents=True, exist_ok=True)
                        if vid.exists():
                            shutil.move(vid, dup_folder / vid.name)
                        self.log(
                            f"  ⚠️ Portfolio video duplicate blocked: {vid.name} closely matches "
                            f"'{prev_entry.get('batch')}/{prev_entry.get('filename')}' (dist={dist})"
                        )
                        continue

                # Content gate on keyframes: visible generator watermark + fake lettering (Veo text)
                frame_paths = [kf.get("start_path"), kf.get("thumb_5s_path"), kf.get("end_path")]
                gate_problems: List[str] = []
                gate_hard = False
                if getattr(self.config, "watermark_check_enabled", True):
                    wm = detect_watermark_any(frame_paths)
                    if wm:
                        gate_problems.append(f"visible generator watermark bottom-right (score={wm.get('score')})")
                        gate_hard = gate_hard or bool(getattr(self.config, "watermark_reject", True))
                if getattr(self.config, "text_detection_enabled", True) and kf.get("thumb_5s_path"):
                    td = detect_text(
                        Path(kf["thumb_5s_path"]),
                        min_confidence=float(getattr(self.config, "text_min_confidence", 0.5)),
                    )
                    if td.get("has_text"):
                        gate_problems.append(f"text in 5s thumbnail: {', '.join(td['tokens'][:6])}")
                        gate_hard = gate_hard or bool(getattr(self.config, "text_reject", True))
                # Temporal QC: morph pop / flicker / jump mid-clip (the 3-frame filmstrip cannot see it)
                if getattr(self.config, "video_motion_qc_enabled", True):
                    mq = self.video_processor.motion_consistency(
                        vid,
                        duration_sec=probe.get("duration_sec"),
                        samples=int(getattr(self.config, "video_motion_qc_samples", 12)),
                        max_spike_ratio=float(getattr(self.config, "video_motion_qc_max_spike_ratio", 4.0)),
                    )
                    kf["motion_qc"] = mq
                    if mq.get("suspicious"):
                        self.log(
                            f"  ⚠️ {vid.name}: sudden frame jump at ~{mq.get('spike_at_sec')}s "
                            f"({mq.get('spike_ratio')}x the clip's normal motion) -> check for morphing/flicker at 100%."
                        )
                if gate_problems and gate_hard:
                    failed_count += 1
                    gate_rejected += 1
                    rejected_ai_dir = folder / "rejected_ai_qa"
                    rejected_ai_dir.mkdir(parents=True, exist_ok=True)
                    if vid.exists():
                        shutil.move(vid, rejected_ai_dir / vid.name)
                    self.log(f"  ❌ Video content gate REJECTED: {vid.name} -> {'; '.join(gate_problems)}")
                    continue
                for pr in gate_problems:
                    self.log(f"  ⚠️ {vid.name}: {pr}")

                batch_phashes.append((vid, ph))
                dedup_passed.append((vid, probe, vcheck, kf))

            # Max N variations per concept for video too (Adobe: > 3 similar = spam)
            max_vid_var = int(getattr(self.config, "video_max_variations_per_concept", 3) or 0)
            if (
                max_vid_var > 0
                and getattr(self.config, "enable_visual_clustering", True)
                and len(dedup_passed) > max_vid_var
            ):
                thumbs = {Path(item[3]["thumb_5s_path"]): item for item in dedup_passed if item[3].get("thumb_5s_path")}
                if len(thumbs) == len(dedup_passed):
                    cl = cluster_and_limit_variations(
                        list(thumbs.keys()),
                        max_per_cluster=max_vid_var,
                        min_good_matches=int(getattr(self.config, "orb_min_good_matches", 25)),
                        ratio_test=float(getattr(self.config, "orb_ratio_test", 0.75)),
                        min_match_ratio=float(getattr(self.config, "orb_min_match_ratio", 0.18)),
                    )
                    excess = {Path(x["path"]) for x in cl.get("excess_rejected", [])}
                    if excess:
                        kept_items = []
                        for tp, item in thumbs.items():
                            if tp in excess:
                                vid_x = item[0]
                                failed_count += 1
                                dup_folder.mkdir(parents=True, exist_ok=True)
                                if vid_x.exists():
                                    shutil.move(vid_x, dup_folder / vid_x.name)
                                self.log(f"  ⚠️ Max {max_vid_var} variations/concept exceeded: held back {vid_x.name}")
                            else:
                                kept_items.append(item)
                        dedup_passed = kept_items

            if not dedup_passed:
                return {"passed": 0, "skipped": skipped_count, "failed": failed_count, "ai_rejected": gate_rejected, "sheet_items": []}

            # [3/5] Vision QC + 3-Tier Video SEO Metadata
            self.log(f"\n[3/5] Video Filmstrip Vision QC & Adobe Stock SEO ({len(dedup_passed)} clip(s))...")
            cached_meta = stage_cache.setdefault("meta_by_stem", {})
            rejected_ai_folder = folder / "rejected_ai_qa"
            ai_rejected_count = gate_rejected
            deferred_count = 0
            qa_passed: List[tuple] = []

            for idx, (vid, probe, vcheck, kf) in enumerate(dedup_passed, start=1):
                r_hash = raw_hashes.get(vid.stem, "")
                cached_entry = cached_meta.get(vid.stem)

                has_live_vision = bool(
                    (self.config.enable_ai_qa or self.config.enable_vision_metadata)
                    and self.qa_auditor.llm.available_vision_providers()
                )
                if (
                    _is_reusable_vision_cache(cached_entry, has_live_vision=has_live_vision)
                    and cached_entry.get("raw_hash") == r_hash
                    and cached_entry.get("title")
                    and cached_entry.get("asset_type") == "video"
                ):
                    meta_res = dict(cached_entry)
                    self.log(f"  ♻️  Reusing cached Video QC+SEO [{idx}/{len(dedup_passed)}]: {vid.name} ✅")
                elif self.config.enable_ai_qa or self.config.enable_vision_metadata:
                    self.log(f"  🔎 [{idx}/{len(dedup_passed)}] Inspecting 3-frame filmstrip for '{vid.name}'...")
                    meta_res = self.qa_auditor.audit_and_generate_video_metadata(
                        filmstrip_path=kf["filmstrip_path"],
                        video_path=vid,
                        video_stats=probe,
                        prompt_hint=prompt_hint or folder.name,
                        log_callback=self.log,
                    )
                else:
                    local_meta = self.metadata_engine.generate_metadata_for_image(
                        vid, prompt_hint=prompt_hint or folder.name, asset_type="video"
                    )
                    meta_res = {
                        "passed": True,
                        "score": 1.0,
                        "reasons": ["Offline video metadata"],
                        "detected_issues": [],
                        "title": local_meta["title"],
                        "keywords": local_meta["keywords"],
                        "category_id": local_meta["category_id"],
                        "suggested_filename": sanitize_filename(
                            content_filename_stem(vid.stem, str(local_meta["title"])),
                            ext=vid_ext, max_len=self.config.max_filename_chars,
                        ),
                        "provider": "offline_local_metadata",
                    }

                if meta_res.get("deferred"):
                    deferred_count += 1
                    self.log(
                        f"  ⏸️  Vision QC unavailable (rate limit/outage): '{vid.name}' kept in raw/ for the next run "
                        "(no unchecked clip is exported)."
                    )
                    continue

                if self.config.enable_ai_qa and not meta_res.get("passed", True):
                    ai_rejected_count += 1
                    failed_count += 1
                    issues = ", ".join(meta_res.get("detected_issues") or meta_res.get("reasons") or ["Failed Video QC"])
                    self.log(f"  ❌ Video AI QC REJECTED '{vid.name}' (Score: {meta_res.get('score')}): {issues}")
                    rejected_ai_folder.mkdir(parents=True, exist_ok=True)
                    if vid.exists():
                        shutil.move(vid, rejected_ai_folder / vid.name)
                    continue

                self.log(
                    f"  ✅ Video QC PASSED ({meta_res.get('provider')}, score={meta_res.get('score')}): "
                    f"\"{meta_res.get('title')}\" | {len(meta_res.get('keywords', []))} kw"
                )
                new_is_fallback = str(meta_res.get("provider", "")).lower().startswith("fallback_local")
                old_is_real = _is_reusable_vision_cache(cached_entry, has_live_vision=True) and (
                    cached_entry.get("raw_hash") == r_hash
                )
                if not (new_is_fallback and old_is_real):
                    cached_meta[vid.stem] = {
                        **meta_res,
                        "asset_type": "video",
                        "raw_hash": r_hash,
                    }
                    _save_stage_cache(cache_path, stage_cache)
                qa_passed.append((vid, probe, vcheck, kf, meta_res))

            if not qa_passed:
                return {
                    "passed": 0,
                    "skipped": skipped_count,
                    "failed": failed_count,
                    "ai_rejected": ai_rejected_count,
                    "sheet_items": [],
                }

            # [4/5] FFmpeg Clean (-an, ProRes 422 HQ .mov / H.264 CBR, +faststart) & Auto Prompt-Pack Naming
            result_folder.mkdir(parents=True, exist_ok=True)
            self.log(f"\n[4/5] FFmpeg Audio Strip & Adobe Stock Video Normalization -> {result_folder}...")
            prompt_entries = self._load_prompt_entries_for_folder(folder)
            claimed_filenames: Set[str] = set()
            csv_path = result_folder / "adobe_stock_metadata.csv"
            sheet_dir = folder / ".video_qa_frames"
            sheet_items: List[Dict[str, Any]] = []
            passed_count = 0

            for vid, probe, vcheck, kf, meta in qa_passed:
                preferred_name = meta.get("suggested_filename") or sanitize_filename(
                    content_filename_stem(vid.stem, str(meta.get("title", ""))),
                    ext=vid_ext, max_len=self.config.max_filename_chars,
                )
                preferred_stem = Path(preferred_name).stem

                matched_prompt = match_prompt_filename_stem(
                    title=str(meta.get("title", "")),
                    keywords=list(meta.get("keywords", [])),
                    orig_stem=vid.stem,
                    folder_name=folder.name,
                    asset_type="video",
                    prompt_entries=prompt_entries,
                    vision_slug=preferred_stem,
                )
                vid_prompt_text = ""
                if matched_prompt is not None:
                    matched_stem, vid_entry, match_score = matched_prompt
                    vid_prompt_text = _prompt_text_of(vid_entry)
                    preferred_stem = matched_stem
                    matched_filename = sanitize_filename(
                        preferred_stem, ext=vid_ext, max_len=self.config.max_filename_chars
                    )
                    meta["suggested_filename"] = matched_filename
                    if vid.stem in cached_meta:
                        cached_meta[vid.stem]["suggested_filename"] = matched_filename
                        _save_stage_cache(cache_path, stage_cache)
                    self.log(f"  🎯 Matched Step-1 video prompt naming: '{vid.stem}' -> '{matched_filename}' (score={match_score})")

                clean_filename = sanitize_filename(preferred_stem, ext=vid_ext, max_len=self.config.max_filename_chars)
                target_out = result_folder / clean_filename
                collision_idx = 1
                while target_out.exists() or target_out.name in claimed_filenames:
                    suffix = f"_{collision_idx}"
                    stem_len = self.config.max_filename_chars - len(vid_ext) - len(suffix)
                    safe_stem = sanitize_filename(preferred_stem, ext="", max_len=stem_len).rstrip("_-")
                    target_out = result_folder / f"{safe_stem}{suffix}{vid_ext}"
                    collision_idx += 1
                claimed_filenames.add(target_out.name)

                target_fps = vcheck.get("target_fps") if vcheck.get("needs_fps_conform") else None
                ok_clean, msg = self.video_processor.clean_video_for_adobe(
                    vid, target_out, probe=probe, target_fps=target_fps, log_callback=self.log
                )
                if not ok_clean:
                    failed_count += 1
                    self.log(f"  ❌ Video clean FAILED for {vid.name}: {msg}")
                    continue

                # [5/5] Final Technical Audit, Manifest, Portfolio Index & CSV
                out_probe = self.video_processor.probe_video(target_out)
                val_res = self.video_processor.validate_output_video(
                    target_out, out_probe, thumb_iqa=kf.get("thumb_iqa")
                )
                if not val_res["is_valid"]:
                    failed_count += 1
                    self.log(f"  ❌ Output video validation FAILED for {target_out.name}: {val_res['errors']}")
                    rejected_qa_folder.mkdir(parents=True, exist_ok=True)
                    if target_out.exists():
                        shutil.move(target_out, rejected_qa_folder / target_out.name)
                    continue

                title = meta.get("title", "")
                keywords = meta.get("keywords", [])
                category_id = meta.get("category_id", 8)

                # Adobe Stock gen-AI rulebook on video metadata (before CSV)
                title, keywords, md_warn = audit_metadata(
                    title, keywords, content_type="video", max_keywords=self.config.max_keywords
                )
                title, keywords, md_ok, junk_warn = repair_metadata(
                    title, keywords, fallback_texts=[vid_prompt_text, prompt_hint or ""],
                    asset_type="video", max_title_chars=self.config.max_title_chars,
                )
                md_warn = list(md_warn) + junk_warn
                if not md_ok:
                    failed_count += 1
                    self.log(
                        f"  ❌ Generic metadata BLOCKED for {target_out.name} (title '{title}'): "
                        "moved to rejected_metadata/ — re-run with Vision metadata or a matching Step-1 prompt."
                    )
                    _safe_quarantine(target_out, folder / "rejected_metadata")
                    continue
                category_id = LocalMetadataEngine.reconcile_category(
                    category_id, title, "video", (find_event_for_folder(folder.name) or {}).get("category", "")
                )
                keywords = prioritize_keywords(
                    keywords, load_json(portfolio_index.path.parent / KEYWORD_PERFORMANCE_FILENAME)
                )
                val_res["warnings"].extend(md_warn)
                _vup = video_upscale_risk(int(probe.get("height") or 0), int(out_probe.get("height") or 0))
                if _vup:
                    val_res["warnings"].append(_vup)

                kw_match = portfolio_index.find_keyword_overlap(
                    keywords,
                    threshold=float(getattr(self.config, "max_keyword_overlap_ratio", 0.65)),
                    exclude_filename=target_out.name,
                )
                if kw_match is not None:
                    prev_entry, ratio = kw_match
                    val_res["warnings"].append(
                        f"High keyword overlap ({int(ratio * 100)}%) with '{prev_entry.get('batch')}/{prev_entry.get('filename')}' — diversify SEO keywords."
                    )

                f_hash = calculate_file_hash(target_out)
                manifest.record_asset(
                    file_hash=f_hash,
                    original_name=vid.stem,
                    output_name=target_out.name,
                    asset_type="video",
                    dimensions=(out_probe.get("width", 0), out_probe.get("height", 0)),
                    megapixels=round((out_probe.get("width", 0) * out_probe.get("height", 0)) / 1_000_000, 2),
                    file_size_mb=out_probe.get("file_size_mb", 0.0),
                    prompt=vid_prompt_text or prompt_hint or folder.name,
                    title=title,
                    keywords=keywords,
                    category_id=category_id,
                    raw_hash=raw_hashes.get(vid.stem, ""),
                    extra={
                        "duration_sec": out_probe.get("duration_sec"),
                        "fps": out_probe.get("fps"),
                        "bitrate_mbps": out_probe.get("bitrate_mbps"),
                        "video_codec": out_probe.get("video_codec"),
                        "has_audio": out_probe.get("has_audio"),
                        "orientation": out_probe.get("orientation"),
                    },
                )
                portfolio_index.record_asset(
                    filename=target_out.name,
                    batch=folder.name,
                    phash=str(kf.get("thumb_phash") or ""),
                    keywords=keywords,
                    clip_vec=None,
                )
                if self.config.export_csv:
                    MetadataEngine.export_adobe_csv(
                        [{
                            "filename": target_out.name,
                            "title": title,
                            "keywords": keywords,
                            "category_id": category_id,
                            "releases": "",
                        }],
                        csv_path,
                    )

                # Copy key frames into persistent preview dir for QA sheet before temp cleanup
                sheet_dir.mkdir(parents=True, exist_ok=True)
                s_dst = sheet_dir / f"{target_out.stem}_start.jpg"
                m_dst = sheet_dir / f"{target_out.stem}_5s.jpg"
                e_dst = sheet_dir / f"{target_out.stem}_end.jpg"
                shutil.copy2(kf["start_path"], s_dst)
                shutil.copy2(kf["thumb_5s_path"], m_dst)
                shutil.copy2(kf["end_path"], e_dst)
                sheet_items.append({
                    "filename": target_out.name,
                    "start_path": s_dst,
                    "thumb_5s_path": m_dst,
                    "end_path": e_dst,
                    "stats": val_res["stats"],
                    "warnings": val_res["warnings"],
                })

                passed_count += 1
                blur_txt = f" | 5s_blur={val_res['stats']['blur_effect']}" if val_res["stats"].get("blur_effect") is not None else ""
                br_txt = f" | {out_probe.get('bitrate_mbps')} Mbps" if out_probe.get("bitrate_mbps") is not None else ""
                audio_txt = "NO AUDIO ✅" if out_probe.get("has_audio") is False else "CHECK AUDIO"
                self.log(
                    f"  ✅ VIDEO READY: {target_out.name} ({out_probe.get('resolution')} {out_probe.get('resolution_label')}, "
                    f"{out_probe.get('fps')}fps, {out_probe.get('duration_sec')}s{br_txt}, {audio_txt}, "
                    f"{out_probe.get('file_size_mb')} MB{blur_txt}) | Cat #{category_id} | {len(keywords)} kw"
                )
                for w in val_res["warnings"]:
                    self.log(f"     ⚠️ {w}")

            if passed_count > 0:
                portfolio_index.save()

            return {
                "passed": passed_count,
                "skipped": skipped_count,
                "failed": failed_count,
                "ai_rejected": ai_rejected_count,
                "sheet_items": sheet_items,
            }
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    def print_submission_checklist(self):
        """Prints a high-visibility reminder of the Adobe Stock Contributor upload requirements."""
        self.log("\n==================================================")
        self.log("📋 ADOBE STOCK SUBMISSION CHECKLIST (MANDATORY)")
        self.log("==================================================")
        self.log("When uploading to https://contributor.stock.adobe.com/:")
        self.log(" 1. 📄 Upload 'adobe_stock_metadata.csv' to auto-fill Title, Keywords & Category.")
        self.log(" 2. ☑️ Check: 'Created using generative AI tools' (MANDATORY for AI images & videos)")
        self.log(" 3. ☑️ Check: 'People and Property are fictional' (If depicting fictional subjects)")
        self.log(" 4. 🎬 Videos: Verify zero audio track, 5-60s duration & crisp t=5s thumbnail frame.")
        self.log(" 5. 🔍 Inspect images at 100% zoom before clicking 'Submit for Review'.")
        self.log("==================================================\n")
