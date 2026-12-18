"""
Commercial-Grade Prompt Library for Adobe Stock (Scene + Edge-Safe Isolated Assets).

Contains:
- ISOLATED studio recipe engineered to avoid Adobe Stock "Quality Issues" rejections
  (halo/fringe, gray gradient backgrounds, noisy white space, soft edges, messy shadows, cropped subjects).
- Edge-risk subject detector (glass, fur, smoke, condensation, tassels, etc. that break clean cutouts).
- Negative prompts for generators that support them (Firefly "Exclude", Flux/SD negative, Midjourney --no).
- Evergreen high-demand niche rotation for daily variety.
- Offline combinatorial subject library (fallback when no LLM key) with stable variant keys for anti-repeat.
"""

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Isolated (cutout) studio recipe — research-based (Adobe Stock quality standards)
# ---------------------------------------------------------------------------
ISOLATED_RECIPE_PARTS: List[Tuple[Tuple[str, ...], str]] = [
    (("#ffffff", "white background"), "isolated on a flat pure solid white background (#FFFFFF), uniform digital white canvas with zero gradient, zero gray tint, and zero vignette"),
    (("zero gradient", "no gradient"), "evenly lit uniform pure white #FFFFFF backdrop with zero studio sweep floor and zero backdrop falloff"),
    (("opaque",), "solid opaque matte subject with rich medium-to-dark true-to-life color and authentic tactile surface texture, clearly defined matte outer contour separating cleanly from #FFFFFF, no rim glare"),
    (("high-key", "shadowless", "edge separation", "key light"), "directional soft studio key light from 45 degrees with subtle fill revealing authentic natural surface grain and crisp form, correct exposure with no blown highlights and no crushed shadows, clean edge separation"),
    (("f/11", "edge-to-edge"), "captured on a 90mm macro lens at f/11 for crisp edge-to-edge optical focus across the entire object, honest unretouched commercial product photography with realistic material texture at 100% zoom, not oversharpened"),
    (("uncropped", "fully in frame"), "centered and fully in frame, filling about 75-80% of the square frame with a clean 10% pure-white margin on all sides"),
    (("no drop shadow", "no cast shadow"), "no drop shadows, no cast shadows, no contact shadow, no floor reflection"),
    (("noise-free", "no grain"), "clean noise-free photographic surfaces, realistic tactile material texture, no airbrushed smooth plastic, no CGI render look, no grain, no haze, no blur"),
    (("no floating", "no loose"), "no floating particles, no loose fragments, no props"),
]

# Subjects/materials whose edges break automatic background removal (halo, gaps, fringing, specular white rim bleed)
ISOLATED_EDGE_RISK_TERMS = {
    "glass": "transparent glass edges", "transparent": "transparency", "translucent": "translucency",
    "semi-transparent": "semi-transparent edges", "film": "translucent/thin film edges",
    "plastic film": "translucent plastic film", "cellophane": "translucent cellophane", "membrane": "thin translucent membrane",
    "frosted": "frosted/translucent material", "crystal": "transparent crystal", "condensation": "condensation droplets",
    "droplet": "water droplets", "droplets": "water droplets", "ice cube": "ice cubes", "ice cubes": "ice cubes",
    "steam": "steam wisps", "smoke": "smoke wisps", "mist": "mist", "vapor": "vapor", "splash": "liquid splash",
    "bubbles": "bubbles", "fur": "fur strands", "furry": "fur strands", "feather": "feathers", "feathers": "feathers",
    "hair": "hair strands", "wisps": "fine wisps", "tassel": "tassels", "tassels": "tassels", "fringe": "fringe",
    "lace": "lace holes", "mesh": "mesh holes", "sheer": "sheer fabric", "tulle": "tulle", "string": "thin strings",
    "thread": "thin threads", "glitter": "glitter specks", "sparkles": "sparkles", "confetti": "confetti",
    "sprinkles": "sprinkles", "crumbs": "crumbs", "petals scattered": "scattered petals", "scattered": "scattered debris",
    "bokeh": "bokeh blur", "watercolor": "watercolor paper bleed", "dandelion": "fluffy seeds", "cotton candy": "fuzzy edges",
    "spider web": "web strands", "fishing line": "thin lines", "wire": "thin wires", "chain": "thin chains",
    "chrome": "mirror-reflective chrome rim bleed", "mirror": "reflective mirror surface",
    "specular": "bright specular rim glare", "reflective": "reflective white-edge bleed",
    "shiny": "shiny specular rim glare", "glossy": "glossy white specular highlights",
    "lacquered": "glossy lacquer white reflections", "varnished": "glossy varnish highlights",
    "satin-brushed": "bright white specular rim glare on white backdrop",
}

