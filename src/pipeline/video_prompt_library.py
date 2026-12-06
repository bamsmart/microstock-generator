"""
Commercial-Grade Google Flow (Veo) Video Prompt Library for Adobe Stock (35% Royalty).

Covers the 6 highest-demand, lowest-rejection Generative AI video categories:
1. motion_bg      - Corporate 3D silk, frosted glass, liquid metal, cybersecurity nexus, bokeh
2. vfx_overlay    - Editor Screen/Add overlays on solid pure black (#000000): sparks, smoke, snow, petals
3. seasonal_video - H-60..H-120 seasonal events (Lunar New Year, Ramadan/Eid, Valentine, Spring, etc.)
4. podium_video   - Empty travertine/marble/oak product display podiums with moving leaf shadows & copy space
5. macro_aerial   - Expensive-to-film drone clouds/Nordic snow/misty forest & slow-mo macro droplets/chocolate/cells
6. vertical_broll - 9:16 Reels/TikTok/Shorts aesthetic backgrounds (cozy desk, rain window, steaming coffee)
"""

import re
from datetime import date
from typing import Dict, List, Optional

VIDEO_CATEGORIES: Dict[str, Dict[str, str]] = {
    "motion_bg": {
        "label": "Motion Backgrounds & Seamless Corporate Loops",
        "aspect_ratio": "16:9",
        "blend_mode": "Normal (Background)",
        "target_duration": "8s (Flow base -> 1080p/4K)",
    },
    "vfx_overlay": {
        "label": "VFX Overlays on Solid Pure Black (#000000)",
        "aspect_ratio": "16:9",
        "blend_mode": "Screen / Add",
        "target_duration": "8s (Flow base -> 1080p/4K)",
    },
    "seasonal_video": {
        "label": "Seasonal & Event H-60..H-120 Campaigns",
        "aspect_ratio": "16:9",
        "blend_mode": "Normal (Background / Hero)",
        "target_duration": "8s (Flow base -> 1080p/4K)",
    },
    "podium_video": {
        "label": "Empty Product Display Podiums & Copy Space",
        "aspect_ratio": "16:9",
        "blend_mode": "Normal (E-Commerce Stage)",
        "target_duration": "8s (Flow base -> 1080p/4K)",
    },
    "macro_aerial": {
        "label": "Macro Slow-Motion & Aerial Drone Views",
        "aspect_ratio": "16:9",
        "blend_mode": "Normal (B-Roll)",
        "target_duration": "8s (Flow base -> 1080p/4K)",
    },
    "vertical_broll": {
        "label": "Vertical 9:16 Social B-Roll (Reels/Shorts/TikTok)",
        "aspect_ratio": "9:16",
        "blend_mode": "Normal (Vertical B-Roll)",
        "target_duration": "8s (Flow base -> 1080x1920/2160x3840)",
    },
}

VIDEO_NEGATIVE_HINTS: Dict[str, str] = {
    "motion_bg": (
        "text, letters, numbers, digits, charts, UI labels, logos, watermark, abrupt cuts, shaky camera, whip pan, "
        "flickering artifacts, people faces, cluttered elements"
    ),
    "vfx_overlay": (
        "gray background, floor, horizon, wall, room, text, numbers, digits, logos, watermark, "
        "abrupt cuts, muddy edges, shaky camera, color banding"
    ),
    "seasonal_video": (
        "text, garbled letters, numbers, digits, labels, brand logos, watermark, distorted faces, extra fingers, "
        "abrupt cuts, shaky camera, melting objects"
    ),
    "podium_video": (
        "products, bottles, boxes, props on podium, text, numbers, digits, labels, logos, watermark, hands, "
        "abrupt cuts, shaky camera, cluttered composition"
    ),
    "macro_aerial": (
        "text, numbers, digits, labels, logos, watermark, shaky handheld camera, fast cuts, lens dirt, "
        "distorted geometry, flickering, people"
    ),
    "vertical_broll": (
        "text, numbers, digits, labels, charts, screens with UI, logos, watermark, recognizable faces, deformed hands, "
        "shaky camera, abrupt cuts, horizontal orientation"
    ),
}

