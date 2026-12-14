"""
Sales & demand data you import by hand from Adobe (nothing here calls the network).

    python main.py --import-sales sales.csv          # downloads + earnings per file (all-time totals)
    python main.py --import-adobe-counts counts.txt  # 'keyword, results, gen-AI results' per line

Sales are stored on each file's record in .review_outcomes.json. From them come revenue per asset (RPA)
per event / type / style, keyword_performance.json, the research prompt line and the event scores.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .market_signals import score_market_signal
from .outcomes import _FILE_RE, OUTCOMES_FILENAME, ReviewOutcomes

KEYWORD_PERFORMANCE_FILENAME = "keyword_performance.json"
ADOBE_COUNTS_FILENAME = ".adobe_counts.json"
# An unsold file younger than this says nothing yet about demand
SALES_MATURE_DAYS = 30
MIN_ASSETS_FOR_RPA = 3
MIN_ASSETS_FOR_WEAK_KEYWORD = 8
DEFAULT_DEMAND_SCORE = 80

_COLUMNS = {
    "filename": ("filename", "file name", "original name", "original filename", "file"),
    "title": ("title", "asset title", "name"),
    "downloads": ("downloads", "download", "sales", "licenses", "unduhan"),
    "revenue": ("earnings", "revenue", "royalties", "royalty", "amount", "income", "pendapatan"),
}


# ---------------------------------------------------------------------------- parsing
def parse_money(raw: str) -> float:
    """'$1,234.50' -> 1234.5, 'US$ 0,66' -> 0.66."""
    s = re.sub(r"[^\d.,\-]", "", raw or "")
    if "," in s and "." in s:
        s = s.replace("," if s.rfind(".") > s.rfind(",") else ".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:,\d{3})+", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_count(raw: str) -> int:
    """'1,234' / '1.234' -> 1234; a decimal such as '2.0' -> 2."""
    s = (raw or "").strip()
    if re.fullmatch(r"\d+[.,]\d{1,2}", s):
        return int(parse_money(s))
    return int(re.sub(r"\D", "", s) or 0)


def parse_sales_text(text: str) -> List[Dict[str, Any]]:
    """
    Accepts a CSV/TSV export or a pasted table with a header (filename and/or title + downloads and/or
    earnings), or header-less '<filename> <downloads> <earnings>' lines. Repeated files are summed.
    """
    text = (text or "").lstrip("﻿").replace("\r\n", "\n").strip()
    if not text:
        return []
    first = text.split("\n", 1)[0]
    delim = max("\t;,", key=first.count)
    header = [h.strip().strip('"').lower() for h in first.split(delim)]
    col = {}
    for field, names in _COLUMNS.items():
        hit = next((h for h in header if h in names), None) or next(
            (h for h in header if any(h.startswith(n + " ") for n in names[:1])), None
        )
        if hit:
            col[field] = hit

    raw: List[Dict[str, Any]] = []
    if ("filename" in col or "title" in col) and ("downloads" in col or "revenue" in col):
        for rec in csv.DictReader(io.StringIO(text), delimiter=delim):
            low = {str(k).strip().lower(): (v or "").strip() for k, v in rec.items() if isinstance(k, str) and not isinstance(v, list)}
            raw.append({
                "filename": Path(low.get(col.get("filename", ""), "")).name,
                "title": low.get(col.get("title", ""), ""),
                # One row per sale when the export has no downloads column
                "downloads": parse_count(low.get(col["downloads"], "")) if "downloads" in col else 1,
                "revenue": parse_money(low.get(col.get("revenue", ""), "")),
            })
    else:
        for line in text.split("\n"):
            m = _FILE_RE.search(line)
            if not m:
                continue
            nums = re.findall(r"[\d][\d.,]*", line[m.end():])
            if not nums:
                continue
            raw.append({
                "filename": Path(m.group(0).strip()).name,
                "title": "",
                "downloads": parse_count(nums[0]),
                "revenue": parse_money(nums[1]) if len(nums) > 1 else 0.0,
            })

    merged: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in raw:
        if not (r["filename"] or r["title"]):
            continue
        key = (r["filename"].lower(), "" if r["filename"] else r["title"].lower())
        if key in merged:
            merged[key]["downloads"] += r["downloads"]
            merged[key]["revenue"] += r["revenue"]
        else:
            merged[key] = r
    return list(merged.values())


def import_sales(
    outcomes: ReviewOutcomes, rows: Iterable[Dict[str, Any]], portfolio_entries: Iterable[Dict[str, Any]] = ()
) -> Dict[str, Any]:
    """
    Set (not add) each file's totals, so importing the same all-time export twice is harmless.
    Files missing from the upload log are looked up in the portfolio index; a title shared by
    several files is left unmatched rather than guessed.
    """
    portfolio = {str(e.get("filename", "")).lower(): e for e in portfolio_entries}
    by_name = {f.lower(): f for f in outcomes.data}
    by_title: Dict[str, set] = {}
    for fn, title in [(f, r.get("title")) for f, r in outcomes.data.items()] + [
        (by_name.get(k, e.get("filename")), e.get("title")) for k, e in portfolio.items()
    ]:
        if title:
            by_title.setdefault(str(title).strip().lower(), set()).add(fn)

    matched, unmatched = 0, []
    for r in rows:
        fn = r["filename"]
        if not fn:
            hits = by_title.get(r["title"].strip().lower(), set())
            fn = next(iter(hits)) if len(hits) == 1 else ""
        entry = portfolio.get(fn.lower())
        fn = by_name.get(fn.lower(), entry["filename"] if entry else "")
        if not fn:
            unmatched.append(r["filename"] or r["title"])
            continue
        if entry and not outcomes.data.get(fn, {}).get("keywords"):
            outcomes.record_upload(
                fn, batch=str(entry.get("batch", "")), title=str(entry.get("title", "")),
                keywords=list(entry.get("keywords") or []),
            )
        rec = outcomes.data[fn]
        rec["downloads"] = int(r["downloads"])
        rec["revenue"] = round(float(r["revenue"]), 2)
        if rec["downloads"] > 0 and rec.get("status") == "pending":
            outcomes.set_status(fn, "accepted")  # it sold, so it passed review
        matched += 1
    return {"matched": matched, "unmatched": unmatched}


# ---------------------------------------------------------------------------- revenue per asset
def event_key(batch: str) -> str:
    """Batch folder -> event key ('<slug>_fx' design folders belong to the same event)."""
    b = (batch or "").strip().lower()
    return b[:-3] if b.endswith("_fx") else b


def _mature_records(outcomes: ReviewOutcomes, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    cutoff = (now or datetime.now()) - timedelta(days=SALES_MATURE_DAYS)
    out = []
    for rec in outcomes.data.values():
        if rec.get("status") == "refused":
            continue
        try:
            old = datetime.fromisoformat(rec.get("uploaded_at") or "") <= cutoff
        except ValueError:
            old = False
        if old or rec.get("downloads"):
            out.append(rec)
    return out


def has_sales(outcomes: ReviewOutcomes) -> bool:
    return any(r.get("downloads") for r in outcomes.data.values())


def rpa_by(outcomes: ReviewOutcomes, field: str, now: Optional[datetime] = None) -> List[Tuple[str, Dict[str, Any]]]:
    """Revenue per asset grouped by a record field ('batch' = event, 'asset_type', 'style'), best first."""
    groups: Dict[str, Dict[str, Any]] = {}
    for rec in _mature_records(outcomes, now):
        name = event_key(rec.get("batch", "")) if field == "batch" else rec.get(field)
        g = groups.setdefault(name or "(unknown)", {"assets": 0, "sold": 0, "downloads": 0, "revenue": 0.0})
        g["assets"] += 1
        g["sold"] += bool(rec.get("downloads"))
        g["downloads"] += int(rec.get("downloads") or 0)
        g["revenue"] += float(rec.get("revenue") or 0)
    for g in groups.values():
        g["rpa"] = round(g["revenue"] / g["assets"], 3)
    return sorted(groups.items(), key=lambda kv: -kv[1]["rpa"])


def format_sales_report(outcomes: ReviewOutcomes) -> List[str]:
    if not has_sales(outcomes):
        return []
    lines = [f"💰 Sales per asset (files sold, or uploaded more than {SALES_MATURE_DAYS} days ago)"]
    for title, field in (("Event / niche", "batch"), ("Asset type", "asset_type"), ("Style", "style")):
        lines.append(f"   {title}:")
        for name, g in rpa_by(outcomes, field)[:12]:
            lines.append(
                f"     • {name[:40]:40s} RPA ${g['rpa']:.2f}  ({g['sold']}/{g['assets']} sold, "
                f"{g['downloads']} downloads, ${g['revenue']:.2f})"
            )
    return lines


# ---------------------------------------------------------------------------- keywords
def build_keyword_performance(outcomes: ReviewOutcomes, now: Optional[datetime] = None) -> Dict[str, Dict[str, Any]]:
    """Top-10 keyword -> assets using it, assets sold, revenue per asset."""
    perf: Dict[str, Dict[str, Any]] = {}
    for rec in _mature_records(outcomes, now):
        for kw in {str(k).strip().lower() for k in (rec.get("keywords") or [])[:10]}:
            p = perf.setdefault(kw, {"assets": 0, "sold": 0, "revenue": 0.0})
            p["assets"] += 1
            p["sold"] += bool(rec.get("downloads"))
            p["revenue"] += float(rec.get("revenue") or 0)
    for p in perf.values():
        p["revenue"] = round(p["revenue"], 2)
        p["rpa"] = round(p["revenue"] / p["assets"], 3)
    return dict(sorted(perf.items(), key=lambda kv: (-kv[1]["rpa"], kv[0])))


def save_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _keyword_verdict(p: Optional[Dict[str, Any]]) -> int:
    """0 = sells, 1 = no evidence, 2 = used often and never sold."""
    if p and p["assets"] >= MIN_ASSETS_FOR_RPA and p["sold"] >= 2:
        return 0
    if p and p["assets"] >= MIN_ASSETS_FOR_WEAK_KEYWORD and p["sold"] == 0:
        return 2
    return 1


def prioritize_keywords(keywords: List[str], perf: Dict[str, Dict[str, Any]], keep_head: int = 5) -> List[str]:
    """
    Reorder only: after the first `keep_head` (title-matched) slots, keywords that sell come first and
    keywords that never sold go last. Nothing is added, so every keyword still describes the image.
    """
    rest = sorted(keywords[keep_head:], key=lambda k: _keyword_verdict(perf.get(k.strip().lower())))
    return keywords[:keep_head] + rest


# ---------------------------------------------------------------------------- Adobe result counts
def parse_adobe_counts(text: str) -> Dict[str, Dict[str, int]]:
    """'keyword, results, gen-AI results' per line (comma, tab, ';' or '|'; thousands separators allowed)."""
    out: Dict[str, Dict[str, int]] = {}
    for line in (text or "").lstrip("﻿").splitlines():
        m = re.match(r'\s*"?([^,;|\t"]+)"?\s*[,;|\t]\s*(.+)$', line)
        if not m or not re.search(r"\d", m.group(2)):
            continue
        rest = m.group(2)
        plain = [p.strip() for p in re.split(r"[,;|\t]", rest)]
        nums = [int(p) for p in plain if p.isdigit()] if all(p.isdigit() or not p for p in plain) else []
        if not nums or len(nums) > 2 or (len(nums) == 2 and nums[1] > nums[0]):
            nums = [int(re.sub(r"\D", "", n)) for n in re.findall(r"\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+", rest)]
        genai = nums[1] if len(nums) > 1 else 0
        out[" ".join(m.group(1).lower().split())] = {"results": nums[0], "genai": min(genai, nums[0])}
    return out


def counts_opportunity(text: str, counts: Dict[str, Dict[str, int]]) -> Optional[float]:
    """Mean 0..100 opportunity of the imported keywords whose words all occur in `text` (None = no match)."""
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    scores = []
    for kw, c in counts.items():
        tokens = set(re.findall(r"[a-z0-9]+", kw))
        if tokens and tokens <= words:
            base = score_market_signal(kw, "adobe_manual", "photo", c["results"], 0).opportunity_score
            # Other gen-AI files are the direct competition: a fully AI-filled search loses a quarter
            scores.append(base * (1 - 0.25 * c["genai"] / max(1, c["results"])))
    return sum(scores) / len(scores) if scores else None


# ---------------------------------------------------------------------------- event scores
class DemandModel:
    """Scores events from the catalog score blended with your own sales, reviews and Adobe counts."""

    def __init__(self, outcomes: Optional[ReviewOutcomes] = None, counts: Optional[Dict[str, Any]] = None):
        self.outcomes = outcomes
        self.counts = counts or {}
        self._rpa = dict(rpa_by(outcomes, "batch")) if outcomes and has_sales(outcomes) else {}
        assets = sum(g["assets"] for g in self._rpa.values())
        self._avg_rpa = sum(g["revenue"] for g in self._rpa.values()) / assets if assets else 0.0
        self._reviews: Dict[str, List[int]] = {}
        for rec in outcomes.data.values() if outcomes else ():
            if rec.get("status") in ("accepted", "refused"):
                self._reviews.setdefault(event_key(rec.get("batch", "")), []).append(rec["status"] == "accepted")

    @classmethod
    def load(cls, dirs: Iterable[Path]) -> "DemandModel":
        """Read the data files from the first of `dirs` that holds each one."""
        dirs = [Path(d) for d in dirs]
        found = next((d / OUTCOMES_FILENAME for d in dirs if (d / OUTCOMES_FILENAME).is_file()), None)
        counts = next((load_json(d / ADOBE_COUNTS_FILENAME) for d in dirs if (d / ADOBE_COUNTS_FILENAME).is_file()), {})
        return cls(ReviewOutcomes(found) if found else None, counts)

    def score(self, event: Dict[str, Any], opportunity: Optional[float] = None) -> float:
        """0..100: 0.4 catalog + 0.3 RPA + 0.2 opportunity + 0.1 acceptance, over the parts that have data."""
        slug = str(event.get("folder_slug", "")).lower()
        parts = [(0.4, float(event.get("demand_score", DEFAULT_DEMAND_SCORE)))]
        rpa = self._rpa.get(slug)
        if rpa and rpa["assets"] >= MIN_ASSETS_FOR_RPA and self._avg_rpa > 0:
            parts.append((0.3, min(100.0, 50.0 * rpa["rpa"] / self._avg_rpa)))  # average event = 50
        manual = counts_opportunity(
            " ".join([str(event.get("name") or event.get("name_tpl", "")), *event.get("scene_seeds", []),
                      *event.get("isolated_seeds", [])]), self.counts
        ) if self.counts else None
        opp = manual if manual is not None else opportunity
        if opp is not None:
            parts.append((0.2, opp))
        reviews = self._reviews.get(slug, [])
        if len(reviews) >= 4:
            parts.append((0.1, 100.0 * sum(reviews) / len(reviews)))
        return sum(w * v for w, v in parts) / sum(w for w, _ in parts)

    def prompt_line(self) -> str:
        """One research-prompt line from your own sales ('' without sales)."""
        if not self._rpa:
            return ""
        best = [n for n, g in self._rpa.items() if g["sold"] and n != "(unknown)"][:5]
        dead = [n for n, g in self._rpa.items() if not g["sold"] and g["assets"] >= 5 and n != "(unknown)"][:5]
        kws = [k for k, p in build_keyword_performance(self.outcomes).items() if _keyword_verdict(p) == 0][:10]
        line = "YOUR ADOBE SALES:"
        if best:
            line += " best revenue per asset: " + "; ".join(best) + "."
        if kws:
            line += " Keywords on files that sell: " + ", ".join(kws) + ". Favour similar buyer needs with NEW subjects."
        if dead:
            line += " Never sold (change angle or skip): " + "; ".join(dead) + "."
        return line + "\n"


def split_evenly_weighted(per_event: int, scores: List[float]) -> List[int]:
    """Prompts per event: one prompt moves from the weakest to the strongest event, the total stays the same."""
    counts = [per_event] * len(scores)
    if per_event >= 2 and len(scores) >= 2 and max(scores) - min(scores) >= 1:
        counts[scores.index(max(scores))] += 1
        counts[scores.index(min(scores))] -= 1
    return counts
