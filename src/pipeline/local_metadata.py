"""
Offline / Local SEO Taxonomy & Keyword Expander for Adobe Stock.
Generates commercial titles, 30-45 high-relevance keywords, and official Adobe Stock category IDs (1-21)
without calling any external API. Fast, deterministic, and 100% offline.
"""

import re
from typing import List, Tuple
from .categories import normalize_category_id, ADOBE_STOCK_CATEGORIES
from .compliance import lint_title, lint_keywords, FORBIDDEN_KEYWORDS

# Category keyword association mapping for automatic category detection (1-21)
CATEGORY_KEYWORDS = {
    1: {"animal", "animals", "cat", "dog", "puppy", "kitten", "bird", "lion", "tiger", "bear", "wildlife", "pet", "pets", "panda", "horse", "fish"},
    2: {"building", "architecture", "house", "home", "interior", "exterior", "room", "kitchen", "bedroom", "living room", "office", "apartment", "facade", "modern", "skyscraper"},
    3: {"business", "finance", "money", "office", "corporate", "meeting", "work", "worker", "strategy", "marketing", "success", "investment"},
    4: {"drink", "drinks", "beverage", "coffee", "tea", "cocktail", "juice", "wine", "beer", "cup", "mug", "glass", "barista"},
    5: {"environment", "nature", "forest", "tree", "trees", "mountain", "ocean", "sea", "climate", "ecology", "earth", "conservation"},
    6: {"emotion", "feeling", "happy", "sad", "love", "peace", "mood", "mind", "concept", "abstract", "dream", "fantasy"},
    7: {"food", "dessert", "fruit", "cake", "bakery", "bread", "meal", "dinner", "breakfast", "cooking", "snack", "tasty", "delicious"},
    8: {"graphic", "resource", "vector", "icon", "sticker", "symbol", "pattern", "texture", "template", "banner", "badge", "clipart", "isolated"},
    9: {"hobby", "leisure", "craft", "gaming", "game", "reading", "book", "music", "guitar", "paint", "drawing", "diy", "relaxation"},
    10: {"industry", "factory", "construction", "manufacturing", "engineering", "machine", "tools", "industrial", "warehouse"},
    11: {"landscape", "scenery", "sunset", "sunrise", "sky", "clouds", "valley", "lake", "river", "beach", "coast", "horizon"},
    12: {"lifestyle", "wellness", "fitness", "yoga", "healthy", "daily", "routine", "fashion", "style", "beauty", "cosmetics"},
    13: {"people", "person", "man", "woman", "child", "children", "baby", "family", "portrait", "face", "smile", "crowd"},
    14: {"plant", "flower", "flowers", "botanical", "leaf", "leaves", "rose", "floral", "garden", "succulent", "flora", "bloom"},
    15: {"culture", "religion", "spiritual", "tradition", "traditional", "festival", "temple", "church", "celebration", "folklore"},
    16: {"science", "medicine", "medical", "doctor", "health", "hospital", "laboratory", "research", "dna", "chemistry", "biology"},
    17: {"social", "community", "charity", "society", "diversity", "equality", "volunteer", "protest", "global"},
    18: {"sport", "sports", "football", "soccer", "basketball", "running", "gym", "athlete", "exercise", "workout", "fitness"},
    19: {"technology", "computer", "ai", "digital", "data", "cyber", "internet", "network", "software", "robot", "futuristic"},
    20: {"transport", "transportation", "car", "vehicle", "automobile", "airplane", "flight", "train", "ship", "boat", "traffic"},
    21: {"travel", "tourism", "vacation", "trip", "holiday", "destination", "landmark", "journey", "explore", "tourist"}
}

