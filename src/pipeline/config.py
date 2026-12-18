"""
Configuration loader and validator for Microstock Generator Pipeline.
Cross-Platform with intelligent defaults.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

try:
    import yaml
except ImportError:
    yaml = None

try:
    from dotenv import load_dotenv
    _project_env = Path(__file__).resolve().parent.parent.parent / ".env"
    if _project_env.exists():
        load_dotenv(dotenv_path=_project_env)
    else:
        load_dotenv(find_dotenv=False)
except Exception:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def get_default_base_dir() -> Path:
    """Return default desktop microstock directory, with graceful fallback if inaccessible."""
    desktop = Path.home() / "Desktop"
    if desktop.exists():
        target = desktop / "microstock_generator"
        try:
            target.mkdir(parents=True, exist_ok=True)
            return target
        except (PermissionError, OSError):
            pass
    fallback = PROJECT_ROOT / "input"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


@dataclass
class PipelineConfig:
    # Directories
    # Default base_dir is ~/Desktop/microstock_generator
    base_dir: Path = field(default_factory=get_default_base_dir)
    output_dir: Optional[Path] = None

    # Upscayl Binaries
    upscayl_bin: Optional[Path] = None
    models_dir: Optional[Path] = None
    skip_upscale: bool = False

    # Generation
    gen_model: str = "imagen-3.0-generate-002"
    aspect_ratio_isolated: str = "1:1"
    aspect_ratio_scene: str = "3:2"
    number_of_images: int = 4
    max_images_per_run: int = 20

    # Upscaling
    upscale_scale: int = 4
    skip_upscale_if_above_mp: float = 4.0
    target_max_megapixels: float = 9.0
    upscale_timeout_per_image_sec: int = 600
    pre_upscale_sharpen_enabled: bool = False
    pre_upscale_sharpen_laplacian_threshold: float = 300.0
    pre_upscale_sharpen_radius: float = 1.0
    pre_upscale_sharpen_amount: float = 0.5
    adaptive_upscale_scale: bool = True     # 2-4 MP sources use 2x (not 4x GAN): less invented texture
    model_isolated: str = "high-fidelity-4x"
    model_scene: str = "high-fidelity-4x"
    model_fallback: str = "high-fidelity-4x"

    # Segmentation & Postprocessing (PNG)
    remove_bg: bool = True               # Optional background removal toggle
    bg_output_dir: Optional[Path] = None # Optional separate folder for transparent cutouts
    bg_model: str = "birefnet-general-lite"
    fallback_bg_model: str = "isnet-general-use"
    flatten_white_matte: bool = True
    white_matte_threshold: int = 250
    alpha_low_cut: int = 40
    alpha_high_snap: int = 200
    guided_filter_radius: int = 3
    feather_radius: float = 0.8
    cleanup_stray_pixels: bool = True
    stray_pixel_min_area: int = 50
    color_decontaminate: bool = True
    use_pymatting_foreground: bool = True
    tight_crop: bool = True
    tight_crop_margin_pct: float = 0.03
    auto_reupscale_if_under_4mp: bool = True
    max_post_crop_enlarge: float = 1.25   # Max linear enlargement when the canvas is under 4 MP

    # Validation & QA (Adobe Stock Rules + Scientific IQA)
    min_megapixels: float = 4.0
    min_source_mp: float = 2.0            # Raw photo/scene below this is rejected before upscaling (0 = off)
    source_mp_reject: bool = True         # False = warning only
    max_megapixels: float = 100.0
    max_file_size_mb: float = 45.0
    max_filename_chars: int = 30
    srgb_enforcement: bool = True
    jpeg_quality: int = 95
    dedup_phash_threshold: int = 6
    max_blur_effect: float = 0.44
    max_noise_sigma: int = 12.0
    max_halo_score: float = 0.18
    generate_qa_contact_sheet: bool = True
    portfolio_dedup_enabled: bool = True
    portfolio_dedup_threshold: int = 9
    max_keyword_overlap_ratio: float = 0.65
    enable_quantitative_qc: bool = True
    quant_min_laplacian_var: float = 100.0
    quant_max_white_bg_std: float = 14.0
    quant_min_white_bg_mean: float = 235.0
    quant_max_white_bg_noise_var: float = 5.0
    quant_max_halo_intensity: float = 0.15
    quant_reject_on_critical: bool = True
    text_detection_enabled: bool = True   # OCR text-in-image gate (Apple Vision / Tesseract, skipped if neither)
    text_reject: bool = True              # True = move to rejected_qa, False = warning only
    text_min_confidence: float = 0.5
    watermark_check_enabled: bool = True  # Visible Gemini/Flow corner watermark gate (images + video frames)
    watermark_reject: bool = True         # True = reject, False = warning only
    enable_visual_clustering: bool = True
    max_variations_per_cluster: int = 3
    orb_min_good_matches: int = 25
    orb_ratio_test: float = 0.75
    orb_min_match_ratio: float = 0.18
    min_batch_concepts: int = 4
    enforce_batch_diversity: bool = False

    # Semantic Audit (Fase 4: OpenCLIP)
    semantic_audit_enabled: bool = True
    semantic_model_name: str = "ViT-B-32"
    semantic_pretrained: str = "laion2b_s34b_b79k"
    semantic_dup_threshold: float = 0.92
    min_keyword_relevance: float = 0.16
    semantic_prompt_threshold: float = 0.90   # Text cosine: new prompt subject vs. prompt history
    semantic_concept_threshold: float = 0.85  # Image cosine: same concept
    max_assets_per_concept: int = 3           # Per 30 days

    # Metadata & Compliance
    gemini_text_model: str = "gemini-3.8-flash"
    gemini_qc_model: str = "gemini-3.5-flash"  # Vision QC gate (non-lite); falls back to gemini_text_model
    gemini_fallback_models: List[str] = field(default_factory=lambda: ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"])
    groq_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    nvidia_text_model: str = "qwen/qwen3.8-27b"
    nvidia_vision_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    github_text_model: str = "openai/gpt-4o-mini"
    github_vision_model: str = "openai/gpt-4o-mini"
    mistral_model: str = "mistral-small-latest"
    openrouter_text_model: str = "openrouter/free"
    openrouter_vision_model: str = "openrouter/free"
    free_tier_delay_sec: float = 4.5
    enable_ai_qa: bool = True
    enable_vision_metadata: bool = True
    defer_on_vision_outage: bool = True   # All Vision providers failed/rate-limited -> keep asset in raw/ for next run
    qa_detail_crops: int = 2              # Extra 100%-zoom crops sent with the Vision QC thumbnail (0 = off)
    embed_iptc_metadata: bool = True
    max_title_chars: int = 70
    min_keywords: int = 25
    max_keywords: int = 49
    strip_forbidden_words: bool = True
    export_csv: bool = True

    # Research & Logging (Hybrid Workflow)
    prompts_dir: Optional[Path] = None   # None -> <base_dir>/prompts (default: ~/Desktop/microstock_generator/prompts)
    logs_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "logs")
    default_prompt_count: int = 12
    research_horizon_min_days: int = 90
    research_horizon_max_days: int = 120
    research_history_days: int = 120
    research_events_per_day: int = 2
    research_prompts_per_type: int = 2
    research_isolated_per_event: int = 3
    research_video_prompts_total: int = 2
    research_design_per_event: int = 3
    research_event_cooldown_days: int = 45
    research_event_horizon_min_days: int = 45
    research_event_horizon_max_days: int = 150

    # Market Signals & Niche Filter (Tasks 2-3, Adobe Stock API alternatives with hard quota caps)
    market_signals_enabled: bool = True
    market_signals_provider: str = "auto"  # "auto" | "pixabay" | "shutterstock" | "pexels" | "apify"
    market_signals_filter_enabled: bool = True
    market_signals_min_opportunity: float = 42.0
    market_signals_max_queries_per_run: int = 12
    market_signals_cache_ttl_hours: float = 24.0
    market_pixabay_max_per_min: int = 60
    market_pixabay_max_per_day: int = 300
    market_pixabay_max_per_month: int = 5000
    market_shutterstock_max_per_day: int = 15
    market_shutterstock_max_per_month: int = 400
    market_pexels_max_per_day: int = 500
    market_pexels_max_per_month: int = 15000
    market_apify_enabled: bool = False  # Opt-in only (uses monthly credit)
    market_apify_actor: str = "igolaizola~adobe-stock-scraper"
    market_apify_max_items: int = 15
    market_apify_max_per_day: int = 3
    market_apify_max_per_month: int = 25

    # Adobe Stock AI Director (Claude Code CLI, subscription-only billing)
    director_enabled: bool = True
    director_sheets: List[str] = field(default_factory=lambda: ["video", "scene"])
    director_model: str = "claude-opus-5-5"
    director_timeout_sec: int = 900
    director_effort: Optional[str] = None
    director_claude_bin: Optional[str] = None

    # Step 5: Adobe Stock SFTP Upload
    sftp_host: str = "sftp.contributor.adobestock.com"
    sftp_port: int = 22
    sftp_max_retries: int = 3
    staggered_upload_enabled: bool = False
    staggered_max_files_per_day: int = 5
    staggered_interval_hours: int = 24
    staggered_max_per_event_per_day: int = 2   # 0 = off
    upload_priority_by_event_date: bool = True  # Seasonal batches closest to their event go first
    upload_min_lead_days: int = 21              # Event batches closer than this are flagged as too late

    # Video Pipeline (Google Flow / Veo -> Adobe Stock 35% Royalty)
    ffmpeg_bin: Optional[Path] = None
    ffprobe_bin: Optional[Path] = None
    video_min_duration_sec: float = 5.0
    video_max_duration_sec: float = 60.0
    video_allowed_fps: List[float] = field(default_factory=lambda: [24.0, 25.0, 30.0, 50.0, 60.0])
    video_min_height_px: int = 1080
    video_allowed_resolutions: List[str] = field(
        default_factory=lambda: [
            "1920x1080", "2048x1080", "3840x2160", "4096x2160", "4096x2304",
            "1080x1920", "2160x3840", "2160x4096", "2304x4096",
        ]
    )
    video_max_file_size_mb: float = 3900.0
    video_strip_audio: bool = True
    video_export_profile: str = "prores_hq"  # "prores_hq" (Apple ProRes 422 HQ .mov, default), "h264_adobe" (20M HD / 45M 4K CBR .mp4), or "h264_crf"
    video_codec: str = "libx264"
    video_pixel_format: str = "yuv420p"
    video_crf: int = 18
    video_target_bitrate_hd_mbps: int = 20
    video_target_bitrate_4k_mbps: int = 45
    video_min_bitrate_hd_mbps: float = 14.0
    video_min_bitrate_4k_mbps: float = 30.0
    video_gop_size: int = 24
    video_preset: str = "medium"
    video_conform_nonstandard_fps: bool = True
    video_thumbnail_check_sec: float = 5.0
    video_remux_if_compliant: bool = True       # Compliant H.264 source -> lossless stream copy (-c:v copy -an)
    video_motion_qc_enabled: bool = True        # Frame-to-frame morph/flicker check on sampled frames
    video_motion_qc_samples: int = 12
    video_motion_qc_max_spike_ratio: float = 4.0
    video_max_variations_per_concept: int = 3
    default_video_prompt_count: int = 10
    video_horizon_min_days: int = 60
    video_horizon_max_days: int = 120

    # Raw config dictionary
    raw: Dict[str, Any] = field(default_factory=dict)


def _resolve_path(raw_path: Any, base_root: Path = PROJECT_ROOT) -> Optional[Path]:
    """Resolve a path safely, expanding ~ (home) and environment variables."""
    if not raw_path:
        return None
    expanded = os.path.expandvars(os.path.expanduser(str(raw_path).strip()))
    p = Path(expanded)
    if not p.is_absolute():
        p = (base_root / p).resolve()
    else:
        p = p.resolve()
    return p


def load_config(config_path: Path = None) -> PipelineConfig:
    """Load configuration from config.yaml, overriding defaults with sensible cross-platform paths."""
    if config_path is None:
        config_path = PROJECT_ROOT / "config.yaml"

    cfg = PipelineConfig()

    data: Dict[str, Any] = {}
    if config_path.exists() and yaml is not None:
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"⚠️ Failed to parse config.yaml: {e}. Using defaults.")

    cfg.raw = data

    # Paths
    paths = data.get("paths", {})
    if "base_dir" in paths and paths["base_dir"]:
        cfg.base_dir = _resolve_path(paths["base_dir"])
    if "output_dir" in paths and paths["output_dir"]:
        cfg.output_dir = _resolve_path(paths["output_dir"])
    if "upscayl_bin" in paths and paths["upscayl_bin"]:
        cfg.upscayl_bin = _resolve_path(paths["upscayl_bin"])
    if "models_dir" in paths and paths["models_dir"]:
        cfg.models_dir = _resolve_path(paths["models_dir"])

    # Generation
    gen = data.get("generation", {})
    cfg.gen_model = gen.get("model", cfg.gen_model)
    cfg.aspect_ratio_isolated = gen.get("aspect_ratio_isolated", cfg.aspect_ratio_isolated)
    cfg.aspect_ratio_scene = gen.get("aspect_ratio_scene", cfg.aspect_ratio_scene)
    cfg.number_of_images = gen.get("number_of_images", cfg.number_of_images)
    cfg.max_images_per_run = gen.get("max_images_per_run", cfg.max_images_per_run)

    # Upscaling
    upsc = data.get("upscaling", {})
    cfg.upscale_scale = upsc.get("scale", cfg.upscale_scale)
    cfg.skip_upscale = bool(upsc.get("skip_upscale", cfg.skip_upscale))
    cfg.skip_upscale_if_above_mp = float(upsc.get("skip_upscale_if_above_mp", cfg.skip_upscale_if_above_mp))
    cfg.target_max_megapixels = float(upsc.get("target_max_megapixels", cfg.target_max_megapixels))
    cfg.upscale_timeout_per_image_sec = int(upsc.get("upscale_timeout_per_image_sec", cfg.upscale_timeout_per_image_sec))
    cfg.pre_upscale_sharpen_enabled = bool(upsc.get("pre_upscale_sharpen_enabled", cfg.pre_upscale_sharpen_enabled))
    cfg.pre_upscale_sharpen_laplacian_threshold = float(
        upsc.get("pre_upscale_sharpen_laplacian_threshold", cfg.pre_upscale_sharpen_laplacian_threshold)
    )
    cfg.pre_upscale_sharpen_radius = float(upsc.get("pre_upscale_sharpen_radius", cfg.pre_upscale_sharpen_radius))
    cfg.pre_upscale_sharpen_amount = float(upsc.get("pre_upscale_sharpen_amount", cfg.pre_upscale_sharpen_amount))
    cfg.adaptive_upscale_scale = bool(upsc.get("adaptive_scale", cfg.adaptive_upscale_scale))
    models = upsc.get("models", {})
    cfg.model_isolated = models.get("isolated", "high-fidelity-4x")
    cfg.model_scene = models.get("scene", cfg.model_scene)
    cfg.model_fallback = models.get("fallback", cfg.model_fallback)

    # Segmentation & Background Removal
    seg = data.get("segmentation", {})
    cfg.remove_bg = bool(seg.get("remove_bg", seg.get("enabled", True)))
    if "bg_output_dir" in seg and seg["bg_output_dir"]:
        cfg.bg_output_dir = _resolve_path(seg["bg_output_dir"])
    cfg.bg_model = seg.get("bg_model", "birefnet-general-lite")
    cfg.fallback_bg_model = seg.get("fallback_bg_model", "isnet-general-use")
    cfg.flatten_white_matte = bool(seg.get("flatten_white_matte", cfg.flatten_white_matte))
    cfg.white_matte_threshold = int(seg.get("white_matte_threshold", cfg.white_matte_threshold))
    cfg.alpha_low_cut = int(seg.get("alpha_low_cut", 40))
    cfg.alpha_high_snap = int(seg.get("alpha_high_snap", 200))
    cfg.guided_filter_radius = int(seg.get("guided_filter_radius", 3))
    cfg.feather_radius = float(seg.get("feather_radius", 0.8))
    cfg.cleanup_stray_pixels = seg.get("cleanup_stray_pixels", cfg.cleanup_stray_pixels)
    cfg.stray_pixel_min_area = int(seg.get("stray_pixel_min_area", cfg.stray_pixel_min_area))
    cfg.color_decontaminate = seg.get("color_decontaminate", cfg.color_decontaminate)
    cfg.use_pymatting_foreground = bool(seg.get("use_pymatting_foreground", cfg.use_pymatting_foreground))
    cfg.tight_crop = seg.get("tight_crop", cfg.tight_crop)
    cfg.tight_crop_margin_pct = float(seg.get("tight_crop_margin_pct", cfg.tight_crop_margin_pct))
    cfg.auto_reupscale_if_under_4mp = seg.get("auto_reupscale_if_under_4mp", cfg.auto_reupscale_if_under_4mp)

    cfg.max_post_crop_enlarge = float(seg.get("max_post_crop_enlarge", cfg.max_post_crop_enlarge))

    # Validation & QA
    val = data.get("validation", {})
    cfg.min_source_mp = float(val.get("min_source_mp", cfg.min_source_mp))
    cfg.source_mp_reject = bool(val.get("source_mp_reject", cfg.source_mp_reject))
    cfg.min_megapixels = float(val.get("min_megapixels", cfg.min_megapixels))
    cfg.max_megapixels = float(val.get("max_megapixels", cfg.max_megapixels))
    cfg.max_file_size_mb = float(val.get("max_file_size_mb", cfg.max_file_size_mb))
    cfg.max_filename_chars = int(val.get("max_filename_chars", cfg.max_filename_chars))
    cfg.srgb_enforcement = val.get("srgb_enforcement", cfg.srgb_enforcement)
    cfg.jpeg_quality = int(val.get("jpeg_quality", cfg.jpeg_quality))
    cfg.dedup_phash_threshold = int(val.get("dedup_phash_threshold", cfg.dedup_phash_threshold))
    cfg.max_blur_effect = float(val.get("max_blur_effect", cfg.max_blur_effect))
    cfg.max_noise_sigma = float(val.get("max_noise_sigma", cfg.max_noise_sigma))
    cfg.max_halo_score = float(val.get("max_halo_score", cfg.max_halo_score))
    cfg.generate_qa_contact_sheet = bool(val.get("generate_qa_contact_sheet", cfg.generate_qa_contact_sheet))
    cfg.portfolio_dedup_enabled = bool(val.get("portfolio_dedup_enabled", cfg.portfolio_dedup_enabled))
    cfg.portfolio_dedup_threshold = int(val.get("portfolio_dedup_threshold", cfg.portfolio_dedup_threshold))
    cfg.max_keyword_overlap_ratio = float(val.get("max_keyword_overlap_ratio", cfg.max_keyword_overlap_ratio))
    cfg.enable_quantitative_qc = bool(val.get("enable_quantitative_qc", cfg.enable_quantitative_qc))
    cfg.quant_min_laplacian_var = float(val.get("quant_min_laplacian_var", cfg.quant_min_laplacian_var))
    cfg.quant_max_white_bg_std = float(val.get("quant_max_white_bg_std", cfg.quant_max_white_bg_std))
    cfg.quant_min_white_bg_mean = float(val.get("quant_min_white_bg_mean", cfg.quant_min_white_bg_mean))
    cfg.quant_max_white_bg_noise_var = float(val.get("quant_max_white_bg_noise_var", cfg.quant_max_white_bg_noise_var))
    cfg.quant_max_halo_intensity = float(val.get("quant_max_halo_intensity", cfg.quant_max_halo_intensity))
    cfg.quant_reject_on_critical = bool(val.get("quant_reject_on_critical", cfg.quant_reject_on_critical))
    cfg.text_detection_enabled = bool(val.get("text_detection_enabled", cfg.text_detection_enabled))
    cfg.text_reject = bool(val.get("text_reject", cfg.text_reject))
    cfg.text_min_confidence = float(val.get("text_min_confidence", cfg.text_min_confidence))
    cfg.watermark_check_enabled = bool(val.get("watermark_check_enabled", cfg.watermark_check_enabled))
    cfg.watermark_reject = bool(val.get("watermark_reject", cfg.watermark_reject))
    cfg.enable_visual_clustering = bool(val.get("enable_visual_clustering", cfg.enable_visual_clustering))
    cfg.max_variations_per_cluster = int(val.get("max_variations_per_cluster", cfg.max_variations_per_cluster))
    cfg.orb_min_good_matches = int(val.get("orb_min_good_matches", cfg.orb_min_good_matches))
    cfg.orb_ratio_test = float(val.get("orb_ratio_test", cfg.orb_ratio_test))
    cfg.orb_min_match_ratio = float(val.get("orb_min_match_ratio", cfg.orb_min_match_ratio))
    cfg.min_batch_concepts = int(val.get("min_batch_concepts", cfg.min_batch_concepts))
    cfg.enforce_batch_diversity = bool(val.get("enforce_batch_diversity", cfg.enforce_batch_diversity))

    # Semantic Audit (OpenCLIP)
    sem = data.get("semantic_audit", {})
    cfg.semantic_audit_enabled = bool(sem.get("enabled", cfg.semantic_audit_enabled))
    cfg.semantic_model_name = sem.get("model_name", cfg.semantic_model_name)
    cfg.semantic_pretrained = sem.get("pretrained", cfg.semantic_pretrained)
    cfg.semantic_dup_threshold = float(sem.get("semantic_dup_threshold", cfg.semantic_dup_threshold))
    cfg.min_keyword_relevance = float(sem.get("min_keyword_relevance", cfg.min_keyword_relevance))
    cfg.semantic_prompt_threshold = float(sem.get("prompt_dup_threshold", cfg.semantic_prompt_threshold))
    cfg.semantic_concept_threshold = float(sem.get("concept_threshold", cfg.semantic_concept_threshold))
    cfg.max_assets_per_concept = int(sem.get("max_assets_per_concept", cfg.max_assets_per_concept))

    # Metadata & Free-Tier Cloud AI
    meta = data.get("metadata", {})
    cfg.gemini_text_model = meta.get("gemini_text_model", cfg.gemini_text_model)
    cfg.gemini_qc_model = meta.get("gemini_qc_model", cfg.gemini_qc_model)
    cfg.max_title_chars = int(meta.get("max_title_chars", cfg.max_title_chars))
    cfg.min_keywords = int(meta.get("min_keywords", cfg.min_keywords))
    cfg.max_keywords = int(meta.get("max_keywords", cfg.max_keywords))
    cfg.strip_forbidden_words = meta.get("strip_forbidden_words", cfg.strip_forbidden_words)
    cfg.export_csv = bool(meta.get("export_csv", cfg.export_csv))
    cfg.embed_iptc_metadata = bool(meta.get("embed_iptc_metadata", cfg.embed_iptc_metadata))

    ft = data.get("free_tier", {})
    cfg.groq_model = ft.get("groq_model", cfg.groq_model)
    cfg.groq_vision_model = ft.get("groq_vision_model", cfg.groq_vision_model)
    cfg.gemini_fallback_models = list(ft.get("gemini_fallback_models", cfg.gemini_fallback_models))
    cfg.nvidia_text_model = ft.get("nvidia_text_model", cfg.nvidia_text_model)
    cfg.nvidia_vision_model = ft.get("nvidia_vision_model", cfg.nvidia_vision_model)
    cfg.github_text_model = ft.get("github_text_model", cfg.github_text_model)
    cfg.github_vision_model = ft.get("github_vision_model", cfg.github_vision_model)
    cfg.mistral_model = ft.get("mistral_model", cfg.mistral_model)
    cfg.openrouter_text_model = ft.get("openrouter_text_model", cfg.openrouter_text_model)
    cfg.openrouter_vision_model = ft.get("openrouter_vision_model", cfg.openrouter_vision_model)
    cfg.free_tier_delay_sec = float(ft.get("min_delay_sec", cfg.free_tier_delay_sec))
    cfg.enable_ai_qa = bool(ft.get("enable_ai_qa", cfg.enable_ai_qa))
    cfg.enable_vision_metadata = bool(ft.get("enable_vision_metadata", cfg.enable_vision_metadata))
    cfg.defer_on_vision_outage = bool(ft.get("defer_on_vision_outage", cfg.defer_on_vision_outage))
    cfg.qa_detail_crops = max(0, int(ft.get("qa_detail_crops", cfg.qa_detail_crops)))

    res_cfg = data.get("research", {})
    if "prompts_dir" in res_cfg and res_cfg["prompts_dir"]:
        cfg.prompts_dir = _resolve_path(res_cfg["prompts_dir"])
    cfg.default_prompt_count = int(res_cfg.get("default_prompt_count", cfg.default_prompt_count))
    cfg.research_horizon_min_days = int(res_cfg.get("horizon_min_days", cfg.research_horizon_min_days))
    cfg.research_horizon_max_days = int(res_cfg.get("horizon_max_days", cfg.research_horizon_max_days))
    cfg.research_history_days = int(res_cfg.get("history_retention_days", cfg.research_history_days))
    cfg.research_events_per_day = int(res_cfg.get("events_per_day", cfg.research_events_per_day))
    cfg.research_prompts_per_type = int(res_cfg.get("prompts_per_type_per_event", cfg.research_prompts_per_type))
    cfg.research_isolated_per_event = int(res_cfg.get("isolated_per_event", cfg.research_isolated_per_event))
    cfg.research_video_prompts_total = int(res_cfg.get("video_prompts_total", cfg.research_video_prompts_total))
    cfg.research_design_per_event = int(res_cfg.get("design_assets_per_event", cfg.research_design_per_event))
    cfg.research_event_cooldown_days = int(res_cfg.get("event_cooldown_days", cfg.research_event_cooldown_days))
    cfg.research_event_horizon_min_days = int(res_cfg.get("event_horizon_min_days", cfg.research_event_horizon_min_days))
    cfg.research_event_horizon_max_days = int(res_cfg.get("event_horizon_max_days", cfg.research_event_horizon_max_days))

    mkt_cfg = data.get("market_signals", {}) or {}
    cfg.market_signals_enabled = bool(mkt_cfg.get("enabled", cfg.market_signals_enabled))
    cfg.market_signals_provider = str(mkt_cfg.get("provider", cfg.market_signals_provider) or "auto").strip().lower()
    cfg.market_signals_filter_enabled = bool(mkt_cfg.get("filter_enabled", cfg.market_signals_filter_enabled))
    cfg.market_signals_min_opportunity = float(mkt_cfg.get("min_opportunity_score", cfg.market_signals_min_opportunity))
    cfg.market_signals_max_queries_per_run = int(mkt_cfg.get("max_queries_per_run", cfg.market_signals_max_queries_per_run))
    cfg.market_signals_cache_ttl_hours = float(mkt_cfg.get("cache_ttl_hours", cfg.market_signals_cache_ttl_hours))
    cfg.market_pixabay_max_per_min = int(mkt_cfg.get("pixabay_max_per_min", cfg.market_pixabay_max_per_min))
    cfg.market_pixabay_max_per_day = int(mkt_cfg.get("pixabay_max_per_day", cfg.market_pixabay_max_per_day))
    cfg.market_pixabay_max_per_month = int(mkt_cfg.get("pixabay_max_per_month", cfg.market_pixabay_max_per_month))
    cfg.market_shutterstock_max_per_day = int(mkt_cfg.get("shutterstock_max_per_day", cfg.market_shutterstock_max_per_day))
    cfg.market_shutterstock_max_per_month = int(mkt_cfg.get("shutterstock_max_per_month", cfg.market_shutterstock_max_per_month))
    cfg.market_pexels_max_per_day = int(mkt_cfg.get("pexels_max_per_day", cfg.market_pexels_max_per_day))
    cfg.market_pexels_max_per_month = int(mkt_cfg.get("pexels_max_per_month", cfg.market_pexels_max_per_month))
    cfg.market_apify_enabled = bool(mkt_cfg.get("apify_enabled", cfg.market_apify_enabled))
    cfg.market_apify_actor = str(mkt_cfg.get("apify_actor", cfg.market_apify_actor) or cfg.market_apify_actor)
    cfg.market_apify_max_items = int(mkt_cfg.get("apify_max_items", cfg.market_apify_max_items))
    cfg.market_apify_max_per_day = int(mkt_cfg.get("apify_max_per_day", cfg.market_apify_max_per_day))
    cfg.market_apify_max_per_month = int(mkt_cfg.get("apify_max_per_month", cfg.market_apify_max_per_month))

    dir_cfg = data.get("director", {}) or {}
    cfg.director_enabled = bool(dir_cfg.get("enabled", cfg.director_enabled))
    raw_sheets = dir_cfg.get("sheets")
    if isinstance(raw_sheets, list) and raw_sheets:
        cfg.director_sheets = [str(s).strip().lower() for s in raw_sheets if str(s).strip()]
    elif isinstance(raw_sheets, str) and raw_sheets.strip():
        cfg.director_sheets = [s.strip().lower() for s in raw_sheets.split(",") if s.strip()]
    cfg.director_model = str(dir_cfg.get("model", cfg.director_model) or cfg.director_model)
    cfg.director_timeout_sec = int(dir_cfg.get("timeout_sec", cfg.director_timeout_sec))
    cfg.director_effort = dir_cfg.get("effort", cfg.director_effort) or None
    cfg.director_claude_bin = dir_cfg.get("claude_bin", cfg.director_claude_bin) or None

    log_cfg = data.get("logging", {})
    if "logs_dir" in log_cfg and log_cfg["logs_dir"]:
        cfg.logs_dir = _resolve_path(log_cfg["logs_dir"])

    sftp_cfg = data.get("upload", {})
    cfg.sftp_host = sftp_cfg.get("sftp_host", cfg.sftp_host)
    cfg.sftp_port = int(sftp_cfg.get("sftp_port", cfg.sftp_port))
    cfg.sftp_max_retries = int(sftp_cfg.get("max_retries", cfg.sftp_max_retries))
    cfg.staggered_upload_enabled = bool(sftp_cfg.get("staggered_enabled", cfg.staggered_upload_enabled))
    cfg.staggered_max_files_per_day = int(
        sftp_cfg.get("staggered_max_files_per_day", cfg.staggered_max_files_per_day)
    )
    cfg.staggered_interval_hours = int(sftp_cfg.get("staggered_interval_hours", cfg.staggered_interval_hours))
    cfg.staggered_max_per_event_per_day = int(
        sftp_cfg.get("max_per_event_per_day", cfg.staggered_max_per_event_per_day)
    )
    cfg.upload_priority_by_event_date = bool(
        sftp_cfg.get("priority_by_event_date", cfg.upload_priority_by_event_date)
    )
    cfg.upload_min_lead_days = int(sftp_cfg.get("min_lead_days", cfg.upload_min_lead_days))

    vid_cfg = data.get("video", {})
    if "ffmpeg_bin" in vid_cfg and vid_cfg["ffmpeg_bin"]:
        cfg.ffmpeg_bin = _resolve_path(vid_cfg["ffmpeg_bin"])
    if "ffprobe_bin" in vid_cfg and vid_cfg["ffprobe_bin"]:
        cfg.ffprobe_bin = _resolve_path(vid_cfg["ffprobe_bin"])
    cfg.video_min_duration_sec = float(vid_cfg.get("min_duration_sec", cfg.video_min_duration_sec))
    cfg.video_max_duration_sec = float(vid_cfg.get("max_duration_sec", cfg.video_max_duration_sec))
    if "allowed_fps" in vid_cfg and isinstance(vid_cfg["allowed_fps"], list) and vid_cfg["allowed_fps"]:
        cfg.video_allowed_fps = [float(x) for x in vid_cfg["allowed_fps"]]
    cfg.video_min_height_px = int(vid_cfg.get("min_height_px", cfg.video_min_height_px))
    if "allowed_resolutions" in vid_cfg and isinstance(vid_cfg["allowed_resolutions"], list) and vid_cfg["allowed_resolutions"]:
        cfg.video_allowed_resolutions = [str(x).strip() for x in vid_cfg["allowed_resolutions"]]
    cfg.video_max_file_size_mb = float(vid_cfg.get("max_file_size_mb", cfg.video_max_file_size_mb))
    cfg.video_strip_audio = bool(vid_cfg.get("strip_audio", cfg.video_strip_audio))
    cfg.video_export_profile = str(vid_cfg.get("export_profile", cfg.video_export_profile)).strip().lower()
    cfg.video_codec = str(vid_cfg.get("codec", cfg.video_codec))
    cfg.video_pixel_format = str(vid_cfg.get("pixel_format", cfg.video_pixel_format))
    cfg.video_crf = int(vid_cfg.get("crf", cfg.video_crf))
    cfg.video_target_bitrate_hd_mbps = int(vid_cfg.get("target_bitrate_hd_mbps", cfg.video_target_bitrate_hd_mbps))
    cfg.video_target_bitrate_4k_mbps = int(vid_cfg.get("target_bitrate_4k_mbps", cfg.video_target_bitrate_4k_mbps))
    cfg.video_min_bitrate_hd_mbps = float(vid_cfg.get("min_bitrate_hd_mbps", cfg.video_min_bitrate_hd_mbps))
    cfg.video_min_bitrate_4k_mbps = float(vid_cfg.get("min_bitrate_4k_mbps", cfg.video_min_bitrate_4k_mbps))
    cfg.video_gop_size = int(vid_cfg.get("gop_size", cfg.video_gop_size))
    cfg.video_preset = str(vid_cfg.get("preset", cfg.video_preset))
    cfg.video_conform_nonstandard_fps = bool(
        vid_cfg.get("conform_nonstandard_fps", cfg.video_conform_nonstandard_fps)
    )
    cfg.video_thumbnail_check_sec = float(vid_cfg.get("thumbnail_check_sec", cfg.video_thumbnail_check_sec))
    cfg.video_remux_if_compliant = bool(vid_cfg.get("remux_if_compliant", cfg.video_remux_if_compliant))
    cfg.video_motion_qc_enabled = bool(vid_cfg.get("motion_qc_enabled", cfg.video_motion_qc_enabled))
    cfg.video_motion_qc_samples = max(4, int(vid_cfg.get("motion_qc_samples", cfg.video_motion_qc_samples)))
    cfg.video_motion_qc_max_spike_ratio = float(
        vid_cfg.get("motion_qc_max_spike_ratio", cfg.video_motion_qc_max_spike_ratio)
    )
    cfg.video_max_variations_per_concept = int(
        vid_cfg.get("max_variations_per_concept", cfg.video_max_variations_per_concept)
    )
    cfg.default_video_prompt_count = int(vid_cfg.get("default_prompt_count", cfg.default_video_prompt_count))
    cfg.video_horizon_min_days = int(vid_cfg.get("horizon_min_days", cfg.video_horizon_min_days))
    cfg.video_horizon_max_days = int(vid_cfg.get("horizon_max_days", cfg.video_horizon_max_days))

    return cfg
