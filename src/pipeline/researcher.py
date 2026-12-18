"""
High-Demand Microstock Research & Commercial-Grade Prompt Engine (Step 1).

Combines:
1. H-90 to H-120 Seasonal Buyer Demand Calendar (what buyers license 3-4 months ahead)
2. Daily rotating 24 evergreen commercial verticals + Live Google Trends RSS signals
3. Rolling 120-day Anti-Repeat History (`prompt_history.json`) so daily runs never repeat subjects
4. Edge-Safe Isolated Studio Prompt Rules (prevents Adobe Stock halo/pixel-gap rejections)
5. Free-Tier LLM synthesis (Groq -> Gemini Flash/Lite -> NVIDIA NIM -> GitHub Models -> OpenRouter :free)
   with curated combinatorial offline commercial library when no API key is set or to top up slots.

Outputs copy-paste ready prompt packs (.txt and .json) with Negative Prompts and <= 30 char filenames.
"""

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .compliance import FORBIDDEN_KEYWORDS, lint_commercial_prompt, lint_video_prompt, sanitize_filename
from .json_importer import _upgrade_isolated_prompt
from .global_events import EventHistory, daily_trend_regions, select_daily_global_events
from .design_assets import (
    DESIGN_FORMATS,
    FX_FOLDER_SUFFIX,
    build_design_prompt,
    design_aspect_ratio,
    design_folder_slug,
    design_formats_for_count,
    design_seeds_for_event,
)
from .llm_router import FreeTierLLMRouter, build_ssl_context
from .adobe_stock_rules import (
    DEMAND_PROMPT_LINE,
    HIGH_DEMAND_AI_CATEGORIES,
    NICHE_DRILL_PROMPT_LINE,
    SATURATION_PROMPT_LINE,
    assess_saturation,
    drill_niche,
    page_one_avoid_line,
    pick_styles,
)
from .prompt_history import PromptHistory
from .top_seller_formulas import (
    TOP_SELLER_PROMPT_LINE,
    top_seller_design_options,
    top_seller_event_line,
    top_seller_video_options,
)
from .outcomes import feedback_prompt_line, load_feedback_for_dirs
from .sales import DemandModel, split_evenly_weighted
from .semantic_audit import SemanticAuditor
from .market_signals import (
    MarketSignalClient,
    filter_and_rank_niches,
    format_market_brief,
    normalize_query,
)
from .prompt_library import (
    ISOLATED_VARIANTS,
    NEGATIVE_PROMPT_ISOLATED,
    NEGATIVE_PROMPT_SCENE,
    assess_isolation_risk,
    assess_reflective_isolated,
    build_offline_isolated_prompt,
    build_offline_scene_prompt,
    daily_niche_rotation,
    generate_offline_candidates,
    pick_isolated_materials,
    scene_variants_for,
    validate_prompt_pack,
    validate_single_prompt,
)
from .video_prompt_library import (
    VIDEO_CATEGORIES,
    VIDEO_NEGATIVE_HINTS,
    assess_video_qa_risk,
    daily_video_niche_rotation,
    generate_offline_video_candidates,
)

# Monthly buyer-demand calendar (indexed by TARGET month, i.e., 3-4 months ahead of today)
SEASONAL_DEMAND_CALENDAR: Dict[int, List[Dict[str, str]]] = {
    1: [
        {"theme": "Q1 Corporate Finance & Fresh Start Goals", "buyer": "SaaS, fintech, consulting decks", "category": "Business"},
        {"theme": "Winter Wellness, Mindfulness & Detox", "buyer": "Health blogs, wellness apps, supplements", "category": "Lifestyle"},
    ],
    2: [
        {"theme": "Lunar New Year Festive Gold & Red Elements", "buyer": "Retail promos, greeting cards, e-commerce banners", "category": "Culture and Religion"},
        {"theme": "Valentine's Day Minimalist Romance & Botanicals", "buyer": "Florists, gift brands, social ads", "category": "Lifestyle"},
        {"theme": "Ramadan & Islamic Geometric Lantern Aesthetics", "buyer": "Regional e-commerce, hospitality, greeting campaigns", "category": "Culture and Religion"},
    ],
    3: [
        {"theme": "Spring Botanicals, Blooming Florals & Pastel Textures", "buyer": "Cosmetics, packaging, print-on-demand", "category": "Plants and Flowers"},
        {"theme": "Eid Mubarak Festive Crescent, Dates & Luxury Tableware", "buyer": "F&B promos, greeting cards, retail banners", "category": "Culture and Religion"},
        {"theme": "International Women's Day & Diverse Leadership", "buyer": "Corporate HR, editorial, NGO campaigns", "category": "People"},
        {"theme": "ESG Sustainability, Green Energy & Eco Packaging", "buyer": "Annual reports, clean-tech startups", "category": "The Environment"},
    ],
    4: [
        {"theme": "Earth Day, Renewable Energy & Circular Economy", "buyer": "Corporate ESG reports, green brands", "category": "The Environment"},
        {"theme": "Easter Pastel Crafts & Spring Picnic Flatlays", "buyer": "Retail, food blogs, stationery", "category": "Food"},
        {"theme": "Tax Season, Accounting & Personal Finance", "buyer": "Fintech, tax software, consulting", "category": "Business"},
    ],
    5: [
        {"theme": "Mother's Day Luxury Floral Arrangements & Soft Pastel", "buyer": "Gift shops, beauty brands, cards", "category": "Plants and Flowers"},
        {"theme": "Outdoor Summer Travel Prep & Minimalist Luggage", "buyer": "Travel agencies, airlines, lifestyle blogs", "category": "Travel"},
    ],
    6: [
        {"theme": "Summer Tropical Drinks, Iced Coffee & Sunlit Shadows", "buyer": "Cafes, beverage brands, summer ads", "category": "Drinks"},
        {"theme": "Remote Work & Digital Nomad Coastal Workspace", "buyer": "Tech companies, productivity apps", "category": "Business"},
    ],
    7: [
        {"theme": "Mid-Year Sales, E-Commerce 3D Icons & Podiums", "buyer": "Online stores, UI designers, marketers", "category": "Graphic Resources"},
        {"theme": "Summer Fitness, Hydration & Outdoor Wellness", "buyer": "Sportswear, nutrition brands", "category": "Sports"},
    ],
    8: [
        {"theme": "Back to School Flatlays, Stationery & EdTech", "buyer": "Education platforms, retail back-to-school", "category": "Business"},
        {"theme": "Early Autumn Warm Aesthetic & Organic Harvest", "buyer": "F&B, home decor, seasonal blogs", "category": "Food"},
    ],
    9: [
        {"theme": "Autumn Cozy Interiors, Warm Knitwear & Coffee", "buyer": "Interior brands, hospitality, magazines", "category": "Lifestyle"},
        {"theme": "Cybersecurity, Cloud AI & Enterprise Data Visuals", "buyer": "B2B SaaS, tech blogs, keynote decks", "category": "Technology"},
    ],
    10: [
        {"theme": "Halloween Cute Pumpkins & Editorial Autumn Decor", "buyer": "POD, party planners, retail banners", "category": "Graphic Resources"},
        {"theme": "Mental Health Awareness & Calm Minimalist Spaces", "buyer": "Healthcare, HR wellness, therapy apps", "category": "Science"},
    ],
    11: [
        {"theme": "Black Friday & Cyber Monday Luxury Product Podiums", "buyer": "E-commerce ads, hero banners", "category": "Graphic Resources"},
        {"theme": "Thanksgiving Harvest Table & Warm Culinary Scenes", "buyer": "Grocery chains, recipe platforms", "category": "Food"},
    ],
    12: [
        {"theme": "Christmas & Winter Holiday Botanicals, Wreaths & Gifts", "buyer": "Retail, greeting cards, packaging", "category": "Graphic Resources"},
        {"theme": "New Year Celebration Gold Bokeh & Minimalist Tableware", "buyer": "Events, hospitality, year-end reports", "category": "Lifestyle"},
    ],
}


def _clean_prompt_forbidden(prompt: str, asset_type: str = "scene") -> str:
    """Enforce Adobe Stock commercial-grade prompt compliance (strip banned IP/buzzwords + upgrade isolated v3.3)."""
    working = prompt
    if asset_type == "isolated":
        working, _ = _upgrade_isolated_prompt(working)
    cleaned, _ = lint_commercial_prompt(working, asset_type=asset_type)
    return cleaned


def get_upcoming_target_months(
    today: Optional[date] = None,
    min_days: int = 90,
    max_days: int = 120,
) -> List[int]:
    """Return ordered list of target calendar months for the H-min_days to H-max_days (3-4 month) window."""
    ref = today or date.today()
    start_target = ref + timedelta(days=min_days)
    end_target = ref + timedelta(days=max_days)

    months: List[int] = []
    cur = start_target.replace(day=1)
    while cur <= end_target:
        if cur.month not in months:
            months.append(cur.month)
        cur = (cur + timedelta(days=32)).replace(day=1)
    return months


def get_upcoming_seasonal_themes(
    today: Optional[date] = None,
    min_days: int = 90,
    max_days: int = 120,
) -> Tuple[str, List[Dict[str, str]]]:
    """Return H-90 to H-120 (3-4 months ahead) target window description and high-demand themes."""
    ref = today or date.today()
    start_target = ref + timedelta(days=min_days)
    end_target = ref + timedelta(days=max_days)
    months = get_upcoming_target_months(today=ref, min_days=min_days, max_days=max_days)

    themes: List[Dict[str, str]] = []
    for m in months:
        themes.extend(SEASONAL_DEMAND_CALENDAR.get(m, []))

    window_label = f"{start_target.strftime('%b %Y')} - {end_target.strftime('%b %Y')}"
    return window_label, themes


_TREND_NOISE_PAT = re.compile(
    r"\b(?:vs\.?|versus|nba|nfl|nhl|mlb|ufc|fifa|uefa|premier league|champions league|"
    r"hockey|basketball|football|soccer|baseball|tennis|cricket|playoffs|standings|score|highlights|"
    r"canadiens|celtics|hornets|lakers|yankees|dodgers|bruins|maple leafs|lightning|rangers|"
    r"weather|temp[eé]rature|forecast|earthquake|tsunami|hurricane|tornado|flood|wildfire|"
    r"election|senate|congress|parliament|president|minister|arrest|murder|shooting|lawsuit|lottery|horoscope|"
    r"episode|trailer|cast|box office|concert|tour dates|ce soir|tonight|yesterday)\b",
    re.IGNORECASE,
)

# Official Adobe Stock 2026/2027 High-Demand Creative Trends married with proven Winning PNG DNA
# Anti "Quality Issues" reject tips (exposure, soft focus, excessive filtering, artifacts/noise).
# 1K (1024 px) AI images upscaled 4x get invented "painted" texture -> main reject cause.
QUALITY_TIP_1 = " QUALITY (anti-reject): Use the highest-resolution model/download available (Gemini: Nano Banana Pro"
QUALITY_TIP_2 = "    'Download full size' 2K+; Flow: download 2K/4K). 1K images need 4x upscaling and get rejected."
QUALITY_TIP_3 = "    Zoom to 100-200% before saving; regenerate if textures look smeared, waxy, plastic or noisy."

ADOBE_HIGH_DEMAND_TRENDS_LINE = (
    "ADOBE STOCK HIGH-DEMAND CREATIVE TRENDS (2026/2027) x WINNING ISOLATED PNG DNA: "
    "ROTATE styles across the set instead of forcing one look: "
    "(1) 'Specific & Useful' — a clearly recognizable object designers can drop into cards, menus, posters and ads, "
    "named with its exact material, origin or use (a Moroccan brass tea tray, an enamel camping mug, a rattan "
    "ketupat case) — NOT the generic clichés every AI contributor uploads (plain ornament, pine sprig, single ripe "
    "fruit, kraft gift box); "
    "(2) 'All the Feels' — rich tactile craftsmanship (grained leather, hammered brass, carved wood, glazed ceramic); "
    "(3) 'Local Flavor' — authentic cultural/regional heritage objects at studio standard; "
    "(4) '3D matte clay' — friendly bold-colored icon objects. "
    "Simple is NOT a defect: what matters is a clear silhouette, saturated medium-to-dark color with strong contrast against #FFFFFF, "
    "and real buyer utility. Adobe compares each file with its whole collection, so a generic object is refused as "
    "'Similar content' even when it is new for you."
)


# Design formats where an illustration style rotation makes sense (overlays/textures/icons keep their own look)
STYLE_ROTATION_DESIGN_FORMATS = {"decor_png", "banner_bg"}


def demand_categories_summary() -> str:
    """One-line summary of Adobe Stock high-demand AI categories for research briefs."""
    return "; ".join(f"{c['category']} ({c['examples']})" for c in HIGH_DEMAND_AI_CATEGORIES)


def niche_drill_line(niche_focus: Optional[str]) -> str:
    """Turn a generic user niche into atom-niche suggestions (empty when no ladder matches)."""
    if not niche_focus:
        return ""
    atoms = drill_niche(niche_focus)
    if not atoms:
        return ""
    return "Drill the niche down to these atom niches (buyer situations), not the generic topic: " + "; ".join(atoms) + "\n"


# Review-outcome feedback loaded once per research run (see _load_review_feedback)
_REVIEW_FEEDBACK: Dict[str, Any] = {}


def _load_review_feedback(output_dir: Path) -> str:
    """Read your own Adobe review results (base dir = prompts dir or its parent) -> prompt line."""
    global _REVIEW_FEEDBACK
    out = Path(output_dir)
    fb = load_feedback_for_dirs([out, out.parent])
    _REVIEW_FEEDBACK = fb or {}
    return feedback_prompt_line(fb) + DemandModel.load([out, out.parent]).prompt_line()


def apply_style_rotation(
    prompt: str,
    subject: str,
    kind: str,
    history: "PromptHistory",
    session_entries: Optional[List[Dict[str, Any]]] = None,
    label: str = "Style",
) -> Tuple[Optional[str], str]:
    """
    Per-subject style rotation (Adobe 'Similar Content' guard): returns (prompt_with_style, style).
    Returns (None, "") when this subject already used ADOBE_MAX_SIMILAR_ITERATIONS styles.
    """
    used = history.style_history(extra_pool=session_entries)
    weak = [w for w in _REVIEW_FEEDBACK.get("weak_styles", []) if w]
    if weak:
        # Styles Adobe keeps refusing count as "used" so the rotation skips them
        key = re.sub(r"\s+", " ", (subject or "").strip().lower())
        used = {k: list(v) for k, v in (used or {}).items()}
        used[key] = list(used.get(key, [])) + [w for w in weak if w not in used.get(key, [])]
        picks = pick_styles(subject, kind, n=1, used=used)
        if not picks:  # every style weak for this subject: fall back to the normal rotation
            picks = pick_styles(subject, kind, n=1, used=history.style_history(extra_pool=session_entries))
    else:
        picks = pick_styles(subject, kind, n=1, used=used)
    if not picks:
        return None, ""
    style = picks[0]
    if style.lower() in (prompt or "").lower():
        return prompt, style
    return f"{(prompt or '').rstrip(' .')}. {label}: {style}", style