# Thematic keyword expansions for commercial stock indexing
THEMATIC_EXPANSIONS = {
    "christmas": ["christmas", "xmas", "holiday", "winter", "celebration", "december", "festive", "greeting", "decoration", "ornament", "traditional", "noel", "new year", "season", "gift"],
    "winter": ["winter", "cold", "snow", "snowy", "frost", "seasonal", "ice", "december", "january", "cozy", "weather"],
    "watercolor": ["watercolor", "watercolour", "hand drawn", "painted", "artistic", "illustration", "painting", "brush stroke", "creative", "textured"],
    "cat": ["cat", "kitten", "kitty", "feline", "cute", "pet", "domestic animal", "whiskers", "adorable", "furry", "companion"],
    "dog": ["dog", "puppy", "canine", "cute", "pet", "domestic animal", "adorable", "friendly", "furry", "companion"],
    "coffee": ["coffee", "cafe", "espresso", "cappuccino", "latte", "caffeine", "beverage", "aroma", "morning", "barista", "hot drink", "roast"],
    "flower": ["flower", "floral", "bloom", "blossom", "botanical", "petals", "nature", "summer", "spring", "garden", "natural", "flora"],
    "kitchen": ["kitchen", "interior", "home", "modern", "cooking", "countertop", "design", "furniture", "clean", "appliance", "room"],
    "living_room": ["living room", "interior", "home", "house", "modern", "cozy", "furniture", "sofa", "couch", "decor", "relaxing"],
    "sticker": ["sticker", "badge", "clipart", "emblem", "patch", "cutout", "isolated", "graphic", "die cut", "design element"],
    "vintage": ["vintage", "retro", "classic", "antique", "nostalgia", "aged", "rustic", "old fashioned", "heritage", "traditional"],
    "modern": ["modern", "contemporary", "minimalist", "sleek", "stylish", "clean", "trendy", "elegant", "design"],
    "nature": ["nature", "outdoors", "natural", "organic", "scenic", "environment", "peaceful", "fresh", "earth"],
    "food": ["food", "delicious", "tasty", "gourmet", "fresh", "cooking", "snack", "appetizing", "culinary", "ingredient"],
    "podium": ["podium", "pedestal", "product display", "cosmetic backdrop", "stage", "plinth", "travertine", "minimalist", "studio", "mockup", "e-commerce", "skincare", "packaging", "beige", "shadow"],
    "workspace": ["workspace", "desk", "home office", "remote work", "laptop", "productivity", "minimalist", "flatlay", "copy space", "interior", "business", "startup", "morning light", "oak"],
    "ramadan": ["ramadan", "eid", "islamic", "lantern", "crescent", "festive", "arabesque", "geometric", "gold", "hospitality", "dates", "celebration", "greeting", "middle east", "muslim"],
    "matcha": ["matcha", "green tea", "iced latte", "beverage", "cafe", "ceremonial", "oat milk", "drink", "refreshing", "glass", "ice cubes", "menu", "barista", "healthy"],
    "fintech": ["fintech", "finance", "security", "shield", "banking", "digital payment", "cybersecurity", "isometric", "3d icon", "trust", "investment", "saas", "app", "corporate"],
    "esg": ["sustainability", "esg", "renewable energy", "solar panel", "green energy", "wind turbine", "eco friendly", "climate", "clean tech", "environment", "carbon neutral", "future", "nature"],
    "spa": ["spa", "wellness", "aromatherapy", "essential oil", "eucalyptus", "relaxation", "skincare", "organic", "botanical", "self care", "zen", "linen", "calm", "natural"],
    "abstract": ["abstract", "glassmorphism", "translucent", "gradient", "wave", "ribbon", "futuristic", "technology", "corporate", "hero banner", "presentation", "minimalist", "clean", "backdrop"],
    "lantern": ["lantern", "fanoos", "lunar new year", "ramadan", "eid", "festive", "candlelight", "warm glow", "celebration", "tradition", "hanging", "night", "bokeh"],
    "lunar": ["lunar new year", "chinese new year", "red lantern", "gold coin", "prosperity", "festive", "celebration", "oriental", "crimson", "heritage", "holiday"],
    "sparks": ["sparks", "embers", "gold sparks", "particles", "vfx", "overlay", "black background", "screen blend", "glowing", "slow motion", "confetti", "fire"],
    "smoke": ["smoke", "vapor", "wisps", "fog", "mist", "overlay", "black background", "screen blend", "laminar", "ethereal", "slow motion", "atmospheric"],
    "bokeh": ["bokeh", "light leak", "ambient", "warm glow", "golden", "defocused", "shimmer", "wedding", "celebration", "motion background", "particles"],
    "cybersecurity": ["cybersecurity", "digital network", "data stream", "nodes", "nexus", "futuristic", "technology", "corporate", "blue", "cyan", "cloud", "server"],
    "aerial": ["aerial", "drone", "flyover", "clouds", "mountains", "nordic", "snow", "landscape", "scenic", "horizon", "tranquil", "nature"],
    "drone": ["drone", "aerial", "flyover", "cinematic", "panoramic", "landscape", "clouds", "nature", "scenic", "elevation", "travel"],
    "silk": ["silk", "satin", "fabric", "waves", "flowing", "smooth", "corporate", "navy blue", "luxury", "motion background", "minimalist", "seamless"],
    "liquid": ["liquid metal", "fluid", "waves", "chrome", "champagne gold", "molten", "smooth", "glossy", "motion background", "luxury", "abstract"],
    "overlay": ["overlay", "vfx", "black background", "screen blend", "add blend", "compositing", "effect", "particles", "video editing", "slow motion"],
    "vertical": ["vertical", "reels", "shorts", "mobile", "portrait orientation", "social media", "story", "b-roll", "aesthetic", "cozy"],
    "fire": ["fire", "flames", "embers", "burn", "slow motion", "orange", "warm", "vfx", "overlay", "black background", "heat"],
    "snow": ["snow", "snowflakes", "falling snow", "winter", "cold", "frost", "holiday", "overlay", "black background", "slow motion"],
    "petal": ["petals", "rose petals", "blossom", "falling", "valentine", "spring", "romantic", "slow motion", "pastel", "botanical", "wedding"],
}


