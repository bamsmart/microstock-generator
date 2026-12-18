"""
Free-Tier Vision Quality Auditor & Adobe Stock SEO Metadata Engine (Step 4).

Combines AI Quality Inspection + Commercial SEO Metadata Generation in a SINGLE
Free-Tier Vision API call (saving 50% of daily free quota):
  Primary  : Google AI Studio Gemini Flash Free Tier
  Fallback : OpenRouter Vision (:free)
  Offline  : Graceful fallback to LocalMetadataEngine (no crash if no API key)

Checks for:
  - Extra fingers / deformed hands / distorted faces or eyes
  - Gibberish text / fake letters / accidental watermarks or logos
  - Melting objects / broken perspective / severe AI artifacts

Generates Adobe-compliant metadata:
  - Title (<= 70 chars, no commas, no AI buzzwords or brands)
  - 35-49 Keywords ordered by relevance (top 10 most important first)
  - Official Adobe Stock Category ID (1-21)
  - Clean SEO Filename slug (<= 30 chars)
"""

import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageOps

from .categories import ADOBE_STOCK_CATEGORIES, normalize_category_id
from .compliance import GENERIC_FILLER_KEYWORDS, lint_keywords, lint_title, sanitize_filename
from .config import PipelineConfig
from .llm_router import FreeTierLLMRouter
from .local_metadata import LocalMetadataEngine
from .metadata_hygiene import clean_filename_hint, content_filename_stem, repair_metadata