# Video subjects that reliably cause Veo/Flow to render garbled numbers/text,
# erratic motion jumps, or deformed anatomy -> wasted 24-credit generations.
VIDEO_QA_RISK_PATTERNS: Dict[str, str] = {
    r"\b(?:financial\s+)?charts?\b|\bgraphs?\b|\bdashboards?\b|\btickers?\b|\bspreadsheets?\b|\binfographics?\b":
        "charts/graphs/dashboards (Veo renders garbled numbers that fail OCR & Adobe QC)",
    r"\b(?:computer|laptop|phone|tablet|monitor|analytics|trading|stock)\s+(?:screens?|displays?)\b|\bui\s+(?:overlay|interface|elements?)\b":
        "UI/device screens (Veo renders garbled interface text & digits)",
    r"\bcalendars?\b|\bclock\s+faces?\b|\bwatch\s+dials?\b|\bscoreboards?\b|\bcalculators?\b|\bkeyboards?\b":
        "clocks/calendars/keyboards (broken digits & misaligned grids)",
    r"\bsignage\b|\bstreet\s+signs?\b|\bneon\s+signs?\b|\bmenu\s+boards?\b|\bnewspapers?\b|\bbook\s+pages?\b|\binvoices?\b|\breceipts?\b|\bprice\s+tags?\b|\blabels?\b":
        "readable signs/documents/labels (garbled AI lettering)",
    r"\bwhip\s+pan\b|\bfast\s+cuts?\b|\bquick\s+cuts?\b|\bmontage\b|\bhandheld\s+shake\b|\bshaky\s+camera\b|\brapid\s+zoom\b|\bcrash\s+zoom\b":
        "erratic camera motion/cuts (triggers motion-jump & Adobe quality rejection)",
    r"\b(?:close[- ]?up\s+)?hands?\b|\bfingers?\b|\btyping\b|\bhandshake\b|\bcrowds?\b|\bhuman\s+faces?\b":
        "hands/faces/crowds (high risk of AI morphing & extra limbs in video)",
}


def assess_video_qa_risk(text: str) -> List[str]:
    """
    Detect high-QA-rejection triggers in a Google Flow (Veo) video prompt before
    spending 24 credits. Ignores explicit negations (e.g. 'no charts', 'no numbers').
    """
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    # Strip negated clauses so 'no text, no numbers, no charts' does not self-trigger
    low = re.sub(r"\b(?:no|without|zero|free\s+of)\s+[a-z0-9/\- ]{1,28}?(?=,|\.|;|$)", " ", low)
    return [reason for pat, reason in VIDEO_QA_RISK_PATTERNS.items() if re.search(pat, low)]

VIDEO_EVERGREEN_NICHES: List[str] = [
    "corporate silk and frosted glass motion backgrounds",
    "cybersecurity digital network particle backgrounds",
    "warm ambient bokeh and light leak overlays",
    "VFX gold sparks, smoke wisps, and embers on pure black",
    "VFX falling snow and floating petals on pure black",
    "minimalist travertine and wood product display podiums",
    "moving window sunlight and botanical gobo shadows",
    "aerial drone flights through clouds and snow peaks",
    "Nordic and Greenland glacial ice aerial landscapes",
    "slow-motion macro water droplets and liquid ripples",
    "commercial food slow-motion chocolate and coffee waves",
    "3D medical and biological cellular motion graphics",
    "vertical 9:16 cozy minimalist workspace B-roll",
    "vertical 9:16 rain droplets on night glass with bokeh",
    "clean fintech and SaaS presentation backdrop loops",
    "sustainable green energy wind and solar aerial views",
    "luxury champagne gold geometric abstract loops",
    "wellness spa water ripples and warm candle ambience",
]


