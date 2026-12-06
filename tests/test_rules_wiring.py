"""Wiring of adobe_stock_rules into compliance, prompt history and researcher."""

from src.pipeline.compliance import lint_commercial_prompt, lint_video_prompt
from src.pipeline.config import PipelineConfig
from src.pipeline.prompt_history import PromptHistory
from src.pipeline.researcher import apply_style_rotation, niche_drill_line


def test_commercial_lint_runs_rulebook():
    out, warns = lint_commercial_prompt("NASA rocket model on a desk, razor-sharp edges, HDR", asset_type="scene")
    low = out.lower()
    assert "nasa" not in low and "razor" not in low and "hdr" not in low
    assert any("IP" in w for w in warns)


def test_video_lint_runs_rulebook():
    out, _ = lint_video_prompt("breaking news footage of a Pikachu balloon, slow dolly")
    assert "pikachu" not in out.lower() and "breaking news" not in out.lower()


def test_default_max_keywords_is_49():
    assert PipelineConfig().max_keywords == 49


def test_style_rotation_caps_at_three(tmp_path):
    h = PromptHistory(tmp_path / "h.json")
    session = []
    styles = []
    for _ in range(4):
        prompt, style = apply_style_rotation("brass bowl on oak table", "brass bowl", "photo", h, session)
        if prompt is None:
            break
        styles.append(style)
        session.append(h.make_entry("brass bowl", "t", prompt, "scene", style=style))
    assert len(styles) == 3 and len(set(styles)) == 3
    assert h.style_history(session)["brass bowl"] == styles


def test_niche_drill_line():
    assert "tempeh" in niche_drill_line("vegetarian food")
    assert niche_drill_line("unknown thing") == ""
    assert niche_drill_line(None) == ""
