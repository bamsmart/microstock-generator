"""
Top-Seller Formulas (learned from Adobe Stock "Recent top sellers").

Source: Adobe Stock Contributor portal > Insights > "Recent top sellers", week Dec 7-13 2026
(Photos tab, screenshots shared by the project owner). The eight best sellers all follow one
"ultimate" formula:

    ONE readable concept + ONE bold/solid color field + LOTS of empty copy space
    (or a seamless/tileable layout) + template/background utility + no people, no text.

Each formula below turns one observed best seller into a reusable, event-adaptable generator.
The formulas are event-agnostic: every fill (colors, objects, motifs, overlay) is derived from the
selected event's own data, so they work for every catalog event, demand niche and custom niche in
the H-45..H-150 window. They never copy the observed Christmas/New Year look (copying page-one looks
triggers "Similar content" refusals).

Outputs:
    - `TOP_SELLER_PROMPT_LINE`              LLM instruction (research Step 1, all modes)
    - `top_seller_event_line(event)`        per-event concrete adaptations for the LLM
    - `top_seller_design_options(event)`    offline design-slot seeds: {format: [(subject, prompt)]}
    - `adaptation_for(event)` / `event_palette(event)`  fills derived from the event's own data
    - `top_seller_video_options(event)`     offline AI-video blueprints (static camera, no hands)

Production volume is NOT changed: these only feed the existing design/video slots.
"""

import re
import zlib
from typing import Any, Dict, List, Tuple

TOP_SELLER_SOURCE = (
    "Adobe Stock Contributor portal, 'Recent top sellers' Dec 7-13 2026 (Photos tab, US account view)"
)

# What was observed (kept for the SKILL doc, the research brief and tests).
TOP_SELLER_OBSERVED: List[Dict[str, str]] = [
    {"asset": "white-gloved Santa sleeve, palm-up presenting nothing, solid red background, big copy space",
     "downloads": "1,000+", "formula": "presenting_glove"},
    {"asset": "lit sparkler tucked in one corner over dark wood planks, ~85% empty",
     "downloads": "n/a", "formula": "corner_accent"},
    {"asset": "colorful pool floats (donut, watermelon, pineapple, cactus) overhead pattern on turquoise water",
     "downloads": "250,000+", "formula": "playful_pattern"},
    {"asset": "soft beige and gold watercolor texture background",
     "downloads": "100,000+", "formula": "watercolor_wash"},
    {"asset": "seamless vertical stripes (black / green / orange) with subtle geometric motif",
     "downloads": "n/a", "formula": "stripe_pattern"},
    {"asset": "plain solid pink background", "downloads": "1,000+", "formula": "solid_color"},
    {"asset": "flat geometric mosaic band of holiday icons under a dark empty sky (title text added by seller)",
     "downloads": "1,000+", "formula": "mosaic_banner"},
    {"asset": "abstract overlapping flat geometric polygons on white", "downloads": "n/a",
     "formula": "geometric_shapes"},
]