class VisionQAAuditor:
    def __init__(self, config: PipelineConfig, llm_router: Optional[FreeTierLLMRouter] = None):
        self.config = config
        self.llm = llm_router or FreeTierLLMRouter(
            gemini_model=config.gemini_text_model,
            gemini_fallback_models=config.gemini_fallback_models,
            groq_model=config.groq_model,
            groq_vision_model=config.groq_vision_model,
            nvidia_text_model=config.nvidia_text_model,
            nvidia_vision_model=config.nvidia_vision_model,
            github_text_model=config.github_text_model,
            github_vision_model=config.github_vision_model,
            mistral_model=config.mistral_model,
            openrouter_text_model=config.openrouter_text_model,
            openrouter_vision_model=config.openrouter_vision_model,
            min_delay_sec=config.free_tier_delay_sec,
        )

    @staticmethod
    def _prepare_thumbnail_bytes(image_path: Path, max_dim: int = 1024) -> bytes:
        with Image.open(image_path) as raw_img:
            img = ImageOps.exif_transpose(raw_img).convert("RGB")
            img.thumbnail((max_dim, max_dim))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            return buf.getvalue()

    @staticmethod
    def _pick_detail_tiles(rgb: "Image.Image", n: int, tile: int = 512) -> List[tuple]:
        """Top-n non-overlapping native-resolution tiles by Laplacian variance (where AI defects show at 100%)."""
        import numpy as np

        w, h = rgb.size
        if n <= 0 or w < tile * 2 or h < tile * 2:
            return []
        gray = np.asarray(rgb.convert("L"), dtype=np.float32)
        lap = np.abs(
            gray[1:-1, 1:-1] * 4 - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
        )
        step = tile // 2
        scored = []
        for y in range(0, h - tile + 1, step):
            for x in range(0, w - tile + 1, step):
                region = lap[y:min(y + tile, lap.shape[0]), x:min(x + tile, lap.shape[1])]
                scored.append((float(region.var()) if region.size else 0.0, x, y))
        scored.sort(reverse=True)
        picks: List[tuple] = []
        for _, x, y in scored:
            if all(abs(x - px) >= tile or abs(y - py) >= tile for px, py in picks):
                picks.append((x, y))
            if len(picks) >= n:
                break
        return [(x, y, x + tile, y + tile) for x, y in picks]

    def _prepare_inspection_bytes(self, image_path: Path, n_crops: int) -> Tuple[bytes, int]:
        """
        Full image (<=1024 px) + n native 100%-zoom detail crops side by side in ONE JPEG,
        so a single free-tier vision call sees what reviewers see at 100% zoom.
        Returns (jpeg_bytes, crops_used).
        """
        with Image.open(image_path) as raw_img:
            full = ImageOps.exif_transpose(raw_img).convert("RGB")
        boxes = self._pick_detail_tiles(full, n_crops)
        thumb = full.copy()
        thumb.thumbnail((1024, 1024))
        if not boxes:
            buf = io.BytesIO()
            thumb.save(buf, format="JPEG", quality=85)
            return buf.getvalue(), 0
        # Keep composite height equal to thumb.height so landscape 3:2 images never get a
        # solid black dead-space block at the bottom (which free Vision models misread as corruption).
        tile = max(256, thumb.height // len(boxes))
        height = thumb.height
        sheet = Image.new("RGB", (thumb.width + 12 + tile, height), (32, 32, 32))
        sheet.paste(thumb, (0, 0))
        for i, box in enumerate(boxes):
            crop = full.crop(box).resize((tile, tile), Image.Resampling.LANCZOS)
            y_pos = min(i * tile, max(0, height - tile))
            sheet.paste(crop, (thumb.width + 12, y_pos))
        buf = io.BytesIO()
        sheet.save(buf, format="JPEG", quality=88)
        return buf.getvalue(), len(boxes)

    def audit_and_generate_metadata(
        self,
        image_path: Path,
        asset_type: str = "scene",
        prompt_hint: Optional[str] = None,
        quant_metrics: Optional[Dict[str, Any]] = None,
        log_callback=None,
    ) -> Dict[str, Any]:
        """
        Single-call Free-Tier Vision QC + Adobe Stock SEO Metadata generator.
        Falls back gracefully to LocalMetadataEngine if no free-tier vision key is configured.
        """
        # Combine folder context + individual filename stem so offline fallback is specific per image
        folder_hint = prompt_hint or image_path.parent.name.replace("_result", "").replace("_upscaled", "")
        if folder_hint.lower() in ("raw", "result", "upscaled", "input", "microstock_generator", "microstock-generator", ""):
            folder_hint = ""
        # Default tool/camera names (Gemini_Generated_Image_<hash>, IMG_0001) are ignored: metadata must
        # come from the picture or the Step-1 prompt, never from the file name.
        file_hint = clean_filename_hint(image_path.stem)
        theme_hint = f"{folder_hint} {file_hint}".strip() if folder_hint and folder_hint.lower() not in file_hint.lower() else (file_hint or folder_hint or "commercial stock")

        # If no Vision API key is set, bypass AI QC and fall back to offline metadata
        if not self.llm.available_vision_providers():
            cat_id, cat_name = LocalMetadataEngine.infer_category(theme_hint)
            title = LocalMetadataEngine.generate_title(
                theme_hint, asset_type=asset_type, max_chars=self.config.max_title_chars
            )
            keywords = LocalMetadataEngine.generate_keywords(
                theme_hint, asset_type=asset_type, max_count=self.config.max_keywords
            )
            out_ext = ".png" if asset_type == "isolated" else ".jpg"
            return {
                "passed": True,
                "score": 1.0,
                "detected_issues": [],
                "reasons": ["Vision AI bypassed (no GEMINI_API_KEY, GROQ_API_KEY, NVIDIA_API_KEY, GITHUB_TOKEN, or OPENROUTER_API_KEY in .env)."],
                "title": title,
                "keywords": keywords,
                "category_id": cat_id,
                "category_name": cat_name,
                "suggested_filename": sanitize_filename(content_filename_stem(image_path.stem, title), ext=out_ext, max_len=self.config.max_filename_chars),
                "provider": "offline_local_metadata",
            }

        crops_used = 0
        try:
            n_crops = int(getattr(self.config, "qa_detail_crops", 0) or 0)
            if n_crops > 0:
                thumb_bytes, crops_used = self._prepare_inspection_bytes(image_path, n_crops)
            else:
                thumb_bytes = self._prepare_thumbnail_bytes(image_path)
        except Exception as e:
            return {
                "passed": False,
                "score": 0.0,
                "detected_issues": [f"Image read error: {e}"],
                "reasons": ["Could not open image for Vision QC."],
                "title": "",
                "keywords": [],
                "category_id": 8,
                "category_name": ADOBE_STOCK_CATEGORIES[8],
                "suggested_filename": image_path.name,
                "provider": "error",
            }

        categories_ref = ", ".join(f"{k}:{v}" for k, v in ADOBE_STOCK_CATEGORIES.items())

        system_prompt = (
            "You are a Top-1% Adobe Stock Microstock SEO Consultant AND Senior Asset Quality Inspector.\n"
            "Your metadata directly determines whether this asset ranks on Page 1 and earns commercial sales.\n"
            "Perform TWO tasks in ONE strict JSON response:\n\n"
            "TASK 1 — COMMERCIAL QUALITY AUDIT (100% ZOOM ADOBE STOCK STANDARDS):\n"
            "Inspect the image rigorously for defects that trigger Adobe Stock 'Quality Issues' rejections:\n"
            "  - Exposure & Noise: Blown highlights, crushed shadows, dirty gray patches/gradients in white backdrops, color banding, or digital noise/grain.\n"
            "  - Focus & Artifacts: Soft focus, blurry silhouette edges, waxy/plastic over-smoothing, melting objects, or broken perspective.\n"
            "  - Isolated Cutout Integrity (CRITICAL if ISOLATED): Messy cast/drop shadows, translucent/fuzzy edges, color halos/fringing, cropped edges touching the frame border, or interior pixel gaps.\n"
            "  - Legal / Anatomy / Text: Extra fingers, distorted faces, garbled pseudo-text, logos, or watermarks.\n"
            "  - Exposure Balance: Underexposed muddy midtones, large clipped black or white areas without detail "
            "(dark #000000 VFX overlays and isolated white cutouts are intentional and OK).\n"
            "  - Commercial Appeal: Reject generic, cliche or purposeless compositions a designer would not license "
            "(Adobe 'low commercial appeal'): no clear subject, awkward crop, cluttered frame, or no usable copy space for scenes.\n"
            "  - Quantitative Pre-Checks: Factor in any supplied quantitative measurement warnings (reject if multiple warnings or borderline softness/dirty background are visible).\n"
            "Set 'passed': false if any clear technical, cutout, or commercial defect exists (score < 0.78).\n\n"
            "TASK 2 — ULTRA-SPECIFIC ADOBE STOCK SEO METADATA (describe ONLY what is visually present):\n"
            "  1. 'title' (max 65 chars, complete words only, plain English phrase, NO commas, NO brand names, NO AI buzzwords):\n"
            "     Put the most-searched subject phrase FIRST; every content word in the title must also appear in keywords #1-#10.\n"
            "     Use the high-converting Adobe Stock formula:\n"
            "     [Specific Style/Material] + [Exact Main Subject] + [Key Visual Detail/Color] + [Setting/Copy Space or Isolated]\n"
            "     CRITICAL FOR ISOLATED PNG: Final file is a TRANSPARENT RGBA PNG — NEVER write 'on white background' or 'white background' in the title.\n"
            "     BAD (too generic): 'Modern office desk scene' or 'Blue object isolated on white background'\n"
            "     GOOD (scene): 'Sunlit oak desk with matte ceramic coffee mug and linen notebook'\n"
            "     GOOD (isolated): 'Ornate navy and antique gold Venetian masquerade mask isolated'\n\n"
            "  2. 'keywords' (array of 25-35 lowercase English keywords, ALL truly relevant, STRICTLY ORDERED by search weight; "
            "fewer accurate keywords rank better than padding — irrelevant tags count as keyword spam):\n"
            "     - Slots #1 to #10 (CRITICAL — highest Adobe Stock algorithm weight):\n"
            "       Exact literal subject nouns, primary object, exact material/craftsmanship, seasonal/event context (if relevant), and 'isolated' / 'transparent cutout' (for PNGs).\n"
            "       NEVER put vague words or 'white background' in slots #1-#10 of a transparent PNG.\n"
            "     - Slots #11 to #25 (Visual Specifics):\n"
            "       Exact colors (e.g. 'espresso brown', 'midnight navy', 'antique gold'), materials/textures\n"
            "       (e.g. 'embossed leather', 'brushed brass', 'carved walnut', 'travertine'), lighting ('studio lighting',\n"
            "       'morning sunlight'), and framing ('isolated', 'cutout', 'overhead', 'copy space').\n"
            "     - Slots #26 to #35 (Buyer Intent, Concepts & Commercial Use Cases):\n"
            "       Concepts the image communicates (e.g. 'growth', 'wellness', 'sustainability', 'celebration', 'trust') and\n"
            "       specific design uses (e.g. 'book cover', 'poster design', 'luxury branding', 'invitation',\n"
            "       'packaging', 'hero banner', 'e-commerce', 'editorial', 'event graphic', 'greeting card').\n"
            "     - STRICTLY FORBIDDEN generic filler words: 'beautiful', 'nice', 'amazing', 'creative', 'artistic',\n"
            "       'visual', 'element', 'object', 'item', 'image', 'picture', 'high quality', 'high resolution',\n"
            "       'photorealistic', '8k', '4k', 'generative ai', 'midjourney'.\n\n"
            f"  3. 'category_id': Exact integer 1-21 from Adobe Stock taxonomy: {categories_ref}.\n"
            "  4. 'filename_slug': Specific descriptive snake_case slug of the main subject (max 22 chars, ASCII only).\n\n"
            "Respond ONLY in valid JSON with this exact schema:\n"
            "{\n"
            '  "passed": true,\n'
            '  "score": 0.92,\n'
            '  "detected_issues": [],\n'
            '  "reasons": ["Sharp commercial focus, natural lighting, clean copy space"],\n'
            '  "title": "Minimalist travertine stone podium with palm leaf shadow on beige wall",\n'
            '  "keywords": ["podium", "travertine", "product display", "cosmetic backdrop", "minimalist", ...],\n'
            '  "category_id": 8,\n'
            '  "filename_slug": "travertine_podium_beige"\n'
            "}"
        )

        quant_summary = ""
        if isinstance(quant_metrics, dict) and quant_metrics.get("llm_context_summary"):
            quant_summary = f" Quantitative pre-checks: {quant_metrics['llm_context_summary']}."

        user_prompt = (
            f"Asset type: {asset_type.upper()} "
            f"({'isolated cutout on white/transparent background' if asset_type == 'isolated' else 'full-scene photograph/backdrop'}). "
            f"Context hint: {theme_hint}.{quant_summary} Evaluate quality and generate Adobe Stock SEO metadata."
        )
        if crops_used:
            user_prompt += (
                f" LAYOUT: the LEFT panel is the whole image downscaled; the {crops_used} RIGHT panel(s) are "
                "native 100%-zoom crops of the most detailed areas. Judge sharpness, waxy/plastic texture, "
                "garbled text, warped hands and GAN crosshatch on the RIGHT crops (that is what the reviewer sees). "
                "Write title/keywords from the LEFT panel only."
            )

        data, provider = self.llm.analyze_image_json(
            image_bytes=thumb_bytes,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            mime_type="image/jpeg",
            log_callback=log_callback,
            gemini_model=self.config.gemini_qc_model,
        )

        out_ext = ".png" if asset_type == "isolated" else ".jpg"

        if not data:
            # Graceful fallback if all free-tier providers hit rate limits
            cat_id, cat_name = LocalMetadataEngine.infer_category(theme_hint)
            title = LocalMetadataEngine.generate_title(
                theme_hint, asset_type=asset_type, max_chars=self.config.max_title_chars
            )
            keywords = LocalMetadataEngine.generate_keywords(
                theme_hint, asset_type=asset_type, max_count=self.config.max_keywords
            )
            return {
                "passed": True,
                "score": 0.85,
                "detected_issues": [],
                "reasons": [f"Vision API unavailable ({provider}); fell back to local metadata."],
                "deferred": bool(getattr(self.config, "defer_on_vision_outage", False)),
                "title": title,
                "keywords": keywords,
                "category_id": cat_id,
                "category_name": cat_name,
                "suggested_filename": sanitize_filename(content_filename_stem(image_path.stem, title), ext=out_ext, max_len=self.config.max_filename_chars),
                "provider": f"fallback_local ({provider})",
            }

        # Lint & enforce Adobe Stock compliance rules on LLM output
        raw_title = str(data.get("title", "")).strip() or LocalMetadataEngine.generate_title(theme_hint, asset_type=asset_type)
        if asset_type == "isolated":
            # Transparent RGBA PNGs must not claim "on white background" in SEO title
            raw_title = re.sub(r"\b(?:on\s+(?:a\s+|pure\s+|solid\s+)?)?white\s+background\b", "", raw_title, flags=re.I)
            raw_title = re.sub(r"\s{2,}", " ", raw_title).strip(" ,.-")
            if raw_title and "isolated" not in raw_title.lower() and len(raw_title) <= self.config.max_title_chars - 9:
                raw_title = f"{raw_title} isolated"
        clean_title, _ = lint_title(raw_title, max_chars=self.config.max_title_chars)

        raw_kw = data.get("keywords", [])
        if isinstance(raw_kw, str):
            raw_kw = [k.strip() for k in raw_kw.split(",") if k.strip()]
        clean_kw, _ = lint_keywords(list(raw_kw), max_count=self.config.max_keywords)
        if asset_type == "isolated":
            clean_kw = [k for k in clean_kw if k not in ("white background", "pure white background", "on white background")]
            if "transparent cutout" not in clean_kw and len(clean_kw) < self.config.max_keywords:
                # Appended, not forced into the top 10: the same tag in every file's top slots made
                # isolated metadata look alike across the portfolio.
                clean_kw.append("transparent cutout")
        # Strip weak generic filler words so top Adobe Stock keyword slots stay razor-specific
        specific_kw = [k for k in clean_kw if k not in GENERIC_FILLER_KEYWORDS]
        if len(specific_kw) >= 15:
            clean_kw = specific_kw
        if len(clean_kw) < self.config.min_keywords:
            fallback_kw = LocalMetadataEngine.generate_keywords(
                clean_title or theme_hint, asset_type=asset_type, max_count=self.config.max_keywords
            )
            banned_iso = {"white background", "pure white background", "on white background"} if asset_type == "isolated" else set()
            # Only pad with keywords that share a word with the title or Step-1 context:
            # unrelated filler tags are treated as keyword spam and lower Adobe search ranking.
            relevant_words = set(re.findall(r"[a-z]{3,}", f"{clean_title} {theme_hint} {' '.join(clean_kw[:10])}".lower()))
            for k in fallback_kw:
                if (
                    k not in clean_kw
                    and k not in GENERIC_FILLER_KEYWORDS
                    and k not in banned_iso
                    and set(re.findall(r"[a-z]{3,}", k.lower())) & relevant_words
                    and len(clean_kw) < self.config.max_keywords
                ):
                    clean_kw.append(k)

        cat_id = normalize_category_id(data.get("category_id", 8))
        cat_name = ADOBE_STOCK_CATEGORIES[cat_id]

        # Generic / file-derived metadata gate ("Generated Image <hash>" never reaches Adobe Stock)
        clean_title, clean_kw, _, _ = repair_metadata(
            clean_title, clean_kw, fallback_texts=[folder_hint, file_hint],
            asset_type=asset_type, max_title_chars=self.config.max_title_chars,
        )
        raw_slug = content_filename_stem(
            image_path.stem, clean_title, str(data.get("filename_slug", "")).strip()
        )
        suggested_filename = sanitize_filename(raw_slug, ext=out_ext, max_len=self.config.max_filename_chars)

        score = float(data.get("score", 0.9))
        detected_issues = [str(x).strip() for x in (data.get("detected_issues") or []) if str(x).strip()]
        passed = bool(data.get("passed", True)) and score >= 0.78 and len(detected_issues) == 0

        return {
            "passed": passed,
            "score": round(score, 2),
            "detected_issues": detected_issues,
            "reasons": list(data.get("reasons", [])),
            "title": clean_title,
            "keywords": clean_kw,
            "category_id": cat_id,
            "category_name": cat_name,
            "suggested_filename": suggested_filename,
            "provider": provider,
        }

    def audit_image(self, image_path: Path, prompt_hint: Optional[str] = None) -> Dict[str, Any]:
        """Backward-compatible wrapper returning QC fields."""
        res = self.audit_and_generate_metadata(image_path, asset_type="scene", prompt_hint=prompt_hint)
        return {
            "passed": res["passed"],
            "score": res["score"],
            "reasons": res["reasons"],
            "detected_issues": res["detected_issues"],
        }

    def audit_and_generate_video_metadata(
        self,
        filmstrip_path: Path,
        video_path: Path,
        video_stats: Optional[Dict[str, Any]] = None,
        prompt_hint: Optional[str] = None,
        log_callback=None,
    ) -> Dict[str, Any]:
        """
        Single-call Free-Tier Vision QC + 3-Tier Adobe Stock Video SEO Metadata
        using a 3-frame filmstrip (Start | 5.0s Adobe Thumbnail | End).
        Falls back gracefully to LocalMetadataEngine(asset_type='video') when offline.
        """
        vid_ext = ".mov" if str(getattr(self.config, "video_export_profile", "prores_hq")).lower() == "prores_hq" else ".mp4"
        folder_hint = prompt_hint or video_path.parent.name.replace("_result", "").replace("_upscaled", "")
        if folder_hint.lower() in ("raw", "result", "upscaled", "input", "microstock_generator", "microstock-generator", ""):
            folder_hint = ""
        # Default tool/camera names (Gemini_Generated_Image_<hash>, IMG_0001) are ignored: metadata must
        # come from the picture or the Step-1 prompt, never from the file name.
        file_hint = clean_filename_hint(video_path.stem)
        theme_hint = (
            f"{folder_hint} {file_hint}".strip()
            if folder_hint and folder_hint.lower() not in file_hint.lower()
            else (file_hint or folder_hint or "commercial motion background")
        )

        if not self.llm.available_vision_providers():
            cat_id, cat_name = LocalMetadataEngine.infer_category(theme_hint, default_id=8)
            title = LocalMetadataEngine.generate_title(
                theme_hint, asset_type="video", max_chars=self.config.max_title_chars
            )
            keywords = LocalMetadataEngine.generate_keywords(
                theme_hint, asset_type="video", max_count=self.config.max_keywords
            )
            return {
                "passed": True,
                "score": 1.0,
                "detected_issues": [],
                "reasons": ["Vision AI bypassed (no GEMINI_API_KEY, GROQ_API_KEY, NVIDIA_API_KEY, GITHUB_TOKEN, or OPENROUTER_API_KEY in .env)."],
                "title": title,
                "keywords": keywords,
                "category_id": cat_id,
                "category_name": cat_name,
                "suggested_filename": sanitize_filename(
                    content_filename_stem(video_path.stem, title), ext=vid_ext, max_len=self.config.max_filename_chars
                ),
                "provider": "offline_local_metadata",
            }

        try:
            thumb_bytes = self._prepare_thumbnail_bytes(filmstrip_path, max_dim=1536)
        except Exception as e:
            return {
                "passed": False,
                "score": 0.0,
                "detected_issues": [f"Filmstrip read error: {e}"],
                "reasons": ["Could not open 3-frame video filmstrip for Vision QC."],
                "title": "",
                "keywords": [],
                "category_id": 8,
                "category_name": ADOBE_STOCK_CATEGORIES[8],
                "suggested_filename": sanitize_filename(
                    video_path.stem, ext=vid_ext, max_len=self.config.max_filename_chars
                ),
                "provider": "error",
            }

        categories_ref = ", ".join(f"{k}:{v}" for k, v in ADOBE_STOCK_CATEGORIES.items())
        vstats = video_stats or {}
        orient = vstats.get("orientation", "horizontal")
        dur = vstats.get("duration_sec", 8.0)
        res_str = vstats.get("resolution", "1920x1080")

        system_prompt = (
            "You are a Top-1% Adobe Stock Video SEO Consultant AND Senior Motion Footage QA Inspector.\n"
            "You are viewing a 3-panel horizontal filmstrip from ONE commercial video clip:\n"
            "  - LEFT panel: Start frame (~1.0s)\n"
            "  - CENTER panel (highlighted): Exact 5.0s frame — Adobe Stock automatically uses THIS frame as the search thumbnail!\n"
            "  - RIGHT panel: End frame (~1s before end)\n\n"
            "Perform TWO tasks in ONE strict JSON response:\n\n"
            "TASK 1 — VIDEO QUALITY & TEMPORAL CONSISTENCY AUDIT:\n"
            "  - 5th-Second Thumbnail Check (CRITICAL): Is the CENTER 5s panel crisp, balanced, and free of melting/morphing?\n"
            "  - Temporal Consistency: Do subjects remain physically coherent from Start -> 5s -> End without sudden morphing, "
            "weird extra limbs, flickering geometry, or scene cuts?\n"
            "  - Corner Watermarks & Garbled Text: Reject if ANY visible corner watermark/logo or garbled AI pseudo-text appears.\n"
            "  - VFX Overlays: If on black background, verify clean pure black background with zero gray patches.\n"
            "Set 'passed': false if any clear visual defect, morphing, garbled text, or visible watermark exists (score < 0.72).\n\n"
            "TASK 2 — 3-TIER ADOBE STOCK VIDEO SEO METADATA (35% Royalty Market):\n"
            "  1. 'title' (max 65 chars, complete words only, plain English phrase, NO commas, NO brands, NO '4k'/'hd'/'ai'):\n"
            "     Formula: [Motion/Camera] + [Exact Subject & Color/Material] + [Action/Mood] + [Use/Background]\n"
            "     GOOD: 'Slow flowing navy blue silk waves corporate motion background'\n"
            "     GOOD: 'Golden sparks rising on solid black background slow motion overlay'\n"
            "  2. 'keywords' (array of 25-35 lowercase English keywords, all truly relevant, strictly ordered by search weight):\n"
            "     - #1-#10: Exact subject, motion verb, format ('motion background', 'overlay', 'slow motion', 'aerial', 'podium').\n"
            "     - #11-#25: Colors, materials, lighting, camera move, orientation ('vertical', 'copy space', 'black background').\n"
            "     - #26-#35: Buyer intent ('corporate', 'presentation', 'screen blend', 'premiere', 'reels', 'e-commerce').\n"
            "     - NEVER include '4k', '8k', 'hd', 'ai generated', 'generative ai', 'veo', 'photorealistic', 'high quality'.\n"
            f"  3. 'category_id': Exact integer 1-21 from Adobe Stock taxonomy: {categories_ref}.\n"
            "  4. 'filename_slug': Specific descriptive snake_case slug (max 22 chars, ASCII only).\n\n"
            "Respond ONLY in valid JSON:\n"
            '{"passed": true, "score": 0.92, "detected_issues": [], '
            '"reasons": ["Sharp 5s thumbnail, consistent motion across frames, clean copy space"], '
            '"title": "...", "keywords": [...], "category_id": 8, "filename_slug": "navy_silk_motion_bg"}'
        )

        user_prompt = (
            f"Video clip info: orientation={orient}, resolution={res_str}, duration={dur}s. "
            f"Context hint: {theme_hint}. Audit Start/5s-Thumb/End frames and generate Adobe Stock Video SEO metadata."
        )

        data, provider = self.llm.analyze_image_json(
            image_bytes=thumb_bytes,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            mime_type="image/jpeg",
            log_callback=log_callback,
            gemini_model=self.config.gemini_qc_model,
        )

        if not data:
            cat_id, cat_name = LocalMetadataEngine.infer_category(theme_hint, default_id=8)
            title = LocalMetadataEngine.generate_title(
                theme_hint, asset_type="video", max_chars=self.config.max_title_chars
            )
            keywords = LocalMetadataEngine.generate_keywords(
                theme_hint, asset_type="video", max_count=self.config.max_keywords
            )
            return {
                "passed": True,
                "score": 0.85,
                "detected_issues": [],
                "reasons": [f"Vision API unavailable ({provider}); fell back to local video metadata."],
                "deferred": bool(getattr(self.config, "defer_on_vision_outage", False)),
                "title": title,
                "keywords": keywords,
                "category_id": cat_id,
                "category_name": cat_name,
                "suggested_filename": sanitize_filename(
                    content_filename_stem(video_path.stem, title), ext=vid_ext, max_len=self.config.max_filename_chars
                ),
                "provider": f"fallback_local ({provider})",
            }

        raw_title = str(data.get("title", "")).strip() or LocalMetadataEngine.generate_title(
            theme_hint, asset_type="video"
        )
        clean_title, _ = lint_title(raw_title, max_chars=self.config.max_title_chars)

        raw_kw = data.get("keywords", [])
        if isinstance(raw_kw, str):
            raw_kw = [k.strip() for k in raw_kw.split(",") if k.strip()]
        clean_kw, _ = lint_keywords(list(raw_kw), max_count=self.config.max_keywords)
        specific_kw = [k for k in clean_kw if k not in GENERIC_FILLER_KEYWORDS]
        if len(specific_kw) >= 15:
            clean_kw = specific_kw
        if len(clean_kw) < self.config.min_keywords:
            fallback_kw = LocalMetadataEngine.generate_keywords(
                clean_title or theme_hint, asset_type="video", max_count=self.config.max_keywords
            )
            for k in fallback_kw:
                if k not in clean_kw and k not in GENERIC_FILLER_KEYWORDS and len(clean_kw) < self.config.max_keywords:
                    clean_kw.append(k)

        cat_id = normalize_category_id(data.get("category_id", 8))
        cat_name = ADOBE_STOCK_CATEGORIES[cat_id]
        clean_title, clean_kw, _, _ = repair_metadata(
            clean_title, clean_kw, fallback_texts=[folder_hint, file_hint],
            asset_type="video", max_title_chars=self.config.max_title_chars,
        )
        raw_slug = content_filename_stem(
            video_path.stem, clean_title, str(data.get("filename_slug", "")).strip()
        )
        suggested_filename = sanitize_filename(raw_slug, ext=vid_ext, max_len=self.config.max_filename_chars)

        score = float(data.get("score", 0.9))
        passed = bool(data.get("passed", score >= 0.72))

        return {
            "passed": passed,
            "score": round(score, 2),
            "detected_issues": list(data.get("detected_issues", [])),
            "reasons": list(data.get("reasons", [])),
            "title": clean_title,
            "keywords": clean_kw,
            "category_id": cat_id,
            "category_name": cat_name,
            "suggested_filename": suggested_filename,
            "provider": provider,
        }