NEGATIVE_PROMPT_ISOLATED = (
    "shadow, cast shadow, drop shadow, contact shadow, studio sweep, cyclorama floor, gradient background, "
    "gray background, off-white tint, vignette, halo, fringe, white rim glow, cutout halo, soft edges, blur, soft focus, "
    "depth of field, pastel washout, low contrast edge, noise, grain, jpeg artifacts, oversharpened, over-processed, "
    "plastic CGI render, airbrushed smooth plastic, waxy smeared texture, blown highlights, specular rim highlight, "
    "glossy, shiny, chrome, mirror reflection, polished metal, satin-brushed metal, cropped, cut off, out of frame, "
    "props, text, letters, logo, watermark, glass, film, cellophane, transparency, smoke, steam, fur, hair strands, "
    "floating particles, reflection"
)

NEGATIVE_PROMPT_SCENE = (
    "text, letters, logo, watermark, signature, people faces, hands, distorted anatomy, motion blur, "
    "out-of-focus main subject, noise, grain, jpeg artifacts, oversaturated, overprocessed, oversharpened, over-processed, plastic look, "
    "waxy smeared texture, blown highlights, crushed shadows, "
    "cluttered composition, cropped subject"
)

# Rotating evergreen high-demand niches (adds daily variety on top of the seasonal window)
EVERGREEN_NICHES: List[str] = [
    "healthy food ingredients and meal prep", "home office productivity and remote work", "skincare and clean beauty products",
    "personal finance, savings and budgeting", "sustainable living and zero-waste household", "minimalist interior design details",
    "coffee and specialty cafe culture", "fitness gear and home workout", "e-commerce shipping, packaging and delivery",
    "education, back to school and online learning", "small business and entrepreneurship tools", "baking and dessert making",
    "gardening, houseplants and seedlings", "travel essentials and vacation planning", "3D clay icons for apps and websites",
    "abstract premium textures and backgrounds", "kitchenware and cooking utensils", "pet care products",
    "medical, pharmacy and wellness supplies", "renewable energy and eco technology", "festive tableware and party supplies",
    "spa, aromatherapy and self-care rituals", "stationery, planners and desk organization", "fresh fruit and vegetable produce",
    # Adobe Stock high-demand AI categories (Dec 2026 research, adobe_stock_rules.HIGH_DEMAND_AI_CATEGORIES)
    "cybersecurity, data privacy and supply chain concepts shown with real objects",
    "specific industry and technical trade close-ups", "healthcare equipment and clinic spaces without people",
    "local sustainable farming and refill culture",
]


def daily_niche_rotation(today: Optional[date] = None, n: int = 3) -> List[str]:
    """Deterministic daily rotation so consecutive days explore different evergreen niches."""
    ref = today or date.today()
    start = (ref.toordinal() * n) % len(EVERGREEN_NICHES)
    return [EVERGREEN_NICHES[(start + i) % len(EVERGREEN_NICHES)] for i in range(n)]


# Cutout-safe matte material families for isolated PNGs. Each isolated slot of a day gets a different
# family (rotated by date, recently used families pushed back) so the sheet is not "matte terracotta X" every day.
ISOLATED_MATERIAL_FAMILIES: List[str] = [
    "unglazed terracotta or earthenware clay",
    "natural walnut or oak wood with visible grain",
    "matte stitched leather",
    "woven rattan, jute or wicker",
    "colored matte stoneware ceramic",
    "dark slate or honed natural stone",
    "fresh whole produce, fruit or vegetables",
    "thick felted wool",
    "natural cork",
    "matte painted wood toy-like object",
    "kraft cardboard or heavy paper craft",
    "raw cast concrete or plaster",
    "dried botanicals tied in a bundle",
    "matte powder-coated enamel metal",
]

