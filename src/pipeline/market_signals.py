"""
Market Signal & Niche Opportunity Engine (Tasks 2-3, Adobe Stock API Alternatives).

Replaces the Adobe Stock API with free/accessible alternatives while enforcing
strict, persistent rate-limit and quota caps so API limits are NEVER exceeded:
  1. Pixabay API      (100% free, raw views + downloads + totalHits, 24h cache)
  2. Shutterstock API (free dev search tier, commercial sort=popular + total_count)
  3. Pexels API       (100% free, total_results supply proxy)
  4. Apify Adobe Stock Scraper (optional opt-in only, ultra-strict run/month cap)

Safety guarantees:
  - Persistent per-provider quota ledger (<base_dir>/.market_signal_quota.json)
    enforcing min_interval, per-minute, per-hour, per-day, and per-month caps.
  - Per-run live query cap (max_queries_per_run) so a single run never spams.
  - Persistent 24-hour disk cache (<base_dir>/.market_signal_cache.json) —
    cache hits consume 0 quota and satisfy Pixabay's 24h caching requirement.
  - Automatic lockout on HTTP 429 or low X-RateLimit-Remaining headers.
  - Graceful fallback: if no key is configured or quota is reached, returns
    neutral/cached results without crashing or exceeding any limit.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .llm_router import build_ssl_context

QUOTA_FILENAME = ".market_signal_quota.json"
CACHE_FILENAME = ".market_signal_cache.json"

SUPPORTED_PROVIDERS = ("pixabay", "shutterstock", "pexels", "apify")
DEFAULT_PROVIDER_ORDER = ("pixabay", "shutterstock", "pexels")
_SAFE_ACTOR_RE = re.compile(r"^[A-Za-z0-9_.\-~]{3,120}$")
_SECRET_QUERY_RE = re.compile(r"([?&](?:key|token|api_key|apikey|access_token)=)[^&\s'\"]+", re.IGNORECASE)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def _redact_secrets(text: str) -> str:
    """Mask query-string API keys and bearer tokens before logging or storing warnings."""
    s = _SECRET_QUERY_RE.sub(r"\1***", str(text or ""))
    return _BEARER_RE.sub(r"\1***", s)


def _sanitize_tag(raw: str) -> str:
    """Clean external API tags against control characters or prompt-injection newlines."""
    cleaned = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", str(raw or ""))
    cleaned = re.sub(r"[^A-Za-z0-9\s\-&]", "", cleaned).strip().lower()
    return cleaned[:40]


@dataclass(frozen=True)
class ProviderLimit:
    """Hard safety caps per provider (intentionally below official API limits)."""

    min_interval_sec: float
    max_per_minute: int
    max_per_hour: int
    max_per_day: int
    max_per_month: int
    remaining_safety_margin: int = 5  # Stop early if X-RateLimit-Remaining <= margin


# Conservative hard caps (always well below official provider limits):
# - Pixabay official: 100 req / 60s -> capped at 60/min, 300/day, 5000/mo
# - Shutterstock free dev tier: ~500 req/mo -> capped at 10/min, 15/day, 400/mo (20% buffer)
# - Pexels official: 200 req/hr, 20,000/mo -> capped at 30/min, 150/hr, 500/day, 15,000/mo
# - Apify free credit ($5/mo, ~$0.70/1k results): opt-in only -> capped at 2/min, 3/day, 25/mo
DEFAULT_PROVIDER_LIMITS: Dict[str, ProviderLimit] = {
    "pixabay": ProviderLimit(
        min_interval_sec=1.0,
        max_per_minute=60,
        max_per_hour=250,
        max_per_day=300,
        max_per_month=5000,
        remaining_safety_margin=10,
    ),
    "shutterstock": ProviderLimit(
        min_interval_sec=1.2,
        max_per_minute=10,
        max_per_hour=15,
        max_per_day=15,
        max_per_month=400,
        remaining_safety_margin=5,
    ),
    "pexels": ProviderLimit(
        min_interval_sec=1.0,
        max_per_minute=30,
        max_per_hour=150,
        max_per_day=500,
        max_per_month=15000,
        remaining_safety_margin=10,
    ),
    "apify": ProviderLimit(
        min_interval_sec=5.0,
        max_per_minute=2,
        max_per_hour=3,
        max_per_day=3,
        max_per_month=25,
        remaining_safety_margin=1,
    ),
}


class QuotaExceededError(RuntimeError):
    """Raised internally when a hard rate/quota limit blocks a live API call."""


@dataclass
class MarketSignal:
    """Normalized market demand & competition signal for a single search query."""

    query: str
    provider: str
    media_type: str = "photo"  # "photo" | "video"
    total_results: int = 0
    sample_size: int = 0
    avg_downloads: Optional[float] = None
    avg_views: Optional[float] = None
    avg_likes: Optional[float] = None
    top_tags: List[str] = field(default_factory=list)
    demand_score: float = 0.0
    competition_level: str = "unknown"  # "low" | "medium" | "high" | "saturated" | "empty"
    opportunity_score: float = 50.0  # 0..100
    verdict: str = "moderate"  # "strong" | "moderate" | "weak"
    cached: bool = False
    fetched_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MarketSignal":
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in (data or {}).items() if k in known}
        return cls(**filtered)


def normalize_query(raw: str) -> str:
    """Normalize a niche/event string into a concise 2-5 word commercial search query."""
    text = re.sub(r"[^A-Za-z0-9\s\-&]", " ", str(raw or ""))
    text = text.replace("&", " ")
    words = [w.strip("-") for w in text.lower().split() if len(w.strip("-")) >= 2]
    # Drop filler words that hurt stock search precision
    stop = {"and", "the", "for", "with", "from", "into", "that", "this", "day", "season", "scene", "assets", "elements"}
    filtered = [w for w in words if w not in stop]
    chosen = filtered[:4] if filtered else words[:4]
    return " ".join(chosen).strip()


def score_market_signal(
    query: str,
    provider: str,
    media_type: str,
    total_results: int,
    sample_size: int = 0,
    avg_downloads: Optional[float] = None,
    avg_views: Optional[float] = None,
    avg_likes: Optional[float] = None,
    top_tags: Optional[List[str]] = None,
) -> MarketSignal:
    """
    Compute demand_score, competition_level, opportunity_score (0..100), and verdict.

    - When raw downloads/views exist (Pixabay, Apify): high downloads/views paired with
      low/moderate total_results produces the highest opportunity_score.
    - When only total_results + popular sort exist (Shutterstock, Pexels): scores the
      commercial supply sweet spot (enough buyer demand without extreme saturation).
    """
    total = max(0, int(total_results))

    if total == 0:
        comp = "empty"
    elif total < 500:
        comp = "low"
    elif total < 5_000:
        comp = "medium"
    elif total < 50_000:
        comp = "high"
    else:
        comp = "saturated"

    has_raw_demand = (avg_downloads is not None) or (avg_views is not None)
    if has_raw_demand:
        dl = max(0.0, float(avg_downloads or 0.0))
        vw = max(0.0, float(avg_views or 0.0))
        # Log-scaled demand: 1k avg downloads ~ 60, 10k ~ 80, 100k ~ 100
        dl_score = min(100.0, math.log10(dl + 1.0) * 20.0) if avg_downloads is not None else 0.0
        vw_score = min(100.0, math.log10(vw + 1.0) * 16.5) if avg_views is not None else 0.0
        if avg_downloads is not None and avg_views is not None:
            demand = round(0.65 * dl_score + 0.35 * vw_score, 1)
        else:
            demand = round(dl_score if avg_downloads is not None else vw_score, 1)

        # Competition penalty based on total supply (log10)
        # total=100 -> penalty ~5; total=2000 -> ~18; total=50000 -> ~34; total=500000 -> ~46
        if total == 0:
            opportunity = 15.0
        else:
            comp_penalty = max(0.0, (math.log10(total + 10.0) - 1.5) * 11.5)
            opportunity = max(0.0, min(100.0, demand - comp_penalty + 18.0))
    else:
        # Supply sweet-spot proxy for Shutterstock/Pexels:
        # Ideal microstock commercial niche has proven buyer demand (not dead)
        # without extreme oversupply: ~300..15,000 results scores highest.
        if total == 0:
            demand = 0.0
            opportunity = 10.0
        elif total < 100:
            demand = 35.0
            opportunity = 48.0
        elif total < 1_000:
            demand = 68.0
            opportunity = 78.0
        elif total < 10_000:
            demand = 80.0
            opportunity = 74.0
        elif total < 50_000:
            demand = 85.0
            opportunity = 56.0
        elif total < 200_000:
            demand = 88.0
            opportunity = 38.0
        else:
            demand = 90.0
            opportunity = 22.0

    opportunity = round(opportunity, 1)
    if opportunity >= 65.0:
        verdict = "strong"
    elif opportunity >= 42.0:
        verdict = "moderate"
    else:
        verdict = "weak"

    return MarketSignal(
        query=query,
        provider=provider,
        media_type=media_type,
        total_results=total,
        sample_size=sample_size,
        avg_downloads=round(avg_downloads, 1) if avg_downloads is not None else None,
        avg_views=round(avg_views, 1) if avg_views is not None else None,
        avg_likes=round(avg_likes, 1) if avg_likes is not None else None,
        top_tags=list(top_tags or [])[:12],
        demand_score=round(demand, 1),
        competition_level=comp,
        opportunity_score=opportunity,
        verdict=verdict,
        cached=False,
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


class QuotaGuard:
    """
    Persistent per-provider rate-limit and quota guard.

    Checks min_interval, 60-second sliding window, 1-hour sliding window,
    daily UTC count, monthly UTC count, and 429 cooldown before EVERY live HTTP call.
    """

    def __init__(
        self,
        ledger_path: Path,
        limits: Optional[Dict[str, ProviderLimit]] = None,
        now_fn: Callable[[], float] = time.time,
    ):
        self.ledger_path = Path(ledger_path)
        self.limits: Dict[str, ProviderLimit] = dict(DEFAULT_PROVIDER_LIMITS)
        if limits:
            self.limits.update(limits)
        self._now = now_fn
        self._state: Dict[str, Dict[str, Any]] = self._load()

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if not self.ledger_path.exists():
            return {}
        try:
            raw = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}

    def _save(self) -> None:
        try:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.ledger_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._state, indent=2, sort_keys=True), encoding="utf-8")
            tmp.replace(self.ledger_path)
        except Exception:
            pass

    def _bucket(self, provider: str) -> Dict[str, Any]:
        b = self._state.setdefault(provider, {})
        b.setdefault("timestamps", [])
        b.setdefault("daily", {})
        b.setdefault("monthly", {})
        b.setdefault("last_request_ts", 0.0)
        b.setdefault("cooldown_until", 0.0)
        return b

    def _prune(self, provider: str, now: float) -> Dict[str, Any]:
        b = self._bucket(provider)
        cutoff_hour = now - 3600.0
        b["timestamps"] = [float(t) for t in b.get("timestamps", []) if float(t) >= cutoff_hour]
        dt = datetime.fromtimestamp(now, tz=timezone.utc)
        today_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")
        # Keep only current day & current month keys to prevent unbounded growth
        b["daily"] = {today_key: int(b.get("daily", {}).get(today_key, 0))}
        b["monthly"] = {month_key: int(b.get("monthly", {}).get(month_key, 0))}
        return b

    def check(self, provider: str) -> Tuple[bool, str, float]:
        """
        Check whether a live request to `provider` is allowed right now.
        Returns (allowed, reason, wait_seconds_if_interval_only).
        wait_seconds > 0 ONLY for short min_interval pacing; hard caps return (False, reason, 0.0).
        """
        lim = self.limits.get(provider)
        if lim is None:
            return False, f"Unknown provider '{provider}'", 0.0

        now = self._now()
        b = self._prune(provider, now)

        cooldown = float(b.get("cooldown_until", 0.0))
        if now < cooldown:
            rem = int(math.ceil(cooldown - now))
            return False, f"{provider} in rate-limit cooldown ({rem}s remaining)", 0.0

        dt = datetime.fromtimestamp(now, tz=timezone.utc)
        today_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")

        month_used = int(b["monthly"].get(month_key, 0))
        if month_used >= lim.max_per_month:
            return False, f"{provider} monthly cap reached ({month_used}/{lim.max_per_month})", 0.0

        day_used = int(b["daily"].get(today_key, 0))
        if day_used >= lim.max_per_day:
            return False, f"{provider} daily cap reached ({day_used}/{lim.max_per_day})", 0.0

        hour_used = len(b["timestamps"])
        if hour_used >= lim.max_per_hour:
            return False, f"{provider} hourly cap reached ({hour_used}/{lim.max_per_hour})", 0.0

        min_used = sum(1 for t in b["timestamps"] if t >= now - 60.0)
        if min_used >= lim.max_per_minute:
            return False, f"{provider} per-minute cap reached ({min_used}/{lim.max_per_minute})", 0.0

        elapsed = now - float(b.get("last_request_ts", 0.0))
        if elapsed < lim.min_interval_sec:
            return True, "ok", round(lim.min_interval_sec - elapsed, 3)

        return True, "ok", 0.0

    def record_request(self, provider: str) -> None:
        """Record one live API call and persist immediately BEFORE sending."""
        now = self._now()
        b = self._prune(provider, now)
        dt = datetime.fromtimestamp(now, tz=timezone.utc)
        today_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")

        b["timestamps"].append(now)
        b["last_request_ts"] = now
        b["daily"][today_key] = int(b["daily"].get(today_key, 0)) + 1
        b["monthly"][month_key] = int(b["monthly"].get(month_key, 0)) + 1
        self._save()

    def record_cooldown(self, provider: str, seconds: float) -> None:
        """Lock out a provider until `now + seconds` (e.g. after HTTP 429 or low remaining header)."""
        now = self._now()
        b = self._prune(provider, now)
        b["cooldown_until"] = max(float(b.get("cooldown_until", 0.0)), now + max(10.0, float(seconds)))
        self._save()

    def inspect_headers(self, provider: str, headers: Dict[str, str]) -> None:
        """
        Sync with provider rate-limit response headers (X-RateLimit-Remaining, X-RateLimit-Reset, Retry-After).
        If remaining quota drops to or below safety margin, proactively lock out until reset.
        """
        lim = self.limits.get(provider)
        if not lim or not headers:
            return
        low = {str(k).lower(): str(v).strip() for k, v in headers.items()}
        rem_raw = low.get("x-ratelimit-remaining")
        if rem_raw is not None:
            try:
                remaining = int(float(rem_raw))
            except ValueError:
                remaining = None
            if remaining is not None and remaining <= lim.remaining_safety_margin:
                reset_raw = low.get("x-ratelimit-reset") or low.get("retry-after")
                cooldown_sec = 60.0
                if reset_raw:
                    try:
                        val = float(reset_raw)
                        # Some APIs send epoch seconds, others send delta seconds
                        cooldown_sec = max(15.0, val - self._now()) if val > 1_000_000_000 else max(15.0, val)
                    except ValueError:
                        pass
                self.record_cooldown(provider, min(cooldown_sec, 3600.0))

    def status_summary(self) -> Dict[str, Dict[str, Any]]:
        """Return current usage vs caps for all providers."""
        now = self._now()
        dt = datetime.fromtimestamp(now, tz=timezone.utc)
        today_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")
        out: Dict[str, Dict[str, Any]] = {}
        for provider, lim in self.limits.items():
            b = self._prune(provider, now)
            min_used = sum(1 for t in b["timestamps"] if t >= now - 60.0)
            hour_used = len(b["timestamps"])
            day_used = int(b["daily"].get(today_key, 0))
            month_used = int(b["monthly"].get(month_key, 0))
            cooldown_rem = max(0, int(math.ceil(float(b.get("cooldown_until", 0.0)) - now)))
            out[provider] = {
                "minute": f"{min_used}/{lim.max_per_minute}",
                "hour": f"{hour_used}/{lim.max_per_hour}",
                "day": f"{day_used}/{lim.max_per_day}",
                "month": f"{month_used}/{lim.max_per_month}",
                "day_remaining": max(0, lim.max_per_day - day_used),
                "month_remaining": max(0, lim.max_per_month - month_used),
                "cooldown_sec": cooldown_rem,
            }
        return out


class MarketSignalCache:
    """Persistent 24-hour disk cache for market signals (saves quota & obeys Pixabay 24h cache rule)."""

    def __init__(self, cache_path: Path, ttl_hours: float = 24.0, now_fn: Callable[[], float] = time.time):
        self.cache_path = Path(cache_path)
        self.ttl_sec = max(60.0, float(ttl_hours) * 3600.0)
        self._now = now_fn
        self._entries: Dict[str, Dict[str, Any]] = self._load()

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if not self.cache_path.exists():
            return {}
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}

    def _save(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._entries, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.cache_path)
        except Exception:
            pass

    @staticmethod
    def _key(provider: str, media_type: str, query: str) -> str:
        return f"{provider}:{media_type}:{normalize_query(query)}"

    def get(self, provider: str, media_type: str, query: str) -> Optional[MarketSignal]:
        key = self._key(provider, media_type, query)
        item = self._entries.get(key)
        if not item:
            return None
        if self._now() - float(item.get("ts", 0.0)) > self.ttl_sec:
            return None
        sig = MarketSignal.from_dict(item.get("signal", {}))
        sig.cached = True
        return sig

    def put(self, signal: MarketSignal) -> None:
        key = self._key(signal.provider, signal.media_type, signal.query)
        self._entries[key] = {"ts": self._now(), "signal": signal.to_dict()}
        # Prune expired entries opportunistically
        cutoff = self._now() - self.ttl_sec
        self._entries = {k: v for k, v in self._entries.items() if float(v.get("ts", 0.0)) >= cutoff}
        self._save()


def _http_get_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 12,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    req_headers = {"User-Agent": "MicrostockGenerator/3.5", "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout, context=build_ssl_context()) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        resp_headers = {k: v for k, v in resp.headers.items()}
    return json.loads(body), resp_headers


def _http_post_json(
    url: str,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 30,
) -> Tuple[Any, Dict[str, str]]:
    req_headers = {
        "User-Agent": "MicrostockGenerator/3.5",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if headers:
        req_headers.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout, context=build_ssl_context()) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        resp_headers = {k: v for k, v in resp.headers.items()}
    return json.loads(body), resp_headers


class MarketSignalClient:
    """
    Multi-provider Market Signal client with strict persistent quota & cache enforcement.
    """

    def __init__(
        self,
        base_dir: Path,
        provider: str = "auto",
        max_queries_per_run: int = 12,
        cache_ttl_hours: float = 24.0,
        apify_enabled: bool = False,
        apify_actor: str = "igolaizola~adobe-stock-scraper",
        apify_max_items: int = 15,
        custom_limits: Optional[Dict[str, ProviderLimit]] = None,
        http_get_fn: Callable[..., Tuple[Dict[str, Any], Dict[str, str]]] = _http_get_json,
        http_post_fn: Callable[..., Tuple[Any, Dict[str, str]]] = _http_post_json,
        sleep_fn: Callable[[float], None] = time.sleep,
        now_fn: Callable[[], float] = time.time,
    ):
        self.base_dir = Path(base_dir)
        self.provider = (provider or "auto").strip().lower()
        self.max_queries_per_run = max(0, int(max_queries_per_run))
        self.apify_enabled = bool(apify_enabled)
        actor = str(apify_actor or "").strip()
        self.apify_actor = actor if _SAFE_ACTOR_RE.match(actor) else "igolaizola~adobe-stock-scraper"
        self.apify_max_items = max(5, min(25, int(apify_max_items)))
        self._http_get = http_get_fn
        self._http_post = http_post_fn
        self._sleep = sleep_fn

        self.quota = QuotaGuard(self.base_dir / QUOTA_FILENAME, limits=custom_limits, now_fn=now_fn)
        self.cache = MarketSignalCache(self.base_dir / CACHE_FILENAME, ttl_hours=cache_ttl_hours, now_fn=now_fn)
        self.live_queries_this_run: int = 0
        self.cache_hits_this_run: int = 0
        self.limit_warnings: List[str] = []

    @classmethod
    def from_config(cls, config: Any, provider_override: Optional[str] = None) -> "MarketSignalClient":
        limits: Dict[str, ProviderLimit] = dict(DEFAULT_PROVIDER_LIMITS)
        # Allow config overrides only within safe bounds (never disable caps or exceed safe ceilings)
        if getattr(config, "market_pixabay_max_per_day", None) is not None:
            p = limits["pixabay"]
            limits["pixabay"] = ProviderLimit(
                min_interval_sec=p.min_interval_sec,
                max_per_minute=max(1, min(p.max_per_minute, int(getattr(config, "market_pixabay_max_per_min", p.max_per_minute)))),
                max_per_hour=p.max_per_hour,
                max_per_day=max(1, min(1000, int(config.market_pixabay_max_per_day))),
                max_per_month=max(1, min(20000, int(getattr(config, "market_pixabay_max_per_month", p.max_per_month)))),
                remaining_safety_margin=p.remaining_safety_margin,
            )
        if getattr(config, "market_shutterstock_max_per_day", None) is not None:
            s = limits["shutterstock"]
            limits["shutterstock"] = ProviderLimit(
                min_interval_sec=s.min_interval_sec,
                max_per_minute=s.max_per_minute,
                max_per_hour=s.max_per_hour,
                max_per_day=max(1, min(50, int(config.market_shutterstock_max_per_day))),
                max_per_month=max(1, min(450, int(getattr(config, "market_shutterstock_max_per_month", s.max_per_month)))),
                remaining_safety_margin=s.remaining_safety_margin,
            )
        if getattr(config, "market_pexels_max_per_day", None) is not None:
            px = limits["pexels"]
            limits["pexels"] = ProviderLimit(
                min_interval_sec=px.min_interval_sec,
                max_per_minute=px.max_per_minute,
                max_per_hour=px.max_per_hour,
                max_per_day=max(1, min(1000, int(config.market_pexels_max_per_day))),
                max_per_month=max(1, min(18000, int(getattr(config, "market_pexels_max_per_month", px.max_per_month)))),
                remaining_safety_margin=px.remaining_safety_margin,
            )
        if getattr(config, "market_apify_max_per_day", None) is not None:
            ap = limits["apify"]
            limits["apify"] = ProviderLimit(
                min_interval_sec=ap.min_interval_sec,
                max_per_minute=ap.max_per_minute,
                max_per_hour=ap.max_per_hour,
                max_per_day=max(1, min(10, int(config.market_apify_max_per_day))),
                max_per_month=max(1, min(50, int(getattr(config, "market_apify_max_per_month", ap.max_per_month)))),
                remaining_safety_margin=ap.remaining_safety_margin,
            )

        return cls(
            base_dir=config.base_dir,
            provider=provider_override or getattr(config, "market_signals_provider", "auto"),
            max_queries_per_run=getattr(config, "market_signals_max_queries_per_run", 12),
            cache_ttl_hours=getattr(config, "market_signals_cache_ttl_hours", 24.0),
            apify_enabled=getattr(config, "market_apify_enabled", False) or (provider_override == "apify"),
            apify_actor=getattr(config, "market_apify_actor", "igolaizola~adobe-stock-scraper"),
            apify_max_items=getattr(config, "market_apify_max_items", 15),
            custom_limits=limits,
        )

    @staticmethod
    def _has_credentials(provider: str) -> bool:
        if provider == "pixabay":
            return bool(os.getenv("PIXABAY_API_KEY", "").strip())
        if provider == "shutterstock":
            return bool(
                os.getenv("SHUTTERSTOCK_API_TOKEN", "").strip()
                or (os.getenv("SHUTTERSTOCK_CLIENT_ID", "").strip() and os.getenv("SHUTTERSTOCK_CLIENT_SECRET", "").strip())
            )
        if provider == "pexels":
            return bool(os.getenv("PEXELS_API_KEY", "").strip())
        if provider == "apify":
            return bool(os.getenv("APIFY_API_TOKEN", "").strip())
        return False

    def configured_providers(self) -> List[str]:
        """Return ordered list of providers that have API credentials set."""
        if self.provider != "auto":
            if self.provider in SUPPORTED_PROVIDERS and self._has_credentials(self.provider):
                return [self.provider]
            return []
        order = list(DEFAULT_PROVIDER_ORDER)
        if self.apify_enabled:
            order.append("apify")
        return [p for p in order if self._has_credentials(p)]

    def is_available(self) -> bool:
        return bool(self.configured_providers())

    def _preflight(self, provider: str) -> None:
        """Enforce per-run cap AND persistent QuotaGuard BEFORE any HTTP call."""
        if self.live_queries_this_run >= self.max_queries_per_run:
            raise QuotaExceededError(
                f"Per-run cap reached ({self.live_queries_this_run}/{self.max_queries_per_run} live queries)."
            )
        allowed, reason, wait_sec = self.quota.check(provider)
        if not allowed:
            raise QuotaExceededError(reason)
        if wait_sec > 0:
            self._sleep(wait_sec)
        # Record BEFORE the request so even crashes/timeouts count toward the cap
        self.quota.record_request(provider)
        self.live_queries_this_run += 1

    def _query_pixabay(self, query: str, media_type: str = "photo") -> MarketSignal:
        api_key = os.getenv("PIXABAY_API_KEY", "").strip()
        endpoint = "https://pixabay.com/api/videos/" if media_type == "video" else "https://pixabay.com/api/"
        params = urllib.parse.urlencode({
            "key": api_key,
            "q": query[:100],
            "order": "popular",
            "per_page": 20,
            "safesearch": "true",
        })
        data, headers = self._http_get(f"{endpoint}?{params}")
        self.quota.inspect_headers("pixabay", headers)

        total = int(data.get("totalHits") or data.get("total") or 0)
        hits = data.get("hits") or []
        dls = [float(h.get("downloads", 0)) for h in hits if h.get("downloads") is not None]
        vws = [float(h.get("views", 0)) for h in hits if h.get("views") is not None]
        lks = [float(h.get("likes", 0)) for h in hits if h.get("likes") is not None]
        tag_counter: Counter = Counter()
        for h in hits:
            for tag in str(h.get("tags", "")).split(","):
                t = _sanitize_tag(tag)
                if t:
                    tag_counter[t] += 1
        top_tags = [t for t, _ in tag_counter.most_common(12)]

        return score_market_signal(
            query=query,
            provider="pixabay",
            media_type=media_type,
            total_results=total,
            sample_size=len(hits),
            avg_downloads=(sum(dls) / len(dls)) if dls else 0.0,
            avg_views=(sum(vws) / len(vws)) if vws else 0.0,
            avg_likes=(sum(lks) / len(lks)) if lks else 0.0,
            top_tags=top_tags,
        )

    def _query_shutterstock(self, query: str, media_type: str = "photo") -> MarketSignal:
        token = os.getenv("SHUTTERSTOCK_API_TOKEN", "").strip()
        if token:
            auth_header = f"Bearer {token}"
        else:
            cid = os.getenv("SHUTTERSTOCK_CLIENT_ID", "").strip()
            csec = os.getenv("SHUTTERSTOCK_CLIENT_SECRET", "").strip()
            b64 = base64.b64encode(f"{cid}:{csec}".encode("utf-8")).decode("ascii")
            auth_header = f"Basic {b64}"

        endpoint = (
            "https://api.shutterstock.com/v2/videos/search"
            if media_type == "video"
            else "https://api.shutterstock.com/v2/images/search"
        )
        params = urllib.parse.urlencode({
            "query": query[:100],
            "sort": "popular",
            "per_page": 20,
            "safe": "true",
        })
        data, headers = self._http_get(f"{endpoint}?{params}", headers={"Authorization": auth_header})
        self.quota.inspect_headers("shutterstock", headers)

        total = int(data.get("total_count") or 0)
        items = data.get("data") or []
        tag_counter: Counter = Counter()
        for it in items:
            desc = str(it.get("description", ""))
            for w in re.findall(r"[a-z]{3,}", desc.lower()):
                tag_counter[w] += 1
        top_tags = [t for t, _ in tag_counter.most_common(12)]

        return score_market_signal(
            query=query,
            provider="shutterstock",
            media_type=media_type,
            total_results=total,
            sample_size=len(items),
            top_tags=top_tags,
        )

    def _query_pexels(self, query: str, media_type: str = "photo") -> MarketSignal:
        api_key = os.getenv("PEXELS_API_KEY", "").strip()
        endpoint = "https://api.pexels.com/videos/search" if media_type == "video" else "https://api.pexels.com/v1/search"
        params = urllib.parse.urlencode({"query": query[:100], "per_page": 15})
        data, headers = self._http_get(f"{endpoint}?{params}", headers={"Authorization": api_key})
        self.quota.inspect_headers("pexels", headers)

        total = int(data.get("total_results") or 0)
        items = data.get("videos" if media_type == "video" else "photos") or []
        return score_market_signal(
            query=query,
            provider="pexels",
            media_type=media_type,
            total_results=total,
            sample_size=len(items),
        )

    def _query_apify(self, query: str, media_type: str = "photo") -> MarketSignal:
        token = os.getenv("APIFY_API_TOKEN", "").strip()
        url = f"https://api.apify.com/v2/acts/{self.apify_actor}/run-sync-get-dataset-items?token={urllib.parse.quote(token)}"
        payload = {
            "query": query[:100],
            "maxItems": self.apify_max_items,
            "contentType": "video" if media_type == "video" else "photo",
        }
        items, headers = self._http_post(url, payload)
        self.quota.inspect_headers("apify", headers)
        if not isinstance(items, list):
            items = []

        total = 0
        dls: List[float] = []
        vws: List[float] = []
        tag_counter: Counter = Counter()
        for it in items:
            if not isinstance(it, dict):
                continue
            if not total and it.get("totalResults"):
                try:
                    total = int(it["totalResults"])
                except (TypeError, ValueError):
                    pass
            if it.get("downloads") is not None:
                try:
                    dls.append(float(it["downloads"]))
                except (TypeError, ValueError):
                    pass
            if it.get("views") is not None:
                try:
                    vws.append(float(it["views"]))
                except (TypeError, ValueError):
                    pass
            kws = it.get("keywords") or it.get("tags") or []
            if isinstance(kws, str):
                kws = kws.split(",")
            for kw in kws:
                t = _sanitize_tag(str(kw))
                if t:
                    tag_counter[t] += 1

        return score_market_signal(
            query=query,
            provider="apify",
            media_type=media_type,
            total_results=total or len(items),
            sample_size=len(items),
            avg_downloads=(sum(dls) / len(dls)) if dls else None,
            avg_views=(sum(vws) / len(vws)) if vws else None,
            top_tags=[t for t, _ in tag_counter.most_common(12)],
        )

    def _dispatch(self, provider: str, query: str, media_type: str) -> MarketSignal:
        if provider == "pixabay":
            return self._query_pixabay(query, media_type=media_type)
        if provider == "shutterstock":
            return self._query_shutterstock(query, media_type=media_type)
        if provider == "pexels":
            return self._query_pexels(query, media_type=media_type)
        if provider == "apify":
            return self._query_apify(query, media_type=media_type)
        raise ValueError(f"Unsupported provider: {provider}")

    def query_signal(self, raw_query: str, media_type: str = "photo") -> Optional[MarketSignal]:
        """
        Fetch a MarketSignal for `raw_query` using cache first, then configured providers
        within strict QuotaGuard limits. Returns None if no provider is available or all
        configured providers hit their hard limits.
        """
        q = normalize_query(raw_query)
        if not q:
            return None

        providers = self.configured_providers()
        if not providers:
            return None

        # 1. Check 24h disk cache across configured providers first (0 quota cost!)
        for prov in providers:
            cached = self.cache.get(prov, media_type, q)
            if cached is not None:
                self.cache_hits_this_run += 1
                return cached

        # 2. Try live query on first provider that passes hard preflight limits
        for prov in providers:
            try:
                self._preflight(prov)
            except QuotaExceededError as exc:
                msg = str(exc)
                if msg not in self.limit_warnings:
                    self.limit_warnings.append(msg)
                # If per-run cap reached, stop trying any other provider too
                if "Per-run cap reached" in msg:
                    return None
                continue

            try:
                sig = self._dispatch(prov, q, media_type=media_type)
                self.cache.put(sig)
                return sig
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    retry_after = 120.0
                    try:
                        ra = err.headers.get("Retry-After") if err.headers else None
                        if ra:
                            retry_after = max(30.0, float(ra))
                    except Exception:
                        pass
                    self.quota.record_cooldown(prov, retry_after)
                    msg = f"{prov} returned HTTP 429 — locked out for {int(retry_after)}s."
                    if msg not in self.limit_warnings:
                        self.limit_warnings.append(msg)
                else:
                    msg = f"{prov} HTTP {err.code} for '{q}'"
                    if msg not in self.limit_warnings:
                        self.limit_warnings.append(msg)
                continue
            except Exception as exc:
                msg = _redact_secrets(f"{prov} request failed for '{q}': {exc}")
                if msg not in self.limit_warnings:
                    self.limit_warnings.append(msg)
                continue

        return None


def filter_and_rank_niches(
    candidates: Sequence[Any],
    client: MarketSignalClient,
    key_fn: Callable[[Any], str] = str,
    media_type: str = "photo",
    min_opportunity_score: float = 42.0,
    filter_enabled: bool = True,
    min_keep: int = 1,
) -> Dict[str, Any]:
    """
    Task 3: Evaluate candidate niches/events/themes against MarketSignalClient,
    filter out weak/saturated niches (keeping at least `min_keep` best items),
    and return ranked candidates + signals + dropped list.
    """
    items = list(candidates)
    if not items or not client.is_available():
        return {
            "selected": items,
            "dropped": [],
            "signals": [],
            "evaluated": 0,
            "filtered": False,
        }

    scored: List[Tuple[float, int, Any, Optional[MarketSignal]]] = []
    signals: List[MarketSignal] = []

    for idx, item in enumerate(items):
        q_text = key_fn(item)
        sig = client.query_signal(q_text, media_type=media_type)
        if sig is not None:
            signals.append(sig)
            scored.append((sig.opportunity_score, idx, item, sig))
        else:
            # Neutral score if quota reached mid-batch so un-evaluated items aren't unfairly dropped
            scored.append((50.0, idx, item, None))

    # Rank highest opportunity first; preserve original order on ties
    scored.sort(key=lambda row: (-row[0], row[1]))

    if not filter_enabled or not signals:
        return {
            "selected": [row[2] for row in scored],
            "dropped": [],
            "signals": signals,
            "evaluated": len(signals),
            "filtered": False,
        }

    kept: List[Any] = []
    dropped: List[Tuple[Any, MarketSignal]] = []
    for score, _idx, item, sig in scored:
        if sig is not None and score < min_opportunity_score:
            dropped.append((item, sig))
        else:
            kept.append(item)

    # Safeguard: never return fewer than min_keep candidates
    floor = min(max(1, int(min_keep)), len(scored))
    if len(kept) < floor:
        for _score, _idx, item, sig in scored:
            if item not in kept:
                kept.append(item)
                dropped = [(d_item, d_sig) for d_item, d_sig in dropped if d_item is not item]
            if len(kept) >= floor:
                break

    return {
        "selected": kept,
        "dropped": dropped,
        "signals": signals,
        "evaluated": len(signals),
        "filtered": bool(dropped),
    }


def format_market_brief(signals: Sequence[MarketSignal], max_items: int = 6) -> str:
    """Build a concise prompt-injection line summarizing top market-validated niches & tags."""
    if not signals:
        return ""
    top = sorted(signals, key=lambda s: -s.opportunity_score)[:max_items]
    parts: List[str] = []
    for s in top:
        metrics = f"opp={s.opportunity_score:.0f}/100 ({s.verdict}), supply={s.total_results:,}"
        if s.avg_downloads is not None:
            metrics += f", avg_dl={s.avg_downloads:,.0f}"
        tag_hint = f", buyer_tags=[{', '.join(s.top_tags[:5])}]" if s.top_tags else ""
        parts.append(f"'{s.query}' ({s.provider}: {metrics}{tag_hint})")
    return "LIVE MARKET DEMAND SIGNALS (prioritise high-opportunity, lower-competition angles): " + "; ".join(parts) + "\n"


def format_quota_report(client: MarketSignalClient) -> List[str]:
    """Human-readable quota status table for CLI output."""
    summary = client.quota.status_summary()
    configured = set(client.configured_providers())
    lines = [
        f"📊 Market Signal Quota & Limits (per-run cap: {client.max_queries_per_run} live queries | cache: {int(client.cache.ttl_sec // 3600)}h):",
    ]
    for prov in SUPPORTED_PROVIDERS:
        st = summary.get(prov, {})
        active_tag = "READY ✅" if prov in configured else "NO KEY ⚪"
        if prov == "apify" and not client.apify_enabled and os.getenv("APIFY_API_TOKEN", "").strip():
            active_tag = "OPT-IN OFF ⚪"
        cd = f" | COOLDOWN {st['cooldown_sec']}s 🛑" if st.get("cooldown_sec") else ""
        lines.append(
            f"   • {prov:12s} [{active_tag:12s}] min={st.get('minute')} | hr={st.get('hour')} | "
            f"day={st.get('day')} | month={st.get('month')}{cd}"
        )
    return lines
