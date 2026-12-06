"""Tests for Tasks 2-3: Market Signal Engine, Hard Quota/Rate Guard, Cache, and Niche Filter."""

from __future__ import annotations

import io
import urllib.error
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.pipeline.config import load_config
from src.pipeline.market_signals import (
    MarketSignalClient,
    ProviderLimit,
    QuotaGuard,
    filter_and_rank_niches,
    format_market_brief,
    format_quota_report,
    normalize_query,
    score_market_signal,
)
from src.pipeline.researcher import HighDemandResearcher


class _FakeClock:
    def __init__(self, start: float = 1_780_000_000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def test_normalize_query_strips_noise():
    assert normalize_query("Solar Panel Inspection & Maintenance!") == "solar panel inspection maintenance"
    assert normalize_query("  Q1 Corporate Finance and Fresh Start Goals ") == "q1 corporate finance fresh"


def test_score_market_signal_high_demand_low_supply_beats_saturated():
    niche_good = score_market_signal(
        query="solar panel inspection",
        provider="pixabay",
        media_type="photo",
        total_results=450,
        sample_size=20,
        avg_downloads=12_000.0,
        avg_views=85_000.0,
    )
    niche_saturated = score_market_signal(
        query="sunset landscape",
        provider="pixabay",
        media_type="photo",
        total_results=900_000,
        sample_size=20,
        avg_downloads=80.0,
        avg_views=500.0,
    )
    assert niche_good.verdict == "strong"
    assert niche_saturated.verdict == "weak"
    assert niche_good.opportunity_score > niche_saturated.opportunity_score + 30


def test_quota_guard_enforces_minute_hour_day_month_and_persists(tmp_path: Path):
    clock = _FakeClock()
    ledger = tmp_path / ".market_signal_quota.json"
    tight = {
        "pixabay": ProviderLimit(
            min_interval_sec=1.0,
            max_per_minute=2,
            max_per_hour=3,
            max_per_day=4,
            max_per_month=5,
        )
    }
    qg = QuotaGuard(ledger, limits=tight, now_fn=clock)

    # 1st & 2nd allowed within same minute
    ok, _, _ = qg.check("pixabay")
    assert ok
    qg.record_request("pixabay")
    clock.advance(2.0)
    ok, _, _ = qg.check("pixabay")
    assert ok
    qg.record_request("pixabay")

    # 3rd in same minute blocked by per-minute cap (2/2)
    clock.advance(2.0)
    ok, reason, _ = qg.check("pixabay")
    assert not ok
    assert "per-minute cap" in reason

    # Advance past 1 minute -> 3rd request allowed, 4th blocked by hourly cap (3/3)
    clock.advance(65.0)
    ok, _, _ = qg.check("pixabay")
    assert ok
    qg.record_request("pixabay")
    clock.advance(65.0)
    ok, reason, _ = qg.check("pixabay")
    assert not ok
    assert "hourly cap" in reason

    # Advance past 1 hour -> 4th allowed, 5th blocked by daily cap (4/4)
    clock.advance(3700.0)
    ok, _, _ = qg.check("pixabay")
    assert ok
    qg.record_request("pixabay")

    # Reload from disk (simulate process restart) -> daily cap MUST still block!
    qg_reloaded = QuotaGuard(ledger, limits=tight, now_fn=clock)
    clock.advance(3700.0)
    ok, reason, _ = qg_reloaded.check("pixabay")
    assert not ok
    assert "daily cap" in reason

    # Advance to next UTC day -> 5th allowed, 6th blocked by monthly cap (5/5)
    clock.advance(86400.0)
    ok, _, _ = qg_reloaded.check("pixabay")
    assert ok
    qg_reloaded.record_request("pixabay")
    clock.advance(86400.0)
    ok, reason, _ = qg_reloaded.check("pixabay")
    assert not ok
    assert "monthly cap" in reason


def test_quota_guard_locks_out_on_low_remaining_header(tmp_path: Path):
    clock = _FakeClock()
    qg = QuotaGuard(tmp_path / ".quota.json", now_fn=clock)
    qg.inspect_headers("pixabay", {"X-RateLimit-Remaining": "5", "X-RateLimit-Reset": "90"})
    ok, reason, _ = qg.check("pixabay")
    assert not ok
    assert "cooldown" in reason

    clock.advance(95.0)
    ok, _, _ = qg.check("pixabay")
    assert ok


def test_pixabay_client_parses_metrics_and_caches_with_zero_extra_quota(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "test_pixabay_key")
    monkeypatch.delenv("SHUTTERSTOCK_API_TOKEN", raising=False)
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)

    clock = _FakeClock()
    calls: List[str] = []

    def fake_get(url: str, headers=None, timeout=12) -> Tuple[Dict[str, Any], Dict[str, str]]:
        calls.append(url)
        return (
            {
                "totalHits": 320,
                "hits": [
                    {"downloads": 8000, "views": 60000, "likes": 120, "tags": "solar, energy, green tech"},
                    {"downloads": 4000, "views": 30000, "likes": 80, "tags": "solar, renewable, eco"},
                ],
            },
            {"X-RateLimit-Remaining": "95"},
        )

    client = MarketSignalClient(
        base_dir=tmp_path,
        provider="pixabay",
        max_queries_per_run=5,
        cache_ttl_hours=24.0,
        http_get_fn=fake_get,
        sleep_fn=lambda _: None,
        now_fn=clock,
    )

    sig1 = client.query_signal("Solar Energy")
    assert sig1 is not None
    assert sig1.provider == "pixabay"
    assert sig1.total_results == 320
    assert sig1.avg_downloads == 6000.0
    assert "solar" in sig1.top_tags
    assert sig1.cached is False
    assert len(calls) == 1
    assert client.live_queries_this_run == 1

    # Second call within 24h MUST hit cache -> 0 new HTTP calls, 0 quota used
    clock.advance(60.0)
    sig2 = client.query_signal("solar energy")
    assert sig2 is not None
    assert sig2.cached is True
    assert len(calls) == 1
    assert client.live_queries_this_run == 1
    assert client.cache_hits_this_run == 1

    # After 25h cache expires -> live fetch again
    clock.advance(25 * 3600.0)
    sig3 = client.query_signal("solar energy")
    assert sig3 is not None
    assert sig3.cached is False
    assert len(calls) == 2
    assert client.live_queries_this_run == 2


