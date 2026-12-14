"""Sales import, demand-weighted events, semantic dedup, upload spacing, title/keyword rules."""

import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

from src.pipeline.adobe_stock_rules import align_keywords_with_title
from src.pipeline.compliance import smart_truncate_title
from src.pipeline.config import load_config
from src.pipeline.global_events import EventHistory, select_daily_global_events
from src.pipeline.llm_router import FreeTierLLMRouter
from src.pipeline.local_metadata import LocalMetadataEngine
from src.pipeline.outcomes import ReviewOutcomes
from src.pipeline.postprocess import tight_crop_rgba
from src.pipeline.prompt_history import PromptHistory
from src.pipeline.sales import (
    DemandModel,
    build_keyword_performance,
    import_sales,
    parse_adobe_counts,
    parse_money,
    parse_sales_text,
    prioritize_keywords,
    rpa_by,
    split_evenly_weighted,
)
from src.pipeline.semantic_audit import SemanticAuditor
from src.pipeline.uploader import AdobeSFTPUploader, StaggeredUploadState, split_into_staggered_batches


def test_title_never_ends_mid_word_or_mid_phrase():
    assert smart_truncate_title("Glowing nodes and wave lines on dark background", 40) == "Glowing nodes and wave lines"
    assert smart_truncate_title("Brass lantern with palm leaf", 70) == "Brass lantern with palm leaf"


def test_alignment_reorders_without_adding_or_dropping():
    kws = ["decor", "stone podium", "beige podium", "travertine", "palm shadow"]
    out, _ = align_keywords_with_title("Travertine stone podium with palm shadow", kws)
    assert sorted(out) == sorted(kws)
    assert out[:3] == ["stone podium", "palm shadow", "travertine"]
    assert align_keywords_with_title("Red kite", ["boat"]) == (["boat"], [])


def test_crop_widens_margin_instead_of_shrinking_below_floor():
    arr = np.zeros((2400, 2400, 4), np.uint8)
    arr[1000:1200, 1000:1200] = 255
    out = tight_crop_rgba(Image.fromarray(arr, "RGBA"), min_megapixels=4.0)
    assert out.width * out.height >= 4_000_000
    assert np.count_nonzero(np.array(out)[:, :, 3]) == 200 * 200


def test_money_formats():
    assert [parse_money(x) for x in ("$1,234.50", "US$ 0,66", "1.234,50", "2,000", "0.33", "")] == [
        1234.5, 0.66, 1234.5, 2000.0, 0.33, 0.0]


def test_sales_parsers():
    rows = parse_sales_text("Filename,Title,Downloads,Earnings\na.png,A,2,$1.50\na.png,A,1,$0.50\nb.jpg,B,0,0\n")
    assert [(r["filename"], r["downloads"], r["revenue"]) for r in rows] == [("a.png", 3, 2.0), ("b.jpg", 0, 0.0)]
    assert parse_sales_text("Title\tEarnings\nRed lamp\t$0.99\nRed lamp\t$0.99")[0]["downloads"] == 2
    assert parse_sales_text("a.png 4 $3.30")[0]["revenue"] == 3.3
    assert parse_sales_text("nothing here") == []


def _outcomes(tmp_path):
    o = ReviewOutcomes.for_base_dir(tmp_path)
    old = datetime.now() - timedelta(days=90)
    for batch, kw in (("ramadan_kareem", "brass lantern"), ("holi_festival", "powder")):
        for i in range(8):
            o.record_upload(f"{batch}_{i}.png", "isolated", batch, title=f"{batch} {i}", when=old, keywords=[kw, "shared"])
    return o


def test_sales_import_is_idempotent_and_feeds_scores(tmp_path):
    o = _outcomes(tmp_path)
    text = "filename,downloads,earnings\n" + "\n".join(f"ramadan_kareem_{i}.png,2,1.00" for i in range(4))
    portfolio = [{"filename": "old.png", "batch": "ramadan_kareem_fx", "title": "Old one", "keywords": ["brass lantern"]}]
    for _ in range(2):
        res = import_sales(o, parse_sales_text(text + "\nold.png,1,0.50\nghost.png,1,1"), portfolio)
    assert res == {"matched": 5, "unmatched": ["ghost.png"]}
    best = rpa_by(o, "batch")[0]
    assert best[0] == "ramadan_kareem" and best[1]["assets"] == 9 and best[1]["revenue"] == 4.5
    assert o.data["ramadan_kareem_0.png"]["status"] == "accepted"
    assert o.data["ramadan_kareem_7.png"]["status"] == "pending"

    o.save()
    model = DemandModel.load([tmp_path / "prompts", tmp_path])
    assert model.score({"folder_slug": "ramadan_kareem"}) > 80 > model.score({"folder_slug": "holi_festival"})
    assert model.score({"folder_slug": "other"}) == 80
    assert "ramadan_kareem" in model.prompt_line() and "Never sold (change angle or skip): holi_festival" in model.prompt_line()

    perf = build_keyword_performance(o)
    kws = ["a", "b", "c", "d", "e", "powder", "new", "brass lantern"]
    assert prioritize_keywords(kws, perf) == ["a", "b", "c", "d", "e", "brass lantern", "new", "powder"]


