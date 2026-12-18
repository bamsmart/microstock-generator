"""
Prompt History & Anti-Repeat Engine for Daily Step 1 Research.

Keeps a rolling log of every generated prompt (default: last 120 days) in
<prompts_dir>/prompt_history.json so daily runs never produce the same subject twice.

Duplicate detection:
  - Exact `variant_key` match (offline library combinations)
  - Fuzzy content similarity (Jaccard on subject-bearing words) >= threshold
  - Same meaning (OpenCLIP text cosine), when OpenCLIP is installed
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .semantic_audit import SemanticAuditor

# Boilerplate words injected by the commercial recipe — ignored for similarity scoring
_BOILERPLATE = {
    "isolated", "pure", "solid", "white", "background", "ffffff", "studio", "lighting", "light", "soft",
    "even", "crisp", "clean", "edges", "edge", "shadow", "shadows", "drop", "cast", "text", "logos",
    "logo", "watermark", "watermarks", "copy", "space", "negative", "natural", "frame", "centered",
    "filling", "margin", "sides", "subject", "silhouette", "uncropped", "full", "commercial",
    "photograph", "photography", "product", "editorial", "authentic", "textures", "texture", "sharp",
    "focus", "lens", "shot", "with", "from", "and", "the", "for", "into", "onto", "over", "under",
    "zero", "gradient", "vignette", "seamless", "noise", "free", "grain", "realistic", "color",
    "grading", "designer", "typography", "generous", "third", "left", "right", "upper", "view",
    "front", "angle", "degree", "softbox", "softboxes", "rim", "macro", "aperture", "detail",
    "highly", "professional", "catalog", "cutout", "high", "quality", "lit", "evenly", "fully",
}

_WORD_RE = re.compile(r"[a-z]{3,}")

# Words that describe color/finish/size, not the motif itself (ignored by the cross-event repeat check)
_MOTIF_FILLER = {
    "golden", "gold", "silver", "red", "green", "blue", "teal", "navy", "crimson", "emerald", "pink", "purple",
    "orange", "yellow", "brown", "black", "warm", "cool", "deep", "dark", "rich", "bright", "subtle", "gentle",
    "floating", "drifting", "falling", "glowing", "matte", "small", "tiny", "large", "simple", "modern",
    "overlay", "particle", "design", "abstract", "festive", "themed", "inspired", "colors", "colored",
}

# Looks that AI models fall back to again and again: once used for a format, they rest for a while
# even when the event (theme) is different ("golden bokeh" overlay every day).
OVERUSED_MOTIFS = ("bokeh", "glitter", "sparkle", "sparkles", "light particles", "gradient", "silk wave", "terracotta")
OVERUSED_MOTIF_REST_DAYS = 21


def motif_tokens(text: str) -> set:
    return {w for w in content_tokens(text) if w not in _MOTIF_FILLER}


def content_tokens(text: str) -> set:
    return {w for w in _WORD_RE.findall((text or "").lower()) if w not in _BOILERPLATE}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class PromptHistory:
    def __init__(self, history_path: Path, retention_days: int = 120, similarity_threshold: float = 0.5,
                 embed_text: Optional[Callable[[str], Optional[List[float]]]] = None, semantic_threshold: float = 0.90):
        self.path = Path(history_path)
        self.retention_days = max(1, int(retention_days))
        self.threshold = float(similarity_threshold)
        self._embed_text = embed_text
        self.semantic_threshold = float(semantic_threshold)
        self._vectors: Dict[str, Optional[List[float]]] = {}
        self.entries: List[Dict[str, Any]] = self._load()
        self._prune()

    def _load(self) -> List[Dict[str, Any]]:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                return list(data.get("entries", []))
            except Exception:
                return []
        return []

    def _prune(self):
        cutoff = datetime.now() - timedelta(days=self.retention_days)
        kept = []
        for e in self.entries:
            try:
                if datetime.fromisoformat(e.get("date", "")) >= cutoff:
                    kept.append(e)
            except Exception:
                continue
        self.entries = kept

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(
                json.dumps({"retention_days": self.retention_days, "entries": self.entries}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self.path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass

    def _signature_text(self, subject: str, theme: str, raw_prompt: str) -> str:
        head = " ".join((raw_prompt or "").split()[:22])
        return f"{subject} {theme} {head}"

    def _same_meaning(self, a: str, b: str) -> bool:
        """Same subject in other words ('brass lantern' / 'golden metal lamp'); False without an embedder."""
        if not self._embed_text or not a or not b:
            return False
        for t in (a, b):
            if t not in self._vectors:
                self._vectors[t] = self._embed_text(t)
        va, vb = self._vectors[a], self._vectors[b]
        return bool(va and vb) and SemanticAuditor.cosine_similarity(va, vb) >= self.semantic_threshold

    def is_duplicate(
        self,
        subject: str,
        theme: str,
        raw_prompt: str,
        asset_type: str,
        variant_key: Optional[str] = None,
        extra_pool: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        pool = list(self.entries) + list(extra_pool or [])
        sig = content_tokens(self._signature_text(subject, theme, raw_prompt))
        subj_tokens = content_tokens(subject)
        for e in pool:
            if variant_key and e.get("variant_key") == variant_key:
                return True
            if e.get("asset_type") != asset_type:
                continue
            if subj_tokens and subj_tokens == set(e.get("subject_tokens", [])):
                return True
            if jaccard(sig, set(e.get("sig_tokens", []))) >= self.threshold:
                return True
            if self._same_meaning(subject, str(e.get("subject", ""))):
                return True
        return False

    def is_cross_event_repeat(
        self,
        subject: str,
        asset_type: str,
        extra_pool: Optional[List[Dict[str, Any]]] = None,
        overlap: float = 0.67,
        motif_rest_days: int = OVERUSED_MOTIF_REST_DAYS,
    ) -> Optional[str]:
        """
        Same look reused under another event name. `is_duplicate` folds the event name into the
        signature, so 'golden bokeh dust' (Mental Health) and 'golden bokeh embers' (Lunar New Year)
        never matched. This compares the subject motif alone across ALL events of the same asset type.
        Returns a short reason, or None.
        """
        mine = motif_tokens(subject)
        low = (subject or "").lower()
        cutoff = datetime.now() - timedelta(days=max(1, int(motif_rest_days)))
        for e in list(self.entries) + list(extra_pool or []):
            if e.get("asset_type") != asset_type:
                continue
            other_subj = str(e.get("subject", ""))
            other = motif_tokens(other_subj)
            if mine and other and len(mine & other) / min(len(mine), len(other)) >= overlap:
                return f"same motif as '{other_subj}'"
            try:
                recent = datetime.fromisoformat(str(e.get("date", ""))) >= cutoff
            except Exception:
                recent = True
            if recent:
                o_low = other_subj.lower()
                for m in OVERUSED_MOTIFS:
                    if re.search(rf"\b{m}\b", low) and re.search(rf"\b{m}\b", o_low):
                        return f"overused motif '{m}' already used in the last {motif_rest_days} days"
        return None

    def recent_subjects_for(self, asset_type: str, limit: int = 12) -> List[str]:
        out: List[str] = []
        for e in reversed(self.entries):
            if e.get("asset_type") == asset_type:
                subj = str(e.get("subject", "")).strip()
                if subj and subj not in out:
                    out.append(subj)
            if len(out) >= limit:
                break
        return out

    def make_entry(
        self,
        subject: str,
        theme: str,
        raw_prompt: str,
        asset_type: str,
        variant_key: Optional[str] = None,
        style: Optional[str] = None,
    ) -> Dict[str, Any]:
        entry = {
            "date": datetime.now().isoformat(timespec="seconds"),
            "asset_type": asset_type,
            "subject": subject,
            "theme": theme,
            "variant_key": variant_key or "",
            "subject_tokens": sorted(content_tokens(subject)),
            "sig_tokens": sorted(content_tokens(self._signature_text(subject, theme, raw_prompt))),
        }
        if style:
            entry["style"] = style
        return entry

    def style_history(self, extra_pool: Optional[List[Dict[str, Any]]] = None) -> Dict[str, List[str]]:
        """Per-subject list of styles already used (for adobe_stock_rules.pick_styles, max 3 per subject)."""
        out: Dict[str, List[str]] = {}
        for e in list(self.entries) + list(extra_pool or []):
            style = e.get("style")
            if not style:
                continue
            key = re.sub(r"\s+", " ", str(e.get("subject", "")).strip().lower())
            if key and style not in out.setdefault(key, []):
                out[key].append(style)
        return out

    def add(self, entry: Dict[str, Any]):
        self.entries.append(entry)

    def recent_subjects(self, limit: int = 60) -> List[str]:
        out: List[str] = []
        for e in reversed(self.entries):
            label = f"{e.get('asset_type', '')}: {e.get('subject') or e.get('theme', '')}".strip()
            if label not in out:
                out.append(label)
            if len(out) >= limit:
                break
        return out