def is_commercial_trend_signal(topic: str) -> bool:
    """Filter out sports scores, weather, crime, politics, and non-commercial news noise from RSS trends."""
    t = (topic or "").strip()
    if len(t) < 3 or len(t) > 60:
        return False
    low = t.lower()
    if any(f in low for f in FORBIDDEN_KEYWORDS):
        return False
    if _TREND_NOISE_PAT.search(low):
        return False
    return True


def fetch_google_trends_rss(geo: str = "US", max_items: int = 12, timeout: int = 8) -> List[str]:
    """Fetch live trending search topics from Google Trends RSS, filtered for commercial-safe stock signals."""
    url = f"https://trends.google.com/trending/rss?geo={geo}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MicrostockGenerator/2.0"})
        with urllib.request.urlopen(req, timeout=timeout, context=build_ssl_context()) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        titles: List[str] = []
        for item in root.findall(".//item/title"):
            if item.text and item.text.strip():
                t = item.text.strip()
                if is_commercial_trend_signal(t):
                    titles.append(t)
            if len(titles) >= max_items:
                break
        return titles
    except Exception:
        return []


class HighDemandResearcher:
    """Researches high-demand microstock topics (3-4 months ahead) with 120-day anti-repeat memory."""

    def __init__(
        self,
        llm_router: Optional[FreeTierLLMRouter] = None,
        market_client: Optional[MarketSignalClient] = None,
        market_filter_enabled: bool = True,
        market_min_opportunity: float = 42.0,
        semantic_auditor: Optional[SemanticAuditor] = None,
        semantic_prompt_threshold: float = 0.90,
    ):
        self.llm = llm_router or FreeTierLLMRouter()
        self.market_client = market_client
        self.history_kwargs: Dict[str, Any] = {
            "embed_text": semantic_auditor.embed_text if semantic_auditor else None,
            "semantic_threshold": semantic_prompt_threshold,
        }
        self.market_filter_enabled = bool(market_filter_enabled)
        self.market_min_opportunity = float(market_min_opportunity)

    def _apply_market_niche_filter(
        self,
        candidates: List[Any],
        key_fn=str,
        media_type: str = "photo",
        min_keep: int = 1,
        log_callback=print,
    ) -> Tuple[List[Any], List[Dict[str, Any]], str]:
        """Run Task 2-3 Market Signal evaluation & niche filtering within strict quota caps."""
        if not self.market_client or not self.market_client.is_available():
            return candidates, [], ""

        provs = ", ".join(self.market_client.configured_providers())
        log_callback(f"\n📈 Evaluating niche demand & competition via Market Signals ({provs})...")
        res = filter_and_rank_niches(
            candidates=candidates,
            client=self.market_client,
            key_fn=key_fn,
            media_type=media_type,
            min_opportunity_score=self.market_min_opportunity,
            filter_enabled=self.market_filter_enabled,
            min_keep=min_keep,
        )
        sigs = res["signals"]
        for s in sigs:
            cache_tag = " [cache]" if s.cached else ""
            dl_txt = f" | avg_dl={s.avg_downloads:,.0f}" if s.avg_downloads is not None else ""
            log_callback(
                f"   • {s.query:28s} | {s.provider:12s} | supply={s.total_results:>8,}{dl_txt} | "
                f"opp={s.opportunity_score:>4.0f}/100 ({s.verdict}){cache_tag}"
            )
        if res["dropped"]:
            dropped_names = ", ".join(f"{sig.query} ({sig.opportunity_score:.0f})" for _, sig in res["dropped"])
            log_callback(f"   🧹 Filtered out {len(res['dropped'])} weak/saturated niche(s): {dropped_names}")
        for warn in self.market_client.limit_warnings:
            log_callback(f"   🛡️  Quota Guard: {warn}")
        log_callback(
            f"   📊 Market API usage this run: {self.market_client.live_queries_this_run}/"
            f"{self.market_client.max_queries_per_run} live | {self.market_client.cache_hits_this_run} cache hit(s)"
        )
        brief = format_market_brief(sigs)
        return res["selected"], [s.to_dict() for s in sigs], brief

    @staticmethod
    def _log_and_save_prompt_validation(
        output_dir: Path,
        prompts: List[Dict[str, Any]],
        mode: str,
        log_callback=print,
    ) -> Dict[str, Any]:
        """Run SKILL v3.2 prompt validation across generated prompts and append to prompt_validation_log.jsonl."""
        report = validate_prompt_pack(prompts)
        if report["passed"]:
            log_callback(
                f"✅ Prompt Validation ({mode}): {report['valid']}/{report['total']} prompt(s) passed SKILL v3.2 compliance."
            )
        else:
            log_callback(
                f"⚠️ Prompt Validation ({mode}): {report['flagged_count']} of {report['total']} prompt(s) flagged — please revise before generation:"
            )
            for item in report["issues"]:
                log_callback(
                    f"   • [{item['asset_type'].upper()}] {item['subject']}: {', '.join(item['issues'])}"
                )

        log_path = Path(output_dir) / "prompt_validation_log.jsonl"
        record = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "mode": mode,
            **report,
        }
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return {**report, "log_path": str(log_path)}

    def run_research(
        self,
        output_dir: Path,
        count: int = 12,
        niche_focus: Optional[str] = None,
        horizon_days_min: int = 90,
        horizon_days_max: int = 120,
        history_retention_days: int = 120,
        today: Optional[date] = None,
        log_callback=print,
    ) -> Dict[str, Any]:
        """
        Execute Step 1 research and export copy-paste ready prompt pack (.txt & .json)
        with 120-day anti-repeat protection and edge-safe isolated studio prompt rules.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        ref_today = today or date.today()

        history = PromptHistory(
            output_dir / "prompt_history.json",
            retention_days=history_retention_days,
            **self.history_kwargs,
        )
        review_feedback_line = _load_review_feedback(output_dir)

        window_label, seasonal_themes = get_upcoming_seasonal_themes(
            today=ref_today,
            min_days=horizon_days_min,
            max_days=horizon_days_max,
        )
        target_months = get_upcoming_target_months(
            today=ref_today,
            min_days=horizon_days_min,
            max_days=horizon_days_max,
        )
        rotating_niches = daily_niche_rotation(today=ref_today, n=3)
        recent_avoid = history.recent_subjects(limit=60)

        log_callback(
            f"📅 Target Buyer Window (H-{horizon_days_min} to H-{horizon_days_max} | 3-4 Months Ahead): {window_label}"
        )
        for st in seasonal_themes:
            log_callback(f"   • {st['theme']} ({st['category']})")
        log_callback(f"🔄 Today's Evergreen Verticals : {', '.join(rotating_niches)}")
        log_callback(
            f"🛡️  Anti-Repeat Memory         : {len(history.entries)} subject(s) tracked (last {history_retention_days} days)"
        )

        log_callback("\n🌐 Fetching live Google Trends RSS signals (free)...")
        live_trends = fetch_google_trends_rss(geo="US", max_items=10)
        if live_trends:
            log_callback(f"   ✅ Fetched {len(live_trends)} live trend signals: {', '.join(live_trends[:5])}...")
        else:
            log_callback("   ℹ️ Live RSS unavailable/offline — using H-90..H-120 seasonal + daily evergreen signals.")

        rotating_niches, _market_signals_out, market_brief = self._apply_market_niche_filter(
            rotating_niches,
            key_fn=str,
            media_type="photo",
            min_keep=2,
            log_callback=log_callback,
        )

        # Prioritize high-converting Isolated PNGs (~67% isolated / ~33% scene) aligned with proven sales
        n_scene = max(1, count // 3) if count >= 3 else (count // 2)
        n_isolated = count - n_scene

        scene_prompts: List[Dict[str, str]] = []
        isolated_prompts: List[Dict[str, str]] = []
        session_entries: List[Dict[str, Any]] = []
        provider_used = "offline_commercial_library"

        # 1. Try Free-Tier Cloud LLM if keys are configured
        if self.llm.available_text_providers():
            log_callback(
                f"\n🤖 Synthesizing {count} unique commercial-grade prompts via Free-Tier LLM "
                f"({', '.join(self.llm.available_text_providers())})..."
            )
            system_prompt = (
                "You are a Top-1% Adobe Stock Creative Director & Commercial Microstock Compliance Specialist. "
                "Generate high-demand, commercial-grade AI image generation prompts engineered to pass Adobe Stock's "
                "strict Technical, Legal/IP, and Quality moderation at 100% zoom on the first try.\n"
                "MANDATORY ADOBE STOCK RULES:\n"
                "1. ZERO IP/LEGAL RISK: Never mention brands, trademarks, logos, copyrighted characters, "
                "recognizable landmarks/modern architecture, newsworthy events, or living/deceased artists (never 'in the style of ...').\n"
                "2. ZERO ANATOMY / RELEASE RISK: Avoid recognizable human faces, celebrities, or complex hand/crowd scenes.\n"
                "3. ZERO TEXT / WATERMARKS: Always specify 'no text, no logos, no watermarks'.\n"
                "4. ZERO AI PLASTIC BUZZWORDS: Never use '8k', '4k', 'photorealistic', 'hyperrealistic', 'unreal engine', "
                "'octane render', 'masterpiece', 'award winning', or 'trending' — describe real camera optics, natural daylight, "
                "and authentic surface micro-textures instead.\n"
                "5. FOR 'scene' PROMPTS (3:2): Specify natural editorial lighting, 50mm prime lens, authentic textures, clear commercial "
                "buyer utility, and generous clean negative copy space (left/right/upper third) for designer headlines.\n"
                "6. FOR 'isolated' PROMPTS (1:1 — CRITICAL QUALITY & HIGH-CONVERTING PNG GUARDRAILS FOR GOOGLE FLOW / IMAGEN 4):\n"
                f"   - {ADOBE_HIGH_DEMAND_TRENDS_LINE}\n"
                "   - Subject MUST be a solid, OPAQUE, clearly recognizable object with saturated medium-to-dark color and strong contrast "
                "against white (e.g. crimson, forest green, navy, terracotta, brass, walnut, cobalt). It may be simple and everyday or "
                "richly crafted — rotate styles across the set. Avoid only white/cream/pale pastel subjects.\n"
                "   - STRICTLY FORBIDDEN for isolated subjects: transparent/frosted glass, plastic/plant-based film, cellophane, membrane, "
                "ice cubes, water droplets/condensation, steam, smoke, mist, fur, hair, feathers, tassels, lace, mesh, thin strings, "
                "watercolor bleed, glitter, confetti, white/cream/ivory objects, OR pale pastel/smooth sugar-cookie subjects (they cause low Laplacian blur & gray studio vignettes).\n"
                "   - NEVER use 'softbox' or 'studio sweep' (they trigger gray floor gradients). MUST specify: 'isolated on a flat pure solid white "
                "background (#FFFFFF), uniform digital white canvas with zero gradient, zero gray tint, and zero vignette, richly colored solid opaque "
                "subject with true-to-life color and natural unretouched material detail, soft even diffused studio lighting with gentle natural shading, "
                "correct exposure with no blown highlights, clean edge separation, no studio sweep floor, no backdrop falloff, shot with a 100mm lens at f/11 "
                "with the whole object in natural sharp focus edge-to-edge (not oversharpened, no plastic CGI render look), "
                "centered full uncropped silhouette with 12% clean pure-white margin on all sides, no drop shadows, no cast shadows, no contact shadow, "
                "no floor reflection, clean noise-free surfaces, no grain, no floating particles, no props, no text, no logos, no watermarks'.\n"
                f"7. {DEMAND_PROMPT_LINE}\n"
                f"8. {NICHE_DRILL_PROMPT_LINE}\n"
                f"9. {TOP_SELLER_PROMPT_LINE}\n"
                f"{review_feedback_line}"
                "Respond ONLY in valid JSON with key 'prompts' containing a list of objects:\n"
                '{"prompts": [{"asset_type": "scene"|"isolated", "aspect_ratio": "3:2"|"1:1", '
                '"subject": "concise 3-6 word subject name", "theme": "...", "buyer": "...", '
                '"folder_slug": "short_snake_case", "filename_slug": "specific_subject_01", "prompt": "..."}]}'
            )

            seasonal_summary = "; ".join(f"{t['theme']} ({t['buyer']})" for t in seasonal_themes)
            trend_summary = ", ".join(live_trends) if live_trends else "N/A"
            niche_line = f"Primary Niche Focus requested by user: {niche_focus}\n" if niche_focus else ""
            avoid_line = (
                "DO NOT REPEAT or closely resemble ANY of these previously generated subjects from the last 120 days:\n"
                + "; ".join(recent_avoid)
                + "\n"
                if recent_avoid
                else ""
            )

            user_prompt = (
                f"Target commercial buyer window (3-4 months ahead, H-{horizon_days_min} to H-{horizon_days_max}): {window_label}\n"
                f"Upcoming high-demand seasonal themes: {seasonal_summary}\n"
                f"Today's rotating evergreen commercial verticals: {', '.join(rotating_niches)}\n"
                f"Adobe Stock high-demand AI categories: {demand_categories_summary()}\n"
                f"Current public trend signals (commercial-safe concepts only): {trend_summary}\n"
                f"{market_brief}"
                f"{niche_line}"
                f"{niche_drill_line(niche_focus)}"
                f"{avoid_line}"
                f"Generate exactly {n_scene} 'scene' prompts (3:2) and {n_isolated} 'isolated' prompts (1:1). "
                "DISTINCT SET STRATEGY (ZERO SIMILAR CONTENT): make every isolated PNG visibly different from the others: "
                "a different physical object, a different dominant color palette, and a different camera viewpoint "
                "(three-quarter, top-down, side profile, low hero angle). "
                "Never share one palette or one lighting look across the set: Adobe groups look-alike uploads as 'Similar content'.\n"
                f"{SATURATION_PROMPT_LINE}"
            )

            data, provider_used = self.llm.generate_json_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                log_callback=log_callback,
            )
            if data and isinstance(data.get("prompts"), list) and len(data["prompts"]) > 0:
                for idx, item in enumerate(data["prompts"], start=1):
                    if not isinstance(item, dict) or not item.get("prompt"):
                        continue
                    a_type = "isolated" if str(item.get("asset_type", "")).lower() == "isolated" else "scene"
                    target_bucket = isolated_prompts if a_type == "isolated" else scene_prompts
                    target_limit = n_isolated if a_type == "isolated" else n_scene
                    if len(target_bucket) >= target_limit:
                        continue

                    raw_prompt = str(item["prompt"]).strip()
                    subject = str(item.get("subject") or item.get("theme") or "commercial subject").strip()
                    theme = str(item.get("theme") or subject.title()).strip()

                    # Reject edge-risk isolated subjects (glass, fur, steam, droplets, etc.)
                    if a_type == "isolated":
                        risks = assess_isolation_risk(f"{subject} {raw_prompt}")
                        if risks:
                            log_callback(
                                f"   ⚠️ Skipped edge-risk isolated prompt '{subject}' ({', '.join(risks)})"
                            )
                            continue

                    # Reject repeats against 120-day rolling history and current session
                    if history.is_duplicate(subject, theme, raw_prompt, a_type, extra_pool=session_entries):
                        log_callback(f"   ⏭️  Skipped repeat prompt '{subject}' (already generated in last {history_retention_days} days)")
                        continue

                    saturation = assess_saturation(subject)
                    if saturation:
                        log_callback(f"   ⏭️  Skipped '{subject}': {saturation[0]} (Adobe 'Similar content' risk)")
                        continue

                    ext = ".png" if a_type == "isolated" else ".jpg"
                    folder_slug = str(item.get("folder_slug", "stock_batch")).strip().lower().replace(" ", "_")[:24]
                    raw_fn_slug = str(item.get("filename_slug", "")).strip() or f"{folder_slug}_{idx:02d}"
                    suggested_filename = sanitize_filename(raw_fn_slug, ext=ext, max_len=30)
                    cleaned_prompt = _clean_prompt_forbidden(raw_prompt, asset_type=a_type)
                    used_style = ""
                    if a_type == "scene":
                        styled, used_style = apply_style_rotation(cleaned_prompt, subject, "photo", history, session_entries)
                        if styled is None:
                            log_callback(f"   ⏭️  Skipped '{subject}': already 3 styles/angles (Adobe similar-content limit)")
                            continue
                        cleaned_prompt = styled
                    elif a_type == "isolated":
                        styled, used_style = apply_style_rotation(
                            cleaned_prompt, subject, "isolated_view", history, session_entries, label="Camera view"
                        )
                        if styled is None:
                            log_callback(f"   ⏭️  Skipped '{subject}': already 3 camera views (Adobe similar-content limit)")
                            continue
                        cleaned_prompt = styled
                    candidate_entry = {
                        "asset_type": a_type,
                        "aspect_ratio": "1:1" if a_type == "isolated" else "3:2",
                        "subject": subject,
                        "theme": theme,
                        "buyer": str(item.get("buyer", "Commercial marketing & design")).strip(),
                        "folder_slug": folder_slug,
                        "suggested_filename": suggested_filename,
                        "prompt": cleaned_prompt,
                        "negative_prompt": NEGATIVE_PROMPT_ISOLATED if a_type == "isolated" else NEGATIVE_PROMPT_SCENE,
                    }
                    llm_issues = validate_single_prompt(candidate_entry)
                    if llm_issues:
                        log_callback(
                            f"   ⚠️ Skipped non-compliant LLM prompt '{subject}' ({', '.join(llm_issues)})"
                        )
                        continue

                    target_bucket.append(candidate_entry)
                    session_entries.append(history.make_entry(subject, theme, raw_prompt, a_type, style=used_style))

                log_callback(
                    f"   ✅ Accepted {len(scene_prompts) + len(isolated_prompts)} unique prompt(s) via Free-Tier provider: {provider_used}"
                )

        # 2. Top up any remaining slots (or full offline generation) with anti-repeat combinatorial library
        need_scene = n_scene - len(scene_prompts)
        need_isolated = n_isolated - len(isolated_prompts)
        if need_scene > 0 or need_isolated > 0:
            if not scene_prompts and not isolated_prompts:
                provider_used = "offline_commercial_library"
                log_callback(
                    "\nℹ️ Using curated H-90..H-120 Commercial Library + 120-Day Anti-Repeat Engine (Rp 0, edge-safe isolated)..."
                )
            else:
                log_callback(
                    f"\nℹ️ Topping up {need_scene + need_isolated} remaining slot(s) from edge-safe H-90..H-120 library..."
                )

            rotation_seed = ref_today.toordinal()
            for a_type, bucket, needed in (
                ("scene", scene_prompts, need_scene),
                ("isolated", isolated_prompts, need_isolated),
            ):
                if needed <= 0:
                    continue
                candidates = generate_offline_candidates(a_type, target_months, rotation_seed)
                if niche_focus:
                    nf = niche_focus.lower()
                    matched = [c for c in candidates if nf in c["subject"].lower() or nf in c["buyer"].lower()]
                    others = [c for c in candidates if c not in matched]
                    candidates = matched + others

                added = 0
                for cand in candidates:
                    if added >= needed:
                        break
                    if history.is_duplicate(
                        cand["subject"],
                        cand["theme"],
                        cand["prompt"],
                        a_type,
                        variant_key=cand["variant_key"],
                        extra_pool=session_entries,
                    ):
                        continue
                    ext = ".png" if a_type == "isolated" else ".jpg"
                    idx_num = len(bucket) + 1
                    entry_out = {
                        "asset_type": a_type,
                        "aspect_ratio": cand["aspect_ratio"],
                        "subject": cand["subject"],
                        "theme": cand["theme"],
                        "buyer": cand["buyer"],
                        "folder_slug": cand["folder_slug"],
                        "suggested_filename": sanitize_filename(
                            f"{cand['folder_slug']}_{idx_num:02d}", ext=ext, max_len=30
                        ),
                        "prompt": _clean_prompt_forbidden(cand["prompt"], asset_type=a_type),
                        "negative_prompt": NEGATIVE_PROMPT_ISOLATED if a_type == "isolated" else NEGATIVE_PROMPT_SCENE,
                    }
                    bucket.append(entry_out)
                    session_entries.append(
                        history.make_entry(
                            cand["subject"],
                            cand["theme"],
                            cand["prompt"],
                            a_type,
                            variant_key=cand["variant_key"],
                        )
                    )
                    added += 1

        # Persist accepted prompts into 120-day rolling anti-repeat history
        for hist_entry in session_entries:
            history.add(hist_entry)
        history.save()

        prompts = scene_prompts + isolated_prompts
        validation_report = self._log_and_save_prompt_validation(
            output_dir=output_dir,
            prompts=prompts,
            mode="research",
            log_callback=log_callback,
        )

        # Export 2 tool-specific .txt files (Scene JPG for Gemini, Isolated PNG for Google Flow) + JSON backup
        ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        scene_txt_path = output_dir / f"gemini_illustration_asset_{ts}.txt"
        isolated_txt_path = output_dir / f"flow_isolated_asset_{ts}.txt"
        json_path = output_dir / f"prompts_{ts}.json"
        written_txt_paths: List[Path] = []

        if scene_prompts:
            self._write_scene_gemini_txt(
                txt_path=scene_txt_path,
                prompts=scene_prompts,
                window_label=window_label,
                horizon_min=horizon_days_min,
                horizon_max=horizon_days_max,
                history_count=len(history.entries),
                retention_days=history_retention_days,
                provider=provider_used,
                niche_focus=niche_focus,
            )
            written_txt_paths.append(scene_txt_path)

        if isolated_prompts:
            self._write_isolated_flow_txt(
                txt_path=isolated_txt_path,
                prompts=isolated_prompts,
                window_label=window_label,
                horizon_min=horizon_days_min,
                horizon_max=horizon_days_max,
                history_count=len(history.entries),
                retention_days=history_retention_days,
                provider=provider_used,
                niche_focus=niche_focus,
            )
            written_txt_paths.append(isolated_txt_path)

        primary_txt = written_txt_paths[0] if written_txt_paths else scene_txt_path
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "generated_at": datetime.now().isoformat(),
                    "target_window": window_label,
                    "horizon_days": [horizon_days_min, horizon_days_max],
                    "provider": provider_used,
                    "niche_focus": niche_focus,
                    "history_count": len(history.entries),
                    "validation_report": validation_report,
                    "txt_files": {
                        "scene_jpg": str(scene_txt_path) if scene_prompts else None,
                        "isolated_png": str(isolated_txt_path) if isolated_prompts else None,
                    },
                    "prompts": prompts,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        if scene_prompts:
            log_callback(f"\n📝 [1/2] Scene JPG Prompts (Gemini)       : {scene_txt_path}")
        if isolated_prompts:
            log_callback(f"📝 [2/2] Isolated PNG Prompts (Google Flow): {isolated_txt_path}")
        log_callback(f"📦 Structured JSON backup saved to         : {json_path}")
        log_callback(f"🛡️  Anti-Repeat History updated            : {history.path} ({len(history.entries)} tracked)")

        return {
            "count": len(prompts),
            "provider": provider_used,
            "target_window": window_label,
            "txt_path": primary_txt,
            "scene_txt_path": scene_txt_path if scene_prompts else None,
            "isolated_txt_path": isolated_txt_path if isolated_prompts else None,
            "txt_paths": written_txt_paths,
            "json_path": json_path,
            "history_path": history.path,
            "history_count": len(history.entries),
            "validation_report": validation_report,
            "prompts": prompts,
        }

    @staticmethod
    def _write_scene_gemini_txt(
        txt_path: Path,
        prompts: List[Dict[str, Any]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        history_count: int,
        retention_days: int,
        provider: str,
        niche_focus: Optional[str],
        events_out: Optional[List[Dict[str, Any]]] = None,
        regions: Optional[List[str]] = None,
        live_trends: Optional[List[str]] = None,
        event_history_count: Optional[int] = None,
        event_cooldown_days: Optional[int] = None,
    ):
        total = sum(len(e.get("scene", [])) for e in events_out) if events_out else len(prompts)
        lines = [
            "======================================================================",
            " FILE 1/3: FULL-SCENE COMMERCIAL JPEGs (.jpg) — FOR GEMINI (Aspect Ratio 3:2)",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max})",
            f" Total Prompts : {total} Scene Prompts (.jpg)",
            f" Anti-Repeat   : {history_count} subjects ({retention_days}-day rolling memory)",
            f" Engine        : {provider}",
            f" Niche Focus   : {niche_focus or 'Auto Daily Commercial Rotation'}",
        ]
        if regions:
            lines.append(
                f" Global Trends : {', '.join(regions)} -> {', '.join((live_trends or [])[:5]) or 'Catalog Rotation'}"
            )
        if event_history_count is not None and event_cooldown_days is not None:
            lines.append(f" Event Memory  : {event_history_count} events ({event_cooldown_days}-day cooldown)")
        lines.extend([
            "======================================================================",
            "",
            "GEMINI IMAGE GENERATION WORKFLOW (SCENE .JPG):",
            " 1. Copy PROMPT (COPY BELOW) and paste directly into Gemini.",
            "    (Wide 3:2 landscape framing & exclusions are embedded in natural English.)",
            " 2. Save generated images into: ~/Desktop/microstock_generator/<folder_slug>/raw/",
            "    (Any download filename is fine — Step 2 auto-converts to sRGB .jpg & renames to Suggested File.)",
            " 3. Run Step 2 (Step2_Process_And_Metadata.command) for QC + Upscale + SEO + CSV.",
            QUALITY_TIP_1,
            QUALITY_TIP_2,
            QUALITY_TIP_3,
            "",
        ])

        def _append_scene_item(idx: int, p: Dict[str, Any], prefix: str = ""):
            raw_p = str(p.get("prompt", "")).strip()
            display_prompt = raw_p if "3:2" in raw_p else f"{raw_p}, wide 3:2 horizontal aspect ratio"
            tag = f"[{prefix}{idx:02d}]" if prefix else f"[{idx:02d}]"
            lines.extend([
                f"{tag} {p.get('subject', p.get('theme', 'Scene'))}",
                f"Theme / Event : {p.get('theme', '')}",
                f"Target Buyer  : {p.get('buyer', '')}",
                f"Batch Folder  : {p.get('folder_slug', 'stock_batch')}/raw/",
                f"Suggested File: {p.get('suggested_filename', '')}  (<= 30 chars, .jpg)",
                f"Aspect Ratio  : {p.get('aspect_ratio', '3:2')}",
                "PROMPT (COPY BELOW):",
                display_prompt,
                f"NEGATIVE PROMPT (Reference): {p.get('negative_prompt', NEGATIVE_PROMPT_SCENE)}",
                "----------------------------------------------------------------------",
                "",
            ])

        if events_out:
            for ev_num, ev in enumerate(events_out, start=1):
                ev_scenes = ev.get("scene", [])
                if not ev_scenes:
                    continue
                lines.extend([
                    "######################################################################",
                    f" EVENT {ev_num}: {ev['name'].upper()} ({len(ev_scenes)} Scene .jpg for Gemini)",
                    f" Region: {ev['region']} | Category: {ev['category']} | Batch: {ev['folder_slug']}/raw/",
                    f" Buyers: {ev['buyer']}",
                    "######################################################################",
                    "",
                ])
                for i, p in enumerate(ev_scenes, start=1):
                    _append_scene_item(i, p, prefix="S")
        else:
            for i, p in enumerate(prompts, start=1):
                _append_scene_item(i, p)

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _write_isolated_flow_txt(
        txt_path: Path,
        prompts: List[Dict[str, Any]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        history_count: int,
        retention_days: int,
        provider: str,
        niche_focus: Optional[str],
        events_out: Optional[List[Dict[str, Any]]] = None,
        regions: Optional[List[str]] = None,
        live_trends: Optional[List[str]] = None,
        event_history_count: Optional[int] = None,
        event_cooldown_days: Optional[int] = None,
    ):
        total = sum(len(e.get("isolated", [])) for e in events_out) if events_out else len(prompts)
        lines = [
            "======================================================================",
            " FILE 2/3: EDGE-SAFE ISOLATED TRANSPARENT PNGs (.png) — FOR GOOGLE FLOW (Aspect Ratio 1:1)",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max})",
            f" Total Prompts : {total} Isolated Prompts (.png)",
            f" Anti-Repeat   : {history_count} subjects ({retention_days}-day rolling memory)",
            f" Engine        : {provider}",
            f" Niche Focus   : {niche_focus or 'Auto Daily Commercial Rotation'}",
        ]
        if regions:
            lines.append(
                f" Global Trends : {', '.join(regions)} -> {', '.join((live_trends or [])[:5]) or 'Catalog Rotation'}"
            )
        if event_history_count is not None and event_cooldown_days is not None:
            lines.append(f" Event Memory  : {event_history_count} events ({event_cooldown_days}-day cooldown)")
        lines.extend([
            "======================================================================",
            "",
            "GOOGLE FLOW (IMAGE / IMAGEN) WORKFLOW (ISOLATED .PNG):",
            " 1. Open Google Flow -> Image mode -> set Aspect Ratio to 1:1 (Square).",
            " 2. Copy PROMPT (COPY BELOW) (#FFFFFF pure white opaque studio recipe).",
            " 3. Save downloaded images into: ~/Desktop/microstock_generator/<folder_slug>/raw/",
            " 4. Step 2 automatically flattens white matte (>250 -> #FFFFFF), removes background",
            "    via BiRefNet + PyMatting anti-halo, embeds sRGB ICC, and renames to Suggested File (.png).",
            QUALITY_TIP_1,
            QUALITY_TIP_2,
            QUALITY_TIP_3,
            "",
        ])

        def _append_iso_item(idx: int, p: Dict[str, Any], prefix: str = ""):
            tag = f"[{prefix}{idx:02d}]" if prefix else f"[{idx:02d}]"
            lines.extend([
                f"{tag} {p.get('subject', p.get('theme', 'Isolated'))}",
                f"Theme / Event : {p.get('theme', '')}",
                f"Target Buyer  : {p.get('buyer', '')}",
                f"Batch Folder  : {p.get('folder_slug', 'stock_batch')}/raw/",
                f"Suggested File: {p.get('suggested_filename', '')}  (<= 30 chars, .png)",
                f"Aspect Ratio  : {p.get('aspect_ratio', '1:1')}",
                "PROMPT (COPY BELOW):",
                str(p.get("prompt", "")).strip(),
                f"NEGATIVE PROMPT / AVOID: {p.get('negative_prompt', NEGATIVE_PROMPT_ISOLATED)}",
                "----------------------------------------------------------------------",
                "",
            ])

        if events_out:
            for ev_num, ev in enumerate(events_out, start=1):
                ev_isos = ev.get("isolated", [])
                if not ev_isos:
                    continue
                lines.extend([
                    "######################################################################",
                    f" EVENT {ev_num}: {ev['name'].upper()} ({len(ev_isos)} Isolated .png for Google Flow)",
                    f" Region: {ev['region']} | Category: {ev['category']} | Batch: {ev['folder_slug']}/raw/",
                    f" Buyers: {ev['buyer']}",
                    "######################################################################",
                    "",
                ])
                for i, p in enumerate(ev_isos, start=1):
                    _append_iso_item(i, p, prefix="I")
        else:
            for i, p in enumerate(prompts, start=1):
                _append_iso_item(i, p)

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _write_video_flow_mov_txt(
        txt_path: Path,
        prompts: List[Dict[str, Any]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        history_count: int,
        retention_days: int,
        provider: str,
        niche_focus: Optional[str],
        video_category: str = "all",
        events_out: Optional[List[Dict[str, Any]]] = None,
        regions: Optional[List[str]] = None,
        live_trends: Optional[List[str]] = None,
        event_history_count: Optional[int] = None,
        event_cooldown_days: Optional[int] = None,
    ):
        total = sum(len(e.get("video", [])) for e in events_out) if events_out else len(prompts)
        lines = [
            "======================================================================",
            " FILE 3/3: COMMERCIAL STOCK VIDEOS (.mov) — FOR GOOGLE FLOW (VEO) (16:9 / 9:16 -> ProRes 422 HQ .mov)",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max})",
            f" Category      : {video_category}",
            f" Total Prompts : {total} Video Prompts (.mov)",
            f" Anti-Repeat   : {history_count} subjects ({retention_days}-day rolling memory)",
            f" Engine        : {provider}",
            f" Niche Focus   : {niche_focus or 'Auto Daily Commercial Rotation'}",
        ]
        if regions:
            lines.append(
                f" Global Trends : {', '.join(regions)} -> {', '.join((live_trends or [])[:5]) or 'Catalog Rotation'}"
            )
        if event_history_count is not None and event_cooldown_days is not None:
            lines.append(f" Event Memory  : {event_history_count} events ({event_cooldown_days}-day cooldown)")
        lines.extend([
            "======================================================================",
            "",
            "GOOGLE FLOW (VEO) WORKFLOW (VIDEO .MOV):",
            " 1. Open Google Flow -> Video mode -> set Aspect Ratio (16:9 or 9:16) & Duration 8s (min 5s).",
            " 2. IMPORTANT: Upscale 720p results inside Flow to 1080p or 4K before downloading!",
            " 3. Save downloaded video clips into: ~/Desktop/microstock_generator/<folder_slug>/raw/",
            " 4. Run Step 2 (Step2_Process_And_Metadata.command) to:",
            "    - Strip Veo native audio (-an) and transcode to Apple ProRes 422 HQ (.mov)",
            "    - Audit the t=5.0s Adobe Stock thumbnail frame via Vision QC",
            "    - Auto-rename output to Suggested File (.mov) + generate adobe_stock_metadata.csv",
            "",
        ])

        def _append_video_item(idx: int, p: Dict[str, Any], prefix: str = ""):
            tag = f"[{prefix}{idx:02d}]" if prefix else f"[{idx:02d}]"
            vcat = str(p.get("video_category", "motion_bg")).upper()
            lines.extend([
                f"{tag} {p.get('subject', p.get('theme', 'Video'))}  [{vcat}]",
                f"Theme / Event   : {p.get('theme', '')}",
                f"Target Buyer    : {p.get('buyer', '')}",
                f"Flow Settings   : Aspect={p.get('aspect_ratio', '16:9')} | Duration={p.get('recommended_duration', '8s')} | Camera={p.get('camera_motion', 'Steady')}",
                f"Blend / Utility : {p.get('blend_mode', 'Normal')}",
                f"Batch Folder    : {p.get('folder_slug', 'flow_videos')}/raw/",
                f"Suggested File: {p.get('suggested_filename', '')}  (<= 30 chars, .mov)",
                "PROMPT (COPY TO GOOGLE FLOW):",
                str(p.get("prompt", "")).strip(),
                f"AVOID / EXCLUDE : {p.get('negative_prompt', VIDEO_NEGATIVE_HINTS.get('motion_bg', ''))}",
                "----------------------------------------------------------------------",
                "",
            ])

        if events_out:
            for ev_num, ev in enumerate(events_out, start=1):
                ev_videos = ev.get("video", [])
                if not ev_videos:
                    continue
                lines.extend([
                    "######################################################################",
                    f" EVENT {ev_num}: {ev['name'].upper()} ({len(ev_videos)} Video .mov for Google Flow)",
                    f" Region: {ev['region']} | Category: {ev['category']} | Batch: {ev['folder_slug']}/raw/",
                    f" Buyers: {ev['buyer']}",
                    "######################################################################",
                    "",
                ])
                for i, p in enumerate(ev_videos, start=1):
                    _append_video_item(i, p, prefix="V")
        else:
            for i, p in enumerate(prompts, start=1):
                _append_video_item(i, p)

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _write_copy_paste_txt(
        txt_path: Path,
        prompts: List[Dict[str, str]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        history_count: int,
        retention_days: int,
        provider: str,
        niche_focus: Optional[str],
    ):
        scenes = [p for p in prompts if p["asset_type"] == "scene"]
        isolated = [p for p in prompts if p["asset_type"] == "isolated"]

        lines = [
            "======================================================================",
            " HIGH-DEMAND COMMERCIAL MICROSTOCK PROMPT PACK (ADOBE STOCK READY)",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max} | 3-4 Months Ahead)",
            f" Anti-Repeat   : {history_count} unique subjects tracked ({retention_days}-day rolling memory)",
            f" Engine        : {provider}",
            f" Niche Focus   : {niche_focus or 'Auto (3-4 Month Seasonal + Daily Evergreen Rotation)'}",
            "======================================================================",
            "",
            "HOW TO USE (HYBRID WORKFLOW):",
            " 1. Copy the PROMPT below into your image generator (Firefly / Flux / Midjourney / Ideogram).",
            " 2. If your generator supports Negative Prompt / Exclude / --no, paste NEGATIVE PROMPT too.",
            " 3. Match the recommended Aspect Ratio (3:2 for Scenes, 1:1 for Isolated PNGs).",
            " 4. Save generated images into: ~/Desktop/microstock_generator/<folder_slug>/raw/ (any filename ok; Step 2 auto-names from Suggested File)",
            " 5. Run Step 2 pipeline: Step2_Process_And_Metadata.command (Vision QC + SEO + Upscale + CSV)",
            "",
        ]

        if scenes:
            lines.append("######################################################################")
            lines.append(f" PART A: FULL-SCENE COMMERCIAL JPEGs ({len(scenes)} Prompts | Aspect Ratio 3:2)")
            lines.append("######################################################################")
            lines.append("")
            for i, p in enumerate(scenes, start=1):
                lines.extend([
                    f"[{i:02d}] {p['theme']}",
                    f"Subject       : {p.get('subject', p['theme'])}",
                    f"Target Buyer  : {p['buyer']}",
                    f"Batch Folder  : {p['folder_slug']}/raw/",
                    f"Suggested File: {p.get('suggested_filename', '')}  (<= 30 chars, Adobe Stock ready)",
                    f"Aspect Ratio  : {p['aspect_ratio']}",
                    "PROMPT (COPY BELOW):",
                    p["prompt"],
                    f"NEGATIVE PROMPT (Optional): {p.get('negative_prompt', NEGATIVE_PROMPT_SCENE)}",
                    "----------------------------------------------------------------------",
                    "",
                ])

        if isolated:
            lines.append("######################################################################")
            lines.append(f" PART B: EDGE-SAFE ISOLATED TRANSPARENT PNGs ({len(isolated)} Prompts | Aspect Ratio 1:1)")
            lines.append(" TIP: Solid opaque, true-to-life colored subjects on #FFFFFF with f/11 natural sharp focus")
            lines.append("      minimize halos, soft edges, and pixel gaps on Adobe Stock.")
            lines.append("######################################################################")
            lines.append("")
            for i, p in enumerate(isolated, start=1):
                lines.extend([
                    f"[{i:02d}] {p['theme']}",
                    f"Subject       : {p.get('subject', p['theme'])}",
                    f"Target Buyer  : {p['buyer']}",
                    f"Batch Folder  : {p['folder_slug']}/raw/",
                    f"Suggested File: {p.get('suggested_filename', '')}  (<= 30 chars, Adobe Stock ready)",
                    f"Aspect Ratio  : {p['aspect_ratio']}",
                    "PROMPT (COPY BELOW):",
                    p["prompt"],
                    f"NEGATIVE PROMPT (Optional): {p.get('negative_prompt', NEGATIVE_PROMPT_ISOLATED)}",
                    "----------------------------------------------------------------------",
                    "",
                ])

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def run_video_research(
        self,
        output_dir: Path,
        count: int = 10,
        niche_focus: Optional[str] = None,
        video_category: str = "all",
        horizon_days_min: int = 60,
        horizon_days_max: int = 120,
        history_retention_days: int = 120,
        today: Optional[date] = None,
        log_callback=print,
    ) -> Dict[str, Any]:
        """
        Execute Step 1 Google Flow (Veo) Video Research and export copy-paste ready
        video prompt packs (.txt & .json) with H-60..H-120 seasonal demand targeting
        and 120-day anti-repeat memory.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        ref_today = today or date.today()
        cat_filter = (video_category or "all").strip().lower()
        if cat_filter not in VIDEO_CATEGORIES:
            cat_filter = "all"

        history = PromptHistory(
            output_dir / "video_prompt_history.json",
            retention_days=history_retention_days,
            **self.history_kwargs,
        )
        review_feedback_line = _load_review_feedback(output_dir)

        window_label, seasonal_themes = get_upcoming_seasonal_themes(
            today=ref_today,
            min_days=horizon_days_min,
            max_days=horizon_days_max,
        )
        target_months = get_upcoming_target_months(
            today=ref_today,
            min_days=horizon_days_min,
            max_days=horizon_days_max,
        )
        rotating_niches = daily_video_niche_rotation(today=ref_today, n=3)
        recent_avoid = history.recent_subjects(limit=60)

        log_callback(
            f"📅 Target Video Buyer Window (H-{horizon_days_min} to H-{horizon_days_max}): {window_label}"
        )
        for st in seasonal_themes:
            log_callback(f"   • {st['theme']} ({st['category']})")
        log_callback(f"🎬 Video Category Focus      : {cat_filter}")
        log_callback(f"🔄 Today's Video Verticals   : {', '.join(rotating_niches)}")
        log_callback(
            f"🛡️  Video Anti-Repeat Memory  : {len(history.entries)} subject(s) tracked (last {history_retention_days} days)"
        )

        log_callback("\n🌐 Fetching live Google Trends RSS signals (free)...")
        live_trends = fetch_google_trends_rss(geo="US", max_items=10)
        if live_trends:
            log_callback(f"   ✅ Fetched {len(live_trends)} live trend signals: {', '.join(live_trends[:5])}...")
        else:
            log_callback("   ℹ️ Live RSS unavailable/offline — using H-60..H-120 seasonal + video evergreen signals.")

        rotating_niches, _video_market_signals, video_market_brief = self._apply_market_niche_filter(
            rotating_niches,
            key_fn=str,
            media_type="video",
            min_keep=2,
            log_callback=log_callback,
        )

        video_prompts: List[Dict[str, str]] = []
        session_entries: List[Dict[str, Any]] = []
        provider_used = "offline_video_library"

        if self.llm.available_text_providers():
            log_callback(
                f"\n🤖 Synthesizing {count} Google Flow (Veo) commercial video prompts via Free-Tier LLM "
                f"({', '.join(self.llm.available_text_providers())})..."
            )
            cat_guide = ", ".join(f"{k} ({v['aspect_ratio']})" for k, v in VIDEO_CATEGORIES.items())
            system_prompt = (
                "You are a Top-1% Adobe Stock Video Creative Director & Google Flow (Veo) Prompt Engineer. "
                "Generate commercial-grade, high-demand B-roll, motion background, VFX overlay, product podium, "
                "and seasonal video prompts designed to pass Adobe Stock Video moderation (35% royalty) on the first try.\n"
                "MANDATORY ADOBE STOCK & GOOGLE FLOW RULES:\n"
                "1. ZERO IP/LEGAL/RELEASE RISK: Never mention brands, logos, trademarks, protected landmarks, "
                "living/deceased artists ('in the style of ...'), recognizable human faces, or complex crowds.\n"
                "2. FUNCTIONAL COMMERCIAL UTILITY (NO WEIRD/CHAOTIC AI CLIPS): Buyers want clean, calm, usable "
                "footage: locked-off tripod, ultra-slow dolly, steady pan, or smooth aerial forward glide.\n"
                "   NEVER use whip pan, handheld shake, fast cuts, montage, or rapid zoom.\n"
                "3. 5TH-SECOND THUMBNAIL STABILITY: Keep motion continuous and visually clear across the entire 8s clip "
                "so the automatic t=5.0s thumbnail frame is sharp and free of morphing.\n"
                "4. ZERO TEXT / NUMBERS / CHARTS / AUDIO / BUZZWORDS (CRITICAL — PROTECT FLOW CREDITS): "
                "NEVER generate financial charts, graphs, dashboards, stock tickers, spreadsheets, device screens with UI, "
                "calendars, clocks, signage, book pages, keyboards, or any object that renders numbers/letters (Veo creates "
                "garbled digits that fail OCR & Adobe QC). Show finance/tech/healthcare via purely visual motion (flowing silk, "
                "glass prisms, glowing particles on #000000, sunlit architectural shadows, clean server LEDs with zero text/numbers). "
                "Never include '8k', '4k', 'hd', 'photorealistic', 'unreal engine', 'octane render', 'masterpiece'. "
                "Always include 'no text, no numbers, no digits, no labels, no logos, no watermarks'.\n"
                f"5. CATEGORIES ({cat_guide}):\n"
                "   - vfx_overlay: MUST state 'isolated on a solid pure black background (#000000)' for Screen/Add blend.\n"
                "   - podium_video: Empty marble/travertine/oak podium with moving sunlight/leaf shadows and empty center copy space.\n"
                "   - vertical_broll: Aspect ratio '9:16' vertical framing for Reels/TikTok/Shorts.\n"
                "Respond ONLY in valid JSON with key 'prompts':\n"
                '{"prompts": [{"video_category": "motion_bg"|"vfx_overlay"|"seasonal_video"|"podium_video"|"macro_aerial"|"vertical_broll", '
                '"aspect_ratio": "16:9"|"9:16", "subject": "concise 3-6 word subject", "theme": "...", "buyer": "...", '
                '"camera_motion": "...", "blend_mode": "Normal"|"Screen / Add", '
                '"folder_slug": "short_snake_case", "filename_slug": "specific_video_01", "prompt": "..."}]}'
            )

            seasonal_summary = "; ".join(f"{t['theme']} ({t['buyer']})" for t in seasonal_themes)
            trend_summary = ", ".join(live_trends) if live_trends else "N/A"
            niche_line = f"Primary Niche Focus requested by user: {niche_focus}\n" if niche_focus else ""
            cat_line = (
                f"Strictly generate prompts ONLY in video_category='{cat_filter}'."
                if cat_filter != "all"
                else "Distribute prompts across high-demand categories: motion_bg, vfx_overlay, seasonal_video, podium_video, macro_aerial, vertical_broll."
            )
            avoid_line = (
                "DO NOT REPEAT or closely resemble ANY of these previously generated subjects:\n"
                + "; ".join(recent_avoid)
                + "\n"
                if recent_avoid
                else ""
            )

            user_prompt = (
                f"Target commercial buyer window (H-{horizon_days_min} to H-{horizon_days_max}): {window_label}\n"
                f"Upcoming high-demand seasonal themes: {seasonal_summary}\n"
                f"Today's rotating video verticals: {', '.join(rotating_niches)}\n"
                f"{page_one_avoid_line(kinds=('video',))}\n"
                f"{TOP_SELLER_PROMPT_LINE}\n"
                f"Current public trend signals: {trend_summary}\n"
                f"{video_market_brief}"
                f"{niche_line}"
                f"{niche_drill_line(niche_focus)}"
                f"{NICHE_DRILL_PROMPT_LINE}\n"
                f"{review_feedback_line}"
                f"{cat_line}\n"
                f"{avoid_line}"
                f"Generate exactly {count} distinct, never-repeated Google Flow (Veo) commercial video prompts."
            )

            data, provider_used = self.llm.generate_json_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                log_callback=log_callback,
            )
            if data and isinstance(data.get("prompts"), list) and len(data["prompts"]) > 0:
                for idx, item in enumerate(data["prompts"], start=1):
                    if len(video_prompts) >= count:
                        break
                    if not isinstance(item, dict) or not item.get("prompt"):
                        continue

                    vcat = str(item.get("video_category", "motion_bg")).strip().lower()
                    if vcat not in VIDEO_CATEGORIES:
                        vcat = cat_filter if cat_filter != "all" else "motion_bg"
                    if cat_filter != "all" and vcat != cat_filter:
                        vcat = cat_filter

                    raw_prompt = str(item["prompt"]).strip()
                    subject = str(item.get("subject") or item.get("theme") or "commercial motion clip").strip()
                    theme = str(item.get("theme") or subject.title()).strip()

                    vid_risks = assess_video_qa_risk(f"{subject} {raw_prompt}")
                    if vid_risks:
                        log_callback(
                            f"   ⚠️ Skipped high-QA-risk LLM video '{subject}' ({'; '.join(vid_risks)}) — protecting Flow credits"
                        )
                        continue

                    if history.is_duplicate(subject, theme, raw_prompt, f"video:{vcat}", extra_pool=session_entries):
                        log_callback(f"   ⏭️  Skipped repeat video prompt '{subject}' (already in {history_retention_days}d history)")
                        continue

                    cat_meta = VIDEO_CATEGORIES[vcat]
                    aspect_ratio = "9:16" if vcat == "vertical_broll" else str(item.get("aspect_ratio") or cat_meta["aspect_ratio"])
                    if aspect_ratio not in ("16:9", "9:16"):
                        aspect_ratio = cat_meta["aspect_ratio"]

                    folder_slug = str(item.get("folder_slug", "flow_videos")).strip().lower().replace(" ", "_")[:24]
                    raw_fn_slug = str(item.get("filename_slug", "")).strip() or f"{folder_slug}_{idx:02d}"
                    suggested_filename = sanitize_filename(raw_fn_slug, ext=".mov", max_len=30)
                    cleaned_prompt, _ = lint_video_prompt(raw_prompt, video_category=vcat)

                    video_prompts.append({
                        "asset_type": "video",
                        "video_category": vcat,
                        "category_label": cat_meta["label"],
                        "aspect_ratio": aspect_ratio,
                        "blend_mode": str(item.get("blend_mode") or cat_meta["blend_mode"]).strip(),
                        "recommended_duration": cat_meta["target_duration"],
                        "camera_motion": str(item.get("camera_motion") or "Slow smooth steady motion").strip(),
                        "subject": subject,
                        "theme": theme,
                        "buyer": str(item.get("buyer", "Commercial agencies, editors & corporate teams")).strip(),
                        "folder_slug": folder_slug,
                        "suggested_filename": suggested_filename,
                        "prompt": cleaned_prompt,
                        "negative_prompt": VIDEO_NEGATIVE_HINTS.get(vcat, VIDEO_NEGATIVE_HINTS["motion_bg"]),
                    })
                    session_entries.append(history.make_entry(subject, theme, raw_prompt, f"video:{vcat}"))

                log_callback(
                    f"   ✅ Accepted {len(video_prompts)} unique Flow video prompt(s) via Free-Tier provider: {provider_used}"
                )

        # Top up remaining slots (or full offline mode)
        needed = count - len(video_prompts)
        if needed > 0:
            if not video_prompts:
                provider_used = "offline_video_library"
                log_callback(
                    "\nℹ️ Using curated H-60..H-120 Google Flow Video Library + 120-Day Anti-Repeat Engine (Rp 0)..."
                )
            else:
                log_callback(f"\nℹ️ Topping up {needed} remaining video slot(s) from Flow commercial library...")

            rotation_seed = ref_today.toordinal()
            candidates = generate_offline_video_candidates(
                video_category=cat_filter,
                target_months=target_months,
                rotation_seed=rotation_seed,
            )
            if niche_focus:
                nf = niche_focus.lower()
                matched = [
                    c for c in candidates
                    if nf in c["subject"].lower() or nf in c["theme"].lower() or nf in c["buyer"].lower()
                ]
                others = [c for c in candidates if c not in matched]
                candidates = matched + others

            for cand in candidates:
                if len(video_prompts) >= count:
                    break
                vcat = cand["video_category"]
                if history.is_duplicate(
                    cand["subject"],
                    cand["theme"],
                    cand["prompt"],
                    f"video:{vcat}",
                    variant_key=cand["variant_key"],
                    extra_pool=session_entries,
                ):
                    continue
                idx_num = len(video_prompts) + 1
                cleaned_prompt, _ = lint_video_prompt(cand["prompt"], video_category=vcat)
                video_prompts.append({
                    "asset_type": "video",
                    "video_category": vcat,
                    "category_label": cand["category_label"],
                    "aspect_ratio": cand["aspect_ratio"],
                    "blend_mode": cand["blend_mode"],
                    "recommended_duration": cand["recommended_duration"],
                    "camera_motion": cand["camera_motion"],
                    "subject": cand["subject"],
                    "theme": cand["theme"],
                    "buyer": cand["buyer"],
                    "folder_slug": cand["folder_slug"],
                    "suggested_filename": sanitize_filename(
                        f"{cand['folder_slug']}_{idx_num:02d}", ext=".mov", max_len=30
                    ),
                    "prompt": cleaned_prompt,
                    "negative_prompt": VIDEO_NEGATIVE_HINTS.get(vcat, VIDEO_NEGATIVE_HINTS["motion_bg"]),
                })
                session_entries.append(
                    history.make_entry(
                        cand["subject"],
                        cand["theme"],
                        cand["prompt"],
                        f"video:{vcat}",
                        variant_key=cand["variant_key"],
                    )
                )

        for hist_entry in session_entries:
            history.add(hist_entry)
        history.save()

        validation_report = self._log_and_save_prompt_validation(
            output_dir=output_dir,
            prompts=video_prompts,
            mode="research-video",
            log_callback=log_callback,
        )

        ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        txt_path = output_dir / f"flow_video_asset_{ts}.txt"
        json_path = output_dir / f"prompts_video_{ts}.json"

        self._write_video_flow_mov_txt(
            txt_path=txt_path,
            prompts=video_prompts,
            window_label=window_label,
            horizon_min=horizon_days_min,
            horizon_max=horizon_days_max,
            history_count=len(history.entries),
            retention_days=history_retention_days,
            provider=provider_used,
            niche_focus=niche_focus,
            video_category=cat_filter,
        )
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "generated_at": datetime.now().isoformat(),
                    "mode": "video",
                    "video_category": cat_filter,
                    "target_window": window_label,
                    "horizon_days": [horizon_days_min, horizon_days_max],
                    "provider": provider_used,
                    "niche_focus": niche_focus,
                    "history_count": len(history.entries),
                    "validation_report": validation_report,
                    "prompts": video_prompts,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        log_callback(f"\n🎬 Flow Video (.mov) Prompt Pack saved to : {txt_path}")
        log_callback(f"📦 Structured JSON backup saved to        : {json_path}")
        log_callback(f"🛡️  Video Anti-Repeat History             : {history.path} ({len(history.entries)} tracked)")

        return {
            "count": len(video_prompts),
            "provider": provider_used,
            "target_window": window_label,
            "txt_path": txt_path,
            "video_txt_path": txt_path,
            "json_path": json_path,
            "history_path": history.path,
            "history_count": len(history.entries),
            "validation_report": validation_report,
            "prompts": video_prompts,
        }

    @staticmethod
    def _write_video_copy_paste_txt(
        txt_path: Path,
        prompts: List[Dict[str, str]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        history_count: int,
        retention_days: int,
        provider: str,
        niche_focus: Optional[str],
        video_category: str,
    ):
        lines = [
            "======================================================================",
            " GOOGLE FLOW (VEO) COMMERCIAL MICROSTOCK VIDEO PROMPT PACK",
            " Target: Adobe Stock Video (35% Royalty) | Zero Audio | 1080p/4K",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max} | 60-120 Days Ahead)",
            f" Category      : {video_category}",
            f" Anti-Repeat   : {history_count} unique video subjects tracked ({retention_days}-day rolling memory)",
            f" Engine        : {provider}",
            f" Niche Focus   : {niche_focus or 'Auto (Seasonal H-60..H-120 + Video Evergreen Rotation)'}",
            "======================================================================",
            "",
            "GOOGLE FLOW (VEO) WORKFLOW & ADOBE STOCK CHECKLIST:",
            " 1. Paste PROMPT below into Google Flow (Veo).",
            " 2. Set Aspect Ratio (16:9 Horizontal or 9:16 Vertical) and base Duration 8s (min 5s).",
            " 3. IMPORTANT: Upscale 720p results inside Flow to 1080p or 4K before downloading!",
            " 4. Drop downloaded .mp4 files into: ~/Desktop/microstock_generator/<folder_slug>/raw/",
            " 5. Run Step 2 (Step2_Process_And_Metadata.command) to:",
            "    - Strip Veo native audio (-an), normalize H.264 yuv420p & conform FPS (24/25/30/60)",
            "    - Extract & Vision-audit the t=5.0s Adobe Stock thumbnail frame",
            "    - Auto-rename .mp4 + generate adobe_stock_metadata.csv & qa_contact_sheet.jpg",
            " 6. Upload result/*.mp4 + CSV and check 'Created using generative AI tools'.",
            "",
        ]

        for i, p in enumerate(prompts, start=1):
            lines.extend([
                f"[{i:02d}] {p['theme']}  [{p.get('video_category', 'motion_bg').upper()}]",
                f"Subject         : {p.get('subject', p['theme'])}",
                f"Target Buyer    : {p['buyer']}",
                f"Flow Settings   : Aspect={p['aspect_ratio']} | Duration={p.get('recommended_duration', '8s')} | Camera={p.get('camera_motion', 'Steady')}",
                f"Blend / Utility : {p.get('blend_mode', 'Normal')}",
                f"Batch Folder    : {p['folder_slug']}/raw/",
                f"Suggested File  : {p.get('suggested_filename', '')}  (<= 30 chars, Adobe Stock ready)",
                "PROMPT (COPY TO GOOGLE FLOW):",
                p["prompt"],
                f"AVOID / EXCLUDE : {p.get('negative_prompt', VIDEO_NEGATIVE_HINTS['motion_bg'])}",
                "----------------------------------------------------------------------",
                "",
            ])

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def run_unified_event_research(
        self,
        output_dir: Path,
        events_count: int = 5,
        per_type_count: int = 3,
        niche_focus: Optional[str] = None,
        video_category: str = "all",
        horizon_days_min: int = 45,
        horizon_days_max: int = 150,
        history_retention_days: int = 120,
        event_cooldown_days: int = 45,
        today: Optional[date] = None,
        log_callback=print,
        design_per_event: int = 5,
        weighted_allocation: bool = False,
        video_total_count: Optional[int] = None,
        isolated_per_event: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        1-Click Unified Step 1 Global Event Research:
        Rotates global seasonal/cultural/commercial events daily (tracked in event_history.json),
        queries rotating global Google Trends regions, and exports ONE single unified .txt & .json
        containing `per_type_count` Scene (3:2) + `per_type_count` Isolated (1:1) +
        `per_type_count` Google Flow Video (16:9 / 9:16) prompts for EVERY selected event.
        With weighted_allocation the strongest event gets one more per type and the weakest one less.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        ref_today = today or date.today()
        events_count = max(1, int(events_count))
        per_type_count = max(1, int(per_type_count))
        design_per_event = max(0, int(design_per_event))
        isolated_per_event = per_type_count if isolated_per_event is None else max(1, int(isolated_per_event))

        history = PromptHistory(
            output_dir / "prompt_history.json",
            retention_days=history_retention_days,
            **self.history_kwargs,
        )
        review_feedback_line = _load_review_feedback(output_dir)
        demand = DemandModel.load([output_dir, output_dir.parent])
        event_history = EventHistory(
            output_dir / "event_history.json",
            cooldown_days=event_cooldown_days,
        )

        start_target = ref_today + timedelta(days=horizon_days_min)
        end_target = ref_today + timedelta(days=horizon_days_max)
        window_label = f"{start_target.strftime('%b %Y')} - {end_target.strftime('%b %Y')}"

        pool_count = (
            min(events_count + 3, 8)
            if (self.market_client and self.market_client.is_available() and not niche_focus)
            else events_count
        )
        selected_events = select_daily_global_events(
            count=pool_count,
            history=event_history,
            today=ref_today,
            horizon_min_days=horizon_days_min,
            horizon_max_days=horizon_days_max,
            niche_focus=niche_focus,
            score_fn=demand.score,
        )
        selected_events, event_market_signals, event_market_brief = self._apply_market_niche_filter(
            selected_events,
            key_fn=lambda e: e["name"],
            media_type="photo",
            min_keep=events_count,
            log_callback=log_callback,
        )
        selected_events = selected_events[:events_count]
        opportunity = {s["query"]: s["opportunity_score"] for s in event_market_signals}
        scores = [demand.score(ev, opportunity.get(normalize_query(ev["name"]))) for ev in selected_events]
        even = [0.0] * len(scores)
        type_counts = split_evenly_weighted(per_type_count, scores if weighted_allocation else even)
        design_counts = split_evenly_weighted(design_per_event, scores if weighted_allocation else even)
        iso_counts = split_evenly_weighted(isolated_per_event, scores if weighted_allocation else even)
        if video_total_count is None:
            video_counts = list(type_counts)
        else:
            v_total = max(0, int(video_total_count))
            video_counts = [0] * len(selected_events)
            if v_total > 0 and selected_events:
                ranked_indices = sorted(range(len(selected_events)), key=lambda idx: scores[idx], reverse=True)
                for k in range(v_total):
                    video_counts[ranked_indices[k % len(ranked_indices)]] += 1

        regions = daily_trend_regions(today=ref_today, n=2)
        log_callback(
            f"🌍 Global Event Window (H-{horizon_days_min} to H-{horizon_days_max}): {window_label}"
        )
        log_callback(
            f"🛡️  Event Cooldown Memory : {len(event_history.entries)} recent event(s) tracked ({event_cooldown_days}-day rotation)"
        )
        log_callback(
            f"🎯 Today's Global Events  : {len(selected_events)} event(s) "
            f"(Scene={sum(type_counts)}, Isolated={sum(iso_counts)}, "
            f"Banner/Design={sum(design_counts)}, Flow Video={sum(video_counts)})"
        )
        for ev, score, n_type, n_iso_log, n_vid in zip(selected_events, scores, type_counts, iso_counts, video_counts):
            log_callback(
                f"   • {ev['name']} [{ev['region']} | {ev['category']}] "
                f"score {score:.0f} -> {n_type} scene, {n_iso_log} isolated, {n_vid} video"
            )

        log_callback(f"\n🌐 Fetching live Global Google Trends RSS ({', '.join(regions)})...")
        live_trends: List[str] = []
        for geo in regions:
            for item in fetch_google_trends_rss(geo=geo, max_items=6):
                if item not in live_trends:
                    live_trends.append(item)
        if live_trends:
            log_callback(f"   ✅ Fetched {len(live_trends)} global trend signals: {', '.join(live_trends[:6])}...")
        else:
            log_callback("   ℹ️ Live RSS unavailable/offline — using Global Event Catalog + 120-Day Anti-Repeat Engine.")

        cat_filter = (video_category or "all").strip().lower()
        if cat_filter not in VIDEO_CATEGORIES:
            cat_filter = "all"

        recent_avoid = history.recent_subjects(limit=60)
        has_llm = bool(self.llm.available_text_providers())
        providers_used: List[str] = []
        session_entries: List[Dict[str, Any]] = []
        all_prompts: List[Dict[str, Any]] = []
        events_out: List[Dict[str, Any]] = []
        rotation_seed = ref_today.toordinal()

        for ev_idx, (ev, n_type, n_iso, n_video, n_design) in enumerate(
            zip(selected_events, type_counts, iso_counts, video_counts, design_counts), start=1
        ):
            ev_name = ev["name"]
            ev_slug = ev["folder_slug"]
            ev_buyer = ev["buyer"]

            ev_scene: List[Dict[str, Any]] = []
            ev_isolated: List[Dict[str, Any]] = []
            ev_video: List[Dict[str, Any]] = []
            ev_design: List[Dict[str, Any]] = []
            wanted_formats = design_formats_for_count(n_design, rotation_seed)

            def _make_design_entry(fmt: str, subject: str, prompt_text: str) -> Dict[str, Any]:
                meta = DESIGN_FORMATS[fmt]
                slot_n = sum(1 for x in ev_design if x["design_format"] == fmt) + 1
                return {
                    "event_id": ev["event_id"],
                    "event_name": ev_name,
                    "event_region": ev["region"],
                    "asset_type": fmt,
                    "design_format": fmt,
                    "design_label": meta["label"],
                    "processing": meta["processing"],
                    "tool": meta["tool"],
                    "usage": meta["usage"],
                    "aspect_ratio": design_aspect_ratio(fmt, subject),
                    "subject": subject,
                    "theme": ev_name,
                    "buyer": ev_buyer,
                    "folder_slug": design_folder_slug(fmt, ev_slug),
                    "suggested_filename": sanitize_filename(
                        f"{ev_slug[:18]}_{meta['short']}_{slot_n:02d}", ext=meta["ext"], max_len=30
                    ),
                    "prompt": _clean_prompt_forbidden(prompt_text, asset_type=fmt),
                    "negative_prompt": meta["negative_prompt"],
                    "extra_keywords": list(meta["keywords"]),
                }

            if has_llm:
                log_callback(
                    f"\n🤖 [{ev_idx}/{len(selected_events)}] Synthesizing {n_type} scene + {n_iso} isolated + {n_video} video + {n_design} design prompts for '{ev_name}'..."
                )
                system_prompt = (
                    "You are a Top-1% Adobe Stock Creative Director & Google Flow (Veo) Video Prompt Engineer. "
                    "For ONE specific Global Event, generate commercial-grade AI prompts that pass Adobe Stock "
                    "Image & Video moderation on the first try.\n"
                    "MANDATORY ADOBE STOCK RULES:\n"
                    "1. ZERO IP/LEGAL/RELEASE RISK: Never mention brands, logos, trademarks, protected landmarks, "
                    "recognizable faces, or living/deceased artists ('in the style of ...').\n"
                    "2. ZERO BUZZWORDS/TEXT: Never use '8k', '4k', 'hd', 'photorealistic', 'hyperrealistic', "
                    "'unreal engine', 'octane render', 'masterpiece', 'award winning'. Always include 'no text, no logos, no watermarks'.\n"
                    "3. SCENE (3:2): Authentic tactile materials, natural daylight, 50mm lens at f/8 for crisp foreground-to-midground focus (no heavy shallow-DOF blur), generous clean copy space.\n"
                    "4. ISOLATED (1:1 — GOOGLE FLOW / IMAGEN 4 — ANTI-QUALITY-ISSUES HERO PNG): "
                    f"{ADOBE_HIGH_DEMAND_TRENDS_LINE} "
                    "STRICTLY MATTE, NON-REFLECTIVE, SOLID OPAQUE physical object with rich medium-to-dark color and AUTHENTIC TACTILE SURFACE TEXTURE "
                    "(unglazed terracotta/stoneware, natural walnut/oak wood grain, matte stitched leather, woven linen/jute, crisp organic botanicals/produce, matte dark slate/kraft) — "
                    "NEVER reflective/metallic/satin-brushed/polished brass/gold/silver/chrome/glossy surfaces (they catch white rim glare on #FFFFFF and cause halo Quality Issues rejects), "
                    "NEVER featureless smooth airbrushed clay/plastic blobs (they look soft/CGI at 100% zoom), "
                    "NEVER glass, film, cellophane, ice, droplets, steam, smoke, fur, feathers, lace, glitter, watercolor, white/cream, or pale pastel; "
                    "flat pure solid '#FFFFFF' digital white canvas, zero gradient/gray tint/vignette, directional soft 45-degree studio key light with subtle fill showing authentic natural texture and high-contrast matte outer contour (NEVER flat washed-out light, 'softbox', or 'studio sweep'), "
                    "90mm macro lens f/11 crisp optical focus edge-to-edge (never 'razor-sharp', 'hyper-detailed', 'micro-texture', 'high contrast'), centered filling 75-80% of the square frame with 10% clean #FFFFFF margin, no drop/cast/contact shadows.\n"
                    "5. VIDEO (Google Flow / Veo): Smooth steady camera (locked tripod, ultra-slow dolly, gentle pan, steady aerial), "
                    "never whip pan/shaky/fast cuts; keep t=5.0s thumbnail frame sharp and clear. If vfx_overlay, use solid '#000000' black background.\n"
                    "6. DESIGN RESOURCES (asset_type 'design', set design_format): designer raw materials that sell steadily. "
                    "'overlay' = event-specific elements (snow, dust motes, sparks, confetti shapes, light leaks, petals, rain) evenly spread on pure solid black (#000000) for Screen blend, never the generic golden bokeh look; "
                    "'texture' = seamless tileable full-frame surface (grain, paper, fabric, stone), no focal point; "
                    "'banner_bg' = wide 16:9 background with decorative elements on one side and a large EMPTY copy-space area; "
                    "'decor_png' = decorative arrangement (corner border, garland, cluster) of several TOUCHING elements forming one connected "
                    "silhouette on flat pure white (#FFFFFF), no floating pieces; "
                    "'vector_icon' = ONE simple flat, line, or hand-drawn doodle icon on plain pure white (#FFFFFF), 2-4 flat colors, no gradients/shading.\n"
                    "Respond ONLY in valid JSON with key 'prompts' containing objects:\n"
                    '{"prompts": [{"asset_type": "scene"|"isolated"|"video"|"design", '
                    '"design_format": "overlay"|"texture"|"banner_bg"|"decor_png"|"vector_icon", '
                    '"video_category": "motion_bg"|"vfx_overlay"|"seasonal_video"|"podium_video"|"macro_aerial"|"vertical_broll", '
                    '"aspect_ratio": "3:2"|"1:1"|"16:9"|"9:16", "subject": "concise 3-6 words", '
                    '"camera_motion": "...", "blend_mode": "Normal"|"Screen / Add", '
                    '"filename_slug": "short_snake_case_01", "prompt": "..."}]}'
                )
                trend_summary = ", ".join(live_trends[:8]) if live_trends else "N/A"
                iso_materials = pick_isolated_materials(
                    n_iso, rotation_seed + ev_idx, history.recent_subjects_for("isolated", limit=12)
                )
                iso_material_line = (
                    "ISOLATED MATERIAL ASSIGNMENT (one per isolated prompt, in order, never swap all to terracotta): "
                    + "; ".join(f"#{i + 1} {m}" for i, m in enumerate(iso_materials)) + ".\n"
                )
                design_avoid_parts = []
                for fmt_name in dict.fromkeys(wanted_formats):
                    recent_fmt = history.recent_subjects_for(f"design:{fmt_name}", limit=8)
                    if recent_fmt:
                        design_avoid_parts.append(f"{fmt_name}: " + "; ".join(recent_fmt))
                design_avoid_line = (
                    "DESIGN LOOKS ALREADY MADE (use a clearly different motif, palette and layout; no bokeh, "
                    "no generic golden particles, no gradient-only backgrounds): " + " | ".join(design_avoid_parts) + "\n"
                    if design_avoid_parts else
                    "DESIGN LOOKS: no bokeh, no generic golden particles, no gradient-only backgrounds.\n"
                )
                avoid_line = (
                    "DO NOT REPEAT these previously generated subjects:\n" + "; ".join(recent_avoid) + "\n"
                    if recent_avoid else ""
                )
                if n_video <= 0:
                    vid_rule = "Do NOT generate any 'video' prompts for this event."
                elif cat_filter != "all":
                    vid_rule = f"For the {n_video} best video prompt(s), use video_category='{cat_filter}'."
                else:
                    vid_rule = (
                        f"For the {n_video} single BEST highest-converting video prompt(s), pick the strongest "
                        "commercial format(s) (e.g. seasonal_video/motion_bg 16:9, podium_video 16:9, or vertical_broll 9:16)."
                    )
                user_prompt = (
                    f"GLOBAL EVENT: {ev_name}\n"
                    f"Region & Category: {ev['region']} | {ev['category']}\n"
                    f"Target Buyers: {ev_buyer}\n"
                    f"Global Trend Signals ({', '.join(regions)}): {trend_summary}\n"
                    f"{event_market_brief}"
                    f"{page_one_avoid_line()}\n"
                    f"{TOP_SELLER_PROMPT_LINE}\n"
                    f"{top_seller_event_line(ev)}\n"
                    f"{NICHE_DRILL_PROMPT_LINE}\n"
                    f"{review_feedback_line}"
                    f"{vid_rule}\n"
                    f"{avoid_line}"
                    f"{iso_material_line}"
                    f"{design_avoid_line}"
                    f"Generate EXACTLY {n_type} 'scene' prompts, {n_iso} 'isolated' prompts, "
                    f"{n_video} 'video' prompts, and {n_design} 'design' prompts "
                    f"(design_format exactly in this order: {', '.join(wanted_formats)}) — "
                    f"ALL strictly tailored to '{ev_name}', "
                    "each with a distinct angle, object, or motion. "
                    "For the isolated PNGs, make each one visibly DISTINCT: a different physical object, a different dominant palette and "
                    "a different camera viewpoint (never one shared palette or lighting look across the set, never the same silhouette).\n"
                    f"{SATURATION_PROMPT_LINE}"
                )

                data, p_used = self.llm.generate_json_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    log_callback=log_callback,
                )

                if data and isinstance(data.get("prompts"), list):
                    if p_used and p_used not in providers_used:
                        providers_used.append(p_used)
                    for item in data["prompts"]:
                        if not isinstance(item, dict) or not item.get("prompt"):
                            continue
                        a_type = str(item.get("asset_type", "")).strip().lower()
                        if a_type in DESIGN_FORMATS:
                            item.setdefault("design_format", a_type)
                            a_type = "design"
                        if a_type not in ("scene", "isolated", "video", "design"):
                            continue
                        raw_prompt = str(item["prompt"]).strip()
                        subject = str(item.get("subject") or ev_name).strip()

                        if a_type == "scene":
                            if len(ev_scene) >= n_type:
                                continue
                            if history.is_duplicate(subject, ev_name, raw_prompt, "scene", extra_pool=session_entries):
                                continue
                            if assess_saturation(subject):
                                log_callback(f"   ⏭️  Skipped saturated scene '{subject}' (Adobe 'Similar content' risk)")
                                continue
                            idx_n = len(ev_scene) + 1
                            raw_slug = str(item.get("filename_slug", "")).strip() or f"{ev_slug}_scn_{idx_n:02d}"
                            entry = {
                                "event_id": ev["event_id"],
                                "event_name": ev_name,
                                "event_region": ev["region"],
                                "asset_type": "scene",
                                "aspect_ratio": "3:2",
                                "subject": subject,
                                "theme": ev_name,
                                "buyer": ev_buyer,
                                "folder_slug": ev_slug,
                                "suggested_filename": sanitize_filename(raw_slug, ext=".jpg", max_len=30),
                                "prompt": _clean_prompt_forbidden(raw_prompt, asset_type="scene"),
                                "negative_prompt": NEGATIVE_PROMPT_SCENE,
                            }
                            styled, scn_style = apply_style_rotation(entry["prompt"], subject, "photo", history, session_entries)
                            if styled is None:
                                continue
                            entry["prompt"] = styled
                            llm_issues = validate_single_prompt(entry)
                            if llm_issues:
                                log_callback(
                                    f"   ⚠️ Skipped non-compliant LLM scene '{subject}' ({', '.join(llm_issues)})"
                                )
                                continue
                            ev_scene.append(entry)
                            session_entries.append(history.make_entry(subject, ev_name, raw_prompt, "scene", style=scn_style))

                        elif a_type == "isolated":
                            if len(ev_isolated) >= n_iso:
                                continue
                            iso_risks = assess_isolation_risk(f"{subject} {raw_prompt}") + assess_reflective_isolated(
                                f"{subject}, {raw_prompt}"
                            )
                            if iso_risks:
                                log_callback(f"   ⏭️  Skipped edge-risk isolated '{subject}' ({', '.join(iso_risks)})")
                                continue
                            if history.is_duplicate(subject, ev_name, raw_prompt, "isolated", extra_pool=session_entries):
                                continue
                            repeat = history.is_cross_event_repeat(subject, "isolated", extra_pool=session_entries)
                            if repeat:
                                log_callback(f"   ⏭️  Skipped repeated isolated '{subject}' ({repeat})")
                                continue
                            if assess_saturation(subject):
                                log_callback(f"   ⏭️  Skipped saturated isolated '{subject}' (Adobe 'Similar content' risk)")
                                continue
                            idx_n = len(ev_isolated) + 1
                            raw_slug = str(item.get("filename_slug", "")).strip() or f"{ev_slug}_iso_{idx_n:02d}"
                            entry = {
                                "event_id": ev["event_id"],
                                "event_name": ev_name,
                                "event_region": ev["region"],
                                "asset_type": "isolated",
                                "aspect_ratio": "1:1",
                                "subject": subject,
                                "theme": ev_name,
                                "buyer": ev_buyer,
                                "folder_slug": ev_slug,
                                "suggested_filename": sanitize_filename(raw_slug, ext=".png", max_len=30),
                                "prompt": _clean_prompt_forbidden(raw_prompt, asset_type="isolated"),
                                "negative_prompt": NEGATIVE_PROMPT_ISOLATED,
                            }
                            styled, iso_view = apply_style_rotation(
                                entry["prompt"], subject, "isolated_view", history, session_entries, label="Camera view"
                            )
                            if styled is None:
                                continue
                            entry["prompt"] = styled
                            llm_issues = validate_single_prompt(entry)
                            if llm_issues:
                                log_callback(
                                    f"   ⚠️ Skipped non-compliant LLM isolated '{subject}' ({', '.join(llm_issues)})"
                                )
                                continue
                            ev_isolated.append(entry)
                            session_entries.append(history.make_entry(subject, ev_name, raw_prompt, "isolated", style=iso_view))

                        elif a_type == "design":
                            fmt = str(item.get("design_format", "")).strip().lower()
                            if fmt not in DESIGN_FORMATS or len(ev_design) >= n_design:
                                continue
                            if sum(1 for x in ev_design if x["design_format"] == fmt) >= wanted_formats.count(fmt):
                                continue
                            if history.is_duplicate(subject, ev_name, raw_prompt, f"design:{fmt}", extra_pool=session_entries):
                                continue
                            repeat = history.is_cross_event_repeat(subject, f"design:{fmt}", extra_pool=session_entries)
                            if repeat:
                                log_callback(f"   ⏭️  Skipped repeated {fmt} '{subject}' ({repeat})")
                                continue
                            entry = _make_design_entry(fmt, subject, raw_prompt)
                            dsg_style = ""
                            if fmt in STYLE_ROTATION_DESIGN_FORMATS:
                                styled, dsg_style = apply_style_rotation(
                                    entry["prompt"], subject, "illustration", history, session_entries
                                )
                                if styled is None:
                                    continue
                                entry["prompt"] = styled
                            llm_issues = validate_single_prompt(entry)
                            if llm_issues:
                                log_callback(
                                    f"   ⚠️ Skipped non-compliant LLM {fmt} '{subject}' ({', '.join(llm_issues)})"
                                )
                                continue
                            ev_design.append(entry)
                            session_entries.append(history.make_entry(subject, ev_name, raw_prompt, f"design:{fmt}", style=dsg_style))

                        else:
                            if len(ev_video) >= n_video:
                                continue
                            vid_risks = assess_video_qa_risk(f"{subject} {raw_prompt}")
                            if vid_risks:
                                log_callback(
                                    f"   ⚠️ Skipped high-QA-risk LLM video '{subject}' ({'; '.join(vid_risks)}) — protecting Flow credits"
                                )
                                continue
                            vcat = str(item.get("video_category", "seasonal_video")).strip().lower()
                            if vcat not in VIDEO_CATEGORIES:
                                vcat = "seasonal_video"
                            if cat_filter != "all":
                                vcat = cat_filter
                            if history.is_duplicate(subject, ev_name, raw_prompt, f"video:{vcat}", extra_pool=session_entries):
                                continue
                            cat_meta = VIDEO_CATEGORIES[vcat]
                            ar = "9:16" if vcat == "vertical_broll" else str(item.get("aspect_ratio") or cat_meta["aspect_ratio"])
                            if ar not in ("16:9", "9:16"):
                                ar = cat_meta["aspect_ratio"]
                            idx_n = len(ev_video) + 1
                            raw_slug = str(item.get("filename_slug", "")).strip() or f"{ev_slug}_vid_{idx_n:02d}"
                            cleaned_v, _ = lint_video_prompt(raw_prompt, video_category=vcat)
                            entry = {
                                "event_id": ev["event_id"],
                                "event_name": ev_name,
                                "event_region": ev["region"],
                                "asset_type": "video",
                                "video_category": vcat,
                                "category_label": cat_meta["label"],
                                "aspect_ratio": ar,
                                "blend_mode": str(item.get("blend_mode") or cat_meta["blend_mode"]).strip(),
                                "recommended_duration": cat_meta["target_duration"],
                                "camera_motion": str(item.get("camera_motion") or "Slow smooth steady motion").strip(),
                                "subject": subject,
                                "theme": ev_name,
                                "buyer": ev_buyer,
                                "folder_slug": ev_slug,
                                "suggested_filename": sanitize_filename(raw_slug, ext=".mov", max_len=30),
                                "prompt": cleaned_v,
                                "negative_prompt": VIDEO_NEGATIVE_HINTS.get(vcat, VIDEO_NEGATIVE_HINTS["motion_bg"]),
                            }
                            llm_issues = validate_single_prompt(entry)
                            if llm_issues:
                                log_callback(
                                    f"   ⚠️ Skipped non-compliant LLM video '{subject}' ({', '.join(llm_issues)})"
                                )
                                continue
                            ev_video.append(entry)
                            session_entries.append(history.make_entry(subject, ev_name, raw_prompt, f"video:{vcat}"))

            # Top up / offline-generate remaining slots cleanly from this event's 3-3-3 blueprints
            # 1) Scene slots (strictly prefer non-duplicate history entries first)
            scene_seeds = list(ev.get("scene_seeds", []))
            for allow_fallback_repeat in (False, True):
                if len(ev_scene) >= n_type or not scene_seeds:
                    break
                for s_idx in range(n_type * 3):
                    if len(ev_scene) >= n_type:
                        break
                    seed_subj = scene_seeds[s_idx % len(scene_seeds)]
                    seed_variants = scene_variants_for(seed_subj)
                    v_code, v_text = seed_variants[(s_idx + rotation_seed) % len(seed_variants)]
                    raw_p = build_offline_scene_prompt(seed_subj, v_text)
                    v_key = f"ev:{ev['event_id']}:scene:{s_idx % len(scene_seeds)}:{v_code}"
                    if not allow_fallback_repeat and history.is_duplicate(
                        seed_subj, ev_name, raw_p, "scene", variant_key=v_key, extra_pool=session_entries
                    ):
                        continue
                    if any(x["subject"] == seed_subj and v_text in x["prompt"] for x in ev_scene):
                        continue
                    slot_n = len(ev_scene) + 1
                    ev_scene.append({
                        "event_id": ev["event_id"],
                        "event_name": ev_name,
                        "event_region": ev["region"],
                        "asset_type": "scene",
                        "aspect_ratio": "3:2",
                        "subject": seed_subj,
                        "theme": ev_name,
                        "buyer": ev_buyer,
                        "folder_slug": ev_slug,
                        "suggested_filename": sanitize_filename(f"{ev_slug}_scn_{slot_n:02d}", ext=".jpg", max_len=30),
                        "prompt": _clean_prompt_forbidden(raw_p, asset_type="scene"),
                        "negative_prompt": NEGATIVE_PROMPT_SCENE,
                    })
                    session_entries.append(history.make_entry(seed_subj, ev_name, raw_p, "scene", variant_key=v_key))

            # 2) Isolated slots (strictly opaque, edge-safe, and non-duplicate first)
            iso_seeds = list(ev.get("isolated_seeds", []))
            for allow_fallback_repeat in (False, True):
                if len(ev_isolated) >= n_iso or not iso_seeds:
                    break
                for i_idx in range(n_iso * 3):
                    if len(ev_isolated) >= n_iso:
                        break
                    seed_subj = iso_seeds[i_idx % len(iso_seeds)]
                    # shift the variant on every pass over the seeds: with 3 seeds and 3 variants the old
                    # (i_idx + seed) pairing gave each seed one fixed variant, capping an event at 3 isolated
                    v_code, v_text = ISOLATED_VARIANTS[
                        (i_idx + i_idx // len(iso_seeds) + rotation_seed) % len(ISOLATED_VARIANTS)
                    ]
                    raw_p = build_offline_isolated_prompt(seed_subj, v_text)
                    v_key = f"ev:{ev['event_id']}:iso:{i_idx % len(iso_seeds)}:{v_code}"
                    if not allow_fallback_repeat and history.is_duplicate(
                        seed_subj, ev_name, raw_p, "isolated", variant_key=v_key, extra_pool=session_entries
                    ):
                        continue
                    if any(x["subject"] == seed_subj and v_text in x["prompt"] for x in ev_isolated):
                        continue
                    slot_n = len(ev_isolated) + 1
                    ev_isolated.append({
                        "event_id": ev["event_id"],
                        "event_name": ev_name,
                        "event_region": ev["region"],
                        "asset_type": "isolated",
                        "aspect_ratio": "1:1",
                        "subject": seed_subj,
                        "theme": ev_name,
                        "buyer": ev_buyer,
                        "folder_slug": ev_slug,
                        "suggested_filename": sanitize_filename(f"{ev_slug}_iso_{slot_n:02d}", ext=".png", max_len=30),
                        "prompt": _clean_prompt_forbidden(raw_p, asset_type="isolated"),
                        "negative_prompt": NEGATIVE_PROMPT_ISOLATED,
                    })
                    session_entries.append(history.make_entry(seed_subj, ev_name, raw_p, "isolated", variant_key=v_key))

            # 3) Video slots (Google Flow / Veo)
            vid_seeds = list(ev.get("video_seeds", []))
            # Top-seller formula video first (static camera, no hands/text), then the event's own seeds.
            ts_videos = [
                {
                    "video_category": tv["video_category"],
                    "aspect_ratio": tv["aspect_ratio"],
                    "camera_motion": tv["camera_motion"],
                    "blend_mode": "Screen / Add" if tv["video_category"] == "vfx_overlay" else "Normal (Background / Hero)",
                    "subject": tv["subject"],
                    "core_prompt": tv["prompt"],
                }
                for tv in top_seller_video_options(ev)
            ]
            if ts_videos:
                lead = ts_videos.pop(rotation_seed % len(ts_videos))
                vid_seeds = [lead] + vid_seeds + ts_videos
            for v_idx in range(n_video * 3):
                if len(ev_video) >= n_video:
                    break
                if not vid_seeds:
                    break
                vs = vid_seeds[v_idx % len(vid_seeds)]
                vcat = cat_filter if cat_filter != "all" else vs["video_category"]
                cat_meta = VIDEO_CATEGORIES[vcat]
                ar = "9:16" if vcat == "vertical_broll" else vs["aspect_ratio"]
                raw_p = vs["core_prompt"]
                v_key = f"ev:{ev['event_id']}:vid:{v_idx % len(vid_seeds)}"
                if v_idx < len(vid_seeds) or not history.is_duplicate(
                    vs["subject"], ev_name, raw_p, f"video:{vcat}", variant_key=v_key, extra_pool=session_entries
                ):
                    if any(x["subject"] == vs["subject"] for x in ev_video) and v_idx < len(vid_seeds):
                        continue
                    slot_n = len(ev_video) + 1
                    cleaned_v, _ = lint_video_prompt(raw_p, video_category=vcat)
                    ev_video.append({
                        "event_id": ev["event_id"],
                        "event_name": ev_name,
                        "event_region": ev["region"],
                        "asset_type": "video",
                        "video_category": vcat,
                        "category_label": cat_meta["label"],
                        "aspect_ratio": ar,
                        "blend_mode": vs["blend_mode"],
                        "recommended_duration": cat_meta["target_duration"],
                        "camera_motion": vs["camera_motion"],
                        "subject": vs["subject"],
                        "theme": ev_name,
                        "buyer": ev_buyer,
                        "folder_slug": ev_slug,
                        "suggested_filename": sanitize_filename(f"{ev_slug}_vid_{slot_n:02d}", ext=".mov", max_len=30),
                        "prompt": cleaned_v,
                        "negative_prompt": VIDEO_NEGATIVE_HINTS.get(vcat, VIDEO_NEGATIVE_HINTS["motion_bg"]),
                    })
                    session_entries.append(
                        history.make_entry(vs["subject"], ev_name, raw_p, f"video:{vcat}", variant_key=v_key)
                    )

            # 4) Design-resource slots (overlay / texture / banner / decor PNG / icon) from event seeds
            if n_design:
                d_seeds = design_seeds_for_event(ev)
                # Top-seller formulas (learned from Adobe "Recent top sellers") lead each format's rotation.
                ts_prompts: Dict[str, str] = {}
                merged_seeds: Dict[str, List[str]] = {}
                ts_opts = top_seller_design_options(ev)
                for fmt_key in set(d_seeds) | set(ts_opts):
                    ts_list = ts_opts.get(fmt_key, [])
                    for ts_subj, ts_prompt in ts_list:
                        ts_prompts[ts_subj] = ts_prompt
                    merged_seeds[fmt_key] = [x[0] for x in ts_list] + [
                        x for x in (d_seeds.get(fmt_key) or []) if x not in ts_prompts
                    ]
                d_seeds = merged_seeds
                for slot_idx, fmt in enumerate(wanted_formats):
                    have = sum(1 for x in ev_design if x["design_format"] == fmt)
                    need = wanted_formats[: slot_idx + 1].count(fmt)
                    if have >= need:
                        continue
                    options = list(d_seeds.get(fmt) or [])
                    if not options:
                        continue
                    picked: Optional[Tuple[str, str, str]] = None
                    fallback: Optional[Tuple[str, str, str]] = None
                    for o_idx in range(len(options)):
                        subj = options[(o_idx + rotation_seed + have) % len(options)]
                        if any(x["subject"] == subj for x in ev_design):
                            continue
                        prompt_text = ts_prompts.get(subj) or build_design_prompt(
                            fmt, subj, style_index=rotation_seed + slot_idx + o_idx
                        )
                        v_key = f"ev:{ev['event_id']}:design:{fmt}:{options.index(subj)}"
                        if fallback is None:
                            fallback = (subj, prompt_text, v_key)
                        if not history.is_duplicate(
                            subj, ev_name, prompt_text, f"design:{fmt}", variant_key=v_key, extra_pool=session_entries
                        ) and not history.is_cross_event_repeat(subj, f"design:{fmt}", extra_pool=session_entries):
                            picked = (subj, prompt_text, v_key)
                            break
                    choice = picked or fallback
                    if choice is None:
                        continue
                    subj, prompt_text, v_key = choice
                    ev_design.append(_make_design_entry(fmt, subj, prompt_text))
                    session_entries.append(
                        history.make_entry(subj, ev_name, prompt_text, f"design:{fmt}", variant_key=v_key)
                    )

            event_history.record(ev["event_id"], ev_name)
            ev_bundle = {
                "event_id": ev["event_id"],
                "name": ev_name,
                "region": ev["region"],
                "category": ev["category"],
                "buyer": ev_buyer,
                "folder_slug": ev_slug,
                "scene": ev_scene,
                "isolated": ev_isolated,
                "video": ev_video,
                "design": ev_design,
            }
            events_out.append(ev_bundle)
            all_prompts.extend(ev_scene)
            all_prompts.extend(ev_isolated)
            all_prompts.extend(ev_video)
            all_prompts.extend(ev_design)

        for hist_entry in session_entries:
            history.add(hist_entry)
        history.save()
        event_history.save()

        validation_report = self._log_and_save_prompt_validation(
            output_dir=output_dir,
            prompts=all_prompts,
            mode="research-all",
            log_callback=log_callback,
        )

        provider_label = ", ".join(providers_used) if providers_used else "global_event_catalog"
        ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        scene_txt_path = output_dir / f"gemini_illustration_asset_{ts}.txt"
        isolated_txt_path = output_dir / f"flow_isolated_asset_{ts}.txt"
        video_txt_path = output_dir / f"flow_video_asset_{ts}.txt"
        design_txt_path = output_dir / f"flow_banner_background_and_etc_{ts}.txt"
        json_path = output_dir / f"prompts_{ts}.json"

        scene_list = [p for p in all_prompts if p.get("asset_type") == "scene"]
        isolated_list = [p for p in all_prompts if p.get("asset_type") == "isolated"]
        video_list = [p for p in all_prompts if p.get("asset_type") == "video"]

        self._write_scene_gemini_txt(
            txt_path=scene_txt_path,
            prompts=scene_list,
            window_label=window_label,
            horizon_min=horizon_days_min,
            horizon_max=horizon_days_max,
            history_count=len(history.entries),
            retention_days=history_retention_days,
            provider=provider_label,
            niche_focus=niche_focus,
            events_out=events_out,
            regions=regions,
            live_trends=live_trends,
            event_history_count=len(event_history.entries),
            event_cooldown_days=event_cooldown_days,
        )
        self._write_isolated_flow_txt(
            txt_path=isolated_txt_path,
            prompts=isolated_list,
            window_label=window_label,
            horizon_min=horizon_days_min,
            horizon_max=horizon_days_max,
            history_count=len(history.entries),
            retention_days=history_retention_days,
            provider=provider_label,
            niche_focus=niche_focus,
            events_out=events_out,
            regions=regions,
            live_trends=live_trends,
            event_history_count=len(event_history.entries),
            event_cooldown_days=event_cooldown_days,
        )
        self._write_video_flow_mov_txt(
            txt_path=video_txt_path,
            prompts=video_list,
            window_label=window_label,
            horizon_min=horizon_days_min,
            horizon_max=horizon_days_max,
            history_count=len(history.entries),
            retention_days=history_retention_days,
            provider=provider_label,
            niche_focus=niche_focus,
            video_category=cat_filter,
            events_out=events_out,
            regions=regions,
            live_trends=live_trends,
            event_history_count=len(event_history.entries),
            event_cooldown_days=event_cooldown_days,
        )
        design_list = [p for p in all_prompts if p.get("design_format")]
        if design_list:
            self._write_design_assets_txt(
                txt_path=design_txt_path,
                events_out=events_out,
                window_label=window_label,
                horizon_min=horizon_days_min,
                horizon_max=horizon_days_max,
                provider=provider_label,
            )
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "generated_at": datetime.now().isoformat(),
                    "mode": "unified_event",
                    "target_window": window_label,
                    "horizon_days": [horizon_days_min, horizon_days_max],
                    "trend_regions": regions,
                    "live_trends": live_trends[:10],
                    "provider": provider_label,
                    "niche_focus": niche_focus,
                    "events_count": len(events_out),
                    "per_type_count": per_type_count,
                    "validation_report": validation_report,
                    "txt_files": {
                        "scene_jpg": str(scene_txt_path),
                        "isolated_png": str(isolated_txt_path),
                        "video_mov": str(video_txt_path),
                        "design_assets": str(design_txt_path) if design_list else "",
                    },
                    "events": events_out,
                    "prompts": all_prompts,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        log_callback(f"\n📝 [1/3] Scene JPG Prompts (Gemini)       : {scene_txt_path}")
        log_callback(f"📝 [2/3] Isolated PNG Prompts (Google Flow): {isolated_txt_path}")
        log_callback(f"🎬 [3/3] Video MOV Prompts (Google Flow)   : {video_txt_path}")
        if design_list:
            log_callback(f"🎨 [+] Design Assets (overlay/texture/banner/decor/icon): {design_txt_path}")
        log_callback(f"📦 Structured JSON Backup                  : {json_path}")
        log_callback(f"🛡️  Event Rotation Memory                   : {event_history.path} ({len(event_history.entries)} tracked)")

        return {
            "count": len(all_prompts),
            "events_count": len(events_out),
            "events": events_out,
            "provider": provider_label,
            "target_window": window_label,
            "trend_regions": regions,
            "txt_path": scene_txt_path,
            "scene_txt_path": scene_txt_path,
            "isolated_txt_path": isolated_txt_path,
            "video_txt_path": video_txt_path,
            "design_txt_path": design_txt_path if design_list else None,
            "txt_paths": [scene_txt_path, isolated_txt_path, video_txt_path] + ([design_txt_path] if design_list else []),
            "json_path": json_path,
            "history_path": history.path,
            "event_history_path": event_history.path,
            "validation_report": validation_report,
            "prompts": all_prompts,
        }

    @staticmethod
    def _write_design_assets_txt(
        txt_path: Path,
        events_out: List[Dict[str, Any]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        provider: str,
    ):
        total = sum(len(e.get("design", [])) for e in events_out)
        lines = [
            "======================================================================",
            " FILE 4/4: DESIGN RESOURCE ASSETS — OVERLAY / TEXTURE / BANNER / DECOR PNG / ICON",
            f" Generated     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window  : {window_label} (H-{horizon_min} to H-{horizon_max})",
            f" Total Prompts : {total} Design Prompts",
            f" Engine        : {provider}",
            "======================================================================",
            "",
            "WORKFLOW PER FORMAT:",
            " OVERLAY  (.jpg, 16:9) -> Gemini. Solid pure black #000000 background (for Screen blend).",
            f"          Save to <event>{FX_FOLDER_SUFFIX}/raw/ (Step 2 will not reject grain/bokeh in *{FX_FOLDER_SUFFIX} folders).",
            f" TEXTURE  (.jpg, 1:1)  -> Gemini. Seamless/tileable. Save to <event>{FX_FOLDER_SUFFIX}/raw/.",
            " BANNER   (.jpg, 16:9) -> Gemini. Large empty area for text. Save to <event>/raw/.",
            " DECOR    (.png, 3:2 or 1:1) -> Google Flow Image. #FFFFFF background, Step 2 turns it into a transparent PNG.",
            " ICON     (.png, 1:1)  -> Google Flow Image. #FFFFFF background, Step 2 turns it into a transparent PNG.",
            "          Optional: Illustrator > Image Trace > save EPS/SVG to sell as a vector (manual upload).",
            " On upload: tick 'Created using generative AI tools'.",
            QUALITY_TIP_1,
            QUALITY_TIP_2,
            QUALITY_TIP_3,
            "",
        ]
        for ev_num, ev in enumerate(events_out, start=1):
            items = ev.get("design", [])
            if not items:
                continue
            lines.extend([
                "######################################################################",
                f" EVENT {ev_num}: {ev['name'].upper()} ({len(items)} Design Assets)",
                f" Category: {ev['category']} | Buyers: {ev['buyer']}",
                "######################################################################",
                "",
            ])
            for i, p in enumerate(items, start=1):
                lines.extend([
                    f"[D{i:02d}] {p['design_format'].upper()} — {p['subject']}",
                    f"Format        : {p.get('design_label', '')}",
                    f"Tool          : {p.get('tool', '')} | Aspect Ratio: {p.get('aspect_ratio', '')}",
                    f"Batch Folder  : {p.get('folder_slug', '')}/raw/",
                    f"Suggested File: {p.get('suggested_filename', '')}",
                    f"Buyer Use     : {p.get('usage', '')}",
                    "PROMPT (COPY BELOW):",
                    str(p.get("prompt", "")).strip(),
                    f"NEGATIVE PROMPT / AVOID: {p.get('negative_prompt', '')}",
                    f"KEYWORD HINTS : {', '.join(p.get('extra_keywords', []))}",
                    "----------------------------------------------------------------------",
                    "",
                ])
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _write_unified_event_txt(
        txt_path: Path,
        events_out: List[Dict[str, Any]],
        window_label: str,
        horizon_min: int,
        horizon_max: int,
        regions: List[str],
        live_trends: List[str],
        history_count: int,
        event_history_count: int,
        event_cooldown_days: int,
        provider: str,
        niche_focus: Optional[str],
        per_type_count: int,
    ):
        total_prompts = sum(len(e["scene"]) + len(e["isolated"]) + len(e["video"]) for e in events_out)
        event_names = " | ".join(e["name"] for e in events_out)
        lines = [
            "======================================================================",
            " UNIFIED DAILY GLOBAL EVENT MICROSTOCK PROMPT PACK (1-FILE 3-3-3)",
            f" Generated       : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f" Buyer Window    : {window_label} (H-{horizon_min} to H-{horizon_max})",
            f" Global Trends   : {', '.join(regions)} -> {', '.join(live_trends[:5]) if live_trends else 'Catalog Rotation'}",
            f" Today's Events  : {event_names}",
            f" Structure       : {len(events_out)} Event(s) x ({per_type_count} Scene + {per_type_count} Isolated + {per_type_count} Flow Video) = {total_prompts} Prompts",
            f" Anti-Repeat     : {event_history_count} events ({event_cooldown_days}d cooldown) | {history_count} subjects (120d memory)",
            f" Engine          : {provider}",
            f" Niche Focus     : {niche_focus or 'Auto Daily Global Event Rotation'}",
            "======================================================================",
            "",
            "1-CLICK HYBRID WORKFLOW:",
            " 1. Copy SCENE (3:2) & ISOLATED (1:1) prompts into your image generator.",
            " 2. Copy GOOGLE FLOW VIDEO (16:9 / 9:16) prompts into Google Flow (Veo) -> 8s -> upscale 1080p/4K.",
            " 3. Save ALL outputs (.jpg/.png/.mp4) into: ~/Desktop/microstock_generator/<folder_slug>/raw/",
            " 4. Double-click Step2_Process_And_Metadata.command -> auto-renames, strips audio, Vision QC & CSV!",
            "",
        ]

        for ev_num, ev in enumerate(events_out, start=1):
            lines.extend([
                "######################################################################",
                f" EVENT {ev_num}: {ev['name'].upper()}",
                f" Region: {ev['region']} | Category: {ev['category']} | Batch: {ev['folder_slug']}/raw/",
                f" Buyers: {ev['buyer']}",
                "######################################################################",
                "",
                f"--- PART A: {len(ev['scene'])} FULL-SCENE COMMERCIAL JPEGs (Aspect Ratio 3:2) ---",
                "",
            ])
            for i, p in enumerate(ev["scene"], start=1):
                lines.extend([
                    f"[S{i:02d}] {p['subject']}",
                    f"Suggested File  : {p['suggested_filename']}  (Batch: {p['folder_slug']}/raw/)",
                    f"Aspect Ratio    : {p['aspect_ratio']}",
                    "PROMPT (COPY BELOW):",
                    p["prompt"],
                    f"NEGATIVE PROMPT : {p['negative_prompt']}",
                    "----------------------------------------------------------------------",
                    "",
                ])

            lines.extend([
                f"--- PART B: {len(ev['isolated'])} EDGE-SAFE ISOLATED PNGs (Aspect Ratio 1:1) ---",
                "",
            ])
            for i, p in enumerate(ev["isolated"], start=1):
                lines.extend([
                    f"[I{i:02d}] {p['subject']}",
                    f"Suggested File  : {p['suggested_filename']}  (Batch: {p['folder_slug']}/raw/)",
                    f"Aspect Ratio    : {p['aspect_ratio']}",
                    "PROMPT (COPY BELOW):",
                    p["prompt"],
                    f"NEGATIVE PROMPT : {p['negative_prompt']}",
                    "----------------------------------------------------------------------",
                    "",
                ])

            lines.extend([
                f"--- PART C: {len(ev['video'])} GOOGLE FLOW (VEO) VIDEOS (1080p/4K, Zero Audio) ---",
                "",
            ])
            for i, p in enumerate(ev["video"], start=1):
                lines.extend([
                    f"[V{i:02d}] {p['subject']}  [{p.get('video_category', 'seasonal_video').upper()}]",
                    f"Flow Settings   : Aspect={p['aspect_ratio']} | Duration={p.get('recommended_duration', '8s')} | Camera={p.get('camera_motion', 'Steady')}",
                    f"Blend / Utility : {p.get('blend_mode', 'Normal')}",
                    f"Suggested File  : {p['suggested_filename']}  (Batch: {p['folder_slug']}/raw/)",
                    "PROMPT (COPY TO GOOGLE FLOW):",
                    p["prompt"],
                    f"AVOID / EXCLUDE : {p['negative_prompt']}",
                    "----------------------------------------------------------------------",
                    "",
                ])

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