def test_unsold_new_uploads_do_not_count_as_failures(tmp_path):
    o = ReviewOutcomes.for_base_dir(tmp_path)
    o.record_upload("new.png", batch="x", keywords=["k"])
    assert build_keyword_performance(o) == {} and DemandModel(o).prompt_line() == ""


def test_adobe_counts_formats_and_effect():
    c = parse_adobe_counts("brass lantern, 4000, 1000\nholi powder\t1,250,000\t300,000\nnote only\nceramic mug, 12,345")
    assert c == {
        "brass lantern": {"results": 4000, "genai": 1000},
        "holi powder": {"results": 1250000, "genai": 300000},
        "ceramic mug": {"results": 12345, "genai": 0},
    }
    m = DemandModel(counts=c)
    assert m.score({"name_tpl": "Brass lantern night"}) > m.score({"name_tpl": "Holi powder"})


def test_events_are_drawn_by_score_and_stable_within_a_day():
    favourite = lambda s: 100.0 if s["event_id"] == "holi_colors" else 62.0  # noqa: E731
    start = date(2026, 12, 1)
    picks = Counter(
        e["event_id"] for d in range(30)
        for e in select_daily_global_events(2, today=start + timedelta(days=d), score_fn=favourite)
    )
    assert picks.most_common(1)[0][0] == "holi_colors" and len(picks) > 5
    assert select_daily_global_events(2, today=start) == select_daily_global_events(2, today=start)


def test_cooldown_depends_on_score(tmp_path):
    h = EventHistory(tmp_path / "e.json")
    h.record("x", "X", when=datetime.now() - timedelta(days=30))
    h.record("y", "Y", when=datetime.now() - timedelta(days=50))
    h._prune()
    assert not h.in_cooldown("x", 95) and h.in_cooldown("x", 80)
    assert not h.in_cooldown("y", 80) and h.in_cooldown("y", 50)


def test_prompt_allocation_keeps_total():
    assert split_evenly_weighted(2, [90, 60]) == [3, 1]
    assert split_evenly_weighted(2, [80, 80]) == [2, 2]
    assert split_evenly_weighted(1, [90, 60]) == [1, 1]


def test_same_meaning_prompt_is_duplicate(tmp_path):
    vec = {"brass lantern": [1.0, 0.0], "golden metal lamp": [0.99, 0.05], "wool scarf": [0.0, 1.0]}
    kw = dict(theme="t", raw_prompt="", asset_type="isolated")
    for embed, expected in ((vec.get, True), (None, False)):
        h = PromptHistory(tmp_path / "none.json", embed_text=embed)
        h.add(h.make_entry("brass lantern", **kw))
        assert h.is_duplicate("golden metal lamp", **{**kw, "theme": "u"}) is expected
        assert not h.is_duplicate("wool scarf", **{**kw, "theme": "u"})


def test_semantic_duplicate_scope():
    now = datetime.now().isoformat()
    entries = [{"batch": "b1", "filename": f"{i}.png", "clip_vec": [1.0, 0.0], "date": now} for i in range(3)]
    a = SemanticAuditor(enabled=False)
    assert a.find_semantic_duplicate([1.0, 0.0], entries, exclude_batch="b1") is None
    assert a.find_semantic_duplicate([1.0, 0.0], entries, exclude_batch="b2") is not None
    assert a.count_recent_concept([1.0, 0.0], entries, 0.85, exclude=("b1", "0.png")) == 2


def _result_file(base: Path, batch: str, name: str):
    d = base / batch / "result"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(name.encode())
    return d / name, d / "manifest.json"


def test_upload_days_limit_event_and_concept(tmp_path):
    pending = [_result_file(tmp_path, b, f"{b}{i}.png") for b in ("aa", "aa_fx", "bb") for i in range(2)]
    days = split_into_staggered_batches(pending, max_per_day=5, max_per_event=2)
    assert sum(len(d) for d in days) == 6
    assert all(sum(f.name.startswith("aa") for f, _ in d) <= 2 for d in days)
    # Two files of 'aa' went out earlier today: only 'bb' may follow
    first = split_into_staggered_batches(pending[1:], max_per_day=5, max_per_event=1, already_today=pending[:1])[0]
    assert [f.name[:2] for f, _ in first] == ["bb"]

    (tmp_path / ".portfolio_index.json").write_text(json.dumps({"entries": [
        {"batch": b, "filename": n, "title": "Brass lantern glowing"} for b, n in (("aa", "aa0.png"), ("bb", "bb0.png"))]}))
    planned = AdobeSFTPUploader(load_config()).plan_days(tmp_path, pending, 5)
    assert not any({"aa0.png", "bb0.png"} <= {f.name for f, _ in d} for d in planned)


