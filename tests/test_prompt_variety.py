"""Variety fixes: banner sheet rotation, cross-event repeat gate, isolated materials, US trends."""
from datetime import date, datetime, timedelta

from src.pipeline.design_assets import DESIGN_FORMAT_ORDER, design_formats_for_count, generic_design_seeds
from src.pipeline.global_events import daily_trend_regions
from src.pipeline.prompt_history import PromptHistory
from src.pipeline.prompt_library import assess_reflective_isolated, pick_isolated_materials


def test_banner_sheet_always_has_banner_and_rotates_other_formats():
    days = [design_formats_for_count(3, seed) for seed in range(739000, 739008)]
    assert all(d[0] == "banner_bg" for d in days)
    assert all(len(set(d)) == 3 for d in days)
    seen = {f for d in days for f in d}
    assert seen == set(DESIGN_FORMAT_ORDER)
    # consecutive days do not get the same pair
    assert days[0] != days[1]


def test_cross_event_repeat_blocks_golden_bokeh_under_new_event(tmp_path):
    h = PromptHistory(tmp_path / "h.json")
    h.add(h.make_entry("subtle golden bokeh dust particles", "Mental Health Month", "x", "design:overlay"))
    # different event name -> old is_duplicate missed it
    assert not h.is_duplicate("Floating golden bokeh and ember particles", "Lunar New Year", "y", "design:overlay")
    assert h.is_cross_event_repeat("Floating golden bokeh and ember particles", "design:overlay")
    assert h.is_cross_event_repeat("Lavender and teal bokeh orbs", "design:overlay")
    assert h.is_cross_event_repeat("falling winter ice crystal dust", "design:overlay") is None
    # other formats are independent
    assert h.is_cross_event_repeat("golden bokeh banner", "design:banner_bg") is None


def test_overused_motif_rests_only_for_a_while(tmp_path):
    h = PromptHistory(tmp_path / "h.json")
    e = h.make_entry("soft bokeh orbs", "Old Event", "x", "design:overlay")
    e["date"] = (datetime.now() - timedelta(days=40)).isoformat(timespec="seconds")
    h.add(e)
    assert h.is_cross_event_repeat("warm bokeh over snowfall", "design:overlay") is None


def test_isolated_materials_rotate_and_skip_recent():
    a = pick_isolated_materials(3, 739000)
    b = pick_isolated_materials(3, 739001)
    assert len(set(a)) == 3 and a != b
    picked = pick_isolated_materials(3, 0, ["matte terracotta ketupat mold"])
    assert not any("terracotta" in m for m in picked)


def test_reflective_isolated_flagged_but_negations_ignored():
    assert assess_reflective_isolated("Polished solid brass traditional round coin")
    assert assess_reflective_isolated("hammered brass sphere, rich warm metallic patina")
    assert not assess_reflective_isolated("matte ceramic jar, non-reflective, no glossy or shiny surfaces")


def test_trend_regions_always_include_us():
    for k in range(10):
        r = daily_trend_regions(today=date(2026, 12, 1) + timedelta(days=k), n=2)
        assert r[0] == "US" and len(set(r)) == 2
    assert daily_trend_regions(today=date(2026, 12, 1)) != daily_trend_regions(today=date(2026, 12, 2))


def test_generic_design_seeds_have_variety_without_bokeh():
    seeds = generic_design_seeds("Lunar New Year")
    for fmt, items in seeds.items():
        assert len(items) >= 3, fmt
    assert not any("bokeh" in s for s in seeds["overlay"])


class _FakeLLM:
    def __init__(self, prompts):
        self.prompts = prompts
        self.user_prompts = []

    def available_text_providers(self):
        return ["fake"]

    def generate_json_text(self, system_prompt, user_prompt, log_callback=print):
        self.user_prompts.append(user_prompt)
        return {"prompts": self.prompts}, "fake"


def test_llm_golden_bokeh_overlay_skipped_on_second_day(tmp_path, monkeypatch):
    from src.pipeline import researcher as R

    monkeypatch.setattr(R, "fetch_google_trends_rss", lambda geo, max_items=6: [])
    bokeh = {
        "asset_type": "design", "design_format": "overlay", "subject": "golden bokeh dust particles",
        "prompt": "Golden bokeh dust particles evenly spread on a pure solid black background (#000000), "
                  "Screen blend, no text, no logos, no watermarks",
    }
    polished = {
        "asset_type": "isolated", "subject": "polished solid brass coin",
        "prompt": "A polished solid brass coin centered on flat pure solid white background (#FFFFFF), no text",
    }
    out_dir = tmp_path / "prompts"
    day1 = date(2026, 12, 16)
    # find a day whose rotation includes overlay, then the next day that includes it again
    overlay_days = [d for d in (day1 + timedelta(days=k) for k in range(8))
                    if "overlay" in design_formats_for_count(3, d.toordinal())]
    llm = _FakeLLM([bokeh, polished])
    res1 = R.HighDemandResearcher(llm_router=llm).run_unified_event_research(
        output_dir=out_dir, events_count=1, per_type_count=2, design_per_event=3, isolated_per_event=3,
        today=overlay_days[0], log_callback=lambda *_: None,
    )
    llm2 = _FakeLLM([dict(bokeh, subject="lavender and teal bokeh orbs",
                          prompt=bokeh["prompt"].replace("Golden bokeh dust particles", "Lavender and teal bokeh orbs")), polished])
    logs = []
    res2 = R.HighDemandResearcher(llm_router=llm2).run_unified_event_research(
        output_dir=out_dir, events_count=1, per_type_count=2, design_per_event=3, isolated_per_event=3,
        today=overlay_days[1], log_callback=logs.append,
    )
    d1 = [p["subject"] for ev in res1["events"] for p in ev["design"]]
    d2 = [p["subject"] for ev in res2["events"] for p in ev["design"]]
    assert "golden bokeh dust particles" in d1
    assert not any("bokeh" in s for s in d2)
    assert any("Skipped repeated overlay" in str(line) for line in logs)
    iso = [p["subject"] for ev in res2["events"] for p in ev["isolated"]]
    assert "polished solid brass coin" not in iso and len(iso) == 3
    assert "ISOLATED MATERIAL ASSIGNMENT" in llm2.user_prompts[0]
    assert "golden bokeh dust particles" in llm2.user_prompts[0]  # shown as a look to avoid