_MATERIAL_KEYWORDS = {
    "terracotta", "earthenware", "walnut", "oak", "leather", "rattan", "jute", "wicker", "stoneware", "ceramic",
    "slate", "stone", "produce", "fruit", "vegetables", "felted", "wool", "cork", "wood", "cardboard", "kraft",
    "concrete", "plaster", "botanicals", "enamel",
}

_REFLECTIVE_ISOLATED_PAT = re.compile(r"\b(?:polished|metallic|mirror(?:ed)?|gilded|lacquered|glossy|shiny|chrome)\b", re.I)


def pick_isolated_materials(n: int, rotation_seed: int = 0, recent_subjects: Optional[List[str]] = None) -> List[str]:
    """`n` distinct material families for today's isolated slots, avoiding families seen in recent subjects."""
    n = max(0, int(n))
    fams = ISOLATED_MATERIAL_FAMILIES
    start = rotation_seed % len(fams)
    order = fams[start:] + fams[:start]
    recent_low = " ".join(recent_subjects or []).lower()

    def _used(fam: str) -> bool:
        keys = [w for w in re.findall(r"[a-z]+", fam.lower()) if w in _MATERIAL_KEYWORDS]
        return any(re.search(rf"\b{k}\b", recent_low) for k in keys)

    fresh = [f for f in order if not _used(f)]
    stale = [f for f in order if _used(f)]
    return (fresh + stale)[:n]


def assess_reflective_isolated(prompt: str) -> List[str]:
    """Reflective finishes (polished/metallic/gilded) that the isolated recipe forbids (white rim glare on #FFFFFF)."""
    low = (prompt or "").lower()
    low = re.sub(r"\b(?:no|without|zero|never|avoid|not)\s+[a-z\-/ ]{0,40}?(?=,|\.|;|$)", " ", low)
    low = re.sub(r"\bnon-[a-z\-]+", " ", low)
    hits = sorted({m.group(0).lower() for m in _REFLECTIVE_ISOLATED_PAT.finditer(low)})
    return [f"reflective finish '{h}'" for h in hits]


def assess_isolation_risk(prompt: str) -> List[str]:
    """Return list of edge-risk reasons for an isolated prompt (empty = cutout-safe)."""
    low = (prompt or "").lower()
    # Ignore risk words in explicit negations like "no smoke", "without glass", "zero glare", "non-reflective"
    low = re.sub(r"\b(?:no|without|zero)\s+[a-z\- ]{0,25}?(?=,|$)", " ", low)
    low = re.sub(r"\bnon-[a-z\-]+", " ", low)
    hits: List[str] = []
    for term, reason in ISOLATED_EDGE_RISK_TERMS.items():
        if re.search(rf"\b{re.escape(term)}\b", low) and reason not in hits:
            hits.append(reason)
    return hits


_WHITE_SUBJECT_PAT = re.compile(
    r"(?:^|\b)(?:(?:matte\s+|crisp\s+|pure\s+|solid\s+|off-)?(?:white|ivory|snow-white|cream)"
    r"\b(?!\s+background|\s+seamless|\s+marble|\s+surface|\s+rim|\s+label|\s+button|\s+accent|\s+birch|\s+canvas|\s+backdrop|\s+margin)"
    r"|pastel\b|pale\s+(?:pink|blue|yellow|mint|lavender|blush|beige)\b|sugar\s+cookie\b)",
    re.IGNORECASE,
)

_COMMERCIAL_HUMAN_PATS = (
    (re.compile(r"\b(?<!-)hand(?!-?drawn|-?painted|-?crafted|-?made|-?woven|-?carved|-?thrown|-?dyed|-?stitched|-?knit|-?forged|-?hammered|-?embossed|-?tooled|-?glazed|-?blown|-?beaten|s-free|le|les|bag|bags)\b", re.I), "human hands/release risk"),
    (re.compile(r"\bhands\b(?!-free)", re.I), "human hands/release risk"),
    (re.compile(r"\b(?:fingers|person|people|volunteer|volunteers|practitioner|skier|crowd|portrait of|team of professionals|human face|faces)\b", re.I), "human/anatomy/release risk"),
)

_COMMERCIAL_TEXT_PAT = re.compile(
    r"\b(?:chinese character|kanji|calligraphy|writing|lettering|inscription|signage|informational displays?|text display|encrypted code)\b",
    re.I,
)