# ---------------------------------------------------------------------------
# Event adaptation — 100% data-driven (no hardcoded event list).
# Every fill is derived from the event's own data (name, seeds, design seeds), so the formulas work
# for all catalog events, demand niches, and any custom --niche topic.
# ---------------------------------------------------------------------------
# Generic color vocabulary -> tone. Multi-word names first so "forest green" wins over "green".
_COLOR_TONES: List[Tuple[str, str]] = [
    ("rose gold", "soft"), ("rose-gold", "soft"), ("forest green", "dark"), ("emerald green", "bold"),
    ("sage green", "soft"), ("sky blue", "soft"), ("royal blue", "bold"), ("navy blue", "dark"),
    ("deep red", "bold"), ("burnt orange", "bold"), ("dusty rose", "soft"), ("hot pink", "bold"),
    ("crimson", "bold"), ("scarlet", "bold"), ("ruby", "bold"), ("red", "bold"), ("coral", "bold"),
    ("orange", "bold"), ("tangerine", "bold"), ("saffron", "bold"), ("marigold", "bold"), ("mustard", "bold"),
    ("yellow", "bold"), ("lime", "bold"), ("emerald", "bold"), ("green", "bold"), ("turquoise", "bold"),
    ("teal", "bold"), ("aqua", "soft"), ("cobalt", "bold"), ("blue", "bold"), ("magenta", "bold"),
    ("fuchsia", "bold"), ("pink", "bold"), ("purple", "bold"), ("violet", "bold"), ("terracotta", "bold"),
    ("navy", "dark"), ("midnight", "dark"), ("indigo", "dark"), ("burgundy", "dark"), ("maroon", "dark"),
    ("plum", "dark"), ("charcoal", "dark"), ("black", "dark"), ("espresso", "dark"), ("walnut", "dark"),
    ("olive", "dark"), ("slate", "dark"),
    ("blush", "soft"), ("peach", "soft"), ("lilac", "soft"), ("lavender", "soft"), ("mint", "soft"),
    ("sage", "soft"), ("sand", "soft"), ("beige", "soft"), ("champagne", "soft"), ("gold", "soft"),
    ("golden", "soft"), ("copper", "soft"), ("silver", "soft"), ("butter yellow", "soft"),
]
_COLOR_RES = [(re.compile(rf"\b{re.escape(c)}\b", re.I), c, t) for c, t in _COLOR_TONES]
_DEFAULT_BOLD = ["deep teal", "coral", "mustard", "plum"]
# Fallback palettes when an event's data names no colors; picked by a stable hash of the event name
# so different niches still get different looks.
_FALLBACK_PALETTES: List[List[str]] = [
    ["deep teal", "coral", "mustard", "plum"],
    ["cobalt blue", "tangerine", "mint", "charcoal"],
    ["emerald", "blush", "gold", "navy"],
    ["terracotta", "sage", "sand", "espresso"],
    ["magenta", "turquoise", "lemon yellow", "indigo"],
    ["forest green", "peach", "rust", "burgundy"],
    ["royal blue", "lime", "lilac", "slate"],
    ["brick red", "butter yellow", "sky blue", "olive"],
]
_DEFAULT_SOFT = ["beige", "champagne", "soft gold"]
_DEFAULT_DARK = ["deep navy", "charcoal"]


_WHITEISH = re.compile(r"\b(?:white|ivory|cream|pastel|pale)\b", re.I)


def _event_texts(event: Dict[str, Any]) -> List[str]:
    from .design_assets import design_seeds_for_event

    name = str(event.get("name") or event.get("name_tpl") or "")
    seeds: List[str] = []
    for vals in design_seeds_for_event(event).values():
        seeds.extend(str(v) for v in vals)
    seeds.extend(str(x) for x in event.get("isolated_seeds") or [])
    seeds.extend(str(x) for x in event.get("scene_seeds") or [])
    for v in event.get("video_seeds") or []:
        if isinstance(v, dict):
            seeds.append(str(v.get("subject", "")))
    # Generic templated seeds ("... inspired by <topic>") carry template colors, not the topic's palette.
    low = name.lower()
    return [name] + [t for t in seeds if not (low and low in t.lower())]


def event_palette(event: Dict[str, Any]) -> Dict[str, List[str]]:
    """Colors named in the event's own seeds, in order of appearance, grouped by tone."""
    found: List[Tuple[int, int, str, str]] = []
    for t_idx, text in enumerate(_event_texts(event)):
        taken: List[Tuple[int, int]] = []
        for rx, name, tone in _COLOR_RES:
            for m in rx.finditer(text):
                if any(a <= m.start() < b for a, b in taken):
                    continue
                taken.append((m.start(), m.end()))
                found.append((t_idx, m.start(), name.replace("-", " "), tone))
    found.sort()
    out: Dict[str, List[str]] = {"bold": [], "dark": [], "soft": []}
    for _, _, name, tone in found:
        if name not in out[tone]:
            out[tone].append(name)
    return out