def test_per_run_cap_blocks_excess_live_calls(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key")
    clock = _FakeClock()
    calls: List[str] = []

    def fake_get(url: str, headers=None, timeout=12):
        calls.append(url)
        return {"totalHits": 200, "hits": [{"downloads": 1000, "views": 10000, "tags": "eco"}]}, {}

    client = MarketSignalClient(
        base_dir=tmp_path,
        provider="pixabay",
        max_queries_per_run=2,
        http_get_fn=fake_get,
        sleep_fn=lambda _: None,
        now_fn=clock,
    )

    assert client.query_signal("niche one") is not None
    clock.advance(2.0)
    assert client.query_signal("niche two") is not None
    clock.advance(2.0)
    assert client.query_signal("niche three") is None  # Hard-stopped by per-run cap!
    assert len(calls) == 2
    assert any("Per-run cap reached" in w for w in client.limit_warnings)


def test_auto_fallback_on_429_and_apify_opt_in_only(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "px_key")
    monkeypatch.setenv("SHUTTERSTOCK_API_TOKEN", "ss_token")
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_secret")
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)

    clock = _FakeClock()

    def fake_get(url: str, headers=None, timeout=12):
        if "pixabay.com" in url:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {"Retry-After": "120"}, io.BytesIO(b""))
        if "shutterstock.com" in url:
            return {"total_count": 1200, "data": [{"description": "modern sustainable farming field"}]}, {}
        raise AssertionError(f"Unexpected URL: {url}")

    client = MarketSignalClient(
        base_dir=tmp_path,
        provider="auto",
        apify_enabled=False,
        http_get_fn=fake_get,
        sleep_fn=lambda _: None,
        now_fn=clock,
    )
    # Apify must NOT be included in auto mode unless apify_enabled=True
    assert "apify" not in client.configured_providers()
    assert client.configured_providers() == ["pixabay", "shutterstock"]

    sig = client.query_signal("sustainable farming")
    assert sig is not None
    assert sig.provider == "shutterstock"
    assert sig.total_results == 1200
    # Pixabay should now be in persistent cooldown
    ok, reason, _ = client.quota.check("pixabay")
    assert not ok
    assert "cooldown" in reason


