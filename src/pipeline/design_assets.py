"""
Design-Resource Asset Formats for Adobe Stock (v3.4).

Adds five commercial "designer raw material" formats on top of scene / isolated / video:

    overlay      Screen-blend JPG overlays on pure black (#000000): snow, glitter, bokeh, sparks, dust.
    texture      Seamless/tileable full-frame JPG surface textures: grain, paper, fabric, snow, stone.
    banner_bg    Wide JPG web-banner backgrounds with a large empty copy-space zone.
    decor_png    Transparent PNG decorative compositions (corner borders, garlands, clusters) that
                 may contain several touching elements, unlike the single-object `isolated` recipe.
    vector_icon  Simple flat / line / doodle icons on #FFFFFF, processed as transparent PNG
                 (optionally traced to EPS/SVG in Illustrator before upload).

These are the cheap-to-make, high-utility assets that sell steadily on Adobe Stock (see the
Christmas overlay / border / icon examples). Every event in the global catalog gets one seed per
format via `EVENT_DESIGN_SEEDS`, and custom niches fall back to `generic_design_seeds()`.

Step 2 routing: overlay + texture prompts are saved into `<folder_slug>_fx/raw/` so the processing
pipeline forces JPG output and relaxes grain/blur hard-rejects that would wrongly kill textures.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

DESIGN_FORMAT_ORDER: List[str] = ["overlay", "texture", "banner_bg", "decor_png", "vector_icon"]

# Folder suffix for formats whose QC must be relaxed (grain / bokeh are intentional) and forced to JPG.
FX_FOLDER_SUFFIX = "_fx"
FX_FORMATS = {"overlay", "texture"}

DESIGN_FORMATS: Dict[str, Dict[str, Any]] = {
    "overlay": {
        "label": "Screen-Blend Overlay (.jpg on #000000)",
        "short": "ovl",
        "ext": ".jpg",
        "aspect_ratio": "16:9",
        "tool": "Gemini (or Google Flow Image)",
        "processing": "scene",
        "negative_prompt": (
            "gray background, gradient background, vignette, lens flare streaks, objects, landscape, "
            "people, text, letters, logo, watermark, jpeg artifacts, banding"
        ),
        "keywords": [
            "overlay", "screen blend", "black background", "photo overlay", "effect", "particles",
            "design element", "backdrop", "layer", "compositing",
        ],
        "usage": "Designers place this over a photo with Screen blend mode; the black becomes transparent.",
    },
    "texture": {
        "label": "Seamless Texture (.jpg, tileable)",
        "short": "tex",
        "ext": ".jpg",
        "aspect_ratio": "1:1",
        "tool": "Gemini (or Google Flow Image)",
        "processing": "scene",
        "negative_prompt": (
            "visible seams, focal point, vignette, uneven lighting, objects, perspective, horizon, "
            "people, text, letters, logo, watermark, jpeg artifacts"
        ),
        "keywords": [
            "texture", "seamless", "tileable", "pattern", "background", "surface", "backdrop",
            "material", "abstract", "wallpaper",
        ],
        "usage": "Used as a background, fill, or texture overlay in Photoshop/Canva.",
    },
    "banner_bg": {
        "label": "Wide Banner Background (.jpg, copy space)",
        "short": "ban",
        "ext": ".jpg",
        "aspect_ratio": "16:9",
        "tool": "Gemini",
        "processing": "scene",
        "negative_prompt": (
            "cluttered copy space, objects in the empty area, people, text, letters, logo, watermark, "
            "jpeg artifacts, harsh vignette"
        ),
        "keywords": [
            "banner", "background", "copy space", "web banner", "header", "backdrop", "template",
            "advertising", "promotion", "wide",
        ],
        "usage": "Website headers, promo banners, and social ads; the empty area holds the text.",
    },
    "decor_png": {
        "label": "Decorative Composition (.png transparent)",
        "short": "dec",
        "ext": ".png",
        "aspect_ratio": "3:2",
        "tool": "Google Flow (Image)",
        "processing": "isolated",
        "negative_prompt": (
            "shadow, cast shadow, drop shadow, gradient background, gray background, vignette, halo, "
            "floating separated pieces, glitter, snow dust, confetti, blur, depth of field, cropped, "
            "cut off, text, letters, logo, watermark"
        ),
        "keywords": [
            "isolated", "transparent background", "png", "decoration", "design element", "border",
            "frame", "cut out", "ornament", "arrangement",
        ],
        "usage": "Greeting card borders, poster decoration, invitation frames; drop in directly with no background removal.",
    },
    "vector_icon": {
        "label": "Simple Icon / Doodle (.png transparent, trace-ready)",
        "short": "ico",
        "ext": ".png",
        "aspect_ratio": "1:1",
        "tool": "Google Flow (Image)",
        "processing": "isolated",
        "negative_prompt": (
            "gradient, shading, 3d render, photo, texture, noise, drop shadow, background scene, "
            "multiple icons, text, letters, logo, watermark"
        ),
        "keywords": [
            "icon", "symbol", "flat design", "illustration", "simple", "sign", "graphic", "isolated",
            "clip art", "design element",
        ],
        "usage": "Icon for apps, web, presentations, stickers. Trace in Illustrator (Image Trace) to sell as an EPS/SVG vector.",
    },
}

VECTOR_STYLES: List[Tuple[str, str]] = [
    (
        "flat",
        "simple flat vector style illustration of {subject}, solid flat colors from a limited palette of "
        "2 to 4 colors, bold clean geometric shapes with smooth edges, no gradients, no shading, no texture",
    ),
    (
        "line",
        "minimal line icon of {subject}, uniform medium stroke weight with rounded line caps, single solid "
        "dark color stroke, no fill, no gradients, no shading, clean geometric construction",
    ),
    (
        "doodle",
        "hand-drawn doodle style vector illustration of {subject}, bold confident marker-like strokes in one "
        "solid saturated color, slightly imperfect organic lines, no gradients, no paper texture",
    ),
]

_DECOR_WIDE_PAT = re.compile(r"\b(?:corner|border|garland|frame|swag|divider|header|edge)\b", re.I)


def build_design_prompt(fmt: str, subject: str, style_index: int = 0) -> str:
    """Build a commercial-grade generation prompt for one design format."""
    subject = (subject or "").strip().rstrip(".")
    if fmt == "overlay":
        return (
            f"{subject}, evenly distributed across the entire frame with natural variation in size and spacing, "
            "isolated on a pure solid black background (#000000), deep uniform black with zero gradient and zero vignette, "
            "no other objects, designed as a Screen blend mode photo overlay, "
            "no text, no logos, no watermarks, wide 16:9 horizontal"
        )
    if fmt == "texture":
        return (
            f"Seamless tileable {subject}, uniform density from edge to edge with no focal point, "
            "flat even lighting with zero vignette, no visible repeating seams, straight-on full-frame surface view, "
            "no objects, no text, no logos, no watermarks, square 1:1"
        )
    if fmt == "banner_bg":
        return (
            f"Wide web banner background, {subject}, smooth uncluttered composition, "
            "the copy space area completely empty and calm for headline text, rich commercial color, "
            "no objects inside the copy space, no text, no logos, no watermarks, wide 16:9 horizontal"
        )
    if fmt == "decor_png":
        ratio = "wide 3:2 horizontal" if _DECOR_WIDE_PAT.search(subject) else "square 1:1"
        return (
            f"Decorative arrangement of {subject}, all elements overlapping into one connected cluster with no separated floating pieces, "
            "isolated on a flat pure solid white background (#FFFFFF), uniform digital white canvas with zero gradient and zero vignette, "
            "true-to-life colored elements with clearly defined edges that separate cleanly from the white, "
            "soft even diffused lighting with gentle natural shading and correct exposure, natural sharp focus throughout, "
            "realistic unretouched material detail, no plastic CGI render look, "
            "no drop shadows, no cast shadows, no glitter, no snow dust, no text, no logos, no watermarks, "
            f"{ratio}"
        )
    if fmt == "vector_icon":
        _, tpl = VECTOR_STYLES[style_index % len(VECTOR_STYLES)]
        body = tpl.format(subject=subject)
        return (
            f"{body}, single icon centered with generous margin on a plain pure white background (#FFFFFF), "
            "no drop shadow, no background scene, no text, no logos, no watermarks, square 1:1"
        )
    raise ValueError(f"Unknown design format '{fmt}'")


def design_aspect_ratio(fmt: str, subject: str = "") -> str:
    if fmt == "decor_png":
        return "3:2" if _DECOR_WIDE_PAT.search(subject or "") else "1:1"
    return str(DESIGN_FORMATS[fmt]["aspect_ratio"])


def design_folder_slug(fmt: str, event_slug: str) -> str:
    return f"{event_slug}{FX_FOLDER_SUFFIX}" if fmt in FX_FORMATS else event_slug


def is_fx_folder(folder_name: str) -> bool:
    return (folder_name or "").lower().endswith(FX_FOLDER_SUFFIX)


def validate_design_prompt(fmt: str, prompt: str, subject: str = "") -> List[str]:
    """Format-specific guardrails (banned terms / people / edge risks are checked by the caller)."""
    low = (prompt or "").lower()
    issues: List[str] = []
    if fmt == "overlay" and "#000000" not in low and "black background" not in low:
        issues.append("overlay missing pure black (#000000) background")
    if fmt == "texture" and "seamless" not in low and "tileable" not in low:
        issues.append("texture missing seamless/tileable specification")
    if fmt == "banner_bg" and "copy space" not in low and "empty" not in low:
        issues.append("banner missing copy space")
    if fmt in ("decor_png", "vector_icon") and "#ffffff" not in low and "white background" not in low:
        issues.append(f"{fmt} missing pure white background (#FFFFFF)")
    return issues


def ensure_design_guardrails(fmt: str, prompt: str) -> str:
    """Append missing mandatory format clauses to an LLM-written design prompt."""
    p = (prompt or "").strip().rstrip(".")
    low = p.lower()
    adds: List[str] = []
    if fmt == "overlay" and "#000000" not in low:
        adds.append("isolated on a pure solid black background (#000000) for Screen blend mode, zero gradient")
    if fmt == "texture" and "seamless" not in low:
        adds.append("seamless tileable, uniform from edge to edge, no focal point")
    if fmt == "banner_bg" and "copy space" not in low:
        adds.append("large empty copy space area for headline text")
    if fmt in ("decor_png", "vector_icon") and "#ffffff" not in low:
        adds.append("isolated on a flat pure solid white background (#FFFFFF), zero gradient, no drop shadows")
    for guard in ("no text", "no logo", "no watermark"):
        if guard not in low:
            adds.append(guard if guard == "no text" else guard + "s")
    return ", ".join([p] + adds) if adds else p


# ---------------------------------------------------------------------------
# Per-event seeds: one subject per format (lists rotate when several are given)
# ---------------------------------------------------------------------------
EVENT_DESIGN_SEEDS: Dict[str, Dict[str, List[str]]] = {
    "q1_corporate_finance": {
        "overlay": ["soft glowing cyan and blue data light particles and thin light streaks"],
        "texture": ["fine navy blue linen book cloth texture"],
        "banner_bg": ["deep navy to teal smooth gradient with subtle rising abstract chart lines on the right, empty left half"],
        "decor_png": ["cluster of stacked gold coins, a small green potted plant and a navy notebook"],
        "vector_icon": ["a rising bar chart with an upward arrow", "a calendar page with a check mark"],
    },
    "dry_january_wellness": {
        "overlay": ["soft rising sparkling water bubbles"],
        "texture": ["fine light gray natural stone texture"],
        "banner_bg": ["soft sage green and mint gradient with fresh lime slices along the right edge, empty left two thirds"],
        "decor_png": ["corner border of fresh mint sprigs, lime wedges and cucumber slices"],
        "vector_icon": ["a water glass with a lemon slice", "a leaf inside a circle"],
    },
    "winter_alpine_sports": {
        "overlay": ["heavy falling snowflakes of mixed sizes in a blizzard"],
        "texture": ["fresh packed snow surface texture with fine ski grooming lines"],
        "banner_bg": ["crisp blue winter sky over soft snowy mountain silhouettes at the bottom edge, empty upper two thirds"],
        "decor_png": ["corner border of snowy fir branches with red rowan berries"],
        "vector_icon": ["a snowflake", "a mountain peak with snow cap"],
    },
    "data_privacy_cyber": {
        "overlay": ["glowing green binary-like dot matrix particles and light streaks"],
        "texture": ["dark carbon fiber weave texture"],
        "banner_bg": ["dark midnight blue background with a subtle glowing hexagon grid fading in from the right, empty left half"],
        "decor_png": ["cluster of a navy shield, a gold padlock and a silver key"],
        "vector_icon": ["a shield with a padlock", "a fingerprint"],
    },
    "lunar_new_year": {
        "overlay": ["glowing golden sparks and warm firework embers"],
        "texture": ["deep red paper texture with subtle fibers"],
        "banner_bg": ["rich crimson red background with soft golden bokeh and paper lantern silhouettes along the top right, empty center left"],
        "decor_png": ["corner border of red paper lanterns, plum blossom branches and gold coins"],
        "vector_icon": ["a red paper lantern", "a plum blossom flower"],
    },
    "valentines_romance": {
        "overlay": ["softly glowing pink and red heart-shaped bokeh lights"],
        "texture": ["blush pink crumpled tissue paper texture"],
        "banner_bg": ["soft blush pink background with scattered deep red rose petals along the right edge, empty left two thirds"],
        "decor_png": ["corner border of deep red roses, eucalyptus leaves and small red heart ornaments"],
        "vector_icon": ["a hand-drawn heart", "two overlapping hearts"],
    },
    "ramadan_kareem": {
        "overlay": ["glowing warm golden light dust and tiny stars"],
        "texture": ["dark emerald velvet fabric texture"],
        "banner_bg": ["deep navy night sky background with a golden crescent moon and hanging lantern silhouettes on the right, empty left half"],
        "decor_png": ["garland of brass Moroccan lanterns hanging at different heights with a gold crescent moon"],
        "vector_icon": ["a crescent moon with a star", "an ornate lantern"],
    },
    "world_cancer_care": {
        "overlay": ["soft floating light blue and violet bokeh orbs"],
        "texture": ["smooth matte lavender paper texture"],
        "banner_bg": ["calm soft lavender and light blue gradient with gentle abstract waves on the right, empty left half"],
        "decor_png": ["cluster of a stethoscope, a blue pill bottle and a green apple"],
        "vector_icon": ["a heart with a pulse line", "a medical cross"],
    },
    "holi_colors": {
        "overlay": ["vivid bursts of colored powder clouds in magenta, yellow and cyan"],
        "texture": ["vibrant multicolor powder paint splatter texture"],
        "banner_bg": ["bright gradient background with colorful powder clouds exploding from the right edge, empty left half"],
        "decor_png": ["cluster of brass bowls filled with bright magenta, yellow, green and blue color powder"],
        "vector_icon": ["a colorful paint splash", "a water balloon"],
    },
    "international_womens_day": {
        "overlay": ["soft drifting purple and gold light particles"],
        "texture": ["violet watercolor paper texture"],
        "banner_bg": ["rich purple to magenta gradient with yellow mimosa flower sprigs along the right edge, empty left two thirds"],
        "decor_png": ["corner border of yellow mimosa flowers and purple tulips"],
        "vector_icon": ["the female symbol inside a circle", "a purple tulip"],
    },
    "eid_mubarak": {
        "overlay": ["glowing golden stars and gentle light sparkles"],
        "texture": ["deep teal geometric arabesque pattern tile texture"],
        "banner_bg": ["emerald green background with an ornate golden geometric arch on the right, empty left half"],
        "decor_png": ["cluster of brass lanterns, a bowl of dates and a gold crescent ornament"],
        "vector_icon": ["a mosque dome silhouette with crescent", "a bowl of dates"],
    },
    "spring_cherry_blossom": {
        "overlay": ["pink cherry blossom petals floating and drifting"],
        "texture": ["soft pink watercolor paper texture"],
        "banner_bg": ["soft sky blue background with pink cherry blossom branches entering from the top right corner, empty lower left"],
        "decor_png": ["corner border of deep pink cherry blossom branches with dark brown twigs"],
        "vector_icon": ["a five-petal cherry blossom flower", "a blooming branch"],
    },
    "world_health_day": {
        "overlay": ["soft glowing teal and white medical light particles"],
        "texture": ["clean light teal terrazzo texture"],
        "banner_bg": ["fresh teal to white gradient with a soft abstract heartbeat line on the right, empty left half"],
        "decor_png": ["cluster of a stethoscope, a red apple and a blue medical clipboard"],
        "vector_icon": ["a heart with a medical cross", "a stethoscope"],
    },
    "earth_day_esg": {
        "overlay": ["drifting green leaves and soft sunlight particles"],
        "texture": ["recycled kraft cardboard paper texture"],
        "banner_bg": ["fresh green gradient with lush tropical leaves along the right edge, empty left two thirds"],
        "decor_png": ["corner border of green monstera, fern and eucalyptus leaves"],
        "vector_icon": ["a planet earth with a leaf", "a recycling symbol"],
    },
    "easter_spring_brunch": {
        "overlay": ["falling small spring flower petals in yellow and lilac"],
        "texture": ["natural woven straw basket texture"],
        "banner_bg": ["soft spring green background with colorful painted eggs and tulips along the bottom edge, empty upper area"],
        "decor_png": ["cluster of painted easter eggs in cobalt, emerald and orange nested in green moss with yellow tulips"],
        "vector_icon": ["a decorated easter egg", "a bunny silhouette"],
    },
    "tax_personal_finance": {
        "overlay": ["falling gold coins in motion"],
        "texture": ["green banknote guilloche style line pattern texture"],
        "banner_bg": ["dark forest green background with stacked gold coins on the right edge, empty left two thirds"],
        "decor_png": ["cluster of a calculator, stacked gold coins and a green piggy bank"],
        "vector_icon": ["a piggy bank with a coin", "a tax document with a percent sign"],
    },
    "songkran_water_festival": {
        "overlay": ["splashing water drops and spray sparkling in sunlight"],
        "texture": ["turquoise pool water surface ripple texture"],
        "banner_bg": ["bright turquoise background with tropical frangipani flowers along the right edge, empty left half"],
        "decor_png": ["corner border of pink frangipani flowers and green palm leaves"],
        "vector_icon": ["a water splash", "a frangipani flower"],
    },
    "mothers_day_botanicals": {
        "overlay": ["softly falling pink rose petals"],
        "texture": ["soft pink linen fabric texture"],
        "banner_bg": ["dusty rose background with a lush peony bouquet entering from the right edge, empty left two thirds"],
        "decor_png": ["corner border of pink peonies, garden roses and green eucalyptus"],
        "vector_icon": ["a tulip bouquet", "a heart with a flower"],
    },
    "mental_health_awareness": {
        "overlay": ["soft drifting green bokeh light orbs"],
        "texture": ["calm sage green handmade paper texture"],
        "banner_bg": ["calm sage green to soft blue gradient with gentle abstract hills at the bottom, empty upper area"],
        "decor_png": ["cluster of green houseplants in terracotta pots with a stack of books"],
        "vector_icon": ["a head silhouette with a sprouting plant", "a lotus flower"],
    },
    "summer_travel_prep": {
        "overlay": ["warm sun flare light leaks and golden glow"],
        "texture": ["fine golden beach sand texture"],
        "banner_bg": ["bright turquoise sea and sky gradient with a palm leaf shadow on the right, empty left half"],
        "decor_png": ["cluster of a straw sun hat, sunglasses, a passport case and seashells"],
        "vector_icon": ["an airplane", "a suitcase"],
    },
    "pride_diversity_inclusion": {
        "overlay": ["rainbow colored bokeh light orbs"],
        "texture": ["rainbow striped painted canvas texture"],
        "banner_bg": ["smooth rainbow gradient background flowing diagonally from the right, empty left center"],
        "decor_png": ["garland of rainbow colored paper fans and pennant flags"],
        "vector_icon": ["a rainbow heart", "interlocking circles in rainbow colors"],
    },
    "world_environment_day": {
        "overlay": ["drifting golden pollen and sunlight dust particles"],
        "texture": ["green moss surface texture"],
        "banner_bg": ["fresh green forest canopy seen from below on the right edge with soft sky, empty left half"],
        "decor_png": ["corner border of fern fronds, oak leaves and acorns"],
        "vector_icon": ["a sprout growing from soil", "a tree inside a circle"],
    },
    "fathers_day_heritage": {
        "overlay": ["warm amber dust particles in a light beam"],
        "texture": ["cognac brown full grain leather texture"],
        "banner_bg": ["dark navy background with a cognac leather wallet, a wristwatch and a tie on the right edge, empty left two thirds"],
        "decor_png": ["cluster of a navy necktie, a leather wallet and a brass wristwatch"],
        "vector_icon": ["a necktie", "a mustache"],
    },
    "summer_solstice_drinks": {
        "overlay": ["sparkling soda bubbles rising"],
        "texture": ["crushed ice texture close up"],
        "banner_bg": ["bright orange and yellow gradient with citrus slices along the right edge, empty left half"],
        "decor_png": ["cluster of orange, lemon and lime slices with mint leaves"],
        "vector_icon": ["an iced drink with a straw", "a sun"],
    },
    "international_yoga_day": {
        "overlay": ["soft golden sunrise light rays and haze"],
        "texture": ["natural cork yoga mat texture"],
        "banner_bg": ["soft peach sunrise gradient with gentle mountain silhouettes at the bottom, empty upper area"],
        "decor_png": ["cluster of a rolled terracotta yoga mat, a wooden block and a green plant"],
        "vector_icon": ["a lotus flower", "a balanced stack of three smooth stones"],
    },
    "midyear_ecommerce_sale": {
        "overlay": ["colorful falling confetti pieces"],
        "texture": ["bright orange corrugated cardboard texture"],
        "banner_bg": ["vibrant orange to pink gradient with 3D shopping bags and gift boxes on the right, empty left half"],
        "decor_png": ["cluster of colorful paper shopping bags, gift boxes and a shopping cart"],
        "vector_icon": ["a shopping bag", "a discount tag with a percent sign"],
    },
    "summer_fitness_hydration": {
        "overlay": ["fresh water splash droplets in motion"],
        "texture": ["rubber gym floor texture with fine speckles"],
        "banner_bg": ["energetic electric blue gradient with a water splash on the right, empty left two thirds"],
        "decor_png": ["cluster of dumbbells, a water bottle and a jump rope in bright colors"],
        "vector_icon": ["a dumbbell", "a water bottle"],
    },
    "outdoor_camping_vanlife": {
        "overlay": ["glowing campfire embers and sparks rising"],
        "texture": ["rough pine tree bark texture"],
        "banner_bg": ["dusk sky gradient over dark pine forest silhouettes at the bottom, empty upper two thirds"],
        "decor_png": ["cluster of a green tent, a lantern, pine cones and a camping mug"],
        "vector_icon": ["a tent under stars", "a campfire"],
    },
    "back_to_school_edtech": {
        "overlay": ["chalk dust particles floating"],
        "texture": ["dark green chalkboard texture with faint smudges"],
        "banner_bg": ["blue background with school supplies pencils, ruler and notebooks along the bottom edge, empty upper area"],
        "decor_png": ["cluster of colored pencils, a red apple, a ruler and stacked books"],
        "vector_icon": ["a graduation cap", "an open book"],
    },
    "late_summer_harvest": {
        "overlay": ["floating wheat chaff and golden dust in sunlight"],
        "texture": ["rustic weathered wood plank texture"],
        "banner_bg": ["warm golden wheat field at the bottom edge under a soft sky, empty upper area"],
        "decor_png": ["cluster of fresh vegetables tomatoes, carrots, peppers and leafy greens in a wooden crate"],
        "vector_icon": ["a wheat ear", "a basket of vegetables"],
    },
    "creator_workspace_economy": {
        "overlay": ["soft purple and blue neon light leaks"],
        "texture": ["dark felt desk mat texture"],
        "banner_bg": ["purple to blue neon gradient with a glowing ring light shape on the right, empty left half"],
        "decor_png": ["cluster of a microphone, headphones and a camera in matte black and orange"],
        "vector_icon": ["a play button", "a microphone"],
    },
    "mid_autumn_mooncake": {
        "overlay": ["warm glowing orange lantern bokeh"],
        "texture": ["golden brown mooncake pastry surface texture"],
        "banner_bg": ["deep blue night sky with a large glowing full moon and paper lanterns on the right, empty left half"],
        "decor_png": ["cluster of red and orange paper lanterns with mooncakes and osmanthus flowers"],
        "vector_icon": ["a mooncake", "a rabbit beside a full moon"],
    },
    "autumn_hygge_interiors": {
        "overlay": ["falling orange and red autumn leaves"],
        "texture": ["chunky knit wool sweater texture in mustard"],
        "banner_bg": ["warm burnt orange background with maple leaves along the right edge, empty left two thirds"],
        "decor_png": ["corner border of orange maple leaves, acorns and small pumpkins"],
        "vector_icon": ["a maple leaf", "a coffee cup with steam lines"],
    },
    "enterprise_cloud_ai": {
        "overlay": ["glowing blue network nodes and connecting light lines"],
        "texture": ["dark brushed aluminum metal texture"],
        "banner_bg": ["deep blue technology gradient with an abstract glowing neural network on the right, empty left half"],
        "decor_png": ["cluster of a navy server rack, a cloud shaped cushion and a laptop"],
        "vector_icon": ["a cloud with an upload arrow", "a chip processor"],
    },
    "diwali_festival_lights": {
        "overlay": ["glowing golden sparkles and warm diya flame bokeh"],
        "texture": ["rich magenta silk fabric texture"],
        "banner_bg": ["deep purple background with glowing clay diya lamps and marigold flowers along the bottom edge, empty upper area"],
        "decor_png": ["garland of orange marigold flowers with brass bells"],
        "vector_icon": ["a diya oil lamp", "a rangoli mandala"],
    },
    "halloween_editorial": {
        "overlay": ["drifting gray fog wisps"],
        "texture": ["cracked dark stone texture"],
        "banner_bg": ["dark purple night background with a full moon and bare tree branches on the right, empty left half"],
        "decor_png": ["cluster of orange pumpkins, a jack o lantern and autumn leaves"],
        "vector_icon": ["a jack o lantern", "a bat", "a ghost"],
    },
    "world_mental_health_oct": {
        "overlay": ["soft green bokeh light particles"],
        "texture": ["calm blue watercolor wash texture"],
        "banner_bg": ["soft green ribbon colored gradient with gentle clouds on the right, empty left half"],
        "decor_png": ["cluster of a green ribbon, a potted plant and a journal"],
        "vector_icon": ["an awareness ribbon", "a brain with a heart"],
    },
    "black_friday_cyber_monday": {
        "overlay": ["falling gold and black confetti"],
        "texture": ["black marble texture with gold veins"],
        "banner_bg": ["dark black background with gold geometric shapes and a soft spotlight on the right, empty left half"],
        "decor_png": ["cluster of black gift boxes with gold ribbons and black shopping bags"],
        "vector_icon": ["a price tag", "a shopping cart"],
    },
    "thanksgiving_harvest": {
        "overlay": ["falling golden autumn leaves"],
        "texture": ["rustic burlap fabric texture"],
        "banner_bg": ["warm brown wooden background with pumpkins, corn and autumn leaves along the right edge, empty left two thirds"],
        "decor_png": ["corner border of autumn leaves, wheat ears, small pumpkins and corn cobs"],
        "vector_icon": ["a pumpkin", "a pie"],
    },
    "singles_day_logistics": {
        "overlay": ["red and gold streaking light trails"],
        "texture": ["brown corrugated cardboard texture"],
        "banner_bg": ["bold red gradient with stacked cardboard shipping boxes on the right, empty left half"],
        "decor_png": ["cluster of brown cardboard boxes, packing tape and red gift bags"],
        "vector_icon": ["a delivery truck", "a parcel box"],
    },
    "christmas_holiday_botanicals": {
        "overlay": [
            "soft white snowflakes and fine snow particles falling",
            "sparkling gold glitter dust and tiny glowing specks",
        ],
        "texture": ["fine monochrome film grain noise on neutral gray", "fresh soft snow surface texture"],
        "banner_bg": [
            "deep crimson red background with soft golden bokeh and white snowflakes along the top and right edges, empty left half",
            "flat illustrated winter village panorama with snowy houses and pine trees along the bottom edge, pale sky empty above",
        ],
        "decor_png": [
            "fresh green fir branches, red holly berries and two brown pinecones",
            "corner border of fir branches, a red poinsettia, red stars and holly berries",
        ],
        "vector_icon": ["a red christmas ball ornament with a bow", "a christmas tree", "a gift box with a bow"],
    },
    "new_years_eve_celebration": {
        "overlay": ["golden firework sparks bursting", "falling gold and silver confetti"],
        "texture": ["champagne gold sequin fabric texture"],
        "banner_bg": ["midnight navy background with golden fireworks bursting on the right, empty left half"],
        "decor_png": ["cluster of gold balloons, gold stars and a champagne colored party hat"],
        "vector_icon": ["a firework burst", "a party popper"],
    },
    "winter_solstice_cabin": {
        "overlay": ["gentle falling snow with soft bokeh"],
        "texture": ["red and green plaid wool flannel texture"],
        "banner_bg": ["deep blue winter night sky with snowy pine silhouettes along the bottom edge, empty upper two thirds"],
        "decor_png": ["corner border of snowy pine branches, red berries and cinnamon sticks"],
        "vector_icon": ["a mug of hot cocoa", "a knitted mitten"],
    },
    "tropical_agriculture_sea": {
        "overlay": ["drifting golden rice chaff and dust in warm sunlight"],
        "texture": ["dried palm leaf woven mat texture"],
        "banner_bg": ["lush green terraced rice field curving along the bottom edge under a soft morning sky, empty upper half"],
        "decor_png": ["cluster of red chili peppers, cinnamon sticks, star anise, nutmeg and cloves"],
        "vector_icon": ["a rice plant", "a coconut tree"],
    },
}


def generic_design_seeds(theme: str) -> Dict[str, List[str]]:
    """Fallback seeds for custom niches not present in EVENT_DESIGN_SEEDS (several per format so days differ)."""
    t = (theme or "seasonal").strip()
    return {
        "overlay": [
            f"tiny drifting dust motes and fine light specks in colors inspired by {t}",
            f"gentle falling flat paper confetti shapes in colors inspired by {t}",
            f"thin soft light leak streaks and faint lens light rays in colors inspired by {t}",
            f"small rising warm ember sparks in colors inspired by {t}",
        ],
        "texture": [
            f"fine natural paper texture in colors inspired by {t}",
            f"woven linen fabric texture in colors inspired by {t}",
            f"hand-made matte plaster wall texture in colors inspired by {t}",
            f"crumpled kraft wrapping paper texture in colors inspired by {t}",
        ],
        "banner_bg": [
            f"solid color background themed for {t} with a few simple decorative objects along the right edge, empty left half",
            f"flat lay of objects themed for {t} tucked into the bottom-left corner on a matte colored paper surface, empty upper right",
            f"rich textured backdrop themed for {t} with a decorative border along the top edge only, empty lower two thirds",
            f"minimal two-tone split background themed for {t} with one simple accent object on the left third, empty right two thirds",
        ],
        "decor_png": [
            f"corner border of colorful decorative elements themed for {t}",
            f"horizontal garland of simple decorative elements themed for {t}",
            f"round wreath cluster of decorative elements themed for {t}",
        ],
        "vector_icon": [
            f"a simple symbol representing {t}",
            f"a simple object icon associated with {t}",
            f"a simple badge shape with a motif representing {t}",
        ],
    }


def design_seeds_for_event(event: Dict[str, Any]) -> Dict[str, List[str]]:
    seeds = event.get("design_seeds") or EVENT_DESIGN_SEEDS.get(str(event.get("event_id", "")))
    if not seeds:
        seeds = generic_design_seeds(str(event.get("name", event.get("event_id", ""))))
    return seeds


def design_formats_for_count(count: int, rotation_seed: int = 0) -> List[str]:
    """
    Return `count` formats for one event. `banner_bg` always leads (the Flow banner sheet must
    contain banners); the remaining slots rotate daily through the other formats via `rotation_seed`,
    so the same pair (e.g. overlay + texture) no longer comes back every day.
    """
    if count <= 0:
        return []
    others = [f for f in DESIGN_FORMAT_ORDER if f != "banner_bg"]
    start = rotation_seed % len(others)
    rotated = others[start:] + others[:start]
    order = ["banner_bg"] + rotated
    return [order[i % len(order)] for i in range(count)]