class LocalMetadataEngine:
    """Fast, deterministic, offline metadata generator for Adobe Stock."""

    @staticmethod
    def infer_category(text: str, default_id: int = 8) -> Tuple[int, str]:
        """Detect the best Adobe Stock Category (1-21) based on word frequency."""
        words = set(re.findall(r"\b[a-zA-Z]{3,}\b", text.lower()))
        best_id = default_id
        max_matches = 0

        for cat_id, cat_keywords in CATEGORY_KEYWORDS.items():
            matches = len(words.intersection(cat_keywords))
            if matches > max_matches:
                max_matches = matches
                best_id = cat_id

        cat_id = normalize_category_id(best_id)
        return cat_id, ADOBE_STOCK_CATEGORIES[cat_id]

    @staticmethod
    def reconcile_category(cat_id: int, title: str, asset_kind: str = "", event_category: str = "") -> int:
        """
        Cross-check the Vision LLM's category: design resources are Graphic Resources (8), clearly cultural
        titles are Culture and Religion (15), and a vague 8 inside a cultural event batch becomes 15.
        """
        if asset_kind in ("overlay", "texture", "vector_icon"):
            return 8
        if LocalMetadataEngine.infer_category(title)[0] == 15:
            return 15
        if cat_id == 8 and event_category == ADOBE_STOCK_CATEGORIES[15]:
            return 15
        return cat_id

    @staticmethod
    def generate_title(theme_hint: str, asset_type: str = "isolated", max_chars: int = 70) -> str:
        """
        Generate a concise, clean, descriptive stock title.
        Example: 'Cute Watercolor Christmas Cat Illustration'
        """
        # Split tokens
        tokens = [w for w in re.split(r"[_\-\s]+", theme_hint.strip()) if w]
        clean_words = []
        for t in tokens:
            t_low = t.lower()
            if t_low not in FORBIDDEN_KEYWORDS and len(t) > 1:
                clean_words.append(t.capitalize())

        if not clean_words:
            clean_words = ["Stock", "Asset"]

        # Append natural stock descriptor if space permits
        if asset_type == "video":
            descriptor = "Motion Background" if any(w in theme_hint.lower() for w in ("bg", "background", "silk", "bokeh", "nexus", "loop", "wave")) else "Footage"
            existing_end = ("footage", "background", "overlay", "loop", "clip", "video", "b-roll", "scene")
        else:
            # "Graphic"/"Scene" on every title made titles near-identical across the portfolio
            # (Adobe counts overused metadata as similar content), so only isolated files get a
            # factual descriptor and scenes keep their own subject words.
            descriptor = "Isolated" if asset_type == "isolated" else ""
            existing_end = ("illustration", "graphic", "photo", "background", "design", "clipart", "isolated")
        if descriptor and len(" ".join(clean_words)) + len(descriptor) + 1 <= max_chars:
            if clean_words[-1].lower() not in existing_end:
                clean_words.append(descriptor)

        title = " ".join(clean_words)
        title, _ = lint_title(title, max_chars=max_chars)
        return title

    @staticmethod
    def generate_keywords(theme_hint: str, asset_type: str = "isolated", max_count: int = 40) -> List[str]:
        """
        Generate 30 to 45 high-relevance commercial keywords using local thematic taxonomy.
        """
        tokens = [w.lower() for w in re.split(r"[_\-\s]+", theme_hint.strip()) if len(w) > 2]
        keywords: List[str] = []

        # 1. Primary specific tokens
        for t in tokens:
            if t not in FORBIDDEN_KEYWORDS and t not in keywords:
                keywords.append(t)

        # 2. Expand related thematic clusters
        for key, related_list in THEMATIC_EXPANSIONS.items():
            if any(key in t or t in key for t in tokens):
                for rel in related_list:
                    if rel not in keywords and rel not in FORBIDDEN_KEYWORDS:
                        keywords.append(rel)

        # 3. Add asset type specific stock tags
        if asset_type == "isolated":
            # Only tags that are true for every isolated file: "clipart/sticker/decal/illustration"
            # were wrong for photo cut-outs and made every file share the same keyword block.
            type_tags = ["isolated", "white background", "cut out", "single object"]
        elif asset_type == "video":
            type_tags = ["motion background", "footage", "b-roll", "slow motion", "video", "seamless", "copy space", "commercial", "clean", "presentation", "editing", "loop"]
        else:
            type_tags = ["commercial"]

        for tag in type_tags:
            if tag not in keywords:
                keywords.append(tag)

        # 4. Fill common high-traffic stock utility keywords if below 30
        if asset_type == "video":
            generic_fillers = ["corporate", "backdrop", "smooth", "modern", "minimalist", "ambient", "cinematic", "digital", "marketing", "template", "intro", "promo"]
        else:
            # Non-video: pad only up to a small floor; vague fillers rank poorly and repeat on every file
            generic_fillers = ["workspace", "background", "interior", "rendering", "design", "decoration", "object", "concept", "creative", "modern", "copy space", "horizontal", "digital", "style"]
        filler_cap = max_count if asset_type == "video" else min(max_count, 22)
        for f in generic_fillers:
            if len(keywords) >= filler_cap:
                break
            if f not in keywords:
                keywords.append(f)

        cleaned_kw, _ = lint_keywords(keywords, max_count=max_count)
        return cleaned_kw

