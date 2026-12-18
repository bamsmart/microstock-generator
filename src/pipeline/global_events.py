"""
Daily Global Event Rotation Engine & 40+ Commercial Event Catalog.

Solves daily prompt repetition by:
1. Maintaining 40+ distinct Global Commercial, Cultural, Awareness & Seasonal Events across months 1-12
2. Tracking recently generated events in `event_history.json` (default 45-day cooldown)
3. Rotating Google Trends RSS queries across global regions (US, GB, DE, JP, AU, SG, CA, FR, ID, IN)
4. Providing structured 3 Scene + 3 Edge-Safe Isolated + 3 Google Flow Video blueprints per event
"""

import json
import random
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

GLOBAL_TREND_REGIONS: List[str] = ["US", "GB", "DE", "JP", "AU", "SG", "CA", "FR", "ID", "IN"]

# Chinese Zodiac cycle (2024=Dragon, 2025=Snake, 2026=Horse, 2027=Goat, ...)
_ZODIAC_BY_MOD12 = {
    0: "Monkey",
    1: "Rooster",
    2: "Dog",
    3: "Pig",
    4: "Rat",
    5: "Ox",
    6: "Tiger",
    7: "Rabbit",
    8: "Dragon",
    9: "Snake",
    10: "Horse",
    11: "Goat",
}


def lunar_zodiac_for_year(year: int) -> str:
    """Return the English Lunar New Year Zodiac animal for a given calendar year (e.g. 2027 -> Goat)."""
    return _ZODIAC_BY_MOD12[year % 12]


def resolve_event_year(month: int, ref_today: Optional[date] = None) -> int:
    """Return the year of the next upcoming occurrence of `month` relative to `ref_today`."""
    ref = ref_today or date.today()
    if month < ref.month:
        return ref.year + 1
    return ref.year


# Lunar / lunisolar holidays move every year: a fixed catalog month drifts by up to a month.
# (month, day) of the main day; years not listed fall back to the catalog month (day 15).
MOVING_EVENT_DATES: Dict[str, Dict[int, Tuple[int, int]]] = {
    "lunar_new_year": {2027: (2, 6), 2028: (1, 26), 2029: (2, 13)},
    "ramadan_kareem": {2027: (2, 8), 2028: (1, 28), 2029: (1, 16)},
    "eid_mubarak": {2027: (3, 10), 2028: (2, 27), 2029: (2, 14)},
    "holi_colors": {2027: (3, 22), 2028: (3, 11), 2029: (3, 1)},
    "easter_spring_brunch": {2027: (3, 28), 2028: (4, 16), 2029: (4, 1)},
    "mid_autumn_mooncake": {2027: (9, 15), 2028: (10, 3), 2029: (9, 22)},
    "diwali_festival_lights": {2027: (10, 29), 2028: (10, 17), 2029: (11, 5)},
}


def event_date_for_year(spec: Dict[str, Any], year: int) -> Optional[date]:
    """Main day of a catalog event in `year` (moving holidays from MOVING_EVENT_DATES)."""
    month = int(spec.get("month", 0) or 0)
    if spec.get("evergreen") or month == 0:
        return None
    md = MOVING_EVENT_DATES.get(str(spec.get("event_id", "")), {}).get(year)
    if md:
        return date(year, md[0], md[1])
    return date(year, month, int(spec.get("day", 15) or 15))


def next_event_date(spec: Dict[str, Any], ref_today: Optional[date] = None) -> Optional[date]:
    """Next occurrence (on or after ref_today) of a catalog event; None for evergreen events."""
    ref = ref_today or date.today()
    for yr in (ref.year, ref.year + 1, ref.year + 2):
        d = event_date_for_year(spec, yr)
        if d is None:
            return None
        if d >= ref:
            return d
    return None


def find_event_for_folder(folder_name: str) -> Optional[Dict[str, Any]]:
    """Catalog event whose folder_slug matches a batch folder name (also '<slug>_fx' design folders)."""
    name = (folder_name or "").strip().lower()
    if name.endswith("_fx"):
        name = name[:-3]
    best = None
    for spec in GLOBAL_EVENTS_CATALOG:
        slug = str(spec.get("folder_slug", "")).lower()
        if slug and (name == slug or name.startswith(slug + "_") or name.startswith(slug)):
            if best is None or len(slug) > len(str(best.get("folder_slug", ""))):
                best = spec
    return best


def daily_trend_regions(today: Optional[date] = None, n: int = 2) -> List[str]:
    """
    Pick `n` distinct Google Trends regions for the given day. US (the target market) is always
    included first; the other slots rotate daily through the rest of GLOBAL_TREND_REGIONS.
    """
    ref = today or date.today()
    count = max(1, min(n, len(GLOBAL_TREND_REGIONS)))
    others = [r for r in GLOBAL_TREND_REGIONS if r != "US"]
    out = ["US"]
    start = ref.toordinal() % len(others)
    for i in range(count - 1):
        out.append(others[(start + i) % len(others)])
    return out


def _vid(
    video_category: str,
    aspect_ratio: str,
    camera_motion: str,
    blend_mode: str,
    subject: str,
    core_prompt: str,
) -> Dict[str, str]:
    return {
        "video_category": video_category,
        "aspect_ratio": aspect_ratio,
        "camera_motion": camera_motion,
        "blend_mode": blend_mode,
        "subject": subject,
        "core_prompt": core_prompt,
    }