def assess_isolated_contrast_risk(subject: str) -> List[str]:
    """Flag white/ivory/cream subjects that blend into a #FFFFFF isolated backdrop."""
    if _WHITE_SUBJECT_PAT.search(subject or ""):
        return ["low-contrast white/cream subject on white background"]
    return []


def assess_commercial_ai_risk(prompt: str, subject: str = "", asset_type: str = "scene") -> List[str]:
    """
    Detect commercial Adobe Stock AI risks in prompts/subjects:
      - Human hands / people / volunteers / faces (anatomy + model release risk)
      - Garbled text risk (calligraphy, writing, signage, characters)
      - Low-contrast white-on-white subjects (when asset_type == 'isolated')
    Negated clauses like 'no text, no people, no hands' are stripped before checking.
    """
    raw_combined = re.sub(r"[\u2010-\u2015\u2212]", "-", f"{subject} {prompt}".strip())
    cleaned = re.sub(r"\b(?:no|without|zero)\s+[a-z\- ]{0,30}?(?=,|\.|$)", " ", raw_combined.lower())
    hits: List[str] = []
    for pat, reason in _COMMERCIAL_HUMAN_PATS:
        if pat.search(cleaned) and reason not in hits:
            hits.append(reason)
    if _COMMERCIAL_TEXT_PAT.search(cleaned):
        hits.append("embedded text/calligraphy risk")
    if (asset_type or "").lower() == "isolated":
        for r in assess_isolated_contrast_risk(subject):
            if r not in hits:
                hits.append(r)
    return hits


ISOLATED_POSITIVE_DEFECT_TERMS: Dict[str, str] = {
    "drop shadow": "un-negated drop shadow",
    "cast shadow": "un-negated cast shadow",
    "shadow": "un-negated shadow",
    "shadows": "un-negated shadows",
    "floor reflection": "un-negated floor reflection",
    "reflection": "un-negated reflection",
    "gradient background": "un-negated gradient background",
    "background gradient": "un-negated gradient background",
    "vignette": "un-negated vignette",
    "depth of field": "shallow depth of field blur",
    "shallow depth": "shallow depth of field blur",
    "blur": "blur term",
    "blurry": "blurry term",
}


def assess_isolated_defect_terms(prompt: str) -> List[str]:
    """Detect un-negated shadow/reflection/gradient/blur terms in an isolated prompt."""
    low = (prompt or "").lower()
    # Strip negated clauses like "no drop shadows, no cast shadows, no gradient, without blur"
    cleaned = re.sub(r"\b(?:no|without|zero)\s+[a-z\- ]{0,35}?(?=,|\.|$)", " ", low)
    hits: List[str] = []
    for term, reason in ISOLATED_POSITIVE_DEFECT_TERMS.items():
        if re.search(rf"\b{re.escape(term)}\b", cleaned) and reason not in hits:
            hits.append(reason)
    return hits


def validate_single_prompt(entry: Dict[str, Any]) -> List[str]:
    """
    Validate a single Step-1 prompt entry against SKILL v3.2 commercial and edge-safe rules.
    Returns a list of violation descriptions (empty = compliant).
    """
    from .compliance import AI_PROMPT_BUZZWORDS, FORBIDDEN_KEYWORDS, PROTECTED_LANDMARKS

    asset_type = str(entry.get("asset_type", "scene")).strip().lower()
    subject = str(entry.get("subject", "")).strip()
    prompt = str(entry.get("prompt", "")).strip()
    combined = f"{subject} {prompt}".strip()
    low_prompt = prompt.lower()
    low_combined = combined.lower()

    issues: List[str] = []
    if not prompt:
        issues.append("empty prompt")
        return issues

    # Banned brands, artists, landmarks, AI plastic buzzwords
    for term in sorted(FORBIDDEN_KEYWORDS | PROTECTED_LANDMARKS | AI_PROMPT_BUZZWORDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(term)}\b", low_combined):
            issues.append(f"banned term '{term}'")

    # Commercial human/text risks
    for r in assess_commercial_ai_risk(prompt, subject=subject, asset_type=asset_type):
        if r not in issues:
            issues.append(r)

    from .design_assets import DESIGN_FORMATS, validate_design_prompt

    if asset_type in DESIGN_FORMATS:
        for r in validate_design_prompt(asset_type, prompt, subject=subject):
            if r not in issues:
                issues.append(r)
        if asset_type == "decor_png":
            for r in assess_isolation_risk(subject):
                msg = f"decor edge-risk: {r}"
                if msg not in issues:
                    issues.append(msg)
        if asset_type in ("decor_png", "vector_icon"):
            for r in assess_isolated_contrast_risk(subject):
                if r not in issues:
                    issues.append(r)
            for r in assess_isolated_defect_terms(prompt):
                msg = f"cutout studio violation: {r}"
                if msg not in issues:
                    issues.append(msg)

    if asset_type == "isolated":
        for r in assess_isolation_risk(combined):
            msg = f"isolated edge-risk: {r}"
            if msg not in issues:
                issues.append(msg)
        for r in assess_isolated_defect_terms(prompt):
            msg = f"isolated studio violation: {r}"
            if msg not in issues:
                issues.append(msg)
        if "#ffffff" not in low_prompt and "white background" not in low_prompt:
            issues.append("missing pure white background (#FFFFFF) studio specification")

    return issues