def daily_video_niche_rotation(today: Optional[date] = None, n: int = 3) -> List[str]:
    """Deterministic daily rotation across high-demand video niches."""
    ref = today or date.today()
    start = (ref.toordinal() * n) % len(VIDEO_EVERGREEN_NICHES)
    return [VIDEO_EVERGREEN_NICHES[(start + i) % len(VIDEO_EVERGREEN_NICHES)] for i in range(n)]


# Curated commercial Flow/Veo prompt blueprints (months=[] means evergreen)
VIDEO_OFFLINE_LIBRARY: List[Dict] = [
    # 1. Motion Backgrounds & Seamless Loops (16:9)
    {
        "video_category": "motion_bg",
        "aspect_ratio": "16:9",
        "subject": "slow flowing navy blue satin silk waves",
        "theme": "Corporate Navy Silk Motion Background",
        "buyer": "Corporate keynotes, SaaS hero banners, finance presentations",
        "camera_motion": "Locked-off tripod, subtle ambient drift",
        "blend_mode": "Normal (Background)",
        "folder_slug": "corporate_silk_bg",
        "months": [],
        "core_prompt": (
            "Locked-off static camera shot of smooth navy blue and midnight indigo satin silk fabric "
            "undulating in slow continuous waves across the frame, soft directional studio key light "
            "highlighting subtle champagne gold sheen along the folds, calm uniform motion with wide "
            "clean negative copy space across the center for presentation typography"
        ),
    },
    {
        "video_category": "motion_bg",
        "aspect_ratio": "16:9",
        "subject": "frosted glass ribbons on emerald green backdrop",
        "theme": "Emerald Frosted Glassmorphism Loop",
        "buyer": "Fintech decks, ESG sustainability reports, agency title screens",
        "camera_motion": "Ultra-slow horizontal pan",
        "blend_mode": "Normal (Background)",
        "folder_slug": "frosted_glass_bg",
        "months": [],
        "core_prompt": (
            "Ultra-slow smooth horizontal pan across layered translucent frosted glass curved ribbons "
            "gliding gently over a deep emerald green and warm sage gradient studio backdrop, soft "
            "diffused rim lighting, clean minimalist depth with generous uncluttered copy space"
        ),
    },
    {
        "video_category": "motion_bg",
        "aspect_ratio": "16:9",
        "subject": "warm beige liquid metal waves",
        "theme": "Warm Beige & Champagne Gold Liquid Metal",
        "buyer": "Luxury cosmetics, skincare hero sections, fashion promo backgrounds",
        "camera_motion": "Locked-off tripod, slow surface ripple",
        "blend_mode": "Normal (Background)",
        "folder_slug": "liquid_metal_bg",
        "months": [],
        "core_prompt": (
            "Locked-off overhead medium shot of smooth brushed warm beige and champagne gold liquid "
            "metal ripples undulating gracefully in continuous slow motion, soft warm studio highlights, "
            "silky seamless surface with generous clean copy space"
        ),
    },
    {
        "video_category": "motion_bg",
        "aspect_ratio": "16:9",
        "subject": "glowing cyan digital network nodes",
        "theme": "Cybersecurity Data Nexus Motion Background",
        "buyer": "B2B tech, cybersecurity keynotes, cloud AI explainers",
        "camera_motion": "Slow smooth forward dolly",
        "blend_mode": "Normal (Background)",
        "folder_slug": "cyber_nexus_bg",
        "months": [],
        "core_prompt": (
            "Slow smooth forward dolly glide through an abstract geometric network of glowing cyan "
            "and cobalt blue data nodes connected by delicate light lines on a deep slate navy backdrop, "
            "calm steady particle flow with clean dark negative space in the left third for text"
        ),
    },
    {
        "video_category": "motion_bg",
        "aspect_ratio": "16:9",
        "subject": "warm golden ambient bokeh light circles",
        "theme": "Warm Amber Ambient Bokeh Background",
        "buyer": "Wedding films, holiday ads, lifestyle YouTube intros",
        "camera_motion": "Locked-off tripod, gentle out-of-focus drift",
        "blend_mode": "Normal / Soft Light",
        "folder_slug": "warm_bokeh_bg",
        "months": [],
        "core_prompt": (
            "Locked-off static shot of soft warm champagne gold and amber circular bokeh lights "
            "drifting slowly across a deep warm espresso background, gentle organic light leak shimmer, "
            "smooth uninterrupted motion with clear center space for titles"
        ),
    },
    # 2. VFX Overlays on Solid Pure Black (#000000)
    {
        "video_category": "vfx_overlay",
        "aspect_ratio": "16:9",
        "subject": "slow motion golden sparks rising on black",
        "theme": "Golden Sparks & Embers VFX Overlay",
        "buyer": "Video editors, Premiere Pro / CapCut Screen & Add overlays, event promos",
        "camera_motion": "Locked-off static tripod",
        "blend_mode": "Screen / Add",
        "folder_slug": "vfx_gold_sparks",
        "months": [],
        "core_prompt": (
            "Locked-off static shot of luminous warm golden sparks and tiny glowing embers drifting "
            "slowly upward in smooth slow motion, isolated on a solid pure black background (#000000) "
            "with zero floor, zero horizon, high contrast bright particles ready for Screen blend overlay"
        ),
    },
    {
        "video_category": "vfx_overlay",
        "aspect_ratio": "16:9",
        "subject": "delicate white smoke wisps rising on black",
        "theme": "Minimalist Wispy Smoke VFX Overlay",
        "buyer": "Commercial product reveals, title sequences, film editors",
        "camera_motion": "Locked-off static tripod",
        "blend_mode": "Screen / Add",
        "folder_slug": "vfx_white_smoke",
        "months": [],
        "core_prompt": (
            "Locked-off static studio shot of silky translucent white smoke ribbons curling slowly "
            "upward in gentle laminar flow, isolated on a solid pure pitch-black background (#000000) "
            "with crisp dark margins on all sides for clean Screen blending mode"
        ),
    },
    {
        "video_category": "vfx_overlay",
        "aspect_ratio": "16:9",
        "subject": "soft snow particles falling slowly on black",
        "theme": "Winter Falling Snow VFX Overlay",
        "buyer": "Holiday commercials, winter YouTube edits, seasonal motion designers",
        "camera_motion": "Locked-off static tripod",
        "blend_mode": "Screen / Add",
        "folder_slug": "vfx_falling_snow",
        "months": [10, 11, 12, 1],
        "core_prompt": (
            "Locked-off static shot of soft natural white snowflakes drifting gently downward at varied "
            "depths in calm slow motion, isolated on a solid pure black background (#000000) with zero "
            "ground or scenery, clean high-contrast particles for Screen overlay"
        ),
    },
    {
        "video_category": "vfx_overlay",
        "aspect_ratio": "16:9",
        "subject": "magical golden dust motes floating on black",
        "theme": "Magical Golden Dust Particles VFX Overlay",
        "buyer": "Beauty ads, fantasy promos, wedding titles, festive intros",
        "camera_motion": "Locked-off static tripod",
        "blend_mode": "Screen / Add",
        "folder_slug": "vfx_gold_dust",
        "months": [],
        "core_prompt": (
            "Locked-off static shot of fine shimmering champagne gold dust motes floating gracefully "
            "across the frame in calm slow motion, isolated on a solid pure black background (#000000), "
            "high contrast luminous particles with clean empty borders for Screen/Add blend"
        ),
    },
    {
        "video_category": "vfx_overlay",
        "aspect_ratio": "16:9",
        "subject": "slow motion warm fire flames on black",
        "theme": "Slow-Motion Fire Flames VFX Overlay",
        "buyer": "Action trailers, restaurant grill promos, sports intros",
        "camera_motion": "Locked-off static tripod",
        "blend_mode": "Screen / Add",
        "folder_slug": "vfx_fire_flames",
        "months": [],
        "core_prompt": (
            "Locked-off static medium shot of clean warm amber and orange fire flames licking upward "
            "in crisp slow motion at the lower third, isolated on a solid pure black background (#000000) "
            "with generous pitch-black headroom for Screen blend compositing"
        ),
    },
    # 3. Seasonal & Event H-60..H-120 Window
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "swaying red paper lanterns in warm night breeze",
        "theme": "Lunar New Year Red Lanterns & Gold Bokeh",
        "buyer": "Lunar New Year retail promos, greeting videos, cultural banners",
        "camera_motion": "Ultra-slow steady dolly forward",
        "blend_mode": "Normal (Hero / Background)",
        "folder_slug": "lunar_lanterns_vid",
        "months": [1, 2],
        "core_prompt": (
            "Ultra-slow steady camera glide facing traditional crimson red silk paper lanterns with "
            "warm internal candle glow swaying gently in a calm night breeze along the upper frame, "
            "soft golden bokeh lights in the dark background with wide clean negative copy space in the center"
        ),
    },
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "slow rotating 3D gold coins on crimson silk",
        "theme": "Lunar New Year Prosperity Gold Coins Loop",
        "buyer": "Holiday sales, fintech festive promos, e-commerce greetings",
        "camera_motion": "Locked-off tripod, slow orbital rotation",
        "blend_mode": "Normal (Background)",
        "folder_slug": "lunar_coins_vid",
        "months": [1, 2],
        "core_prompt": (
            "Locked-off macro shot of polished matte gold traditional round coins rotating slowly in "
            "mid-air over an out-of-focus deep crimson red silk background with soft warm rim lighting "
            "and ample clean copy space on the right half for promotional text"
        ),
    },
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "Moroccan fanoos brass lantern with flickering candlelight",
        "theme": "Ramadan & Eid Fanoos Lantern Warm Ambience",
        "buyer": "Ramadan & Eid greeting campaigns, hospitality, regional e-commerce",
        "camera_motion": "Ultra-slow smooth push-in",
        "blend_mode": "Normal (Hero / Background)",
        "folder_slug": "ramadan_lantern_vid",
        "months": [2, 3, 4],
        "core_prompt": (
            "Ultra-slow smooth push-in shot of an ornate brushed brass Moroccan fanoos lantern glowing "
            "with gentle flickering warm candlelight on a stone surface in a dimly lit warm room, "
            "delicate geometric light shadows and clean dark copy space on the left side"
        ),
    },
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "minimalist mosque silhouette at golden dawn",
        "theme": "Eid Twilight Mosque Silhouette & Drifting Clouds",
        "buyer": "Ramadan/Eid broadcast bumpers, greeting cards, cultural documentaries",
        "camera_motion": "Locked-off wide shot, slow drifting clouds",
        "blend_mode": "Normal (Background)",
        "folder_slug": "eid_mosque_dawn_vid",
        "months": [2, 3, 4],
        "core_prompt": (
            "Locked-off wide landscape shot of a clean minimalist mosque dome and minaret silhouette "
            "against a calm golden amber and soft indigo dawn sky with slow drifting clouds and wide "
            "open negative sky space in the upper frame for greeting typography"
        ),
    },
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "slow motion pastel rose petals drifting in morning light",
        "theme": "Valentine & Spring Rose Petals Slow Motion",
        "buyer": "Florists, skincare spring launches, wedding & Valentine promos",
        "camera_motion": "Slow smooth horizontal pan",
        "blend_mode": "Normal (Background)",
        "folder_slug": "spring_petals_vid",
        "months": [1, 2, 3, 4, 5],
        "core_prompt": (
            "Slow smooth horizontal pan through soft blush pink and ivory rose petals floating gently "
            "downward in warm golden morning sunlight against a creamy out-of-focus pastel background, "
            "delicate botanical atmosphere with generous clean center copy space"
        ),
    },
    {
        "video_category": "seasonal_video",
        "aspect_ratio": "16:9",
        "subject": "warm holiday candle and pine wreath golden bokeh",
        "theme": "Christmas Warm Wreath & Bokeh Backdrop",
        "buyer": "Winter holiday ads, greeting cards, retail sales bumpers",
        "camera_motion": "Ultra-slow forward dolly",
        "blend_mode": "Normal (Background)",
        "folder_slug": "christmas_bokeh_vid",
        "months": [10, 11, 12],
        "core_prompt": (
            "Ultra-slow forward dolly past fresh pine evergreen branches and warm gold ornaments on the "
            "left edge opening into glowing warm Christmas tree bokeh across a clean dark amber background "
            "with ample right-side copy space"
        ),
    },
    # 4. Product Display Podiums & Copy Space
    {
        "video_category": "podium_video",
        "aspect_ratio": "16:9",
        "subject": "empty travertine stone podium with moving leaf shadows",
        "theme": "Travertine Stone Podium & Sunlit Leaf Shadows",
        "buyer": "Skincare brands, cosmetic ads, e-commerce product compositing",
        "camera_motion": "Locked-off tripod, moving gobo sunlight",
        "blend_mode": "Normal (Product Stage)",
        "folder_slug": "travertine_podium_v",
        "months": [],
        "core_prompt": (
            "Locked-off static studio shot of a completely empty round warm beige travertine stone "
            "display podium resting on a matte sand plaster surface against a neutral wall, gentle "
            "morning sunlight and soft palm leaf shadows swaying slowly across the backdrop, empty "
            "uncluttered podium top and clean center copy space"
        ),
    },
    {
        "video_category": "podium_video",
        "aspect_ratio": "16:9",
        "subject": "empty natural oak wood table with swaying shadow",
        "theme": "Warm Oak Table Sunlight & Leaf Shadow Stage",
        "buyer": "Coffee brands, wellness packaging, organic food promos",
        "camera_motion": "Locked-off tripod, gentle breeze shadow",
        "blend_mode": "Normal (Product Stage)",
        "folder_slug": "oak_table_podium_v",
        "months": [],
        "core_prompt": (
            "Locked-off static eye-level shot of a completely empty natural light oak wood tabletop "
            "in front of a warm off-white limewash wall, soft golden hour window sunlight casting "
            "slowly swaying botanical olive leaf shadows across the surface, clean empty center"
        ),
    },
    {
        "video_category": "podium_video",
        "aspect_ratio": "16:9",
        "subject": "empty white marble pedestal with soft studio light",
        "theme": "Minimalist White Marble Pedestal Copy Space",
        "buyer": "Luxury fragrance, jewelry ads, tech product launch backdrops",
        "camera_motion": "Ultra-slow subtle orbital pan",
        "blend_mode": "Normal (Product Stage)",
        "folder_slug": "marble_podium_v",
        "months": [],
        "core_prompt": (
            "Ultra-slow subtle pan around an empty cylindrical cream marble pedestal with soft gray "
            "veining set against a clean soft warm gray architectural backdrop, gentle moving window "
            "light beam, completely bare pedestal surface ready for product compositing"
        ),
    },
    # 5. Macro Slow-Motion & Aerial Drone Views (Expensive to Film)
    {
        "video_category": "macro_aerial",
        "aspect_ratio": "16:9",
        "subject": "smooth aerial drone flight through white clouds",
        "theme": "Aerial Flight Above White Cumulus Clouds",
        "buyer": "Aviation, corporate vision films, travel, mindfulness apps",
        "camera_motion": "Steady forward aerial glide",
        "blend_mode": "Normal (B-Roll)",
        "folder_slug": "aerial_clouds_vid",
        "months": [],
        "core_prompt": (
            "Steady smooth forward aerial drone glide flying gently through fluffy sunlit white "
            "cumulus clouds above a soft pastel blue horizon, serene continuous motion, natural "
            "daylight and clean open sky space"
        ),
    },
    {
        "video_category": "macro_aerial",
        "aspect_ratio": "16:9",
        "subject": "aerial drone view over snowy Nordic mountain ridges",
        "theme": "Nordic Glacial Snow Peaks Aerial Landscape",
        "buyer": "Climate documentaries, outdoor apparel, winter luxury travel",
        "camera_motion": "Steady slow aerial forward flyover",
        "blend_mode": "Normal (B-Roll)",
        "folder_slug": "nordic_snow_aerial",
        "months": [11, 12, 1, 2],
        "core_prompt": (
            "Steady slow aerial drone flyover gliding smoothly above pristine snow-covered Nordic "
            "mountain ridges and glacial valleys under crisp pale blue morning sky, soft golden sun "
            "rim light on the snow peaks, tranquil uninterrupted motion"
        ),
    },
    {
        "video_category": "macro_aerial",
        "aspect_ratio": "16:9",
        "subject": "high-speed macro water droplet creating calm ripples",
        "theme": "Macro Slow-Motion Water Droplet & Ripples",
        "buyer": "Skincare hydration ads, beverage commercials, wellness intros",
        "camera_motion": "Locked-off macro tripod",
        "blend_mode": "Normal (Macro B-Roll)",
        "folder_slug": "macro_water_drop",
        "months": [],
        "core_prompt": (
            "Locked-off 100mm macro slow-motion shot of a single crystal-clear water droplet falling "
            "onto a calm pale aqua water surface, forming crisp concentric ripples with soft clean "
            "studio reflections and generous negative space"
        ),
    },
    {
        "video_category": "macro_aerial",
        "aspect_ratio": "16:9",
        "subject": "slow motion velvety dark chocolate wave swirl",
        "theme": "Macro Melted Dark Chocolate Commercial Wave",
        "buyer": "Food commercials, bakery promos, confectionery ads",
        "camera_motion": "Ultra-slow macro pan",
        "blend_mode": "Normal (Macro B-Roll)",
        "folder_slug": "macro_chocolate_v",
        "months": [],
        "core_prompt": (
            "Ultra-slow macro pan over rich glossy melted dark chocolate flowing in thick velvety "
            "ribbons in smooth slow motion, warm softbox studio highlights emphasizing creamy liquid "
            "texture with clean edge-to-edge focus"
        ),
    },
    {
        "video_category": "macro_aerial",
        "aspect_ratio": "16:9",
        "subject": "translucent blue biological cells floating gently",
        "theme": "3D Medical Biological Cells Macro Loop",
        "buyer": "Pharma explainers, biotech startups, medical conference backdrops",
        "camera_motion": "Slow smooth drift forward",
        "blend_mode": "Normal (Medical Visual)",
        "folder_slug": "bio_cells_macro_v",
        "months": [],
        "core_prompt": (
            "Slow smooth macro drift past translucent cobalt blue and soft teal spherical biological "
            "cells floating gently in a clean fluid medium, shallow studio depth of field, serene "
            "clinical lighting with clean space on the left for scientific overlays"
        ),
    },
    # 6. Vertical 9:16 Social B-Roll (Reels / TikTok / Shorts)
    {
        "video_category": "vertical_broll",
        "aspect_ratio": "9:16",
        "subject": "cozy minimalist oak desk with morning sunlight shadow",
        "theme": "Vertical 9:16 Cozy Morning Workspace B-Roll",
        "buyer": "Productivity creators, Reels/Shorts quote backgrounds, SaaS mobile ads",
        "camera_motion": "Locked-off vertical tripod",
        "blend_mode": "Normal (Vertical 9:16)",
        "folder_slug": "vert_cozy_desk",
        "months": [],
        "core_prompt": (
            "Vertical 9:16 locked-off shot of a tidy minimalist oak desk corner with a matte ceramic "
            "mug and closed linen notebook bathed in warm morning sunlight, soft leaf shadows swaying "
            "slowly across the clean upper wall copy space for vertical Reels text"
        ),
    },
    {
        "video_category": "vertical_broll",
        "aspect_ratio": "9:16",
        "subject": "raindrops sliding down night window with warm bokeh",
        "theme": "Vertical 9:16 Rainy Night Window Ambience",
        "buyer": "Lo-fi/ambient channels, wellness apps, storytelling Reels/TikTok",
        "camera_motion": "Locked-off close-up vertical shot",
        "blend_mode": "Normal (Vertical 9:16)",
        "folder_slug": "vert_rain_window",
        "months": [],
        "core_prompt": (
            "Vertical 9:16 locked-off close-up of clear raindrops glistening and trickling slowly down "
            "a dark glass windowpane at night, soft warm golden and amber city street bokeh glowing "
            "out of focus behind the glass with clean upper framing"
        ),
    },
    {
        "video_category": "vertical_broll",
        "aspect_ratio": "9:16",
        "subject": "gentle steam rising from ceramic coffee cup on wood",
        "theme": "Vertical 9:16 Steaming Morning Coffee B-Roll",
        "buyer": "Cafes, morning routine Reels, lifestyle mobile campaigns",
        "camera_motion": "Ultra-slow vertical tilt up",
        "blend_mode": "Normal (Vertical 9:16)",
        "folder_slug": "vert_coffee_steam",
        "months": [],
        "core_prompt": (
            "Vertical 9:16 ultra-slow subtle camera rise facing a matte stoneware mug of hot black "
            "coffee on a sunlit wooden table, delicate wisps of steam curling gently upward through "
            "warm morning window light with clean negative wall space above for mobile text"
        ),
    },
]


