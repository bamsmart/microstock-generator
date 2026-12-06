"""
Adobe Stock Generative-AI Rulebook (research snapshot: Dec 2026).

One place for the review rules that cause AI rejections, so prompts, metadata and
QC all check the same list. Sources (Adobe Contributor help center):
- Generative AI content guidelines + FAQ: label as gen AI, tick "People and Property are
  fictional", no artist/real-person/fictional-character/brand/government-agency names in
  prompt, title or keywords, nothing implying a real newsworthy event, max 3 iterations of
  similar assets (more = spam), gen AI can't go to Illustrative Editorial, "don't increase
  resolution in ways that degrade quality", don't use inaccurate tags (e.g. "3D render").
- Photo technical requirements: JPEG, sRGB, 4-100 MP, <= 45 MB.
- Titles & keywords: title ideally < 70 chars, up to 49 keywords, first 10 weigh most,
  one language, no trademarks/brands/personal info.
- Quality & technical issues: soft focus, over-sharpening artifacts, noise, invasive
  post-processing, exposure, white balance, oversaturation, unnatural cutouts,
  chromatic aberration; video must not be upscaled (HD -> 4K); vector artboard >= 15 MP.
- Common refusal reasons: similar content, low commercial appeal (flowers, pets,
  sunsets, food need a distinctive angle), IP (products, logos, architecture, artworks).

Pure-Python, no heavy imports: safe to call from researcher, compliance and coordinator.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Hard limits
# ---------------------------------------------------------------------------
ADOBE_MIN_MP = 4.0
ADOBE_MAX_MP = 100.0
ADOBE_MAX_FILE_MB = 45.0
ADOBE_MAX_KEYWORDS = 49
ADOBE_TITLE_SOFT_MAX = 70
ADOBE_TITLE_HARD_MAX = 200
ADOBE_TOP_KEYWORDS = 10
ADOBE_MAX_SIMILAR_ITERATIONS = 3
ADOBE_VECTOR_MIN_ARTBOARD_MP = 15.0

# Sweet spot learned from the Dec 2026 "Quality Issues" rejections: native 2K/4K output
# downsized to ~9 MP passes 100% zoom; a 1 MP source pushed 4x by an AI upscaler does not.
RECOMMENDED_OUTPUT_MP = 9.0
MIN_SOURCE_MP_FOR_UPSCALE = 2.0
MAX_SAFE_LINEAR_UPSCALE = 2.0

# ---------------------------------------------------------------------------
# Metadata / prompt IP terms not covered by compliance.FORBIDDEN_KEYWORDS
# ---------------------------------------------------------------------------
GOVERNMENT_AGENCY_TERMS = {
    "nasa", "fbi", "cia", "nsa", "fda", "cdc", "irs", "fema", "dea", "atf", "usda", "epa",
    "pentagon", "white house", "united nations", "unicef", "unesco", "who logo", "world health organization",
    "nato", "european union flag", "interpol", "secret service", "us army", "us navy", "us air force",
    "marine corps", "police department", "nypd", "lapd", "red cross",
}

FICTIONAL_CHARACTER_TERMS = {
    "mickey mouse", "minnie mouse", "donald duck", "spider-man", "spiderman", "batman", "superman",
    "wonder woman", "iron man", "captain america", "hulk", "harry potter", "hogwarts", "star wars",
    "darth vader", "yoda", "pokemon", "pikachu", "hello kitty", "super mario", "sonic the hedgehog", "shrek", "princess elsa",
    "disney frozen", "minions", "grinch", "snoopy", "peanuts comic", "garfield", "barbie", "transformers",
    "teenage mutant ninja turtles", "sesame street", "winnie the pooh", "peppa pig", "paw patrol",
    "bluey", "squid game", "lord of the rings", "hobbit", "game of thrones", "marvel", "dc comics",
    "pixar", "ghibli", "studio ghibli", "simpsons", "santa claus coca-cola",
}

# Wording that implies a real, newsworthy event (forbidden for gen AI) or editorial use
NEWSWORTHY_TERMS = {
    "breaking news", "news photo", "real event", "actual event", "live footage", "documentary photo",
    "eyewitness", "editorial use only", "illustrative editorial", "press photo", "war crime",
    "terrorist attack", "protest in", "riot in", "election day in",
}

# Tags Adobe calls inaccurate on AI files, plus tool/label words that are not image content
# Ambiguous tool names (gemini = zodiac sign, flux = physics, prompt = punctual) are only banned
# in their tool form; plain words stay valid subject keywords.
GENAI_LABEL_TERMS = {
    "generative ai", "generativeai", "ai generated", "ai-generated", "ai art", "ai image",
    "midjourney", "dall-e", "dalle", "stable diffusion", "adobe firefly", "firefly ai", "imagen",
    "google gemini", "gemini ai", "nano banana", "flux ai", "flux.1", "google veo", "veo 3", "openai sora",
    "ai prompt", "text prompt", "neural network art", "upscaled", "4k", "8k", "hd", "uhd",
    "high resolution", "high quality",
}

AMBIGUOUS_TOOL_WORDS = {"gemini", "firefly", "flux", "prompt", "veo", "sora"}

# Accurate for Illustrations (3D clay, digital paintings) but "inaccurate tags" on a camera-plausible Photo
PHOTO_ONLY_BANNED_TERMS = {"3d render", "render", "rendering", "cgi", "digital art", "3d illustration"}

# Graphic asset formats that always go to Illustrations
GRAPHIC_ASSET_TYPES = {"vector", "icon", "vector_icon", "pattern", "overlay", "texture_graphic"}

# ---------------------------------------------------------------------------
# Prompt wording that produces the over-processed "CGI" look reviewers refuse
# ---------------------------------------------------------------------------
OVERPROCESSING_REWRITES: List[Tuple[str, str]] = [
    (r"razor[- ]sharp", "in natural sharp focus"),
    (r"crisp micro[- ]texture", "true-to-life surface texture"),
    (r"ultra[- ]sharp", "in natural sharp focus"),
    (r"hyper[- ]?detailed", "naturally detailed"),
    (r"ultra[- ]?detailed", "naturally detailed"),
    (r"insanely detailed", "naturally detailed"),
    (r"extreme(?:ly)? detailed", "naturally detailed"),
    (r"high tonal contrast", "balanced natural contrast"),
    (r"punchy contrast", "balanced natural contrast"),
    (r"hyper[- ]?vivid|ultra[- ]?vivid|vibrant saturated|oversaturated|super saturated", "true-to-life color"),
    (r"glossy cgi|cgi look|3d render(?:ed)?|octane|unreal engine|ray[- ]?traced", "photographed"),
    (r"\bhdr\b", "evenly exposed"),
    (r"shadowless high[- ]key", "soft even high-key light"),
    (r"perfect(?:ly)? flawless", "clean"),
    (r"8k|16k|4k resolution|8k resolution", ""),
]

# ---------------------------------------------------------------------------
# Subjects AI still renders badly -> most common "Quality Issues/artifacts" refusals
# ---------------------------------------------------------------------------
AI_ARTIFACT_RISKS: Dict[str, str] = {
    r"\bhands?\b|\bfingers?\b|holding|handshake|gripping": "hands/fingers (extra or fused fingers)",
    r"\btext\b|lettering|signage|sign board|label with|newspaper|book page|menu board|calendar page": "readable text (garbled letters)",
    r"crowd|audience|many people|group of people|stadium": "crowds (melted faces, duplicated people)",
    r"knit|crochet|lace|filigree|embroider|macrame|woven pattern|ornate carving|engraved": "fine handcraft patterns (mushy texture)",
    r"glitter|confetti|sprinkles|sequins": "glitter/confetti (noise-like specks)",
    r"\bsteam\b|\bsmoke\b|vapor|mist": "steam/smoke (smeared haze)",
    r"keyboard|piano keys|chessboard|chess|clock face|watch dial|calculator": "regular grids/dials (wrong count, broken symmetry)",
    r"guitar strings|violin|harp|bicycle|spokes|chain link|fence": "thin repeated lines (broken or merged lines)",
    r"mirror|reflection|glass of water|wine glass|transparent glass": "reflections/transparency (impossible physics)",
    r"teeth|smiling widely|open mouth": "teeth (blurred or extra teeth)",
    r"\beyes?\b close[- ]?up|eye macro": "eye close-ups (asymmetric irises)",
}

# Heavily supplied subjects: only accepted with a distinctive angle or concrete use case
OVERSUPPLIED_SUBJECTS: Dict[str, str] = {
    r"\bsunset\b|\bsunrise\b": "sunset/sunrise",
    r"\bflowers?\b(?! shop)|bouquet|\broses?\b": "flowers",
    r"\bcats?\b|\bdogs?\b|\bpuppy\b|\bkitten\b": "pets",
    r"business handshake|handshake deal": "business handshake",
    r"glowing (?:ai )?brain|robot hand|humanoid robot|circuit brain": "generic AI/robot",
    r"mountain landscape|scenic landscape|beautiful landscape": "generic landscape",
    r"cup of coffee|coffee cup on table": "generic coffee cup",
}

# ---------------------------------------------------------------------------
# Demand: what buyers search for, matched to asset types this project produces
# ---------------------------------------------------------------------------
# Adobe 2026 Creative Trends: All the Feels, Connectioneering, Surreal Silliness, Local Flavor.
# Third-party demand/supply snapshots (Nov 2026): authentic remote work, night sky, multi-generational
# meals, local sustainable farming, school portraits, regional holidays (Makar Sankranti,
# Republic Day, Veterans Day) score high demand vs low supply. Best AI niches = concepts that are hard
# or expensive to photograph, backgrounds/textures, and specific industrial/technical scenes whose
# titles use precise terms (e.g. impeller, photovoltaic cell inspection).
HIGH_DEMAND_AI_CATEGORIES: List[Dict[str, str]] = [
    {"category": "Hard-to-photograph business concepts",
     "examples": "cybersecurity, data privacy, supply chain, inflation, ESG reporting shown with real objects and settings",
     "buyer": "corporate blogs, fintech, SaaS landing pages", "asset": "scene photo with copy space"},
    {"category": "Specific industry & technical scenes",
     "examples": "solar panel inspection, water treatment pump, warehouse robotics, lab pipetting, EV charging",
     "buyer": "B2B websites, trade media, training material", "asset": "scene photo, precise technical title"},
    {"category": "Healthcare & wellness (no real people needed)",
     "examples": "pharmacy shelves, dental tools, physiotherapy equipment, mental health calm spaces",
     "buyer": "clinics, insurers, health apps", "asset": "scene / isolated photo"},
    {"category": "Sustainability & local food",
     "examples": "local sustainable farming, zero-waste kitchen, refill station, compost, regenerative agriculture",
     "buyer": "ESG reports, grocery, NGOs", "asset": "scene photo"},
    {"category": "Backgrounds, textures & copy-space layouts",
     "examples": "paper, linen, concrete, terrazzo, soft gradient, flat lay with empty space",
     "buyer": "designers, social media templates, packaging", "asset": "illustration/texture, scene with copy space"},
    {"category": "Isolated everyday & seasonal objects",
     "examples": "clean single objects designers can drop into cards, menus, ads (fruit, tools, gift box, ornament)",
     "buyer": "e-commerce, POD, social posts", "asset": "isolated photo on white / PNG"},
    {"category": "Local Flavor (regional culture & holidays)",
     "examples": "Lunar New Year, Diwali, Ramadan/Eid, Makar Sankranti, Republic Day, Day of the Dead food & decor",
     "buyer": "regional marketers, retail, education", "asset": "scene / isolated photo, no religious misuse"},
    {"category": "All the Feels (multisensory textures)",
     "examples": "fizz, melting, pouring, steam-free close textures, tactile materials",
     "buyer": "food & beverage, beauty, ads", "asset": "macro scene photo / video loop"},
    {"category": "Surreal Silliness (playful concepts)",
     "examples": "playful surreal product scenes, absurd but clean 3D-clay concepts",
     "buyer": "social ads, Gen Z brands", "asset": "illustration (not Photos category)"},
    {"category": "Seamless motion & VFX loops",
     "examples": "abstract motion backgrounds, light leaks, particles on black, product podium loops",
     "buyer": "video editors, presenters", "asset": "video 1080p/4K native, 5-60 s, no audio"},
]

DEMAND_PROMPT_LINE = (
    "ADOBE STOCK BUYER DEMAND (Dec 2026 research): prioritise concepts that are hard or costly to photograph "
    "(cybersecurity, supply chain, ESG, inflation shown with real objects), specific industry scenes with precise "
    "technical names (solar panel inspection, water-treatment pump, lab pipetting, EV charging), healthcare/wellness "
    "spaces without identifiable people, local sustainable food, backgrounds/textures with copy space, clean isolated "
    "everyday objects, and regional holidays (Local Flavor). Avoid oversupplied generic subjects (sunsets, flowers, "
    "pets, business handshake, glowing AI brain) unless the angle and buyer use are clearly new. "
    "Avoid subjects AI renders badly: hands close-up, readable text, crowds, knit/lace/filigree, glitter/confetti, "
    "steam/smoke, keyboards/clock dials/chessboards, thin strings or spokes."
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None


def find_ip_terms(text: str) -> List[str]:
    """Return IP / newsworthy / gen-AI label terms found in text (whole-word, case-insensitive)."""
    low = _norm(text)
    hits: List[str] = []
    for group in (GOVERNMENT_AGENCY_TERMS, FICTIONAL_CHARACTER_TERMS, NEWSWORTHY_TERMS):
        for term in group:
            if _contains_term(low, term):
                hits.append(term)
    return sorted(set(hits))


def rewrite_overprocessing_terms(prompt: str) -> Tuple[str, List[str]]:
    """Replace CGI/over-sharpening wording with natural photographic wording."""
    out = prompt or ""
    warnings: List[str] = []
    for pat, repl in OVERPROCESSING_REWRITES:
        rx = re.compile(pat, re.IGNORECASE)
        if rx.search(out):
            found = rx.search(out).group(0)
            out = rx.sub(repl, out)
            warnings.append(f"Replaced over-processing term '{found}'" + (f" -> '{repl}'" if repl else ""))
    out = re.sub(r"\s*,\s*(,\s*)+", ", ", out)
    out = re.sub(r"\s{2,}", " ", out).replace(" ,", ",").strip(" ,")
    return out, warnings


def assess_ai_artifact_risk(prompt: str) -> List[str]:
    """List subjects in the prompt that AI generators commonly render with visible defects."""
    low = _norm(prompt)
    # ignore negations like "no text", "no hands"
    low = re.sub(r"\b(?:no|without|zero)\s+[a-z\- ]{1,20}?(?=,|\.|$)", " ", low)
    return [label for pat, label in AI_ARTIFACT_RISKS.items() if re.search(pat, low)]


def assess_oversupply(prompt: str) -> List[str]:
    low = _norm(prompt)
    return [label for pat, label in OVERSUPPLIED_SUBJECTS.items() if re.search(pat, low)]


def audit_prompt(prompt: str) -> Tuple[str, List[str]]:
    """Prompt-side gate: strip IP terms, rewrite CGI wording, warn about artifact/oversupply risk."""
    warnings: List[str] = []
    cleaned = prompt or ""
    for term in find_ip_terms(cleaned):
        cleaned = re.sub(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", "", cleaned, flags=re.IGNORECASE)
        warnings.append(f"Removed IP/newsworthy term '{term}' from prompt.")
    cleaned, rw = rewrite_overprocessing_terms(cleaned)
    warnings.extend(rw)
    for risk in assess_ai_artifact_risk(cleaned):
        warnings.append(f"AI artifact risk: {risk}. Inspect at 200% or pick another subject.")
    for sub in assess_oversupply(cleaned):
        warnings.append(f"Oversupplied subject ({sub}): needs a distinctive angle or clear buyer use.")
    return cleaned, warnings


def audit_metadata(
    title: str,
    keywords: List[str],
    content_type: str = "photo",
    max_keywords: int = ADOBE_MAX_KEYWORDS,
    max_title_chars: int = ADOBE_TITLE_SOFT_MAX,
) -> Tuple[str, List[str], List[str]]:
    """
    Metadata-side gate applied right before IPTC embed / CSV export.
    Drops IP, newsworthy and gen-AI label terms, dedupes keywords, caps at 49,
    and keeps titles short. Returns (title, keywords, warnings).
    """
    warnings: List[str] = []
    banned = GOVERNMENT_AGENCY_TERMS | FICTIONAL_CHARACTER_TERMS | NEWSWORTHY_TERMS | GENAI_LABEL_TERMS
    if content_type == "photo":
        banned = banned | PHOTO_ONLY_BANNED_TERMS
    try:
        from .compliance import FORBIDDEN_KEYWORDS, PROTECTED_LANDMARKS
        banned = banned | set(FORBIDDEN_KEYWORDS) | set(PROTECTED_LANDMARKS)
    except Exception:  # pragma: no cover - standalone use
        pass
    # "artificial intelligence" is a legit SUBJECT keyword for AI-concept images; only the
    # tool/label words are banned. Keep it allowed in metadata.
    banned.discard("artificial intelligence")
    # Plain words with real subject meanings (zodiac, insect, physics, punctual) stay allowed in metadata
    banned -= AMBIGUOUS_TOOL_WORDS

    t = re.sub(r"\s+", " ", (title or "").replace(",", " ")).strip()
    for term in sorted(banned, key=len, reverse=True):
        if _contains_term(t.lower(), term):
            t = re.sub(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", "", t, flags=re.IGNORECASE)
            warnings.append(f"Removed '{term}' from title.")
    t = re.sub(r"\s{2,}", " ", t).strip(" -:;.")
    if len(t) > max_title_chars:
        cut = t[:max_title_chars]
        t = cut.rsplit(" ", 1)[0] if " " in cut else cut
        warnings.append(f"Title shortened to <= {max_title_chars} chars.")

    seen = set()
    kws: List[str] = []
    for kw in keywords or []:
        k = _norm(str(kw)).strip(" .,;")
        if not k or k in seen:
            continue
        if any(_contains_term(k, term) for term in banned):
            warnings.append(f"Dropped keyword '{kw}'.")
            continue
        if content_type == "photo" and k in {"illustration", "vector", "drawing", "cartoon"}:
            warnings.append(f"Dropped inaccurate keyword '{kw}' for a Photos submission.")
            continue
        seen.add(k)
        kws.append(k)
    if len(kws) > max_keywords:
        kws = kws[:max_keywords]
        warnings.append(f"Keywords capped at {max_keywords}.")
    return t, kws, warnings


def adobe_content_type(asset_type: str, prompt: str = "") -> str:
    """
    Adobe rule: photo-realistic images that could come from a camera -> 'Photos';
    everything else generated (3D clay, flat graphics, patterns, overlays, surreal) -> 'Illustrations'.
    """
    a = (asset_type or "").lower()
    low = _norm(prompt)
    if a in GRAPHIC_ASSET_TYPES:
        return "Illustrations"
    if re.search(r"3d clay|clay render|isometric|flat (?:vector|illustration)|cartoon|surreal|pattern|seamless tile|watercolor|line art", low):
        return "Illustrations"
    return "Photos"


def upscale_risk(src_w: int, src_h: int, out_w: int, out_h: int) -> List[str]:
    """Warn when output is pushed further than reviewers tolerate (source < 2 MP or > 2x linear)."""
    warnings: List[str] = []
    if src_w <= 0 or src_h <= 0:
        return warnings
    src_mp = src_w * src_h / 1e6
    lin = max(out_w / src_w, out_h / src_h)
    if src_mp < MIN_SOURCE_MP_FOR_UPSCALE:
        warnings.append(f"Source only {src_mp:.1f} MP: download native 2K/4K instead of AI-upscaling.")
    if lin > MAX_SAFE_LINEAR_UPSCALE + 1e-6:
        warnings.append(f"Upscaled {lin:.1f}x linear: Adobe refuses resolution increases that degrade quality.")
    return warnings


def video_upscale_risk(src_height: int, out_height: int) -> Optional[str]:
    """Adobe: don't upscale footage (e.g. HD -> 4K); submit at original resolution or smaller."""
    if src_height and out_height and out_height > src_height:
        return f"Video upscaled {src_height}p -> {out_height}p: Adobe declines upscaled footage."
    return None