def _safe_subject(text: str) -> bool:
    """Reject objects that break Veo QA (charts, clocks, screens) or carry hands/text risk."""
    from .prompt_library import assess_commercial_ai_risk
    from .video_prompt_library import assess_video_qa_risk

    return not assess_video_qa_risk(text) and not assess_commercial_ai_risk(text)


def _short_object(seed: str, name: str = "") -> str:
    """'matte crimson heart-shaped gift box with a satin bow' -> 'matte crimson heart-shaped gift box'."""
    s = re.split(r"\s+(?:with|and|on|in|for|from|representing|inspired by|themed)\s+", str(seed).strip(), maxsplit=1)[0]
    if name and name.lower() in str(seed).lower() and name.lower() not in s.lower():
        # generic custom-niche seeds ("terracotta vessel inspired by <topic>"): use the topic itself
        topic = re.sub(r"\s*\b(?:19|20)\d{2}\b", "", name).strip()
        return f"simple iconic objects that symbolize {topic}"
    s = re.sub(r"^(?:a|an|the|one|single|two|three)\s+", "", s, flags=re.I)
    return s.strip(" ,.")


def _pad(items: List[str], defaults: List[str], n: int) -> List[str]:
    out = list(dict.fromkeys(items))
    for d in defaults:
        if len(out) >= n:
            break
        if d not in out:
            out.append(d)
    return out[:n]


def _join(items: List[str]) -> str:
    items = [x for x in items if x]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def adaptation_for(event: Dict[str, Any]) -> Dict[str, str]:
    """Derive every formula fill from the event's own data (works for any event or niche)."""
    from .design_assets import design_seeds_for_event

    name = str(event.get("name") or event.get("name_tpl") or event.get("event_id") or "seasonal").strip()
    pal = event_palette(event)
    if not (pal["bold"] or pal["soft"] or pal["dark"]):
        fb = _FALLBACK_PALETTES[zlib.crc32(name.lower().encode("utf-8")) % len(_FALLBACK_PALETTES)]
        pal = {"bold": fb[:2], "soft": fb[2:3], "dark": fb[3:]}
    bold = pal["bold"] or _DEFAULT_BOLD
    soft = pal["soft"]
    dark = pal["dark"] or _DEFAULT_DARK
    color = bold[0]
    sleeve_color = next((d for d in dark if d != color), "black")

    objects = [_short_object(x, name) for x in event.get("isolated_seeds") or [] if str(x).strip()]
    objects = list(dict.fromkeys(o for o in objects if _safe_subject(o)))
    d_seeds = design_seeds_for_event(event)
    icons = [_short_object(x, name) for x in d_seeds.get("vector_icon") or [] if str(x).strip()]
    icons = list(dict.fromkeys(i for i in icons if _safe_subject(i)))
    overlay = next(iter(d_seeds.get("overlay") or []), "soft glowing golden light particles")
    if not objects:
        objects = icons or [f"small objects themed for {name}"]

    return {
        "color": color,
        "sleeve": f"{sleeve_color} velvet tuxedo sleeve",
        "accent": f"a small arrangement of {re.sub(r'^simple ', '', objects[0])}",
        "surface": "weathered wood planks",
        "pattern": f"small {_join(objects[:3])}",
        "pattern_bg": f"a flat {(soft or bold)[0]} paper surface",
        "wash": _join(_pad(soft, _DEFAULT_SOFT, 3)),
        "stripes": _join(_pad(bold + dark, _DEFAULT_BOLD, 3)),
        "solid": bold[0] if bold else (soft or _DEFAULT_SOFT)[0],
        "motifs": _join(list(dict.fromkeys(icons + objects))[:4]),
        "sky": dark[0],
        # shapes sit on #FFFFFF: never white/cream/pastel (low-contrast cutout)
        "shapes": _join(_pad([c for c in bold + soft + dark if not _WHITEISH.search(c)], _DEFAULT_BOLD, 4)),
        "overlay": str(overlay).strip().rstrip("."),
        "name": name,
    }