GLOBAL_EVENTS_CATALOG: List[Dict[str, Any]] = [
    # --- MONTH 1 ---
    {
        "event_id": "q1_corporate_finance",
        "name_tpl": "Q1 Corporate Finance & Fresh Start {year}",
        "month": 1,
        "region": "Global",
        "category": "Business",
        "buyer": "SaaS, fintech, consulting keynote decks, annual planning",
        "folder_slug": "q1_finance",
        "scene_seeds": [
            "minimalist oak desk with a linen quarterly planner, brass pen and ceramic espresso cup",
            "architectural concrete conference table with closed matte folders and soft morning window light",
            "travertine office podium displaying neat stacked brass coins and a sleek closed tablet",
        ],
        "isolated_seeds": [
            "3D matte clay upward bar chart icon in navy blue and gold",
            "hardcover linen annual planner notebook with a brushed brass bookmark clip",
            "3D clay piggy bank in forest green with a polished gold coin",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Locked-off tripod, slow wave drift", "Normal (Background)",
                 "navy blue and gold corporate silk waves",
                 "Locked-off static shot of smooth navy blue satin silk undulating slowly with subtle champagne gold edge highlights and generous clean center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod, moving sunlight", "Normal (Product Stage)",
                 "empty oak desk corner with morning sunlight",
                 "Locked-off static studio shot of an empty natural light oak desk surface against a warm plaster wall with soft morning sunlight shifting gently across clean copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical minimalist morning planner desk",
                 "Vertical 9:16 locked-off shot of a tidy oak desk corner with a matte ceramic coffee cup and closed linen notebook under warm morning window shadows with clean upper copy space"),
        ],
    },
    {
        "event_id": "dry_january_wellness",
        "name_tpl": "Dry January & Holistic Wellness {year}",
        "month": 1,
        "region": "North America / Europe",
        "category": "Lifestyle",
        "buyer": "Wellness apps, supplements, yoga studios, clean nutrition brands",
        "folder_slug": "jan_wellness",
        "scene_seeds": [
            "sunlit spa counter with rolled organic cotton towels, bamboo tray and ceramic matcha bowl",
            "morning kitchen island with fresh citrus halves, ceramic pitcher and green botanical sprigs",
            "calm minimalist studio floor with rolled cork yoga mat and warm oak blocks in soft daylight",
        ],
        "isolated_seeds": [
            "matte sage green ceramic matcha whisking bowl",
            "stainless steel insulated wellness bottle in matte terracotta",
            "fresh sliced pink grapefruit half with vibrant opaque pulp",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Locked-off 100mm macro slow-mo", "Normal (Macro B-Roll)",
                 "slow motion water ripple in pale aqua",
                 "Locked-off 100mm macro slow-motion shot of calm pale aqua water forming gentle concentric ripples under soft spa studio light with clean negative space"),
            _vid("podium_video", "16:9", "Locked-off tripod, swaying leaf shadow", "Normal (Product Stage)",
                 "empty travertine spa podium with eucalyptus shadow",
                 "Locked-off static shot of an empty round beige travertine stone podium against a warm cream wall with gentle eucalyptus leaf shadows swaying across the clean surface"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical sunlit wellness corner with linen and ceramic",
                 "Vertical 9:16 locked-off shot of rolled cream linen towels beside a matte ceramic vase on warm wood bathed in calm morning sunlight with clean upper copy space"),
        ],
    },
    {
        "event_id": "winter_alpine_sports",
        "name_tpl": "Winter Alpine & Snow Adventure {year}",
        "month": 1,
        "region": "Global / Nordic / Alps",
        "category": "Sports",
        "buyer": "Outdoor apparel, ski resorts, winter travel campaigns",
        "folder_slug": "winter_alpine",
        "scene_seeds": [
            "pristine snow-covered alpine mountain ridge under crisp pale blue dawn light with clean sky space",
            "warm timber chalet bench with folded wool beanie, matte ski goggles and insulated thermos",
            "winding snow-lined pine forest trail illuminated by soft golden morning sunlight",
        ],
        "isolated_seeds": [
            "matte navy blue ski helmet with dark tinted visor",
            "pair of bright red knitted winter mittens with folded cuffs",
            "brushed steel insulated outdoor thermos flask with matte black cap",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial flyover over snowy Nordic mountain peaks",
                 "Steady slow aerial drone flyover gliding smoothly above pristine snow-covered Nordic mountain ridges under crisp pale blue morning sky with tranquil continuous motion"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "soft snow particles falling slowly on pure black",
                 "Locked-off static shot of soft natural white snowflakes drifting gently downward in slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical drone rise", "Normal (Vertical 9:16)",
                 "vertical snow-dusted pine forest canopy",
                 "Vertical 9:16 ultra-slow aerial rise above frosted evergreen pine treetops blanketed in fresh white snow under soft golden morning light"),
        ],
    },
    {
        "event_id": "data_privacy_cyber",
        "name_tpl": "Data Privacy Day & Cybersecurity {year}",
        "month": 1,
        "region": "Global",
        "category": "Technology",
        "buyer": "B2B SaaS, enterprise security, cloud infrastructure keynotes",
        "folder_slug": "data_privacy",
        "scene_seeds": [
            "minimalist dark slate desk with a sleek closed aluminum laptop and metallic security key fob",
            "clean architectural server corridor with soft cool cyan accent lighting and center copy space",
            "modern dark glass studio pedestal lit by subtle cobalt blue rim light for tech hero banners",
        ],
        "isolated_seeds": [
            "3D matte clay security shield icon in deep navy with a gold check mark",
            "3D matte clay padlock icon in slate gray with brushed brass shackle",
            "3D clay microchip cube icon in cobalt blue and matte silver",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "glowing cyan cybersecurity data nexus",
                 "Slow smooth forward dolly glide through an abstract geometric network of glowing cyan and cobalt blue data nodes on a deep navy backdrop with clean left copy space"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "frosted dark slate glassmorphism tech waves",
                 "Ultra-slow smooth horizontal pan across layered translucent dark slate and cobalt frosted panels gliding gently with subtle cyan rim light and clean copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static shot", "Screen / Add",
                 "floating cyan digital dust particles on pure black",
                 "Locked-off static shot of crisp luminous cyan micro data particles drifting gently upward in slow motion, isolated on a solid pure black background (#000000) for Screen blend"),
        ],
    },

    # --- MONTH 2 ---
    {
        "event_id": "lunar_new_year",
        "name_tpl": "Lunar Chinese New Year {year} (Year of the {zodiac})",
        "month": 2,
        "region": "Asia & Global",
        "category": "Culture and Religion",
        "buyer": "Retail promos, greeting cards, e-commerce banners, F&B campaigns",
        "folder_slug": "lunar_new_year",
        "scene_seeds": [
            "festive crimson lacquer table with plain red envelopes, fresh mandarins and gold ingots in warm light",
            "minimalist Lunar New Year tea setting with red ceramic teapot, gold tray and soft lantern glow",
            "crimson silk and brushed gold paper-cut festive backdrop with generous clean center copy space",
        ],
        "isolated_seeds": [
            "round crimson red silk paper lantern with smooth gold end caps",
            "polished solid gold traditional round coin with a square center hole",
            "matte vermilion red ceramic tea caddy jar with a fitted gold lid",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow steady dolly forward", "Normal (Hero / Background)",
                 "swaying crimson red lanterns in warm night breeze",
                 "Ultra-slow steady camera glide facing traditional crimson red paper lanterns with warm internal glow swaying gently along the upper frame, soft golden bokeh behind clean center copy space"),
            _vid("seasonal_video", "16:9", "Locked-off tripod, slow rotation", "Normal (Background)",
                 "slow rotating 3D gold coins over crimson silk",
                 "Locked-off macro shot of polished matte gold traditional round coins rotating slowly over an out-of-focus deep crimson silk backdrop with ample clean right-side copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "luminous golden sparks rising on pure black",
                 "Locked-off static shot of warm festive golden sparks and glowing embers drifting slowly upward in slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
        ],
    },
    {
        "event_id": "valentines_romance",
        "name_tpl": "Valentine's Day Minimalist Romance {year}",
        "month": 2,
        "region": "Global",
        "category": "Lifestyle",
        "buyer": "Florists, luxury gifts, beauty brands, restaurant promos",
        "folder_slug": "valentine_2027",
        "scene_seeds": [
            "pastel blush linen table with fresh pink garden roses, ceramic plate and morning shadow play",
            "minimalist stone breakfast tray with heart-shaped artisanal pastry, berries and espresso cup",
            "warm cream travertine podium framed by fresh crimson rose petals and soft sunlit copy space",
        ],
        "isolated_seeds": [
            "matte crimson heart-shaped rigid gift box with a fitted satin bow",
            "single velvety deep red rose bloom with clean green stem leaves",
            "artisan ruby-pink ceramic coffee mug with smooth rounded handle",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Slow smooth horizontal pan", "Normal (Background)",
                 "slow motion blush pink rose petals drifting",
                 "Slow smooth horizontal pan through soft blush pink and ivory rose petals floating gently downward in warm morning sunlight with generous clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static shot", "Screen / Add",
                 "warm rose-gold ambient bokeh dust on pure black",
                 "Locked-off static shot of soft warm rose-gold circular dust motes drifting gently in slow motion, isolated on a solid pure black background (#000000) for Screen blend"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical sunlit blush rose vase on cream stone",
                 "Vertical 9:16 locked-off shot of a matte cream ceramic vase holding three blush roses on travertine stone with gentle swaying morning sunlight shadows and clean upper copy space"),
        ],
    },
    {
        "event_id": "ramadan_kareem",
        "name_tpl": "Ramadan Kareem & Geometric Lanterns {year}",
        "month": 2,
        "region": "MENA / Southeast Asia / Global",
        "category": "Culture and Religion",
        "buyer": "Regional e-commerce, hospitality iftar promos, greeting campaigns",
        "folder_slug": "ramadan_kareem",
        "scene_seeds": [
            "warm travertine iftar table with an ornate brushed brass fanoos lantern and ceramic bowl of dates",
            "minimalist dark emerald plaster arch alcove lit by warm golden lantern shadow patterns and copy space",
            "calm twilight desert terrace with brass tea service, woven rug and soft warm amber lantern glow",
        ],
        "isolated_seeds": [
            "ornate brushed brass Moroccan fanoos lantern with solid matte panels",
            "polished solid gold crescent moon sculptural ornament on a flat base",
            "matte terracotta ceramic bowl neatly filled with natural dark brown medjool dates",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow smooth push-in", "Normal (Hero / Background)",
                 "Moroccan brass fanoos lantern warm ambient glow",
                 "Ultra-slow smooth push-in shot of an ornate brushed brass Moroccan fanoos lantern glowing softly on a warm stone surface in a dimly lit room with clean dark copy space on the left"),
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle shimmer", "Normal (Background)",
                 "warm emerald and gold ambient bokeh backdrop",
                 "Locked-off static shot of soft warm gold circular bokeh lights drifting gently over a deep emerald green velvet backdrop with ample clean center copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical warm brass lantern and dates table",
                 "Vertical 9:16 locked-off shot of a brushed brass lantern beside a matte ceramic bowl of dates on warm travertine stone with soft golden shadows and clean upper copy space"),
        ],
    },
    {
        "event_id": "world_cancer_care",
        "name_tpl": "World Cancer Day & Preventive Healthcare {year}",
        "month": 2,
        "region": "Global",
        "category": "Science",
        "buyer": "Hospitals, biotech, wellness insurance, NGO awareness campaigns",
        "folder_slug": "preventive_care",
        "scene_seeds": [
            "bright calm clinic consultation desk with stethoscope, ceramic mug and folded linen",
            "clean modern laboratory counter with stainless steel tray, closed medical chart and daylight",
            "soft pastel blue studio surface with minimalist wooden wellness blocks and wide copy space",
        ],
        "isolated_seeds": [
            "3D matte clay lavender awareness ribbon icon with smooth rounded edges",
            "matte navy and brushed steel acoustic stethoscope folded neatly",
            "3D matte clay medical first-aid kit box in deep navy with coral cross",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Slow smooth macro drift", "Normal (Medical Visual)",
                 "3D translucent blue biological cells floating",
                 "Slow smooth macro drift past calm cobalt blue and soft teal spherical biological forms floating gently in a clean fluid studio space with clean left-side copy space"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "calm pale blue frosted glass medical waves",
                 "Ultra-slow horizontal pan across smooth pale sky-blue and white frosted curved layers in soft clinical lighting with wide uncluttered copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty pale stone healthcare podium in bright daylight",
                 "Locked-off static shot of an empty smooth pale gray stone display pedestal against a clean off-white wall with gentle morning window daylight"),
        ],
    },

    # --- MONTH 3 ---
    {
        "event_id": "holi_colors",
        "name_tpl": "Holi Festival of Colors {year}",
        "month": 3,
        "region": "South Asia / Global",
        "category": "Culture and Religion",
        "buyer": "Cultural campaigns, creative agencies, beverage & retail promos",
        "folder_slug": "holi_festival",
        "scene_seeds": [
            "bright wooden courtyard table with matte terracotta bowls of vibrant saffron, magenta and teal gulal powder",
            "minimalist white stone backdrop framed by neat mounds of rich yellow, coral and violet natural pigment",
            "festive brass platter holding colorful organic color cones and marigold blossoms in sunlight",
        ],
        "isolated_seeds": [
            "terracotta clay bowl filled with compact vibrant magenta pigment mound",
            "handcrafted brass platter holding three bright saffron and teal pigment cones",
            "3D matte clay festive drum dholak in warm terracotta and gold",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth fluid wave", "Normal (Background)",
                 "vibrant magenta saffron teal silk waves",
                 "Slow smooth undulating waves of vibrant magenta, saffron yellow and teal satin silk flowing gracefully in bright daylight with clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off slow-motion tripod", "Screen / Add",
                 "bright golden and coral pigment particles on pure black",
                 "Locked-off slow-motion shot of luminous warm coral and golden dust motes swirling gently upward, isolated on a solid pure black background (#000000) for Screen blend"),
            _vid("vertical_broll", "9:16", "Slow vertical overhead pan", "Normal (Vertical 9:16)",
                 "vertical colorful terracotta pigment bowls in sunlight",
                 "Vertical 9:16 slow smooth pan over neat terracotta bowls filled with saffron, magenta and turquoise pigment on pale stone with clean upper copy space"),
        ],
    },
    {
        "event_id": "international_womens_day",
        "name_tpl": "International Women's Day & Leadership {year}",
        "month": 3,
        "region": "Global",
        "category": "Business",
        "buyer": "Corporate HR campaigns, editorial headers, NGO & brand tributes",
        "folder_slug": "womens_day",
        "scene_seeds": [
            "bright editorial studio desk with fresh yellow mimosa branches, linen notebook and brass fountain pen",
            "minimalist lavender and cream travertine podium framed by fresh spring botanicals with wide copy space",
            "warm sunlit creative workspace flatlay with pastel stationery, ceramic vase and leather portfolio",
        ],
        "isolated_seeds": [
            "3D matte clay violet trophy cup icon with brushed gold handles",
            "fresh yellow mimosa floral branch tied with a dusty lavender satin ribbon",
            "hardcover plum purple leather executive notebook with a brass clasp",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "soft lavender and champagne silk waves",
                 "Ultra-slow smooth pan across flowing soft lavender and champagne cream silk fabric under warm studio light with generous clean center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod, gentle sunlight", "Normal (Product Stage)",
                 "empty cream travertine podium with warm floral shadow",
                 "Locked-off static shot of an empty cream travertine podium against a soft blush plaster wall with gentle swaying botanical shadows"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical sunlit mimosa blooms in ceramic vase",
                 "Vertical 9:16 locked-off shot of yellow mimosa branches in a matte cream ceramic vase on an oak desk bathed in warm morning light with clean upper copy space"),
        ],
    },
    {
        "event_id": "eid_mubarak",
        "name_tpl": "Eid al-Fitr Luxury Tableware & Crescent {year}",
        "month": 3,
        "region": "MENA / Southeast Asia / Global",
        "category": "Culture and Religion",
        "buyer": "Eid greeting cards, F&B hampers, luxury retail & hospitality",
        "folder_slug": "eid_mubarak",
        "scene_seeds": [
            "luxury marble Eid dessert table with brass serving tray, pistachio pastries and emerald linen napkins",
            "warm cream plaster arch interior with hanging brass crescent decor and wide negative copy space",
            "sunlit minimalist dining vignette with matte gold tea pot, ceramic dates dish and olive sprigs",
        ],
        "isolated_seeds": [
            "matte emerald green ceramic gift hamper box with a wide gold ribbon bow",
            "polished brushed brass Arabic dallah coffee pot with curved spout",
            "matte terracotta ceramic plate holding neat green pistachio baklava squares",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Locked-off wide shot, slow clouds", "Normal (Background)",
                 "minimalist mosque dome silhouette at golden dawn",
                 "Locked-off wide landscape shot of a clean minimalist mosque dome silhouette against a calm golden amber and indigo dawn sky with slow drifting clouds and wide upper copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "magical champagne gold crescent dust on pure black",
                 "Locked-off static shot of shimmering champagne gold dust motes floating gracefully in slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
            _vid("podium_video", "16:9", "Locked-off studio tripod", "Normal (Product Stage)",
                 "empty warm beige marble pedestal with golden hour shadow",
                 "Locked-off static shot of an empty warm cream marble display pedestal against a sand plaster wall with slow moving golden hour geometric light shadows"),
        ],
    },
    {
        "event_id": "spring_cherry_blossom",
        "name_tpl": "Spring Cherry Blossom & Botanicals {year}",
        "month": 3,
        "region": "Japan / Global",
        "category": "Plants and Flowers",
        "buyer": "Cosmetics, skincare packaging, spring retail banners, travel",
        "folder_slug": "spring_sakura",
        "scene_seeds": [
            "minimalist pale stone surface framed by fresh pink cherry blossom branches and soft morning shadows",
            "pastel sage linen backdrop with blooming white ranunculus stems and generous left-side copy space",
            "bright garden greenhouse wooden bench with terracotta pots and fresh spring tulip stems",
        ],
        "isolated_seeds": [
            "fresh pink sakura cherry blossom twig with three opaque open blooms",
            "matte sage green ceramic bud vase holding a single coral pink tulip",
            "terracotta pot with a compact blooming deep plum and emerald hyacinth",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Slow smooth horizontal pan", "Normal (Background)",
                 "pastel cherry blossom petals drifting in morning light",
                 "Slow smooth horizontal pan through soft pastel pink cherry blossom petals floating gently downward in warm morning sunlight with generous clean center copy space"),
            _vid("macro_aerial", "16:9", "Ultra-slow macro push-in", "Normal (Macro B-Roll)",
                 "macro pink spring cherry blossoms swaying softly",
                 "Ultra-slow macro push-in on delicate pink cherry blossoms swaying gently in a calm spring breeze against soft pale sky out-of-focus background"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical spring sakura branch and sunlit wall shadow",
                 "Vertical 9:16 locked-off shot of a fresh cherry blossom branch beside a cream plaster wall with gentle swaying morning sunlight shadows and clean upper copy space"),
        ],
    },

    # --- MONTH 4 ---
    {
        "event_id": "world_health_day",
        "name_tpl": "World Health Day & Digital Healthcare Innovation {year}",
        "month": 4,
        "region": "Global",
        "category": "Science",
        "commercial_tier": "Tier 1 High Demand",
        "demand_score": 93,
        "buyer": "Telehealth platforms, medical device branding, health insurance UI, hospital keynotes",
        "folder_slug": "world_health",
        "scene_seeds": [
            "bright modern clinical workspace with stainless steel tray, digital tablet and warm window daylight",
            "minimalist teal studio surface with stethoscope, ceramic tea mug and wide left copy space",
            "clean architectural medical desk with closed linen chart folder and soft morning shadows",
        ],
        "isolated_seeds": [
            "3D matte clay heart pulse icon in vibrant coral red and gold",
            "matte teal and brushed steel acoustic stethoscope folded neatly",
            "3D matte clay medicine capsule bottle in cobalt blue and amber",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "calm sky blue and teal medical waves",
                 "Ultra-slow horizontal pan across smooth pale sky blue and teal curved glass layers in soft clinical lighting with wide uncluttered copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty pale stone healthcare display stage",
                 "Locked-off static shot of an empty smooth pale gray stone display pedestal against a clean off-white wall with gentle morning window daylight"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical minimalist medical desk and stethoscope",
                 "Vertical 9:16 locked-off shot of a folded stethoscope and closed notebook on a pale oak desk bathed in bright morning light with clean upper copy space"),
        ],
    },
    {
        "event_id": "earth_day_esg",
        "name_tpl": "Earth Day, Renewable Energy & ESG {year}",
        "month": 4,
        "region": "Global",
        "category": "The Environment",
        "buyer": "Corporate ESG reports, clean-tech startups, eco packaging brands",
        "folder_slug": "earth_day_esg",
        "scene_seeds": [
            "modern clean rooftop solar array gleaming under crisp blue morning sky with upper copy space",
            "minimalist oak desk with biodegradable kraft packaging box, green seedlings and linen notebook",
            "rolling emerald hills with sleek white wind turbines turning calmly in soft golden hour light",
        ],
        "isolated_seeds": [
            "3D matte clay green earth globe icon with raised continents",
            "biodegradable kraft paper takeaway box with neat folded lid",
            "small terracotta pot holding a sturdy young green oak seedling",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady smooth aerial forward glide", "Normal (B-Roll)",
                 "aerial flyover over white wind turbines on green hills",
                 "Steady slow aerial drone flyover gliding above white wind turbines turning calmly across lush green hills under clear morning sky"),
            _vid("podium_video", "16:9", "Locked-off tripod, moving leaf shadow", "Normal (Product Stage)",
                 "empty raw oak wood podium with green botanical shadow",
                 "Locked-off static shot of an empty natural light oak wood pedestal against a warm off-white plaster wall with slowly swaying botanical leaf shadows"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical drone rise", "Normal (Vertical 9:16)",
                 "vertical misty emerald pine forest at dawn",
                 "Vertical 9:16 ultra-slow aerial glide above a lush emerald evergreen forest canopy bathed in soft golden dawn mist"),
        ],
    },
    {
        "event_id": "easter_spring_brunch",
        "name_tpl": "Easter Pastel Crafts & Spring Table {year}",
        "month": 4,
        "region": "Europe / Americas / Oceania",
        "category": "Food",
        "buyer": "Supermarkets, bakeries, greeting cards, family lifestyle brands",
        "folder_slug": "easter_spring",
        "scene_seeds": [
            "soft cream linen brunch table with hand-painted matte pastel eggs in a ceramic bowl and wild daisies",
            "warm wooden bakery board with freshly baked hot cross buns, ceramic butter dish and morning light",
            "pastel sage studio table with woven wicker basket, painted ceramic eggs and generous copy space",
        ],
        "isolated_seeds": [
            "cluster of three hand-painted ceramic easter eggs in cobalt blue, emerald green and warm terracotta",
            "carved solid pale oak wooden bunny figurine in minimalist modern silhouette",
            "woven natural wicker picnic basket with closed double lids",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "soft pastel mint and cream silk waves",
                 "Ultra-slow smooth pan across pastel mint, butter cream and soft blush satin waves in gentle morning daylight with clean center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty pastel cream travertine display pedestal",
                 "Locked-off static shot of an empty soft cream stone podium against a warm pastel sage wall with gentle moving morning sunlight"),
            _vid("vertical_broll", "9:16", "Locked-off vertical overhead shot", "Normal (Vertical 9:16)",
                 "vertical sunlit spring linen table with ceramic bowl",
                 "Vertical 9:16 locked-off overhead shot of cream linen fabric and a matte pastel ceramic bowl bathed in soft dappled window light with clean upper copy space"),
        ],
    },
    {
        "event_id": "tax_personal_finance",
        "name_tpl": "Tax Season & Personal Finance {year}",
        "month": 4,
        "region": "US / UK / Global",
        "category": "Business",
        "buyer": "Fintech apps, accounting software, wealth advisory campaigns",
        "folder_slug": "tax_finance",
        "scene_seeds": [
            "tidy white oak desk with matte white calculator, neat manila folders and fountain pen in daylight",
            "minimalist dark slate tabletop with stacked brass coins, leather billfold and clean right copy space",
            "modern accounting workspace flatlay with bound ledger book, ceramic mug and crisp daylight",
        ],
        "isolated_seeds": [
            "matte slate gray desktop calculator with brushed brass buttons",
            "3D matte clay gold dollar coin stack icon with clean beveled edges",
            "cognac brown leather bifold wallet standing upright",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "emerald and navy fintech abstract geometric wave",
                 "Slow smooth forward dolly over clean emerald green and navy blue matte geometric undulating tiles with soft studio highlights and clean copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty slate gray stone desk podium in daylight",
                 "Locked-off static shot of an empty smooth charcoal slate stone pedestal on a minimalist light oak surface with soft directional daylight"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical minimalist desk notebook and brass pen",
                 "Vertical 9:16 locked-off shot of a closed linen ledger notebook and brushed brass pen on warm oak bathed in calm morning window light with clean upper copy space"),
        ],
    },
    {
        "event_id": "songkran_water_festival",
        "name_tpl": "Songkran & Tropical Spring Water Festival {year}",
        "month": 4,
        "region": "Southeast Asia / Global",
        "category": "Travel",
        "buyer": "Tourism boards, airlines, hospitality, summer wellness promos",
        "folder_slug": "songkran_fest",
        "scene_seeds": [
            "sunlit teakwood terrace table with hammered silver water bowl holding floating jasmine and marigold blooms",
            "tropical resort spa stone bench with fresh white frangipani blossoms and soft palm leaf shadows",
            "warm wooden courtyard setting with woven straw sunhat, ceramic vessel and golden afternoon light",
        ],
        "isolated_seeds": [
            "hammered brushed brass ceremonial bowl with clean rounded rim",
            "fresh golden marigold flower garland wreath tightly woven",
            "handwoven natural rattan sun hat with wide dark navy band",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Locked-off 100mm macro slow-mo", "Normal (Macro B-Roll)",
                 "slow motion clear water droplet concentric ripples",
                 "Locked-off 100mm macro slow-motion shot of a crystal-clear water droplet falling onto calm pale turquoise water, forming crisp concentric ripples"),
            _vid("podium_video", "16:9", "Locked-off tripod, moving palm shadow", "Normal (Product Stage)",
                 "empty teak wood podium with tropical palm shadow",
                 "Locked-off static shot of an empty warm teak wood display platform against a sunlit cream plaster wall with palm leaf shadows swaying gently"),
            _vid("vertical_broll", "9:16", "Slow vertical tilt up", "Normal (Vertical 9:16)",
                 "vertical tropical resort palm shadow on stone wall",
                 "Vertical 9:16 ultra-slow tilt along a sunlit warm cream stone wall covered in gently swaying tropical palm shadows with clean center copy space"),
        ],
    },

    # --- MONTH 5 ---
    {
        "event_id": "mothers_day_botanicals",
        "name_tpl": "Mother's Day Luxury Botanicals {year}",
        "month": 5,
        "region": "Global",
        "category": "Plants and Flowers",
        "buyer": "Gift shops, beauty & fragrance brands, greeting card templates",
        "folder_slug": "mothers_day",
        "scene_seeds": [
            "warm cream linen table with lush pastel pink peony bouquet in matte ceramic pitcher and gift box",
            "sunlit travertine vanity tray with delicate eucalyptus sprigs, silk ribbon and generous left copy space",
            "soft blush plaster backdrop with artisan kraft gift box tied in champagne satin bow and dried florals",
        ],
        "isolated_seeds": [
            "square dusty rose gift box tied neatly with a champagne gold satin ribbon bow",
            "matte terracotta ceramic pitcher filled with compact magenta pink peonies",
            "hardcover blush linen keepsake album with subtle gold foil spine",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Slow smooth horizontal pan", "Normal (Background)",
                 "soft blush peony and rose petals slow motion",
                 "Slow smooth pan across soft blush pink petals floating calmly in warm golden morning light against a creamy out-of-focus backdrop with wide copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty warm beige travertine podium with floral shadow",
                 "Locked-off static shot of an empty beige travertine stone podium against a soft blush wall with gentle sunlit floral shadows moving slowly"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical blush pink peonies in ceramic vase",
                 "Vertical 9:16 locked-off shot of blush pink peonies in a matte ceramic vase on warm wood in golden morning window light with clean upper copy space"),
        ],
    },
    {
        "event_id": "mental_health_awareness",
        "name_tpl": "Mental Health & Mindfulness Month {year}",
        "month": 5,
        "region": "Global",
        "category": "Lifestyle",
        "buyer": "Therapy apps, HR employee wellness, healthcare & meditation brands",
        "folder_slug": "mindful_may",
        "scene_seeds": [
            "serene Japandi living corner with low oak stool, stoneware tea cup and warm morning sunbeam",
            "calm bedside linen setup with closed gratitude journal, ceramic diffuser and eucalyptus stem",
            "tranquil pebble stone garden tray with smooth river stones and soft diffused daylight copy space",
        ],
        "isolated_seeds": [
            "matte sage green ceramic essential oil diffuser cone",
            "stack of three smooth dark charcoal river stones balanced neatly",
            "natural cork meditation cushion block with rounded beveled edges",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Ultra-slow steady drift", "Normal (Background)",
                 "calm sage green and warm sand silk waves",
                 "Locked-off static shot of calm sage green and warm sand matte fabric waves undulating gently in slow continuous motion with wide clean copy space"),
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "smooth aerial glide through serene white cumulus clouds",
                 "Steady smooth forward aerial drone glide flying gently through fluffy sunlit white cumulus clouds above a tranquil pastel blue horizon"),
            _vid("vertical_broll", "9:16", "Locked-off vertical close-up", "Normal (Vertical 9:16)",
                 "vertical calm sunlight shadows on minimalist bedroom wall",
                 "Vertical 9:16 locked-off shot of soft warm morning sunlight and gentle tree leaf shadows moving slowly across a textured cream limewash wall"),
        ],
    },
    {
        "event_id": "summer_travel_prep",
        "name_tpl": "Outdoor Summer Travel & Luggage {year}",
        "month": 5,
        "region": "Global",
        "category": "Travel",
        "buyer": "Airlines, booking apps, luggage & travel insurance ads",
        "folder_slug": "travel_prep",
        "scene_seeds": [
            "sunlit minimalist foyer with matte sage hardshell carry-on suitcase, straw hat and leather passport holder",
            "warm oak map table with vintage brass compass, leather luggage tag and clean left-side copy space",
            "coastal hotel balcony stone ledge overlooking calm sunlit turquoise sea horizon with wide sky space",
        ],
        "isolated_seeds": [
            "matte olive green hardshell four-wheel carry-on suitcase",
            "cognac leather passport cover with matching luggage tag",
            "classic brushed brass pocket travel compass with closed lid",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady smooth aerial flyover", "Normal (B-Roll)",
                 "aerial drone view over calm turquoise coastline",
                 "Steady smooth aerial drone flyover gliding above calm crystal turquoise ocean water meeting pale golden sand under soft morning sunlight"),
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "warm golden sunset sky and soft drifting clouds",
                 "Locked-off wide shot of warm golden hour amber and soft pastel blue sky with slow drifting clouds and generous clean center copy space"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical drone glide", "Normal (Vertical 9:16)",
                 "vertical coastal turquoise waves meeting sandy shore",
                 "Vertical 9:16 steady overhead aerial shot of gentle white foam turquoise ocean waves washing slowly onto clean golden sand"),
        ],
    },

    # --- MONTH 6 ---
    {
        "event_id": "pride_diversity_inclusion",
        "name_tpl": "Pride Month & Corporate Diversity Inclusion {year}",
        "month": 6,
        "region": "Global",
        "category": "Business",
        "commercial_tier": "Tier 1 High Demand",
        "demand_score": 95,
        "buyer": "Corporate HR campaigns, DEI reports, brand inclusion banners, social media ads",
        "folder_slug": "pride_dei",
        "scene_seeds": [
            "minimalist white studio table styled with vibrant rainbow silk ribbons, linen notebook and warm morning light",
            "modern corporate office reception desk with subtle colorful prismatic glass decor and generous copy space",
            "bright architectural plaster backdrop with delicate rainbow spectrum light reflections and clean center space",
        ],
        "isolated_seeds": [
            "3D matte clay rainbow heart icon with smooth rounded gradient facets",
            "cluster of six matte ceramic desk pencils in rich jewel-tone colors",
            "3D matte clay interlocking unity ribbon emblem in warm rainbow tones",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth horizontal pan", "Normal (Background)",
                 "soft pastel rainbow prismatic light reflections",
                 "Slow smooth horizontal pan across soft pastel rainbow spectrum light refractions drifting gently on a warm cream backdrop with wide clean copy space"),
            _vid("podium_video", "16:9", "Locked-off studio tripod", "Normal (Product Stage)",
                 "empty cream podium framed by subtle rainbow prism light",
                 "Locked-off static shot of an empty smooth cream display pedestal against a neutral wall lit by soft morning rainbow prism light beams"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical sunlit workspace with subtle rainbow light leak",
                 "Vertical 9:16 locked-off shot of a tidy oak desk corner bathed in warm morning light with soft rainbow glass refractions across clean upper copy space"),
        ],
    },
    {
        "event_id": "world_environment_day",
        "name_tpl": "World Environment Day & Sustainability Action {year}",
        "month": 6,
        "region": "Global",
        "category": "The Environment",
        "commercial_tier": "Tier 1 High Demand",
        "demand_score": 94,
        "buyer": "Eco-branding, corporate sustainability reports, clean-tech ads, NGO campaigns",
        "folder_slug": "world_env",
        "scene_seeds": [
            "sunlit eco laboratory counter with green leaves, glass beaker, ceramic jar and wide copy space",
            "minimalist raw stone desk with recycled kraft folder, green sprout seedling and golden daylight",
            "architectural plaster studio surface displaying raw timber block, linen swatch and botanical shadow",
        ],
        "isolated_seeds": [
            "3D matte clay green leaf eco icon with raised veins",
            "recycled kraft paper mailer envelope with green leaf stamp",
            "small terracotta pot holding a lush green succulent plant",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial flyover above green forest canopy mist",
                 "Steady slow aerial drone forward glide above a dense emerald forest canopy bathed in soft golden dawn mist with tranquil continuous motion"),
            _vid("podium_video", "16:9", "Locked-off tripod, swaying leaf shadow", "Normal (Product Stage)",
                 "empty raw stone display pedestal with green leaf shadow",
                 "Locked-off static shot of an empty natural stone platform against an off-white wall with swaying green botanical shadows"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical drone rise", "Normal (Vertical 9:16)",
                 "vertical sunlit green canopy and golden morning light",
                 "Vertical 9:16 ultra-slow aerial rise above lush green treetops under soft golden morning sunbeams"),
        ],
    },
    {
        "event_id": "fathers_day_heritage",
        "name_tpl": "Father's Day Craft & Heritage Gifts {year}",
        "month": 6,
        "region": "Global",
        "category": "Lifestyle",
        "buyer": "Menswear, leather goods, specialty coffee, watch & gift retail",
        "folder_slug": "fathers_day",
        "scene_seeds": [
            "rich walnut wood desk with cognac leather briefcase, brass pen and matte black ceramic mug",
            "minimalist espresso bar counter with cast iron pour-over kettle, roasted beans and warm morning shadow",
            "dark charcoal slate studio podium framed by leather gift box and brushed steel watch case",
        ],
        "isolated_seeds": [
            "classic analog wristwatch with dark navy dial and brown leather strap",
            "matte black stainless steel gooseneck pour-over coffee kettle",
            "handstitched dark espresso brown leather cardholder wallet",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Locked-off tripod, slow ripple", "Normal (Background)",
                 "dark espresso and brushed bronze liquid waves",
                 "Locked-off overhead shot of smooth dark espresso brown and brushed bronze metallic ripples undulating gently in slow motion with clean copy space"),
            _vid("podium_video", "16:9", "Locked-off studio tripod", "Normal (Product Stage)",
                 "empty dark walnut wood and slate product pedestal",
                 "Locked-off static studio shot of an empty dark slate pedestal resting on rich walnut wood against a warm charcoal backdrop with soft directional key light"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical tilt up", "Normal (Vertical 9:16)",
                 "vertical morning dark roast coffee in stoneware mug",
                 "Vertical 9:16 ultra-slow subtle rise facing a matte black stoneware mug of hot black coffee on dark walnut wood with gentle steam wisps in morning window light"),
        ],
    },
    {
        "event_id": "summer_solstice_drinks",
        "name_tpl": "Summer Solstice & Cafe Beverages {year}",
        "month": 6,
        "region": "Global",
        "category": "Drinks",
        "buyer": "Cafes, beverage brands, summer menu boards, social promos",
        "folder_slug": "summer_drinks",
        "scene_seeds": [
            "sunlit outdoor bistro stone table with ceramic iced matcha bowl, fresh lime wedges and palm shadow",
            "coastal wooden bar counter with matte terracotta pitcher, citrus slices and bright golden copy space",
            "warm beige travertine surface with ripe summer peaches, ceramic tumbler and dappled afternoon light",
        ],
        "isolated_seeds": [
            "ripe halved golden summer peach showing pit and bright orange flesh",
            "matte coral ceramic tumbler cup with smooth ribbed texture",
            "fresh bright yellow whole lemon with a single attached green leaf",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Ultra-slow macro pan", "Normal (Macro B-Roll)",
                 "macro slow motion creamy coffee and milk swirl",
                 "Ultra-slow macro pan over rich velvety espresso coffee and creamy oat milk swirling together in smooth slow motion under warm softbox studio light"),
            _vid("podium_video", "16:9", "Locked-off tripod, moving sunlight", "Normal (Product Stage)",
                 "empty sunlit sand travertine summer beverage stage",
                 "Locked-off static shot of an empty warm sand travertine pedestal against a sunlit cream wall with crisp tropical palm leaf shadows swaying slowly"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical sunlit cafe stone table with palm shadows",
                 "Vertical 9:16 locked-off shot of a sunlit cream travertine cafe corner with warm dappled palm shadows drifting slowly across clean upper copy space"),
        ],
    },
    {
        "event_id": "international_yoga_day",
        "name_tpl": "International Yoga & Outdoor Mindfulness {year}",
        "month": 6,
        "region": "Global",
        "category": "Sports",
        "buyer": "Fitness apps, activewear brands, wellness retreats",
        "folder_slug": "yoga_day",
        "scene_seeds": [
            "sunlit wooden deck overlooking misty morning forest with unrolled sage yoga mat and water flask",
            "minimalist sunlit studio floor with cork yoga blocks, folded cotton strap and generous wall copy space",
            "calm courtyard stone terrace with bamboo mat, ceramic tea pot and soft sunrise glow",
        ],
        "isolated_seeds": [
            "neatly rolled matte sage green TPE yoga mat tied with cotton strap",
            "solid natural cork rectangular yoga brick block with chamfered edges",
            "matte terracotta ceramic singing bowl with turned wooden mallet",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial glide over golden sunrise mountain valley mist",
                 "Steady slow aerial drone forward glide above a peaceful sunlit mountain valley filled with soft morning mist under warm golden sunrise light"),
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle drift", "Normal (Background)",
                 "warm sunrise amber and soft sage gradient waves",
                 "Locked-off static shot of smooth warm sunrise amber and soft sage translucent layers drifting gently with serene uninterrupted motion and wide copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical sunlit yoga studio wooden floor and shadows",
                 "Vertical 9:16 locked-off shot of a calm sunlit oak floor corner with a neatly rolled sage yoga mat and gentle swaying window leaf shadows above"),
        ],
    },

    # --- MONTH 7 ---
    {
        "event_id": "midyear_ecommerce_sale",
        "name_tpl": "Mid-Year E-Commerce Sales & 3D Podiums {year}",
        "month": 7,
        "region": "Global",
        "category": "Graphic Resources",
        "buyer": "Online marketplaces, UI designers, SaaS promo banners, retail ads",
        "folder_slug": "midyear_sales",
        "scene_seeds": [
            "clean architectural pastel blue multi-tier product display podiums with soft studio shadow and copy space",
            "minimalist coral and cream geometric stepped display stage under crisp softbox studio lighting",
            "warm limestone arched display niche with clean circular pedestal ready for product compositing",
        ],
        "isolated_seeds": [
            "3D matte clay coral pink shopping bag icon with rounded handles",
            "3D matte clay golden percentage discount badge icon on cobalt blue disc",
            "3D matte clay cardboard delivery parcel box with neat kraft tape",
        ],
        "video_seeds": [
            _vid("podium_video", "16:9", "Ultra-slow orbital pan", "Normal (Product Stage)",
                 "empty cylindrical cream marble e-commerce pedestal",
                 "Ultra-slow subtle orbital pan around an empty cylindrical cream marble pedestal against a clean warm gray architectural backdrop with soft moving light beam"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "warm beige and champagne gold liquid metal loop",
                 "Locked-off overhead shot of smooth brushed warm beige and champagne gold liquid metal ripples undulating in continuous slow motion with generous copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "festive gold sparks celebration particles on pure black",
                 "Locked-off static shot of crisp warm golden celebration sparks rising smoothly in slow motion, isolated on a solid pure black background (#000000) for Screen blend"),
        ],
    },
    {
        "event_id": "summer_fitness_hydration",
        "name_tpl": "Summer Fitness & Active Hydration {year}",
        "month": 7,
        "region": "Global",
        "category": "Sports",
        "buyer": "Sportswear, nutrition brands, gym memberships, fitness apps",
        "folder_slug": "summer_fitness",
        "scene_seeds": [
            "bright gym studio oak bench with matte black dumbbells, rolled cotton towel and steel water bottle",
            "sunlit outdoor running track edge with matte athletic sneakers and insulated hydration flask",
            "minimalist concrete fitness corner with kettlebell, jump rope and generous left-side copy space",
        ],
        "isolated_seeds": [
            "matte charcoal neoprene-coated hexagonal cast iron dumbbell",
            "matte cobalt blue insulated stainless steel sports water bottle",
            "heavy cast iron kettlebell in matte dark slate gray",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Locked-off 100mm macro slow-mo", "Normal (Macro B-Roll)",
                 "high-speed macro blue water ripple hydration",
                 "Locked-off 100mm macro slow-motion shot of crisp crystal water ripples radiating across a clean cobalt blue studio surface with energetic highlights"),
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "dynamic cobalt and cyan sleek abstract ribbons",
                 "Slow smooth forward dolly past sleek cobalt blue and bright cyan matte architectural ribbons curving gracefully against a clean dark slate backdrop"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical sunlit gym corner with dumbbells and bottle",
                 "Vertical 9:16 locked-off shot of matte dumbbells and an insulated sports bottle on a sunlit oak bench with clean upper copy space for Reels workout tips"),
        ],
    },
    {
        "event_id": "outdoor_camping_vanlife",
        "name_tpl": "Outdoor Camping & Nature Retreat {year}",
        "month": 7,
        "region": "North America / Europe / Oceania",
        "category": "Travel",
        "buyer": "Outdoor gear brands, eco tourism, campervan rentals",
        "folder_slug": "camp_retreat",
        "scene_seeds": [
            "pine forest campsite wooden table with matte olive enamel mug, brass lantern and folded canvas map",
            "scenic mountain overlook with dark green dome tent silhouette at golden sunset and clean sky space",
            "rustic cedar picnic bench beside calm pine lake at dawn with warm morning mist",
        ],
        "isolated_seeds": [
            "classic dark forest green speckled enamel camping coffee mug",
            "matte olive green canvas rolled hiking backpack with leather straps",
            "vintage matte brass hurricane camping lantern with solid metal frame",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial flyover above misty summer pine forest lake",
                 "Steady slow aerial drone forward glide over a calm mirror-like mountain lake surrounded by evergreen pine trees under soft golden sunrise light"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "warm campfire embers drifting upward on pure black",
                 "Locked-off static shot of glowing orange campfire embers drifting gently upward in slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical drone rise", "Normal (Vertical 9:16)",
                 "vertical sunlit evergreen forest canopy",
                 "Vertical 9:16 ultra-slow aerial glide rising gently above lush green pine trees bathed in warm golden afternoon light"),
        ],
    },

    # --- MONTH 8 ---
    {
        "event_id": "back_to_school_edtech",
        "name_tpl": "Back to School & EdTech Learning {year}",
        "month": 8,
        "region": "Global",
        "category": "Business",
        "buyer": "Education platforms, stationery retail, university campaigns",
        "folder_slug": "back_to_school",
        "scene_seeds": [
            "bright maple study desk flatlay with stacked hardcover notebooks, wooden ruler, pencils and red apple",
            "minimalist warm classroom shelf with colorful matte bookends, globe and clean copy space",
            "modern student workspace with closed pastel laptop sleeve, brass pen cup and morning daylight",
        ],
        "isolated_seeds": [
            "stack of three hardcover notebooks in navy, mustard and forest green",
            "matte mustard yellow canvas school backpack with tan leather base",
            "ripe matte deep crimson red apple with a single crisp green stem leaf",
        ],
        "video_seeds": [
            _vid("podium_video", "16:9", "Locked-off tripod, moving sunlight", "Normal (Product Stage)",
                 "empty maple study desk surface with morning light",
                 "Locked-off static shot of an empty light maple study desk against a clean off-white wall with gentle morning window sunlight shifting across clean copy space"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "navy mustard and sage abstract layered paper waves",
                 "Ultra-slow smooth horizontal pan across matte layered geometric paper waves in navy blue, mustard yellow and sage green with wide clean copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical tidy study desk corner with books and mug",
                 "Vertical 9:16 locked-off shot of neat stacked hardcover notebooks and a ceramic mug on a sunlit wooden desk with generous upper copy space"),
        ],
    },
    {
        "event_id": "late_summer_harvest",
        "name_tpl": "Organic Farmers Market & Culinary Harvest {year}",
        "month": 8,
        "region": "Global",
        "category": "Food",
        "buyer": "Grocery chains, recipe apps, organic food packaging",
        "folder_slug": "organic_harvest",
        "scene_seeds": [
            "rustic oak kitchen table with woven basket of heirloom tomatoes, fresh basil and linen apron",
            "pale limestone counter flatlay with sliced sourdough loaf, olive oil ceramic cruet and figs",
            "sunlit farmhouse pantry shelf with terracotta bowls, wooden cutting board and clean copy space",
        ],
        "isolated_seeds": [
            "golden crusty artisan sourdough bread boule with scored wheat pattern",
            "ripe deep purple fresh fig halved showing rich red interior",
            "matte olive green ceramic olive oil pouring bottle with dark wood cork",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Ultra-slow macro pan", "Normal (Macro B-Roll)",
                 "macro slow motion velvety dark chocolate and cream",
                 "Ultra-slow macro pan over rich glossy melted dark chocolate flowing in thick velvety ribbons in smooth slow motion under warm softbox studio light"),
            _vid("podium_video", "16:9", "Locked-off tripod, gentle breeze shadow", "Normal (Product Stage)",
                 "empty oak kitchen counter with olive leaf shadows",
                 "Locked-off static shot of an empty warm oak wood tabletop against a cream limewash wall with soft swaying olive leaf sunlight shadows"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical rustic sunlit wooden kitchen board",
                 "Vertical 9:16 locked-off shot of a warm oak serving board and cream linen cloth bathed in golden afternoon window light with clean upper copy space"),
        ],
    },
    {
        "event_id": "creator_workspace_economy",
        "name_tpl": "Creator Economy & Remote Workspace {year}",
        "month": 8,
        "region": "Global",
        "category": "Technology",
        "buyer": "SaaS productivity tools, creator platforms, audio/video gear brands",
        "folder_slug": "creator_desk",
        "scene_seeds": [
            "minimalist walnut creator desk with closed sleek aluminum laptop, matte studio headphones and warm lamp",
            "modern architectural studio desk with acoustic wood slat wall, ceramic mug and wide copy space",
            "clean neutral home office vignette with wireless keyboard, linen mousepad and soft morning light",
        ],
        "isolated_seeds": [
            "matte charcoal over-ear studio monitor headphones folded neatly",
            "sleek brushed aluminum wireless mechanical keyboard in compact layout",
            "3D matte clay video camera icon in slate navy and coral accent",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "warm amber and slate abstract studio light leaks",
                 "Locked-off static shot of warm amber and soft slate ambient bokeh light beams drifting slowly across a clean dark studio backdrop with wide center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod", "Normal (Product Stage)",
                 "empty walnut desk and acoustic wood slat backdrop",
                 "Locked-off static shot of an empty smooth walnut tabletop in front of a warm oak acoustic wood slat wall with soft diffused key light"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical cozy creator desk in warm evening lamp light",
                 "Vertical 9:16 locked-off shot of a tidy walnut desk corner with warm ambient desk lamp glow and clean upper wall copy space for creator Reels"),
        ],
    },

    # --- MONTH 9 ---
    {
        "event_id": "mid_autumn_mooncake",
        "name_tpl": "Mid-Autumn Lantern & Mooncake Festival {year}",
        "month": 9,
        "region": "East & Southeast Asia / Global",
        "category": "Culture and Religion",
        "buyer": "Bakery hampers, luxury hotel promos, cultural greeting banners",
        "folder_slug": "mid_autumn",
        "scene_seeds": [
            "dark walnut tea table with embossed golden mooncakes on ceramic plate and warm amber paper lantern",
            "minimalist indigo silk backdrop with glowing full moon round lantern silhouette and clean copy space",
            "warm wooden tray with cast iron teapot, ceramic tea cups and traditional baked pastries",
        ],
        "isolated_seeds": [
            "traditional round baked golden mooncake with crisp embossed floral pattern",
            "matte black cast iron Japanese tetsubin teapot with curved handle",
            "warm amber round paper festival lantern with dark wood rim",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow steady dolly", "Normal (Hero / Background)",
                 "warm amber paper lanterns glowing at twilight",
                 "Ultra-slow steady camera glide past warm golden amber round lanterns swaying gently against a deep indigo evening backdrop with clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "warm golden moonlight dust floating on pure black",
                 "Locked-off static shot of fine warm champagne gold dust particles drifting calmly across the frame, isolated on a solid pure black background (#000000) for Screen blend"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical warm tea tray and lantern glow",
                 "Vertical 9:16 locked-off shot of a matte cast iron teapot on dark walnut wood bathed in warm amber lantern light with clean upper copy space"),
        ],
    },
    {
        "event_id": "autumn_hygge_interiors",
        "name_tpl": "Autumn Cozy Hygge Interiors & Coffee {year}",
        "month": 9,
        "region": "Global",
        "category": "Lifestyle",
        "buyer": "Interior decor brands, specialty coffee, hospitality magazines",
        "folder_slug": "autumn_hygge",
        "scene_seeds": [
            "warm oak coffee table with chunky terracotta knit throw, ceramic latte mug and golden afternoon light",
            "minimalist plaster fireplace mantel with dried oak leaves, brass tray and wide negative copy space",
            "cozy reading armchair corner with woven linen cushion and warm window light shadows",
        ],
        "isolated_seeds": [
            "matte burnt terracotta stoneware coffee mug with wide curved handle",
            "folded chunky oatmeal wool knit throw blanket in neat stack",
            "matte terracotta ceramic vase holding dried golden wheat stalks",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle drift", "Normal (Background)",
                 "warm amber and espresso ambient autumn bokeh",
                 "Locked-off static shot of soft warm amber and caramel circular bokeh lights drifting slowly over a rich espresso backdrop with clear center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod, golden hour shadow", "Normal (Product Stage)",
                 "empty warm oak pedestal with autumn leaf shadows",
                 "Locked-off static shot of an empty natural oak pedestal against a warm oatmeal plaster wall with gentle swaying autumn leaf shadows"),
            _vid("vertical_broll", "9:16", "Locked-off vertical close-up", "Normal (Vertical 9:16)",
                 "vertical rainy autumn night window with warm bokeh",
                 "Vertical 9:16 locked-off close-up of clear raindrops glistening and trickling slowly down a dark night windowpane with warm golden city bokeh behind"),
        ],
    },
    {
        "event_id": "enterprise_cloud_ai",
        "name_tpl": "Enterprise Cloud AI & Tech Keynotes {year}",
        "month": 9,
        "region": "Global",
        "category": "Technology",
        "buyer": "B2B SaaS, enterprise cloud conferences, developer platforms",
        "folder_slug": "cloud_ai_tech",
        "scene_seeds": [
            "futuristic minimalist dark cobalt architectural hall with glowing cyan light lines and wide copy space",
            "clean matte glass studio podium illuminated by subtle teal and indigo rim lighting",
            "sleek dark anodized aluminum hardware module resting on matte slate stone in cool studio light",
        ],
        "isolated_seeds": [
            "3D matte clay neural node sphere cluster in cobalt blue and teal",
            "3D matte clay cloud server cube icon in slate navy and cyan",
            "3D matte clay rocket launch icon in slate navy, silver and coral orange",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "abstract glowing indigo and cyan data streams",
                 "Slow smooth forward dolly through clean abstract indigo and cyan luminous particle streams flowing steadily in dark space with ample left copy space"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "emerald and navy frosted glass tech planes",
                 "Ultra-slow smooth horizontal pan across layered frosted glass panels lit in deep navy and cyan edge glow with generous clean copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "glowing blue tech light particles on pure black",
                 "Locked-off static shot of sharp luminous cobalt blue micro light particles drifting gently upward, isolated on a solid pure black background (#000000) for Screen blend"),
        ],
    },

    # --- MONTH 10 ---
    {
        "event_id": "diwali_festival_lights",
        "name_tpl": "Diwali Festival of Lights {year}",
        "month": 10,
        "region": "India / Global",
        "category": "Culture and Religion",
        "buyer": "Festive retail promos, gold & jewelry ads, greeting campaigns",
        "folder_slug": "diwali_lights",
        "scene_seeds": [
            "rich warm stone courtyard edge lined with hand-painted clay diya lamps and golden marigold petals",
            "deep royal maroon silk tabletop with polished brass oil lamp and wide negative copy space",
            "festive warm amber geometric arch backdrop with subtle golden bokeh glow and uncluttered center",
        ],
        "isolated_seeds": [
            "hand-painted terracotta clay diya oil lamp with scalloped rim",
            "polished solid brass traditional lotus urli decorative bowl",
            "vivid orange and yellow tightly woven marigold flower blossom ring",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow smooth push-in", "Normal (Hero / Background)",
                 "warm clay diya lamps glowing with soft golden bokeh",
                 "Ultra-slow smooth push-in past glowing traditional terracotta diya lamps along a warm stone ledge with soft golden bokeh behind clean upper copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "warm golden festive sparkles rising on pure black",
                 "Locked-off static shot of warm luminous golden sparks drifting gently upward in slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical golden bokeh and marigold festive backdrop",
                 "Vertical 9:16 locked-off shot of warm amber bokeh lights glowing softly behind a brass bowl of marigold blossoms with clean upper copy space"),
        ],
    },
    {
        "event_id": "halloween_editorial",
        "name_tpl": "Halloween Editorial Autumn Decor {year}",
        "month": 10,
        "region": "North America / Europe / Global",
        "category": "Graphic Resources",
        "buyer": "Retail banners, party planners, POD, seasonal F&B promos",
        "folder_slug": "halloween_decor",
        "scene_seeds": [
            "minimalist dark slate dining table with matte terracotta and cream pumpkins and warm evening shadow",
            "moody charcoal plaster shelf with carved matte black ceramic pumpkin and clean center copy space",
            "rustic oak porch bench with heirloom orange pumpkins, dried autumn leaves and warm dusk light",
        ],
        "isolated_seeds": [
            "ripe round bright orange pumpkin with a curved dark green stem",
            "matte burnt terracotta ceramic miniature pumpkin decor with smooth ribs",
            "3D matte clay cute midnight purple witch hat with brass buckle",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle ambient drift", "Normal (Background)",
                 "moody dark purple and amber halloween bokeh",
                 "Locked-off static shot of deep midnight purple and warm amber circular bokeh lights drifting slowly across a dark charcoal backdrop with clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "delicate rising white mist wisps on pure black",
                 "Locked-off static studio shot of silky translucent white mist ribbons curling slowly upward, isolated on a solid pure black background (#000000) for Screen blend"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical moody dark stone pumpkin table",
                 "Vertical 9:16 locked-off shot of a matte orange pumpkin on dark charcoal stone bathed in warm evening light with clean upper copy space"),
        ],
    },
    {
        "event_id": "world_mental_health_oct",
        "name_tpl": "World Mental Health Day & Calm Workspaces {year}",
        "month": 10,
        "region": "Global",
        "category": "Science",
        "buyer": "Healthcare platforms, corporate HR wellness, mindfulness apps",
        "folder_slug": "mental_health_10",
        "scene_seeds": [
            "bright tranquil counseling office corner with cream boucle chair, oak side table and soft daylight",
            "minimalist desk with matte ceramic chamomile tea cup, closed linen journal and wide copy space",
            "peaceful indoor courtyard with green fern leaves and warm diffused afternoon sunbeams",
        ],
        "isolated_seeds": [
            "3D matte clay green ribbon wellness badge with smooth rounded finish",
            "matte sage green stoneware herbal tea mug with matching walnut coaster",
            "soft linen-bound mindfulness journal in warm sage green",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady smooth aerial forward glide", "Normal (B-Roll)",
                 "serene drone flight above soft white clouds",
                 "Steady smooth forward aerial drone glide flying peacefully above soft sunlit white cumulus clouds under calm pastel blue sky"),
            _vid("motion_bg", "16:9", "Ultra-slow horizontal pan", "Normal (Background)",
                 "calm warm cream and sage frosted glass waves",
                 "Ultra-slow smooth horizontal pan across soft warm cream and muted sage curved frosted layers with tranquil studio light and generous copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical calm morning sunlight on sage wall",
                 "Vertical 9:16 locked-off shot of gentle morning sunlight and soft leaf shadows moving calmly across a warm cream plaster wall"),
        ],
    },

    # --- MONTH 11 ---
    {
        "event_id": "black_friday_cyber_monday",
        "name_tpl": "Black Friday & Cyber Monday Luxury Podiums {year}",
        "month": 11,
        "region": "Global",
        "category": "Graphic Resources",
        "buyer": "E-commerce hero banners, luxury retail ads, tech launch promos",
        "folder_slug": "black_friday",
        "scene_seeds": [
            "sleek matte black architectural podium with brushed champagne gold rim light and clean center space",
            "minimalist charcoal basalt stepped product stage against obsidian backdrop with subtle spotlight",
            "modern obsidian and brushed brass luxury display arch with generous negative copy space",
        ],
        "isolated_seeds": [
            "matte black luxury rigid gift box tied with a champagne gold satin bow",
            "3D matte clay black and gold percentage price tag icon",
            "matte black kraft shopping bag with sturdy twisted cord handles",
        ],
        "video_seeds": [
            _vid("podium_video", "16:9", "Ultra-slow orbital pan", "Normal (Product Stage)",
                 "empty matte black and gold luxury product podium",
                 "Ultra-slow subtle orbital pan around an empty matte black basalt cylinder podium with brushed gold trim against a dark charcoal backdrop and soft rim light"),
            _vid("motion_bg", "16:9", "Locked-off tripod, slow metallic wave", "Normal (Background)",
                 "obsidian black and champagne gold silk waves",
                 "Locked-off static shot of deep obsidian black satin silk undulating slowly with subtle champagne gold edge highlights and generous clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "luxury gold confetti sparks falling on pure black",
                 "Locked-off static shot of shimmering champagne gold sparks drifting slowly across the frame, isolated on a solid pure black background (#000000) for Screen overlay"),
        ],
    },
    {
        "event_id": "thanksgiving_harvest",
        "name_tpl": "Thanksgiving Harvest Table & Culinary {year}",
        "month": 11,
        "region": "North America / Global",
        "category": "Food",
        "buyer": "Grocery chains, recipe platforms, seasonal hospitality promos",
        "folder_slug": "thanksgiving",
        "scene_seeds": [
            "warm rustic oak dining table with ceramic serving platter, roasted squash, sage sprigs and linen napkins",
            "minimalist autumn harvest flatlay with copper saucepan, heirloom pumpkins and warm golden copy space",
            "sunlit kitchen island with freshly baked pecan tart on stoneware plate and brass serving fork",
        ],
        "isolated_seeds": [
            "golden roasted butternut squash halved showing rich orange flesh",
            "matte terracotta ceramic pie baking dish with fluted rim",
            "polished solid copper saucepan with brushed brass handle",
        ],
        "video_seeds": [
            _vid("podium_video", "16:9", "Locked-off tripod, warm golden shadow", "Normal (Product Stage)",
                 "empty rustic walnut dining table in golden hour light",
                 "Locked-off static shot of an empty warm walnut wood tabletop against an oatmeal plaster wall with gentle golden hour window light shifting slowly"),
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle bokeh drift", "Normal (Background)",
                 "warm autumn copper and amber bokeh lights",
                 "Locked-off static shot of soft warm copper and golden amber circular bokeh lights drifting gently over a deep warm umber backdrop with clean center copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical warm rustic table with linen and stoneware",
                 "Vertical 9:16 locked-off shot of folded oatmeal linen napkins and matte stoneware plates on warm walnut wood in soft golden hour light with clean upper copy space"),
        ],
    },
    {
        "event_id": "singles_day_logistics",
        "name_tpl": "Singles Day 11.11 & Global Logistics {year}",
        "month": 11,
        "region": "Asia / Global",
        "category": "Business",
        "buyer": "Logistics platforms, courier apps, e-commerce fulfillment SaaS",
        "folder_slug": "global_ecom",
        "scene_seeds": [
            "clean studio packing table with neat brown corrugated shipping parcels, kraft tape and wooden pallet",
            "bright modern fulfillment shelf with uniform kraft boxes and clean left-side typography copy space",
            "minimalist pastel teal e-commerce stage with stacked closed parcel boxes in soft studio daylight",
        ],
        "isolated_seeds": [
            "closed brown corrugated cardboard shipping box with crisp folded edges",
            "3D matte clay delivery van icon in navy blue and warm orange",
            "3D matte clay barcode scanner and parcel icon in slate gray and teal",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Slow smooth forward dolly", "Normal (Background)",
                 "clean teal and navy e-commerce geometric wave",
                 "Slow smooth forward dolly across clean teal and deep navy matte geometric ripples with crisp studio lighting and generous center copy space"),
            _vid("podium_video", "16:9", "Locked-off studio tripod", "Normal (Product Stage)",
                 "empty pastel gray architectural e-commerce podium",
                 "Locked-off static shot of an empty smooth pale gray architectural display podium against a clean neutral wall with soft even studio lighting"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical neat kraft parcel boxes on wooden table",
                 "Vertical 9:16 locked-off shot of neatly stacked closed kraft shipping boxes on an oak table in bright studio daylight with clean upper copy space"),
        ],
    },

    # --- MONTH 12 ---
    {
        "event_id": "christmas_holiday_botanicals",
        "name_tpl": "Christmas Holiday Botanicals & Gifts {year}",
        "month": 12,
        "region": "Global",
        "category": "Graphic Resources",
        "buyer": "Retail holiday ads, greeting cards, packaging, gift guides",
        "folder_slug": "christmas_holiday",
        "scene_seeds": [
            "warm wooden table with kraft paper gift boxes, red velvet ribbons and fresh pine evergreen sprigs",
            "minimalist cream fireplace shelf with evergreen cedar garland, matte gold ornaments and copy space",
            "cozy holiday dining flatlay with forest green linen, brass candlesticks and pinecones",
        ],
        "isolated_seeds": [
            "square kraft paper gift box tied with a wide crimson satin ribbon bow",
            "fresh green pine evergreen wreath decorated with matte gold berries",
            "matte crimson red ceramic holiday mug with smooth white rim",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow forward dolly", "Normal (Background)",
                 "pine evergreen branches and warm christmas gold bokeh",
                 "Ultra-slow forward dolly past fresh pine evergreen branches and matte gold ornaments on the left edge opening into warm golden bokeh with clean right copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "slow motion winter snow falling on pure black",
                 "Locked-off static shot of soft white snowflakes drifting gently downward in calm slow motion, isolated on a solid pure black background (#000000) for Screen overlay"),
            _vid("vertical_broll", "9:16", "Locked-off vertical shot", "Normal (Vertical 9:16)",
                 "vertical cozy holiday pine wreath and warm bokeh",
                 "Vertical 9:16 locked-off shot of a fresh pine evergreen branch corner with warm golden bokeh lights glowing softly behind clean center copy space"),
        ],
    },
    {
        "event_id": "new_years_eve_celebration",
        "name_tpl": "New Year's Eve {next_year} Celebration & Gold Bokeh",
        "month": 12,
        "region": "Global",
        "category": "Lifestyle",
        "buyer": "Year-end corporate reports, event agencies, hospitality NYE promos",
        "folder_slug": "nye_celebration",
        "scene_seeds": [
            "dark midnight navy tabletop with brushed gold celebration trays, silk ribbon and generous copy space",
            "minimalist champagne gold and charcoal velvet event stage lit by warm evening bokeh glow",
            "luxury black marble dining surface with polished gold cutlery, linen napkin and soft ambient lights",
        ],
        "isolated_seeds": [
            "3D matte gold celebration star ornament with clean beveled facets",
            "matte black and gold cylindrical luxury party gift tin with fitted lid",
            "3D matte clay brass party horn trumpet icon in gold and midnight navy",
        ],
        "video_seeds": [
            _vid("motion_bg", "16:9", "Locked-off tripod, gentle shimmer", "Normal (Background)",
                 "champagne gold and midnight navy bokeh celebration",
                 "Locked-off static shot of warm champagne gold circular bokeh lights drifting gently over a deep midnight navy backdrop with generous clean center copy space"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "champagne gold sparks rising on pure black",
                 "Locked-off static shot of luminous warm champagne gold sparks drifting gracefully upward in slow motion, isolated on a solid pure black background (#000000) for Screen blend"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical champagne gold bokeh celebration backdrop",
                 "Vertical 9:16 locked-off shot of warm golden bokeh lights shimmering softly over a deep dark espresso background with clean center copy space for Reels"),
        ],
    },
    {
        "event_id": "winter_solstice_cabin",
        "name_tpl": "Winter Solstice & Cozy Cabin Retreat {year}",
        "month": 12,
        "region": "Northern Hemisphere / Global",
        "category": "Travel",
        "buyer": "Hospitality, winter wellness, home fragrance, lifestyle blogs",
        "folder_slug": "winter_solstice",
        "scene_seeds": [
            "warm timber cabin window ledge with wool throw, ceramic hot cocoa mug and snowy pines outside",
            "minimalist Scandinavian pinewood bench with felt slippers, knitted scarf and soft winter daylight",
            "cozy rustic hearth stone corner with stacked birch logs, ceramic vessel and wide copy space",
        ],
        "isolated_seeds": [
            "matte oatmeal stoneware hot cocoa mug with thick rolled rim",
            "pair of warm charcoal felted wool indoor cabin slippers",
            "neat bundle of three dry white birch firewood logs tied with jute twine",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial drone over snow-dusted Nordic winter forest",
                 "Steady slow aerial drone forward glide over a tranquil snow-dusted Nordic pine forest under soft pale golden winter twilight"),
            _vid("vfx_overlay", "16:9", "Locked-off static tripod", "Screen / Add",
                 "warm fireplace flames licking upward on pure black",
                 "Locked-off static medium shot of clean warm amber fire flames licking upward in slow motion at the lower third, isolated on a solid pure black background (#000000)"),
            _vid("vertical_broll", "9:16", "Ultra-slow vertical tilt up", "Normal (Vertical 9:16)",
                 "vertical steaming hot cocoa mug on rustic wood",
                 "Vertical 9:16 ultra-slow subtle rise facing a matte stoneware mug of hot cocoa on warm rustic pinewood with gentle steam wisps and clean upper copy space"),
        ],
    },

    # --- EVERGREEN (eligible every day, local Southeast Asia advantage) ---
    {
        "event_id": "tropical_agriculture_sea",
        "name_tpl": "Southeast Asia Tropical Agriculture & Spices",
        "month": 0,
        "evergreen": True,
        "demand_score": 78,
        "region": "Southeast Asia / Indonesia",
        "category": "Industry",
        "buyer": "Agribusiness & ESG reports, commodity news, food brands, travel and education publishers",
        "folder_slug": "tropical_agri",
        "scene_seeds": [
            "aerial view of a vast oil palm plantation in neat rows with a winding dirt access road",
            "aerial view of green terraced rice fields curving along a hillside in soft morning light",
            "wide view of a lush tea garden on rolling hills under a soft overcast sky",
        ],
        "isolated_seeds": [
            "bunch of fresh red oil palm fruits",
            "whole brown coconut with green husk",
            "bundle of dark brown cinnamon sticks tied with jute",
        ],
        "video_seeds": [
            _vid("macro_aerial", "16:9", "Steady slow aerial forward glide", "Normal (B-Roll)",
                 "aerial drone over oil palm plantation rows",
                 "Steady slow aerial drone forward glide over neat rows of a vast tropical oil palm plantation with a dirt road curving through under soft daylight"),
            _vid("macro_aerial", "16:9", "Steady slow aerial lateral glide", "Normal (B-Roll)",
                 "aerial drone over green rice terraces",
                 "Steady slow aerial lateral glide over lush green terraced rice fields following the curves of the hillside in soft morning light"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 "vertical tea garden rows on misty hills",
                 "Vertical 9:16 locked-off shot of bright green tea bushes in curved rows on a hillside with soft mist drifting in the background and clean upper copy space"),
        ],
    },
]


