from src.pipeline.adobe_stock_rules import (
    ADOBE_MAX_KEYWORDS,
    adobe_content_type,
    assess_ai_artifact_risk,
    audit_metadata,
    audit_prompt,
    find_ip_terms,
    rewrite_overprocessing_terms,
    upscale_risk,
    video_upscale_risk,
)


def test_overprocessing_words_rewritten():
    out, warns = rewrite_overprocessing_terms(
        "brass bowl, razor-sharp edges, crisp micro-texture, high tonal contrast, 8k, HDR"
    )
    low = out.lower()
    for bad in ("razor", "micro-texture", "tonal contrast", "8k", "hdr"):
        assert bad not in low
    assert "natural sharp focus" in low
    assert len(warns) >= 4


def test_ip_terms_in_prompt_removed():
    out, warns = audit_prompt("NASA astronaut helmet next to a Pikachu plush, breaking news photo")
    low = out.lower()
    assert "nasa" not in low and "pikachu" not in low and "breaking news" not in low
    assert any("IP" in w for w in warns)


def test_common_words_not_false_positive():
    assert find_ip_terms("frozen berries and peanuts in a bowl, sonic toothbrush") == []


def test_artifact_risk_detected_and_negation_ignored():
    risks = assess_ai_artifact_risk("woman's hands holding a knitted scarf with confetti")
    assert any("hands" in r for r in risks)
    assert any("handcraft" in r for r in risks)
    assert any("confetti" in r for r in risks)
    assert assess_ai_artifact_risk("ceramic mug on white, no text, no logos") == []


def test_metadata_audit_caps_and_cleans():
    kws = ["Ceramic Mug", "ceramic mug", "AI generated", "Midjourney", "illustration", "breakfast"] + [
        f"kw{i}" for i in range(60)
    ]
    title, out, warns = audit_metadata(
        "Ceramic mug, AI generated, on a white background for a cozy breakfast menu design layout today",
        kws,
        content_type="photo",
    )
    assert "ai generated" not in title.lower() and "," not in title
    assert len(title) <= 70
    assert len(out) == ADOBE_MAX_KEYWORDS
    assert out[0] == "ceramic mug"
    assert "ai generated" not in out and "midjourney" not in out and "illustration" not in out
    assert warns


def test_ai_concept_keyword_allowed():
    _, out, _ = audit_metadata("Server room concept", ["artificial intelligence", "data center"])
    assert "artificial intelligence" in out


def test_content_type():
    assert adobe_content_type("isolated", "red apple on pure white") == "Photos"
    assert adobe_content_type("scene", "3D clay icon of a rocket") == "Illustrations"
    assert adobe_content_type("pattern") == "Illustrations"


def test_upscale_risk():
    assert upscale_risk(1024, 1024, 4096, 4096)  # 1 MP x4 -> both warnings
    assert len(upscale_risk(1024, 1024, 4096, 4096)) == 2
    assert upscale_risk(2048, 2048, 3000, 3000) == []
    assert video_upscale_risk(1080, 2160)
    assert video_upscale_risk(2160, 2160) is None


def test_style_rotation_respects_similar_limit():
    from src.pipeline.adobe_stock_rules import pick_styles

    a = pick_styles("red apple", "illustration", n=2)
    assert len(a) == 2 and a == pick_styles("red apple", "illustration", n=2)  # stable
    b = pick_styles("red apple", "illustration", n=5, used={"red apple": a})
    assert len(b) == 1 and b[0] not in a  # 3 total max
    assert pick_styles("red apple", n=3, used={"red apple": a + b}) == []


def test_drill_niche_goes_to_atom_level():
    from src.pipeline.adobe_stock_rules import drill_niche

    atoms = drill_niche("food")
    assert "tempeh and quinoa lunch box for office workers" in atoms
    assert drill_niche("vegetarian food") == ["tempeh and quinoa lunch box for office workers"]
    assert drill_niche("unknown topic") == []