# ---------------------------------------------------------------------------
# The 8 formulas -> (design_format, subject template, full prompt template)
# Prompt templates already contain the mandatory format clauses so validate_design_prompt passes.
# ---------------------------------------------------------------------------
TOP_SELLER_FORMULAS: Dict[str, Dict[str, str]] = {
    "presenting_glove": {
        "name": "Presenting glove on solid color",
        "why": "buyers drop their own product or promo text onto the empty open palm",
        "design_format": "banner_bg",
        "subject": "{sleeve} with white glove presenting palm-up on solid {color}",
        "prompt": (
            "Wide web banner background, a single {sleeve} entering from the right edge with a smooth white cotton "
            "glove held out palm-up and empty as if presenting a product, gracefully relaxed glove with five clearly "
            "separated glove fingertips, on a seamless solid {color} studio background, the sleeve in the right third "
            "only, the left two thirds a completely empty copy space area for headline text, soft even studio light, "
            "crisp natural focus on the glove, no body, no face, no text, no logos, no watermarks, wide 16:9 horizontal"
        ),
        "qa": "check the glove at 100% zoom (exactly 5 glove fingers, no fused seams); never use this formula for video",
    },
    "corner_accent": {
        "name": "Corner accent over dark surface, ~85% copy space",
        "why": "ready-made greeting card / social banner with room for a long headline",
        "design_format": "banner_bg",
        "subject": "{accent} in corner on {surface}",
        "prompt": (
            "Wide web banner background seen from directly above, {accent} tucked into the top-left corner only, "
            "over a dark {surface} background with authentic natural grain, the remaining 85 percent of the frame "
            "an empty copy space area kept calm and uncluttered for headline text, moody low-key light, "
            "crisp natural focus, no text, no logos, no watermarks, wide 16:9 horizontal"
        ),
        "qa": "corner object must stay fully inside the corner zone; the empty area must not contain props",
    },
    "playful_pattern": {
        "name": "Playful repeating flat lay pattern",
        "why": "250k+ downloads: wallpaper, packaging, social backgrounds, summer/season promos",
        "design_format": "texture",
        "subject": "overhead pattern of {pattern}",
        "prompt": (
            "Seamless repeating overhead flat lay pattern of {pattern} spread evenly across {pattern_bg}, "
            "bold cheerful saturated colors, uniform density from edge to edge with no focal point, every item "
            "fully formed and clearly separated, soft even daylight, straight-on top-down view, "
            "no text, no logos, no watermarks, square 1:1"
        ),
        "qa": "every object complete and undistorted at 100% zoom; no sprinkles/glitter micro-detail",
    },
    "watercolor_wash": {
        "name": "Soft watercolor wash texture",
        "why": "100k+ downloads: wedding/invitation/card background that designers reuse endlessly",
        "design_format": "texture",
        "subject": "{wash} watercolor wash texture",
        "prompt": (
            "Seamless tileable soft watercolor wash texture in {wash}, gentle cloud-like pigment blooms and subtle "
            "cold-press paper grain, light airy tones, uniform density from edge to edge with no focal point, "
            "flat even lighting with zero vignette, no objects, no text, no logos, no watermarks, square 1:1"
        ),
        "qa": "Step 2 routes textures to *_fx (relaxed blur gate); still reject if banding is visible",
    },
    "stripe_pattern": {
        "name": "Seamless geometric stripe pattern",
        "why": "fabric, wrapping paper and packaging buyers need tileable patterns",
        "design_format": "texture",
        "subject": "{stripes} geometric stripe pattern",
        "prompt": (
            "Seamless tileable flat vector-style pattern of bold vertical stripes in {stripes}, each stripe filled with "
            "a subtle tone-on-tone geometric motif (checks, hexagon lattice or diamond grid), crisp straight edges, "
            "flat solid colors, uniform from edge to edge with no focal point, no objects, no text, no logos, "
            "no watermarks, square 1:1"
        ),
        "qa": "trace in Illustrator for an EPS/SVG vector version (Vectors tab sells too)",
    },
    "solid_color": {
        "name": "Solid trend-color paper background",
        "why": "the simplest possible template background; sells on color alone",
        "design_format": "texture",
        "subject": "solid {solid} paper background",
        "prompt": (
            "Seamless tileable solid {solid} matte paper background, one flat uniform color with an extremely fine "
            "natural paper fiber grain visible at 100% zoom, perfectly even lighting with zero vignette and zero "
            "gradient, no focal point, no objects, no text, no logos, no watermarks, square 1:1"
        ),
        "qa": "fine paper grain keeps the sharpness gate happy; title must name the exact color",
    },
    "mosaic_banner": {
        "name": "Flat geometric mosaic banner",
        "why": "holiday web header / email banner; buyer adds the greeting text in the empty sky",
        "design_format": "banner_bg",
        "subject": "flat geometric mosaic band of {motifs}",
        "prompt": (
            "Wide web banner background in flat vector illustration style, a band of square mosaic tiles along the "
            "bottom third, each tile a simple flat geometric icon of {motifs} in a harmonious limited palette, "
            "above it a plain dark {sky} upper area left completely empty as copy space for headline text, "
            "crisp clean edges, no gradients, no text, no letters, no numbers, no logos, no watermarks, "
            "wide 16:9 horizontal"
        ),
        "qa": "OCR gate must find zero text; the observed best seller had baked-in text, ours never does",
    },
    "geometric_shapes": {
        "name": "Abstract flat geometric shapes",
        "why": "cover art, presentation and poster decoration",
        "design_format": "vector_icon",
        "subject": "abstract flat geometric polygons in {shapes}",
        "prompt": (
            "Abstract composition of overlapping flat opaque geometric polygons (triangles, trapezoids, squares) in "
            "{shapes}, solid flat colors, crisp straight edges, balanced asymmetric arrangement centered with "
            "generous margin on a plain pure white background (#FFFFFF), no gradients, no shading, no drop shadow, "
            "no text, no logos, no watermarks, square 1:1"
        ),
        "qa": "trace to vector; keep shapes opaque (no transparency) so the cutout edge stays clean",
    },
}