SUBMISSION_CHECKLIST = [
    "Tick 'Created using generative AI tools' on every file.",
    "Tick 'People and Property are fictional' when any person or property appears.",
    "Choose Photos only for camera-plausible photoreal images, otherwise Illustrations.",
    "Never submit gen AI to Illustrative Editorial.",
    "Max 3 similar iterations per concept; spread similar concepts over several days.",
    "Inspect at 100% (photo) and 200-300% (AI fine detail, edges, small repeated objects).",
    "Title < 70 chars, 25-49 keywords, most important 10 first, one language.",
]


# ---------------------------------------------------------------------------
# Adobe Stock page-one snapshot (Dec 2026, gen-AI filter, video + illustrations)
# Read from stock.adobe.com search; rotate into research briefs, refresh monthly.
# ---------------------------------------------------------------------------
PAGE_ONE_TRENDS_DEC2026: Dict[str, List[str]] = {
    "video": [
        "cybersecurity & scam alerts (phishing, payment fraud, router malware, green-screen phone alerts)",
        "cloud/IT status & UI animations (outage panel, backup app, security patch, KPI dashboards)",
        "everyday-economy explainers (grocery inflation line, mortgage rates, layoffs org chart)",
        "skilled trades & industrial close-ups (plumbing insulation, drywall taping, rolling mill, dishwasher conveyor)",
        "VFX on black/green screen with alpha (particle bursts, logo reveals, burn transitions, light trails)",
        "abstract gradient & silk wave loops, vertical 9:16 versions",
        "Christmas/New Year loops with copy space, Chhath Puja and regional festivals",
        "wellness clinics & fitness app UI (IV hydration, tracker dashboards)",
    ],
    "illustration": [
        "Christmas/winter decor PNG cutouts, Advent, festive drinks",
        "awareness days (World AIDS Day, Persons with Disabilities Day, Men's Day)",
        "cultural festivals (Diwali, Japanese New Year)",
        "healthcare: rehabilitation, prosthetics, nursing, dental tools, immune-system diagrams",
        "business/fintech: cybersecurity, commodity charts, data cubes, mockup screens",
        "watercolor hand-painted elements on textured paper, flat icon sets, 3D gold/glow objects",
    ],
}