def generate_offline_video_candidates(
    video_category: str = "all",
    target_months: Optional[List[int]] = None,
    rotation_seed: int = 0,
) -> List[Dict[str, str]]:
    """
    Generate ordered, seasonal-prioritized commercial video prompt candidates for Google Flow (Veo).
    Each candidate carries a stable variant_key for 120-day anti-repeat history.
    """
    cat_filter = (video_category or "all").strip().lower()
    if cat_filter not in VIDEO_CATEGORIES:
        cat_filter = "all"

    months_set = set(target_months or [])
    pool = [
        item for item in VIDEO_OFFLINE_LIBRARY
        if cat_filter == "all" or item["video_category"] == cat_filter
    ]
    if not pool:
        pool = list(VIDEO_OFFLINE_LIBRARY)

    seasonal_hits = [x for x in pool if x["months"] and months_set.intersection(x["months"])]
    evergreen_hits = [x for x in pool if not x["months"]]
    other_hits = [x for x in pool if x not in seasonal_hits and x not in evergreen_hits]

    # Deterministic daily rotation inside evergreen pool
    if evergreen_hits and rotation_seed:
        shift = rotation_seed % len(evergreen_hits)
        evergreen_hits = evergreen_hits[shift:] + evergreen_hits[:shift]

    ordered = seasonal_hits + evergreen_hits + other_hits
    results: List[Dict[str, str]] = []
    for item in ordered:
        vcat = item["video_category"]
        meta = VIDEO_CATEGORIES[vcat]
        results.append({
            "asset_type": "video",
            "video_category": vcat,
            "category_label": meta["label"],
            "aspect_ratio": item["aspect_ratio"],
            "blend_mode": item.get("blend_mode", meta["blend_mode"]),
            "recommended_duration": meta["target_duration"],
            "camera_motion": item["camera_motion"],
            "subject": item["subject"],
            "theme": item["theme"],
            "buyer": item["buyer"],
            "folder_slug": item["folder_slug"],
            "variant_key": f"vid_{vcat}_{item['folder_slug']}",
            "prompt": item["core_prompt"],
        })
    return results