def test_second_run_same_day_does_not_bypass_event_cap(tmp_path):
    for i in range(3):
        _result_file(tmp_path, "aa", f"aa{i}.png")
    up = AdobeSFTPUploader(load_config())
    up.username = up.password = "test"
    sent = []

    def fake(batch, log_callback=print):
        from src.pipeline.manifest import ManifestManager, calculate_file_hash
        for f, m in batch:
            ManifestManager(m).mark_uploaded(calculate_file_hash(f), f.name)
        sent.append([f.name for f, _ in batch])
        return len(batch), 0, sent[-1]

    up._upload_batch_paramiko = up._upload_batch_curl = fake
    quiet = lambda *_: None  # noqa: E731
    up.upload_pending(tmp_path, staggered=True, log_callback=quiet)
    assert len(StaggeredUploadState(tmp_path / ".upload_schedule_state.json").files_in_window()) == 2
    second = up.upload_pending(tmp_path, staggered=True, log_callback=quiet)
    assert second["deferred"] and sent == [["aa0.png", "aa1.png"]]


def test_category_cross_check():
    fix = LocalMetadataEngine.reconcile_category
    assert fix(7, "Snow particles", "overlay") == 8
    assert fix(7, "Traditional temple festival lamp", "isolated") == 15
    assert fix(8, "Brass lamp", "isolated", "Culture and Religion") == 15
    assert fix(7, "Pumpkin pie", "isolated", "Culture and Religion") == 7


def test_qc_model_is_tried_first_then_lite(monkeypatch):
    r = FreeTierLLMRouter(gemini_model="lite", gemini_fallback_models=[], min_delay_sec=0)
    r.gemini_key, tried = "k", []
    monkeypatch.setattr(r, "available_vision_providers", lambda: ["gemini"])

    def call(**kw):
        tried.append(kw["model_override"])
        if kw["model_override"] == "strong":
            raise RuntimeError("429 resource_exhausted")
        return '{"passed": true}'

    monkeypatch.setattr(r, "_call_gemini", call)
    assert r.analyze_image_json(b"x", "s", "u", gemini_model="strong")[0] == {"passed": True}
    assert tried == ["strong", "lite"]


def test_low_resolution_photo_rejected_but_icon_kept(tmp_path):
    from src.pipeline.coordinator import PipelineCoordinator

    cfg = load_config()
    cfg.base_dir, cfg.prompts_dir = tmp_path, tmp_path / "prompts"
    cfg.enable_ai_qa = cfg.enable_vision_metadata = cfg.semantic_audit_enabled = False
    cfg.enforce_batch_diversity = cfg.remove_bg = False
    cfg.skip_upscale = True
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "prompts_2026-12-01_100000.json").write_text(json.dumps({"prompts": [{
        "asset_type": "vector_icon", "design_format": "vector_icon", "subject": "flat kettle icon", "theme": "kettle",
        "folder_slug": "icon_batch", "suggested_filename": "flat_kettle_icon.png", "prompt": "flat kettle icon"}]}))
    noise = np.random.default_rng(0).integers(0, 255, (1000, 1000, 3), np.uint8)
    logs = []
    for batch, name in (("photo_batch", "wood_table"), ("icon_batch", "flat_kettle_icon")):
        raw = tmp_path / batch / "raw"
        raw.mkdir(parents=True)
        Image.fromarray(noise).save(raw / f"{name}.png")
        coord = PipelineCoordinator(cfg)
        coord.log = lambda m="", b=batch: logs.append((b, str(m)))
        coord.process_batch_folder(tmp_path / batch, asset_type="auto")
    rejected = {b for b, m in logs if "Source resolution REJECTED" in m}
    assert rejected == {"photo_batch"}


def test_cross_batch_lookalike_is_moved_to_rejected_similar(tmp_path):
    from src.pipeline.coordinator import PipelineCoordinator

    cfg = load_config()
    cfg.base_dir, cfg.prompts_dir = tmp_path, tmp_path / "prompts"
    cfg.enable_ai_qa = cfg.enable_vision_metadata = cfg.enable_quantitative_qc = False
    cfg.enforce_batch_diversity = cfg.remove_bg = False
    cfg.skip_upscale = True
    x, y = np.meshgrid(np.arange(2400), np.arange(2000))
    checker = np.where(((x // 60 + y // 60) % 2)[..., None] == 0, [190, 150, 90], [60, 80, 120]).astype(np.uint8)
    for similar, expected in ((True, "rejected_similar"), (False, "result")):
        base = tmp_path / str(similar)
        raw = base / "new" / "raw"
        raw.mkdir(parents=True)
        Image.fromarray(checker).save(raw / "wood_table.png")
        cfg.base_dir = base
        (base / ".portfolio_index.json").write_text(json.dumps({"entries": [
            {"filename": "o.jpg", "batch": "old", "clip_vec": [1.0, 0.0], "date": "2026-01-01"}]}))
        coord = PipelineCoordinator(cfg)
        coord.semantic_auditor.embed_image = lambda p, v=[1.0, 0.0] if similar else [0.0, 1.0]: v
        coord.semantic_auditor.score_keywords_relevance = lambda *a, **k: []
        coord.process_batch_folder(base / "new", asset_type="scene")
        assert [p.parent.name for p in (base / "new").rglob("*.jpg") if "contact" not in p.name] == [expected]