# ---------------------------------------------------------------------------
# Anti-"Similar Content" strategy: style rotation + niche drilling
# Same subject in a different look serves buyers who already have a set style,
# but never send one subject in every style: max ADOBE_MAX_SIMILAR_ITERATIONS per subject.
# ---------------------------------------------------------------------------
STYLE_VARIANTS: Dict[str, List[str]] = {
    "photo": [
        "natural window-light editorial photo",
        "top-down flat lay with copy space",
        "moody low-key photo with a single soft light",
        "bright airy high-key lifestyle photo",
        "macro close-up of the material texture",
    ],
    "illustration": [
        "soft watercolor on textured paper",
        "flat vector-style illustration with limited palette",
        "3D matte clay render",
        "hand-drawn ink line art with light color wash",
        "paper-cut layered craft style",
        "vintage risograph print texture",
        "isometric icon style",
    ],
}


def pick_styles(subject: str, kind: str = "illustration", n: int = 2, used: Optional[Dict[str, List[str]]] = None) -> List[str]:
    """
    Deterministic per-subject style rotation (stable across runs) that skips styles already
    used for that subject and never returns more than ADOBE_MAX_SIMILAR_ITERATIONS in total.
    """
    import hashlib

    pool = STYLE_VARIANTS.get(kind, STYLE_VARIANTS["illustration"])
    key = _norm(subject)
    already = list((used or {}).get(key, []))
    room = max(0, ADOBE_MAX_SIMILAR_ITERATIONS - len(already))
    start = int(hashlib.md5(key.encode()).hexdigest(), 16) % len(pool)
    ordered = pool[start:] + pool[:start]
    picks = [s for s in ordered if s not in already][: min(n, room)]
    return picks