# Strong events may return sooner (prompt history forces new subjects); weak ones rest longer
STRONG_EVENT_SCORE, STRONG_EVENT_COOLDOWN_DAYS = 90, 21
WEAK_EVENT_SCORE, WEAK_EVENT_COOLDOWN_DAYS = 65, 60


def _weighted_order(specs: List[Dict[str, Any]], score_fn: Callable[[Dict[str, Any]], float], ref: date) -> List[Dict[str, Any]]:
    """Daily weighted shuffle (same result all day): higher scores come first more often, every event gets a turn."""
    rng = random.Random(ref.toordinal())
    # Scores cluster around 80, so weight the distance above 60: 95 is drawn 1.75x as often as 80
    keyed = [(rng.random() ** (1.0 / max(1.0, score_fn(s) - 60.0)), i) for i, s in enumerate(specs)]
    return [specs[i] for _, i in sorted(keyed, reverse=True)]


class EventHistory:
    """Tracks recently used Global Events in `event_history.json` so daily runs never repeat."""

    def __init__(self, history_path: Path, cooldown_days: int = 45):
        self.path = Path(history_path)
        self.cooldown_days = max(1, int(cooldown_days))
        self.entries: List[Dict[str, str]] = self._load()
        self._prune()

    def _load(self) -> List[Dict[str, str]]:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                entries = data.get("entries", [])
                return entries if isinstance(entries, list) else []
            except Exception:
                return []
        return []

    def _prune(self):
        cutoff = datetime.now() - timedelta(days=max(self.cooldown_days, WEAK_EVENT_COOLDOWN_DAYS))
        kept: List[Dict[str, str]] = []
        for e in self.entries:
            try:
                if datetime.fromisoformat(e.get("date", "")) >= cutoff:
                    kept.append(e)
            except Exception:
                continue
        self.entries = kept

    def recent_event_ids(self) -> List[str]:
        return [str(e.get("event_id", "")) for e in self.entries if e.get("event_id")]

    def in_cooldown(self, event_id: str, score: float) -> bool:
        days = self.cooldown_days
        if score >= STRONG_EVENT_SCORE:
            days = min(days, STRONG_EVENT_COOLDOWN_DAYS)
        elif score < WEAK_EVENT_SCORE:
            days = max(days, WEAK_EVENT_COOLDOWN_DAYS)
        cutoff = datetime.now() - timedelta(days=days)
        return any(e.get("event_id") == event_id and datetime.fromisoformat(e["date"]) >= cutoff for e in self.entries)

    def record(self, event_id: str, event_name: str, when: Optional[datetime] = None):
        ts = (when or datetime.now()).isoformat(timespec="seconds")
        self.entries.append({"event_id": event_id, "name": event_name, "date": ts})

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(
                json.dumps({"cooldown_days": self.cooldown_days, "entries": self.entries}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self.path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass


def _hydrate_event(spec: Dict[str, Any], ref_today: date, min_lead_days: int = 0) -> Dict[str, Any]:
    if spec.get("evergreen") or int(spec.get("month", 0)) == 0:
        hydrated = dict(spec)
        hydrated["name"] = spec["name_tpl"].format(
            year=ref_today.year, next_year=ref_today.year + 1, zodiac=lunar_zodiac_for_year(ref_today.year)
        )
        hydrated["year"] = ref_today.year
        return hydrated
    nd = next_event_date(spec, ref_today)
    if nd is None:
        nd = date(resolve_event_year(int(spec["month"]), ref_today=ref_today), int(spec["month"]), 15)
    # Backlog mode: an event closer than the upload lead time targets its next occurrence
    if min_lead_days > 0 and (nd - ref_today).days < min_lead_days:
        nd = next_event_date(spec, nd + timedelta(days=1)) or nd.replace(year=nd.year + 1)
    yr = nd.year
    zodiac = lunar_zodiac_for_year(yr)
    name = spec["name_tpl"].format(year=yr, next_year=yr + 1, zodiac=zodiac)
    hydrated = dict(spec)
    hydrated["name"] = name
    hydrated["year"] = yr
    hydrated["event_date"] = nd.isoformat()
    hydrated["month"] = nd.month
    return hydrated


def _custom_niche_event(niche_focus: str, ref_today: date) -> Dict[str, Any]:
    clean_name = niche_focus.strip()
    slug = re.sub(r"[^a-z0-9]+", "_", clean_name.lower()).strip("_")[:18] or "custom_niche"
    return {
        "event_id": f"custom_{slug}",
        "name": clean_name,
        "name_tpl": clean_name,
        "month": ref_today.month,
        "year": ref_today.year,
        "region": "Global",
        "category": "Graphic Resources",
        "buyer": f"Commercial campaigns, branding, editorial & e-commerce for {clean_name}",
        "folder_slug": slug,
        "scene_seeds": [
            f"minimalist travertine table display styled for {clean_name} with soft morning daylight",
            f"editorial flatlay arrangement showcasing {clean_name} on warm natural linen",
            f"architectural plaster studio backdrop highlighting {clean_name} with generous copy space",
        ],
        "isolated_seeds": [
            f"unglazed matte terracotta decorative vessel inspired by {clean_name} with authentic tactile clay grain",
            f"carved walnut wood sculptural ornament representing {clean_name} with visible natural wood grain",
            f"stitched matte saddle-leather and stoneware desk object themed around {clean_name}",
        ],
        "video_seeds": [
            _vid("seasonal_video", "16:9", "Ultra-slow smooth forward dolly", "Normal (Hero / Background)",
                 f"slow motion commercial scene for {clean_name}",
                 f"Ultra-slow smooth forward dolly showcasing an atmospheric commercial studio scene themed around {clean_name} with soft studio lighting and clean center copy space"),
            _vid("podium_video", "16:9", "Locked-off tripod, moving sunlight", "Normal (Product Stage)",
                 f"empty travertine podium for {clean_name}",
                 f"Locked-off static shot of an empty warm travertine stone display podium styled for {clean_name} with gentle swaying morning sunlight shadows and clean center copy space"),
            _vid("vertical_broll", "9:16", "Locked-off vertical tripod", "Normal (Vertical 9:16)",
                 f"vertical commercial B-roll for {clean_name}",
                 f"Vertical 9:16 locked-off shot of a clean minimalist studio vignette themed around {clean_name} bathed in warm morning light with clean upper copy space"),
        ],
    }


def _demand_niche_events(ref_today: date) -> List[Dict[str, Any]]:
    """Evergreen atom-niche events from the Adobe buyer-demand ladders (adobe_stock_rules.NICHE_LADDERS)."""
    try:
        from .adobe_stock_rules import NICHE_LADDERS
    except Exception:  # pragma: no cover
        return []
    out: List[Dict[str, Any]] = []
    for root, ladders in NICHE_LADDERS.items():
        for ladder in ladders:
            ev = _custom_niche_event(ladder[-1], ref_today)
            ev["event_id"] = "niche_" + ev["event_id"][len("custom_"):]
            ev["category"] = f"Demand niche: {root}"
            ev["buyer"] = f"{ladder[1]} / {ladder[2]} buyers (evergreen, high demand vs supply)"
            ev["evergreen"] = True
            ev["prehydrated"] = True
            out.append(ev)
    return out


def select_daily_global_events(
    count: int = 5,
    history: Optional[EventHistory] = None,
    today: Optional[date] = None,
    horizon_min_days: int = 45,
    horizon_max_days: int = 150,
    niche_focus: Optional[str] = None,
    score_fn: Callable[[Dict[str, Any]], float] = lambda s: float(s.get("demand_score", 80)),
) -> List[Dict[str, Any]]:
    """
    Pick `count` distinct, non-recently-repeated Global Events targeting the forward buyer window.
    Ensures consecutive days rotate cleanly across continents, industries, and cultures.
    """
    ref = today or date.today()
    start_target = ref + timedelta(days=horizon_min_days)
    end_target = ref + timedelta(days=horizon_max_days)

    target_months: List[int] = []
    cur = start_target.replace(day=1)
    while cur <= end_target:
        if cur.month not in target_months:
            target_months.append(cur.month)
        cur = (cur + timedelta(days=32)).replace(day=1)

    recent_ids = {
        s["event_id"]
        for s in GLOBAL_EVENTS_CATALOG + _demand_niche_events(ref)
        if history and history.in_cooldown(s["event_id"], score_fn(s))
    }
    window_end = (end_target.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    window_start = start_target.replace(day=1)

    def _in_window(spec: Dict[str, Any]) -> bool:
        nd = next_event_date(spec, window_start)
        return nd is not None and nd <= window_end

    # Handle explicit niche focus (e.g. "Lunar Chinese New Year 2027", "April Mob")
    if niche_focus and niche_focus.strip():
        nf_low = niche_focus.strip().lower()
        generic_tokens = {"day", "new", "year", "the", "for", "and", "with", "asset", "assets", "theme"}
        nf_tokens = [t for t in re.findall(r"[a-z0-9]+", nf_low) if len(t) >= 3 and not t.isdigit()]
        meaningful_tokens = [t for t in nf_tokens if t not in generic_tokens] or nf_tokens
        min_hits = max(1, (len(meaningful_tokens) + 1) // 2)
        scored: List[tuple] = []
        for spec in GLOBAL_EVENTS_CATALOG:
            title_hay = f"{spec['event_id']} {spec['name_tpl']}".lower()
            full_hay = f"{title_hay} {spec['category']} {spec['buyer']} {' '.join(spec['scene_seeds'])}".lower()
            title_hits = sum(1 for t in meaningful_tokens if t in title_hay)
            full_hits = sum(1 for t in meaningful_tokens if t in full_hay)
            if title_hits >= min_hits or (len(meaningful_tokens) == 1 and full_hits >= 1):
                scored.append((title_hits * 10 + full_hits, spec))
        scored.sort(key=lambda x: x[0], reverse=True)

        selected: List[Dict[str, Any]] = []
        if scored:
            for _, spec in scored:
                if len(selected) >= count:
                    break
                selected.append(_hydrate_event(spec, ref, min_lead_days=horizon_min_days))
        else:
            selected.append(_custom_niche_event(niche_focus, ref))

        if len(selected) < count:
            # Top up remaining slots from fresh window events not yet selected
            used = {s["event_id"] for s in selected}
            for spec in GLOBAL_EVENTS_CATALOG:
                if len(selected) >= count:
                    break
                if _in_window(spec) and spec["event_id"] not in used and spec["event_id"] not in recent_ids:
                    selected.append(_hydrate_event(spec, ref))
                    used.add(spec["event_id"])
        return selected[:count]

    # Normal daily rotation: forward window first, then the full catalog, each drawn weighted by demand score
    window_pool = [s for s in GLOBAL_EVENTS_CATALOG if _in_window(s) or s.get("evergreen")]
    fresh_window = _weighted_order([s for s in window_pool if s["event_id"] not in recent_ids], score_fn, ref)
    fresh_global = _weighted_order(
        [s for s in GLOBAL_EVENTS_CATALOG if s["event_id"] not in recent_ids and s not in window_pool], score_fn, ref
    )

    # Fallback pool ordered from oldest-used to most-recently-used if all 40+ events were exhausted
    used_order = history.recent_event_ids() if history else []
    stale_pool = sorted(
        GLOBAL_EVENTS_CATALOG,
        key=lambda s: used_order.index(s["event_id"]) if s["event_id"] in used_order else -1,
    )

    # When in-season events are used up, fill with evergreen buyer-demand atom niches (always sell,
    # never out of season) BEFORE falling back to off-season catalog events or repeats.
    demand_pool = _weighted_order(
        [n for n in _demand_niche_events(ref) if n["event_id"] not in recent_ids], score_fn, ref
    )

    candidate_pool = fresh_window + demand_pool + fresh_global + stale_pool

    chosen: List[Dict[str, Any]] = []
    chosen_ids: set = set()
    chosen_categories: set = set()

    # Pass 1: maximize category & regional diversity across selected events
    for spec in candidate_pool:
        if len(chosen) >= count:
            break
        if spec["event_id"] in chosen_ids:
            continue
        if spec["category"] in chosen_categories:
            continue
        chosen.append(spec if spec.get("prehydrated") else _hydrate_event(spec, ref))
        chosen_ids.add(spec["event_id"])
        chosen_categories.add(spec["category"])

    # Pass 2: fill any remaining slots if categories overlapped
    for spec in candidate_pool:
        if len(chosen) >= count:
            break
        if spec["event_id"] in chosen_ids:
            continue
        chosen.append(spec if spec.get("prehydrated") else _hydrate_event(spec, ref))
        chosen_ids.add(spec["event_id"])

    return chosen