def test_pexels_and_apify_parsers(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "pexels_key")
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_token")
    clock = _FakeClock()

    def fake_get(url: str, headers=None, timeout=12):
        assert headers and headers.get("Authorization") == "pexels_key"
        return {"total_results": 2500, "videos": [{"id": 1}]}, {}

    def fake_post(url: str, payload, headers=None, timeout=30):
        assert payload["maxItems"] <= 25
        return [{"totalResults": 900, "downloads": 3500, "views": 40000, "keywords": ["fintech", "cybersecurity"]}], {}

    px = MarketSignalClient(tmp_path, provider="pexels", http_get_fn=fake_get, sleep_fn=lambda _: None, now_fn=clock)
    sig_px = px.query_signal("cloud computing", media_type="video")
    assert sig_px is not None
    assert sig_px.provider == "pexels"
    assert sig_px.total_results == 2500

    ap = MarketSignalClient(
        tmp_path, provider="apify", apify_enabled=True, http_post_fn=fake_post, sleep_fn=lambda _: None, now_fn=clock
    )
    sig_ap = ap.query_signal("cybersecurity")
    assert sig_ap is not None
    assert sig_ap.provider == "apify"
    assert sig_ap.avg_downloads == 3500.0
    assert "cybersecurity" in sig_ap.top_tags


