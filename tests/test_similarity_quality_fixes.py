"""Guards against Adobe Stock 'Similar content' and 'Quality issues' refusals."""
from pathlib import Path

from src.pipeline.adobe_stock_rules import (
    SATURATION_PROMPT_LINE,
    STYLE_VARIANTS,
    assess_saturation,
    page_one_avoid_line,
    pick_styles,
    upscaled_output_target_mp,
)
from src.pipeline.dedup import PortfolioIndex
from src.pipeline.local_metadata import LocalMetadataEngine


def test_generic_clichés_are_flagged_as_saturated():
    for subj in (
        "red christmas ornament",
        "kraft gift box with red ribbon",
        "halved ripe avocado with the pit",
        "abstract blue gradient wave background",
        "orange pumpkin with a curled green stem",
    ):
        assert assess_saturation(subj), subj


def test_specific_subjects_pass_saturation_guard():
    for subj in (
        "Ukrainian straw Christmas ornament",
        "hand-blown Polish glass bauble with folk pattern",
        "Filipino capiz-shell parol star lantern",
        "heart rate monitor on wrist",
        "sourdough starter jar",
        "centrifugal impeller inspection",
    ):
        assert assess_saturation(subj) == [], subj


def test_page_one_line_tells_llm_to_avoid_not_copy():
    line = page_one_avoid_line()
    assert "do not" in line.lower()
    assert "SIMILARITY" in SATURATION_PROMPT_LINE.upper()


def test_isolated_viewpoints_rotate():
    views = STYLE_VARIANTS["isolated_view"]
    assert len(set(views)) >= 5
    first = pick_styles("brass diya lamp", "isolated_view", n=1)
    assert first and first[0] in views
    second = pick_styles("brass diya lamp", "isolated_view", n=1, used={"brass diya lamp": first})
    assert second and second[0] != first[0]


def test_isolated_prompt_gets_camera_view():
    from src.pipeline.researcher import apply_style_rotation

    class _History:
        def style_history(self, extra_pool=None):
            return {}

    out, view = apply_style_rotation(
        "brass diya lamp isolated on white", "brass diya lamp", "isolated_view", _History(), [], label="Camera view"
    )
    assert view in STYLE_VARIANTS["isolated_view"]
    assert out.endswith(f"Camera view: {view}")
    scene, style = apply_style_rotation("cozy cabin", "cozy cabin", "photo", _History(), [])
    assert ". Style: " in scene and style


def test_upscaled_files_stay_near_adobe_floor():
    assert upscaled_output_target_mp(2.5, "scene", 9.0) == 4.8
    assert upscaled_output_target_mp(2.5, "isolated", 9.0) == 7.0
    assert upscaled_output_target_mp(5.0, "scene", 9.0) == 9.0  # native >= 4 MP keeps full size
    assert upscaled_output_target_mp(0.0, "scene", 9.0) == 9.0  # unknown source size: unchanged


def test_local_metadata_has_no_identical_boilerplate():
    kws = LocalMetadataEngine.generate_keywords("brass diya lamp", "isolated", max_count=40)
    for bad in ("clipart", "sticker", "decal", "illustration", "wallpaper", "beautiful"):
        assert bad not in kws
    assert {"brass", "diya", "lamp", "isolated", "white background"} <= set(kws)
    assert not LocalMetadataEngine.generate_title("modern luxury kitchen interior", "scene").endswith("Scene")
    assert "Graphic" not in LocalMetadataEngine.generate_title("brass diya lamp", "isolated")


def test_portfolio_catches_same_title_and_same_top_keywords(tmp_path: Path):
    idx = PortfolioIndex(tmp_path / ".portfolio_index.json")
    top = ["christmas", "ornament", "red", "holiday", "xmas", "festive", "decoration", "bauble", "winter", "tree"]
    idx.record_asset("a.png", "b1", keywords=top + ["glass"], title="Red Christmas Ornament Isolated")
    assert idx.find_title_overlap("Red Christmas Ornament isolated") is not None
    assert idx.find_title_overlap("Ukrainian Straw Star Ornament") is None
    other = ["christmas", "ornament", "holiday", "xmas", "festive", "decoration", "straw", "ukrainian", "folk", "star"]
    match = idx.find_top_keyword_overlap(other, top_n=10, min_shared=6)
    assert match is not None and len(match[1]) == 6
    assert idx.find_top_keyword_overlap(["brass", "diya", "lamp", "oil", "diwali", "india"], min_shared=6) is None
    # title survives an update that omits it
    idx.record_asset("a.png", "b1", keywords=top)
    assert idx.entries[0]["title"] == "Red Christmas Ornament Isolated"