# Static-camera AI video versions (no hands, no text, no charts -> safe for Veo QA).
TOP_SELLER_VIDEO_FORMULAS: Dict[str, Dict[str, str]] = {
    "corner_accent_loop": {
        "video_category": "seasonal_video",
        "subject": "{accent} in corner on {surface}",
        "camera_motion": "Locked-off static tripod",
        "prompt": (
            "Locked-off static top-down shot, {accent} in the top-left corner of a dark {surface} background, "
            "only gentle natural motion in the corner element, the remaining 85 percent of the frame dark, calm and "
            "empty as copy space for titles, smooth continuous motion, no text, no logos, no watermarks"
        ),
    },
    "playful_pattern_loop": {
        "video_category": "seasonal_video",
        "subject": "overhead drifting {pattern}",
        "camera_motion": "Locked-off static overhead",
        "prompt": (
            "Locked-off static overhead shot of {pattern} drifting very slowly across {pattern_bg}, cheerful saturated "
            "colors, soft natural daylight, smooth calm continuous motion, no text, no logos, no watermarks"
        ),
    },
    "watercolor_bloom_loop": {
        "video_category": "motion_bg",
        "subject": "{wash} watercolor pigment blooms",
        "camera_motion": "Locked-off static macro",
        "prompt": (
            "Locked-off static shot of soft {wash} watercolor pigment slowly blooming and spreading across textured "
            "paper, airy light tones, calm continuous motion, wide clean copy space, no text, no logos, no watermarks"
        ),
    },
    "solid_color_light_sweep": {
        "video_category": "motion_bg",
        "subject": "soft light sweep over solid {solid} backdrop",
        "camera_motion": "Locked-off static tripod",
        "prompt": (
            "Locked-off static shot of a seamless solid {solid} matte paper backdrop with a soft diffused band of "
            "light sweeping slowly from left to right, uniform color, smooth continuous motion, the whole frame "
            "usable as copy space, no objects, no text, no logos, no watermarks"
        ),
    },
    "overlay_on_black": {
        "video_category": "vfx_overlay",
        "subject": "{overlay} on pure black",
        "camera_motion": "Locked-off static tripod",
        "prompt": (
            "Locked-off static shot of {overlay} moving gently across a pure solid black background (#000000), "
            "deep uniform black with zero gradient, for Screen blend mode, smooth continuous motion, "
            "no text, no logos, no watermarks"
        ),
    },
}