# Niche ladder: generic -> sub -> micro -> "atom" niche. Generic level is what everyone uploads.
NICHE_LADDERS: Dict[str, List[List[str]]] = {
    "food": [
        ["healthy food", "vegetarian food", "high-protein vegetarian meal prep", "tempeh and quinoa lunch box for office workers"],
        ["healthy food", "gut health food", "fermented foods", "homemade kimchi and kefir on a kitchen counter"],
        ["healthy food", "diabetic-friendly food", "low glycemic breakfast", "steel-cut oats with berries and walnuts"],
        ["kids food", "school lunch", "allergy-safe school lunch", "nut-free bento box with labeled compartments"],
    ],
    "business": [
        ["finance", "personal finance", "debt payoff", "envelope budgeting cash stuffing on a desk"],
        ["cybersecurity", "consumer scams", "payment fraud", "card skimmer on a gas station pump"],
        ["remote work", "hybrid office", "hot desking", "desk booking tablet beside an empty shared desk"],
    ],
    "health": [
        ["healthcare", "physiotherapy", "post-surgery knee rehab", "resistance bands and knee brace on a clinic mat"],
        ["healthcare", "dental care", "pediatric dentistry", "child-size toothbrush and fluoride varnish tray"],
        ["wellness", "sleep health", "sleep hygiene", "blackout curtains, mouth tape and sleep tracker on nightstand"],
    ],
    "industry": [
        ["energy", "solar power", "solar maintenance", "technician cleaning photovoltaic panels with a soft brush"],
        ["construction", "interior finishing", "drywall finishing", "joint compound over gypsum board seam"],
        ["water", "water treatment", "pump maintenance", "centrifugal impeller inspection in a pump room"],
    ],
}

NICHE_DRILL_PROMPT_LINE = (
    "NICHE DRILL (anti Similar Content): never stop at a generic subject (food, business, flowers). "
    "Drill each idea down: generic -> sub-niche -> micro-niche -> atom niche (a concrete buyer situation), "
    "e.g. food -> healthy food -> vegetarian -> high-protein vegetarian meal prep -> tempeh quinoa office lunch box. "
    "Title with the precise atom-niche words buyers type. For each subject choose ONE style that differs from the "
    "common catalog look (watercolor, paper-cut, 3D matte clay, moody low-key photo, flat lay...) and never send the "
    "same subject in more than 3 styles or angles."
)


def drill_niche(topic: str, depth: int = 3) -> List[str]:
    """Return atom-niche (or the requested depth) suggestions for a broad topic."""
    t = _norm(topic)
    out: List[str] = []
    for root, ladders in NICHE_LADDERS.items():
        for ladder in ladders:
            if t == root or t in ladder:
                start = ladder.index(t) + 1 if t in ladder else 0
                if start < len(ladder):
                    out.append(ladder[min(len(ladder) - 1, max(start, depth))])
    return out