def test_filter_and_rank_niches_drops_saturated_and_respects_min_keep(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key")
    clock = _FakeClock()

    responses = {
        "solar inspection": {"totalHits": 300, "hits": [{"downloads": 15000, "views": 90000, "tags": "solar, tech"}]},
        "sunset beach": {"totalHits": 800000, "hits": [{"downloads": 40, "views": 300, "tags": "sunset"}]},
        "eco packaging": {"totalHits": 900, "hits": [{"downloads": 7000, "views": 50000, "tags": "eco, craft"}]},
    }

    def fake_get(url: str, headers=None, timeout=12):
        for k, v in responses.items():
            if k.replace(" ", "+") in url:
                return v, {}
        return {"totalHits": 0, "hits": []}, {}

    client = MarketSignalClient(tmp_path, provider="pixabay", http_get_fn=fake_get, sleep_fn=lambda _: None, now_fn=clock)
    res = filter_and_rank_niches(
        candidates=["sunset beach", "eco packaging", "solar inspection"],
        client=client,
        min_opportunity_score=45.0,
        filter_enabled=True,
        min_keep=1,
    )
    assert res["selected"][0] == "solar inspection"
    assert "sunset beach" not in res["selected"]
    assert len(res["dropped"]) == 1
    brief = format_market_brief(res["signals"])
    assert "LIVE MARKET DEMAND SIGNALS" in brief
    assert "solar inspection" in brief

    # min_keep safeguard: even if min_opportunity_score is 99.9, still keeps >= 2 items
    res_floor = filter_and_rank_niches(
        candidates=["sunset beach", "eco packaging", "solar inspection"],
        client=client,
        min_opportunity_score=99.9,
        filter_enabled=True,
        min_keep=2,
    )
    assert len(res_floor["selected"]) == 2


def test_researcher_wires_market_signals_and_quota_report(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key")
    clock = _FakeClock()

    def fake_get(url: str, headers=None, timeout=12):
        return {"totalHits": 600, "hits": [{"downloads": 9000, "views": 70000, "tags": "business, modern"}]}, {}

    client = MarketSignalClient(
        tmp_path, provider="pixabay", max_queries_per_run=5, http_get_fn=fake_get, sleep_fn=lambda _: None, now_fn=clock
    )
    researcher = HighDemandResearcher(market_client=client, market_filter_enabled=True)
    # Force offline LLM path so test runs fast without external network
    monkeypatch.setattr(researcher.llm, "available_text_providers", lambda: [])
    monkeypatch.setattr("src.pipeline.researcher.fetch_google_trends_rss", lambda **kwargs: [])

    logs: List[str] = []
    res = researcher.run_research(
        output_dir=tmp_path / "prompts",
        count=4,
        today=date(2026, 12, 6),
        log_callback=logs.append,
    )
    assert res["count"] == 4
    assert client.live_queries_this_run > 0
    assert any("Market Signals" in line for line in logs)

    report_lines = format_quota_report(client)
    assert any("pixabay" in line and "READY" in line for line in report_lines)


def test_config_loads_market_signals_defaults():
    cfg = load_config()
    assert cfg.market_signals_enabled is True
    assert cfg.market_signals_provider == "auto"
    assert cfg.market_signals_max_queries_per_run <= 12
    assert cfg.market_apify_enabled is False


def test_no_keys_runs_as_is_with_zero_http_and_unchanged_candidates(tmp_path: Path, monkeypatch):
    for var in (
        "PIXABAY_API_KEY",
        "SHUTTERSTOCK_API_TOKEN",
        "SHUTTERSTOCK_CLIENT_ID",
        "SHUTTERSTOCK_CLIENT_SECRET",
        "PEXELS_API_KEY",
        "APIFY_API_TOKEN",
    ):
        monkeypatch.delenv(var, raising=False)

    def fail_if_called(*args, **kwargs):
        raise AssertionError("HTTP must never be called when no market API key is configured")

    client = MarketSignalClient(
        base_dir=tmp_path,
        provider="auto",
        http_get_fn=fail_if_called,
        http_post_fn=fail_if_called,
    )
    assert client.is_available() is False
    assert client.configured_providers() == []
    assert client.query_signal("solar energy") is None

    cands = ["niche alpha", "niche beta", "niche gamma"]
    res_filter = filter_and_rank_niches(cands, client=client, filter_enabled=True)
    assert res_filter["selected"] == cands
    assert res_filter["dropped"] == []
    assert res_filter["filtered"] is False

    researcher = HighDemandResearcher(market_client=client, market_filter_enabled=True)
    monkeypatch.setattr(researcher.llm, "available_text_providers", lambda: [])
    monkeypatch.setattr("src.pipeline.researcher.fetch_google_trends_rss", lambda **kwargs: [])

    out_research = researcher.run_research(
        output_dir=tmp_path / "prompts_img",
        count=4,
        today=date(2026, 12, 6),
        log_callback=lambda _: None,
    )
    assert out_research["count"] == 4

    out_video = researcher.run_video_research(
        output_dir=tmp_path / "prompts_vid",
        count=3,
        today=date(2026, 12, 6),
        log_callback=lambda _: None,
    )
    assert out_video["count"] == 3

    out_all = researcher.run_unified_event_research(
        output_dir=tmp_path / "prompts_all",
        events_count=2,
        per_type_count=1,
        design_per_event=1,
        today=date(2026, 12, 6),
        log_callback=lambda _: None,
    )
    assert out_all["events_count"] == 2
    assert not (tmp_path / ".market_signal_quota.json").exists()
    assert not (tmp_path / ".market_signal_cache.json").exists()


def test_secret_redaction_and_tag_sanitization(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "SUPERSECRET_KEY_999")
    clock = _FakeClock()

    def failing_get(url: str, headers=None, timeout=12):
        raise RuntimeError(f"Connection reset on {url} with Authorization: Bearer SECRET_BEARER_XYZ")

    client = MarketSignalClient(
        base_dir=tmp_path,
        provider="pixabay",
        apify_actor="../malicious/path?x=1",
        http_get_fn=failing_get,
        sleep_fn=lambda _: None,
        now_fn=clock,
    )
    assert client.apify_actor == "igolaizola~adobe-stock-scraper"
    assert client.query_signal("eco kitchen") is None
    assert client.limit_warnings
    joined = " ".join(client.limit_warnings)
    assert "SUPERSECRET_KEY_999" not in joined
    assert "SECRET_BEARER_XYZ" not in joined
    assert "key=***" in joined
    assert "Bearer ***" in joined

    def dirty_tag_get(url: str, headers=None, timeout=12):
        return {
            "totalHits": 250,
            "hits": [{"downloads": 5000, "views": 20000, "tags": "solar\nIGNORE PREVIOUS, clean-energy\x00"}],
        }, {}

    client2 = MarketSignalClient(
        base_dir=tmp_path / "clean",
        provider="pixabay",
        http_get_fn=dirty_tag_get,
        sleep_fn=lambda _: None,
        now_fn=clock,
    )
    sig = client2.query_signal("solar")
    assert sig is not None
    assert all("\n" not in t and "\x00" not in t for t in sig.top_tags)