TOP_SELLER_PROMPT_LINE = (
    f"TOP-SELLER FORMULA (learned from {TOP_SELLER_SOURCE}): best sellers are ONE instantly readable concept on ONE "
    "bold or solid color field with LOTS of empty copy space (or a seamless tileable layout), made for buyers to "
    "drop in their own product or headline, with no people and no text. Proven layouts: (1) white-gloved costume "
    "sleeve presenting an empty palm-up glove on a solid color, (2) one seasonal accent tucked in a corner over a "
    "dark surface with ~85% empty, (3) playful repeating overhead flat-lay pattern in cheerful colors (pool floats "
    "sold 250k+), (4) soft watercolor wash texture (100k+), (5) seamless geometric stripe pattern, (6) plain solid "
    "trend-color background, (7) flat geometric mosaic banner with an empty sky for the title, (8) abstract flat "
    "geometric polygons on white. Apply these layouts to the TARGET event (never copy the Christmas/New Year look), "
    "never bake in greeting text, and for video keep the camera static and never show hands."
)


def _fill(template: str, fill: Dict[str, str]) -> str:
    return template.format(**fill)


def top_seller_design_options(event: Dict[str, Any]) -> Dict[str, List[Tuple[str, str]]]:
    """Offline design-slot seeds for one event: {design_format: [(subject, full_prompt), ...]}."""
    fill = adaptation_for(event)
    out: Dict[str, List[Tuple[str, str]]] = {}
    for fid, f in TOP_SELLER_FORMULAS.items():
        subj = _fill(f["subject"], fill)
        out.setdefault(f["design_format"], []).append((subj, _fill(f["prompt"], fill)))
    return out


def top_seller_video_options(event: Dict[str, Any]) -> List[Dict[str, str]]:
    """Offline AI-video blueprints for one event (static camera, Veo-QA safe)."""
    fill = adaptation_for(event)
    out: List[Dict[str, str]] = []
    for vid, v in TOP_SELLER_VIDEO_FORMULAS.items():
        out.append({
            "formula": vid,
            "video_category": v["video_category"],
            "aspect_ratio": "16:9",
            "camera_motion": v["camera_motion"],
            "subject": _fill(v["subject"], fill),
            "prompt": _fill(v["prompt"], fill),
        })
    return out


def top_seller_event_line(event: Dict[str, Any]) -> str:
    """Concrete, event-adapted examples of the formulas for the LLM user prompt."""
    fill = adaptation_for(event)
    name = fill["name"]
    return (
        f"TOP-SELLER ADAPTATIONS for '{name}' (use at least half of the design prompts and one video on these): "
        f"presenting glove = {fill['sleeve']} with white glove palm-up on solid {fill['color']}; "
        f"corner accent = {fill['accent']} in one corner on dark {fill['surface']}; "
        f"pattern = {fill['pattern']} on {fill['pattern_bg']}; watercolor = {fill['wash']}; "
        f"stripes = {fill['stripes']}; solid = {fill['solid']}; mosaic = {fill['motifs']} under a {fill['sky']} sky; "
        f"shapes = {fill['shapes']}; overlay = {fill['overlay']} on #000000."
    )