def validate_prompt_pack(prompts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Validate all generated prompts from Step 1 against SKILL v3.2 rules.
    Returns summary report with flagged items for revision logging.
    """
    flagged: List[Dict[str, Any]] = []
    for idx, entry in enumerate(prompts, start=1):
        issues = validate_single_prompt(entry)
        if issues:
            flagged.append(
                {
                    "index": idx,
                    "asset_type": str(entry.get("asset_type", "scene")),
                    "subject": str(entry.get("subject", entry.get("theme", f"prompt_{idx}"))),
                    "suggested_filename": str(entry.get("suggested_filename", "")),
                    "issues": issues,
                }
            )
    total = len(prompts)
    return {
        "total": total,
        "valid": total - len(flagged),
        "flagged_count": len(flagged),
        "passed": len(flagged) == 0,
        "issues": flagged,
    }


# ---------------------------------------------------------------------------
# Offline combinatorial library (fallback when no LLM key is configured)
# months: [] = evergreen, otherwise preferred calendar months (1-12)
# ---------------------------------------------------------------------------
ISOLATED_SUBJECTS: List[Dict] = [
    {"subject": "matte sage green ceramic coffee mug", "buyer": "Cafe menus, kitchenware e-commerce", "months": []},
    {"subject": "ripe red apple with a single green leaf", "buyer": "Grocery, nutrition, education", "months": [8, 9, 10]},
    {"subject": "stack of three hardcover books in navy, mustard and forest green", "buyer": "Education, bookstores, back to school", "months": [7, 8]},
    {"subject": "cognac brown leather wallet", "buyer": "Fashion accessories, Father's Day, finance", "months": [5, 6]},
    {"subject": "halved ripe avocado with the pit", "buyer": "Healthy food, recipe apps, nutrition", "months": []},
    {"subject": "golden butter croissant", "buyer": "Bakery, breakfast menus, food delivery", "months": []},
    {"subject": "black cast iron skillet", "buyer": "Kitchenware stores, cooking blogs", "months": [10, 11]},
    {"subject": "gift box wrapped in kraft paper with a wide red satin ribbon bow", "buyer": "Holiday sales, gift shops", "months": [11, 12]},
    {"subject": "round red paper lantern with smooth curved ribs", "buyer": "Lunar New Year promos, greeting cards", "months": [1, 2]},
    {"subject": "polished gold crescent moon ornament", "buyer": "Ramadan & Eid campaigns, greeting cards", "months": [2, 3]},
    {"subject": "matte terracotta ceramic bowl filled with natural dark brown medjool dates", "buyer": "Ramadan F&B promos, healthy snacks", "months": [2, 3]},
    {"subject": "heart-shaped deep red gift box with lid", "buyer": "Valentine's Day promotions, gift brands", "months": [1, 2]},
    {"subject": "3D clay security shield icon in navy with a gold check mark", "buyer": "Fintech apps, cybersecurity sites", "months": []},
    {"subject": "3D clay light bulb icon in warm yellow", "buyer": "Startup decks, idea and innovation concepts", "months": []},
    {"subject": "3D clay piggy bank in coral pink with a gold coin", "buyer": "Banking, savings, personal finance apps", "months": [1, 4]},
    {"subject": "3D clay calendar icon with a red binding", "buyer": "Scheduling apps, planners, HR tools", "months": [12, 1]},
    {"subject": "matte stainless steel insulated water bottle", "buyer": "Fitness, hydration, eco products", "months": [5, 6, 7]},
    {"subject": "hand-painted botanical ceramic easter eggs in cobalt blue, emerald and terracotta", "buyer": "Easter retail, greeting cards", "months": [3, 4]},
    {"subject": "brown corrugated cardboard shipping box with closed flaps", "buyer": "E-commerce, logistics, delivery apps", "months": [11, 12]},
    {"subject": "kraft paper shopping bag with folded paper handles", "buyer": "Retail sales, Black Friday, eco packaging", "months": [10, 11]},
    {"subject": "3D clay green four-leaf clover", "buyer": "St. Patrick's Day promos, luck concepts", "months": [2, 3]},
    {"subject": "galvanized metal watering can", "buyer": "Garden centers, spring campaigns", "months": [3, 4, 5]},
    {"subject": "yellow safety hard hat", "buyer": "Construction, engineering, industry", "months": []},
    {"subject": "matte charcoal slate desktop calculator with warm brass buttons", "buyer": "Tax season, accounting, finance", "months": [2, 3, 4]},
    {"subject": "terracotta pot with a compact jade succulent", "buyer": "Houseplant shops, interior decor", "months": [3, 4]},
    {"subject": "orange pumpkin with a curled green stem", "buyer": "Autumn & Halloween retail", "months": [9, 10]},
    {"subject": "matte dark chocolate bar segment block", "buyer": "Confectionery, Valentine's, desserts", "months": [1, 2]},
    {"subject": "wooden serving board with a handle", "buyer": "Kitchenware, food styling, restaurants", "months": []},
]

ISOLATED_VARIANTS: List[Tuple[str, str]] = [
    ("front", "straight front view at eye level"),
    ("tq", "three-quarter view from slightly above"),
    ("elev", "elevated 30-degree product view"),
]

SCENE_SUBJECTS: List[Dict] = [
    {"subject": "minimalist oak desk with a closed linen notebook and ceramic mug", "buyer": "SaaS, productivity, business decks", "months": [1, 8, 9]},
    {"subject": "overhead flatlay of fresh salad ingredients on a pale stone counter", "buyer": "Recipe apps, nutrition, grocery", "months": [1, 5, 6]},
    {"subject": "travertine stone podium with a palm leaf shadow on a beige plaster wall", "buyer": "Cosmetic brands, product mockups", "months": []},
    {"subject": "festive Ramadan table with a brass lantern and bowl of dates on travertine", "buyer": "Ramadan & Eid F&B campaigns", "months": [2, 3]},
    {"subject": "Lunar New Year table with plain red envelopes, mandarins and gold coins", "buyer": "Lunar New Year retail promos", "months": [1, 2]},
    {"subject": "Valentine's breakfast tray with heart-shaped pancakes and fresh berries", "buyer": "Valentine's food & gift promos", "months": [1, 2]},
    {"subject": "spa still life with rolled linen towels, river stones and eucalyptus sprigs", "buyer": "Wellness, spa, self-care brands", "months": []},
    {"subject": "spring seedlings in biodegradable pots on a sunny windowsill", "buyer": "Gardening, eco brands, spring campaigns", "months": [3, 4]},
    {"subject": "rooftop solar panels under a clear blue sky", "buyer": "ESG reports, clean energy companies", "months": [3, 4]},
    {"subject": "kraft shipping boxes stacked beside a packing tape dispenser on a wooden table", "buyer": "E-commerce, logistics, small business", "months": [10, 11]},
    {"subject": "cozy reading nook with a knitted blanket and steaming tea cup", "buyer": "Lifestyle, hygge, home decor", "months": [10, 11, 12]},
    {"subject": "pastel easter eggs in a ceramic bowl on soft linen", "buyer": "Easter retail, greeting cards", "months": [3, 4]},
    {"subject": "neatly organized pantry shelves with glass jars of grains and pasta", "buyer": "Home organization, spring cleaning", "months": [3, 4]},
    {"subject": "personal budget planner with a calculator, coins and a pen on a white desk", "buyer": "Tax season, personal finance", "months": [2, 3, 4]},
    {"subject": "freshly baked sourdough loaf on a flour-dusted wooden board", "buyer": "Bakeries, recipe blogs", "months": []},
    {"subject": "abstract layered paper waves in soft gradient tones", "buyer": "Presentation & website backgrounds", "months": []},
    {"subject": "modern bright kitchen counter with a fruit bowl and marble backsplash", "buyer": "Real estate, interior brands", "months": []},
    {"subject": "back to school flatlay of notebooks, pencils and an apple on a wooden desk", "buyer": "Education, retail back-to-school", "months": [7, 8]},
    {"subject": "summer iced coffee on a sunlit cafe table with dappled shadows", "buyer": "Cafes, beverage summer promos", "months": [5, 6, 7]},
    {"subject": "home workout corner with a yoga mat, dumbbells and a water bottle", "buyer": "Fitness apps, sportswear", "months": [1, 6, 7]},
    {"subject": "Christmas gift boxes in kraft paper with evergreen sprigs on a wooden table", "buyer": "Holiday retail, greeting cards", "months": [11, 12]},
    {"subject": "St. Patrick's Day table with shamrock-shaped cookies and green napkins", "buyer": "Seasonal F&B and party promos", "months": [2, 3]},
]

SCENE_VARIANTS: List[Tuple[str, str]] = [
    ("ovl", "overhead flatlay composition, clean negative copy space on the left third"),
    ("45r", "45-degree editorial angle, clean negative copy space on the right third"),
    ("eyt", "eye-level view with the main subject in crisp focus and a gently softened background, clean negative copy space in the upper third"),
]

# Outdoor / aerial / landscape compositions (no flatlays, no window light)
OUTDOOR_SCENE_VARIANTS: List[Tuple[str, str]] = [
    ("aer", "high aerial drone view looking down at a gentle angle, clean open sky or uniform area in the upper third for copy space"),
    ("wid", "wide establishing view at eye level with a low horizon, generous clean sky copy space in the upper half"),
    ("top", "straight top-down drone view with strong graphic patterns, a calm uniform area on the right third for copy space"),
]

# Abstract / bokeh / backdrop compositions (no lens talk, no tabletop props)
ABSTRACT_SCENE_VARIANTS: List[Tuple[str, str]] = [
    ("abl", "main visual elements concentrated on the right, smooth empty area on the left half for copy space"),
    ("abc", "elements framing the edges, calm empty center for copy space"),
    ("abt", "elements along the bottom edge, smooth empty upper area for copy space"),
]

_OUTDOOR_PAT = re.compile(
    r"\b(?:aerial|drone|landscape|hills?|mountains?|plantations?|rice fields?|rice terraces?|forest(?!\s+green)|"
    r"farmland|orchard|vineyard|coastline|beach|ocean|lake|valley|desert|skyline|rooftop|wind turbines?|"
    r"solar (?:array|farm|panels?)|meadow|countryside|island(?!\s+counter)|waterfall|jungle|tea garden|horizon|balcony)\b",
    re.I,
)
_ABSTRACT_PAT = re.compile(r"\b(?:bokeh|abstract|gradient|light leaks?)\b", re.I)
_TABLETOP_PAT = re.compile(
    r"\b(?:table|tabletop|desk|counter|shelf|tray|board|bench|windowsill|podium|pedestal|flatlay|plate|bowl|kitchen)\b", re.I
)


def scene_recipe_for(subject: str) -> str:
    """Pick the scene recipe ('outdoor', 'abstract', 'tabletop') that fits the subject."""
    subj = subject or ""
    if _TABLETOP_PAT.search(subj):
        return "tabletop"
    if _OUTDOOR_PAT.search(subj):
        return "outdoor"
    if _ABSTRACT_PAT.search(subj):
        return "abstract"
    return "tabletop"


def scene_variants_for(subject: str) -> List[Tuple[str, str]]:
    recipe = scene_recipe_for(subject)
    if recipe == "outdoor":
        return OUTDOOR_SCENE_VARIANTS
    if recipe == "abstract":
        return ABSTRACT_SCENE_VARIANTS
    return SCENE_VARIANTS


def _rank_by_months(items: List[Dict], target_months: List[int], rotation_seed: int) -> List[Dict]:
    seasonal = [i for i in items if any(m in i["months"] for m in target_months)]
    evergreen = [i for i in items if not i["months"]]
    others = [i for i in items if i not in seasonal and i not in evergreen]

    def rotate(lst: List[Dict]) -> List[Dict]:
        if not lst:
            return lst
        k = rotation_seed % len(lst)
        return lst[k:] + lst[:k]

    return rotate(seasonal) + rotate(evergreen) + rotate(others)


def build_offline_isolated_prompt(subject: str, view: str) -> str:
    return (
        f"Commercial studio cutout photograph of a {subject}, {view}, "
        "isolated on a flat pure solid white background (#FFFFFF), uniform digital white canvas with zero gradient, zero gray tint, and zero vignette, "
        "solid opaque matte subject with rich medium-to-dark true-to-life color and authentic tactile surface texture, "
        "clearly defined matte outer contour that separates cleanly from #FFFFFF, no rim glare, "
        "directional soft studio key light from 45 degrees with subtle fill revealing natural surface grain and crisp three-dimensional form, "
        "correct exposure with no blown highlights and no crushed shadows, clean edge separation, no studio sweep floor, no backdrop falloff, "
        "captured on a 90mm macro lens at f/11 for crisp edge-to-edge optical focus across the entire object, honest unretouched commercial product photography, not oversharpened, "
        "centered and fully in frame, filling about 75-80% of the square frame with a clean 10% pure-white margin on all sides, "
        "no drop shadows, no cast shadows, no contact shadow, no floor reflection, clean noise-free photographic surfaces, "
        "no airbrushed smooth plastic, no CGI render look, no grain, no haze, no floating particles, no loose fragments, no props, no text, no logos, no watermarks"
    )


def build_offline_scene_prompt(subject: str, composition: str) -> str:
    recipe = scene_recipe_for(subject)
    if recipe == "outdoor":
        return (
            f"Commercial landscape photograph of {subject}, {composition}, "
            "natural outdoor daylight with soft even light, true-to-life natural colors, "
            "wide angle lens with sharp detail from foreground to horizon, straight level horizon, "
            "balanced uncluttered composition with clear commercial utility, "
            "no people, no vehicles, no text, no logos, no watermarks"
        )
    if recipe == "abstract":
        return (
            f"Commercial abstract background of {subject}, {composition}, "
            "smooth clean gradients, rich harmonious color palette, soft luminous light, "
            "no objects in the copy space, no people, no text, no logos, no watermarks"
        )
    return (
        f"Commercial editorial photograph of a {subject}, {composition}, "
        "soft natural window daylight, authentic tactile surface texture, realistic editorial color grading, "
        "shot on a 50mm prime lens at f/8 for crisp foreground-to-midground focus without heavy background blur, "
        "balanced uncluttered composition with clear commercial utility, "
        "no people, no text, no logos, no watermarks"
    )


def generate_offline_candidates(
    asset_type: str,
    target_months: List[int],
    rotation_seed: int,
) -> List[Dict]:
    """Yield ordered offline candidates (seasonal first) with stable variant_key for anti-repeat tracking."""
    if asset_type == "isolated":
        subjects, variants, builder = ISOLATED_SUBJECTS, ISOLATED_VARIANTS, build_offline_isolated_prompt
    else:
        subjects, variants, builder = SCENE_SUBJECTS, SCENE_VARIANTS, build_offline_scene_prompt

    ranked = _rank_by_months(subjects, target_months, rotation_seed)
    candidates: List[Dict] = []
    # Variant-major ordering: every subject appears once before any subject repeats with a new angle
    for v_idx in range(len(variants)):
        for item in ranked:
            item_variants = variants if asset_type == "isolated" else scene_variants_for(item["subject"])
            v_code, v_text = item_variants[(v_idx + rotation_seed) % len(item_variants)]
            slug = re.sub(r"[^a-z0-9]+", "_", item["subject"].lower()).strip("_")
            candidates.append({
                "asset_type": asset_type,
                "aspect_ratio": "1:1" if asset_type == "isolated" else "3:2",
                "subject": item["subject"],
                "theme": item["subject"].title()[:60],
                "buyer": item["buyer"],
                "folder_slug": slug[:24].rstrip("_"),
                "variant_key": f"{asset_type}:{slug}:{v_code}",
                "prompt": builder(item["subject"], v_text),
            })
    return candidates
