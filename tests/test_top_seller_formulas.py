"""Top-seller formulas (Adobe Stock 'Recent top sellers' Dec 7-13 2026) -> event-adapted prompts."""

from src.pipeline.design_assets import DESIGN_FORMATS
from src.pipeline.prompt_library import validate_single_prompt
from src.pipeline.top_seller_formulas import (
    TOP_SELLER_FORMULAS,
    TOP_SELLER_OBSERVED,
    TOP_SELLER_PROMPT_LINE,
    TOP_SELLER_SOURCE,
    adaptation_for,
    top_seller_design_options,
    top_seller_event_line,
    top_seller_video_options,
)
from src.pipeline.video_prompt_library import assess_video_qa_risk

def _all_events():
    """Every catalog event (hydrated), every evergreen demand niche, plus free-text custom niches."""
    from datetime import date

    from src.pipeline.global_events import (
        GLOBAL_EVENTS_CATALOG,
        _custom_niche_event,
        _demand_niche_events,
        _hydrate_event,
    )

    ref = date(2026, 12, 18)
    evs = [_hydrate_event(spec, ref) for spec in GLOBAL_EVENTS_CATALOG]
    evs += _demand_niche_events(ref)
    evs += [_custom_niche_event(n, ref) for n in ("St. Patrick's Day 2027", "Pet Wellness", "Tax Season")]
    return evs


TARGET_EVENTS = _all_events()


def _catalog(event_id):
    return next(e for e in TARGET_EVENTS if e["event_id"] == event_id)


def test_every_observed_top_seller_maps_to_a_formula():
    assert len(TOP_SELLER_OBSERVED) == 8
    for obs in TOP_SELLER_OBSERVED:
        assert obs["formula"] in TOP_SELLER_FORMULAS
    for f in TOP_SELLER_FORMULAS.values():
        assert f["design_format"] in DESIGN_FORMATS


def test_no_hardcoded_event_list():
    """Formulas must be event-agnostic: no event ids or holiday names baked into the module code."""
    import inspect

    from src.pipeline import top_seller_formulas as T
    from src.pipeline.global_events import GLOBAL_EVENTS_CATALOG

    code = inspect.getsource(T).split('"""', 2)[2]  # skip the module docstring
    for spec in GLOBAL_EVENTS_CATALOG:
        assert spec["event_id"] not in code
    for word in ("valentine", "easter", "patrick", "mother", "christmas", "halloween"):
        assert word not in code.lower().replace("christmas/new year look", "")


def test_fills_follow_each_events_own_data():
    palettes = {}
    for ev in TARGET_EVENTS:
        fill = adaptation_for(ev)
        assert all(v and "{" not in v for v in fill.values()), ev["event_id"]
        palettes[ev["event_id"]] = (fill["color"], fill["wash"], fill["motifs"])
    # different events get different looks (not one fixed template)
    assert len(set(palettes.values())) >= len(palettes) * 0.8
    val = next(e for e in TARGET_EVENTS if e["event_id"] == "valentines_romance")
    assert adaptation_for(val)["color"] in ("pink", "red", "deep red", "crimson")


def test_design_prompts_pass_validator_for_all_events():
    for ev in TARGET_EVENTS:
        opts = top_seller_design_options(ev)
        assert {"banner_bg", "texture", "vector_icon"} <= set(opts)
        for fmt, items in opts.items():
            for subject, prompt in items:
                issues = validate_single_prompt({"asset_type": fmt, "subject": subject, "prompt": prompt})
                assert issues == [], (ev["name"], fmt, subject, issues)
                assert "{" not in prompt and "no text" in prompt


def test_videos_are_static_and_veo_qa_safe():
    for ev in TARGET_EVENTS:
        vids = top_seller_video_options(ev)
        assert len(vids) == 5
        for v in vids:
            assert "Locked-off" in v["prompt"]
            assert assess_video_qa_risk(v["prompt"]) == [], (ev["name"], v["formula"])
            assert "glove" not in v["prompt"]  # never hands in video


def test_prompt_lines_name_source_and_event():
    assert "Recent top sellers" in TOP_SELLER_SOURCE
    assert "copy space" in TOP_SELLER_PROMPT_LINE and "never bake in greeting text" in TOP_SELLER_PROMPT_LINE
    for ev in TARGET_EVENTS:
        line = top_seller_event_line(ev)
        assert ev["name"] in line and "{" not in line


def test_offline_event_research_uses_top_seller_design_and_video(tmp_path):
    """End-to-end offline (no LLM key): design + video slots start from top-seller formulas, volume unchanged."""
    from datetime import date

    from src.pipeline.llm_router import FreeTierLLMRouter
    from src.pipeline.researcher import HighDemandResearcher

    router = FreeTierLLMRouter()
    for k in ("gemini_key", "groq_key", "nvidia_key", "github_key", "openrouter_key"):
        setattr(router, k, "")
    res = HighDemandResearcher(llm_router=router).run_unified_event_research(
        output_dir=tmp_path,
        events_count=1,
        per_type_count=3,
        niche_focus="Valentine's Day 2027",
        today=date(2026, 12, 18),
        log_callback=lambda *_: None,
    )
    assert res["count"] == 9 + 5  # production volume unchanged
    ev = res["events"][0]
    design = ev["design"]
    assert len(design) == 5
    prefixes = [f["prompt"].split("{", 1)[0][:40] for f in TOP_SELLER_FORMULAS.values()]
    formula_formats = {f["design_format"] for f in TOP_SELLER_FORMULAS.values()}
    for d in design:
        if d["design_format"] in formula_formats:  # overlay / decor_png keep the event's own seeds
            assert any(d["prompt"].startswith(p) for p in prefixes), d["prompt"][:80]
    ts_video_subjects = {v["subject"] for v in top_seller_video_options(_catalog("valentines_romance"))}
    assert ev["video"][0]["subject"] in ts_video_subjects
