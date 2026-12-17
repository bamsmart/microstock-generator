"""
Adobe Stock AI Director pass (Claude Code CLI, subscription-only).

Refines the Step 1 prompt .txt files with Claude Opus (>= 5.5) by calling the
local `claude -p` CLI that is logged in with a Claude subscription (Pro/Max).

Billing guard (never spend beyond the monthly subscription):
  * Before any call we run `claude auth status` and require
    authMethod == "claude.ai" (subscription login) and apiProvider == "firstParty".
  * The subprocess environment is scrubbed of every variable that could switch
    Claude Code to pay-as-you-go API billing or a cloud provider
    (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, Bedrock/Vertex/Foundry flags, ...).
  * No --fallback-model is passed, and the response's modelUsage is checked: if
    the answer did not come from Opus >= 5.5 the output is discarded.
  * A usage-limit / auth error stops the whole pass cleanly (remaining files are
    left untouched) instead of retrying.

When the refined copy `<original_stem>_director.txt` is written and validated,
the superseded original `.txt` is removed so only one prompt sheet per type
remains (if the director fails or stops, the original `.txt` is kept).
Batch Folder / Suggested File / IDs are validated so Step 2 filename
matching keeps working.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

DEFAULT_MODEL = "claude-opus-5-5"
MIN_OPUS_VERSION = (5, 5)

# Env vars that would make Claude Code bill an API key / cloud account instead
# of the claude.ai subscription. They are removed from the subprocess env.
BILLING_ENV_VARS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_BEDROCK_BASE_URL",
    "ANTHROPIC_VERTEX_BASE_URL",
    "ANTHROPIC_VERTEX_PROJECT_ID",
    "ANTHROPIC_FOUNDRY_API_KEY",
    "ANTHROPIC_FOUNDRY_BASE_URL",
    "ANTHROPIC_FOUNDRY_RESOURCE",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "AWS_BEARER_TOKEN_BEDROCK",
)

USAGE_LIMIT_HINTS = (
    "usage limit",
    "rate limit",
    "rate_limit",
    "limit reached",
    "limit will reset",
    "out of extra usage",
    "credit balance",
    "overloaded",
    "please run /login",
    "invalid api key",
    "not logged in",
)

DIRECTOR_BRIEF = """You are a senior Adobe Stock AI content director and art buyer. You refine
generative-AI prompt sheets that a contributor pastes into Gemini / Google Flow
(Imagen / Veo) to create stock assets for Adobe Stock.

Your goal: every prompt must yield an asset that (1) passes Adobe Stock
generative-AI review on the first try and (2) sells - broad commercial
usefulness for designers, marketers and agencies.

For EACH prompt entry, improve:
1. COMMERCIAL APPEAL - a clear, single concept a buyer would search for; a
   strong focal subject; on-trend but timeless styling; colour palette that
   suits ads and packaging; realistic light; generous, clean COPY SPACE placed
   deliberately (state where: left third, upper third, etc.) when it fits the
   asset type.
2. ADOBE STOCK ACCEPTANCE - photoreal detail and sharp focus on the subject,
   no warped geometry, no garbled text, no extra fingers / malformed anatomy,
   no over-processing, no noise/banding. Respect the asset type rules already in
   the sheet (pure #FFFFFF background for isolated / decor / icon PNG, pure
   #000000 background for screen-blend overlays, seamless edges for textures,
   3:2 / 16:9 / 1:1 aspect ratios, video camera motion and loop rules).
3. IP & COMPLIANCE - remove anything that risks rejection: brand names, logos,
   trademarked products or designs, famous landmarks with property rights,
   copyrighted characters, real or recognisable people, artist names / "in the
   style of", readable text, flags or religious symbols used disrespectfully,
   and any misleading claims. Keep people out unless the entry already
   requires them (then: fictional, diverse, no likeness of real persons).
4. GENAI PROMPT CRAFT - concrete nouns, materials, lighting, lens / camera
   language, composition and mood in natural English; one coherent scene; no
   contradictions; keep the existing exclusions ("no text, no logos, no
   watermarks", background colour rules, aspect ratio phrase). Keep each
   PROMPT a single paragraph and under ~90 words (video prompts may be a bit
   longer if the sheet already uses timing/camera beats).
5. AVOID "QUALITY ISSUES" REJECTS (exposure, soft focus, excessive filtering,
   artifacts/noise). Write prompts that look like an honest, well-exposed
   commercial photograph: soft even diffused light with natural shading,
   correct exposure (no blown highlights, no crushed shadows), true-to-life
   colour, realistic unretouched material texture, natural sharp focus.
   REMOVE words that push the generator into an over-processed / CGI look:
   "razor-sharp", "hyper-detailed", "ultra-detailed", "micro-texture",
   "high contrast", "vivid", "HDR", "8k", "4k", "photorealistic", "hyperrealistic",
   "glossy render", "octane", "masterpiece". Prefer simple subjects with large,
   clean surfaces over intricate filigree, embossing, tiny repeating patterns,
   dense confetti/glitter or fine fibres, which AI renders as smeared mush.
   In NEGATIVE PROMPT include: oversharpened, over-processed, plastic CGI render, waxy
   smeared texture, blown highlights, noise, jpeg artifacts.
5b. ISOLATED PNG ANTI-"QUALITY ISSUES" RULES (CRITICAL — #1 cause of rejects):
   - NEVER use reflective, metallic, satin-brushed, polished brass/gold/silver/chrome,
     or glossy/lacquered surfaces on #FFFFFF — they catch bright white rim reflections
     that cause white cutout halos (halo > 0.20) and Adobe Quality Issues rejects.
     If an entry uses satin brass, polished gold, chrome, or glossy surfaces, REWRITE
     the material to a rich MATTE non-reflective tactile material (unglazed terracotta,
     matte stoneware, carved walnut/oak wood with visible grain, matte stitched leather,
     matte woven fabric, matte anodized dark slate, or natural organic botanicals/food).
   - NEVER make isolated objects featureless smooth airbrushed blobs ("smooth rounded
     clay", "plain block") — they render soft/CGI at 100% zoom. Always include authentic
     macroscopic natural surface texture (wood grain, clay tooth, leather stitching,
     organic skin/veins) lit with directional soft 45-degree studio key light so edges
     and surface grain are crisp at 100% zoom.
   - Always frame the subject to fill 75-80% of the square 1:1 canvas (clean 10%
     pure #FFFFFF margin on all sides) so native 2K pixels stay dense after cutout.
6. TITLE & KEYWORD QUALITY - if an entry has a title-like line, KEYWORD HINTS
   or similar metadata, make it buyer-search oriented: title under 70 chars
   of plain descriptive English (no keyword stuffing, no brand names),
   keywords ordered by importance, the most important 10 first, no
   trademarks, no repeated words, max 49. Never use government agency names,
   fictional characters, artist or real-person names, or wording tied to a
   newsworthy real event.

6. VIDEO PROMPTS (Google Flow / Veo — expensive per generation, zero wasted credits):
   NEVER keep or invent financial charts, graphs, dashboards, stock tickers,
   spreadsheets, screens/monitors with UI, calendars, clocks, signage, book
   pages, keyboards, close-up hands, or anything that causes rendered numbers
   or letters (garbled digits fail OCR & Adobe QC). Rewrite any such video
   entry into purely visual, text-free, number-free continuous motion (locked
   tripod, ultra-slow dolly or glide, continuous uninterrupted calm pacing from
   start to finish, no cuts, no abrupt ending, no fade-out, no morphing — never
   write duration numbers like '5s' or '8 seconds' in the prompt — and always end
   with "no text, no numbers, no digits, no labels, no logos, no watermarks").

STRICT OUTPUT RULES (the file is parsed by software):
- Return ONLY the full refined sheet as plain text. No markdown fences, no
  preamble, no closing remarks.
- Keep the header, workflow section, separators (=====, #####, -----), event
  blocks and the order of entries exactly as they are.
- Keep every entry ID (e.g. [S01], [I03], [V02], [D04]) and keep these lines
  BYTE-IDENTICAL: "Batch Folder", "Suggested File", "Aspect Ratio", "Format",
  "Tool". Do not add or remove entries.
- You may rewrite: the one-line subject after the ID, "PROMPT (COPY BELOW):"
  or "PROMPT (COPY TO GOOGLE FLOW):" text, "NEGATIVE PROMPT" / "AVOID / EXCLUDE"
  text, "KEYWORD HINTS", "Target Buyer" / "Buyer Use".
- After each entry's NEGATIVE PROMPT / AVOID / EXCLUDE (or KEYWORD HINTS line if present) add
  exactly one line starting with "DIRECTOR NOTE :" - a short note in
  English (max 25 words) on what you changed and why it sells / passes
  review.
- LANGUAGE: the entire output must be in English. Translate any non-English
  text in the sheet (header, workflow notes, Buyer Use, subjects, notes) into
  clear English, except the locked lines above, which stay byte-identical.
"""

ID_RE = re.compile(r"^\[([A-Z]{1,3}\d{2,3})\]", re.MULTILINE)
LOCKED_LINE_RE = re.compile(r"^(Batch Folder|Suggested File|Aspect Ratio)\s*:.*$", re.MULTILINE)
PROMPT_MARKER_RE = re.compile(r"^PROMPT \(COPY (?:BELOW|TO GOOGLE FLOW)\):$", re.MULTILINE)


@dataclass
class DirectorResult:
    source: Path
    output: Optional[Path] = None
    ok: bool = False
    model: str = ""
    message: str = ""
    notional_cost_usd: float = 0.0


@dataclass
class DirectorRun:
    ok: bool
    message: str
    auth: Dict = field(default_factory=dict)
    results: List[DirectorResult] = field(default_factory=list)


def subscription_env() -> Dict[str, str]:
    """Copy of os.environ with every API-billing / cloud-provider variable removed."""
    env = {k: v for k, v in os.environ.items() if k not in BILLING_ENV_VARS}
    return env


def find_claude_cli(explicit: Optional[str] = None) -> Optional[str]:
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.exists() else None
    found = shutil.which("claude")
    if found:
        return found
    for cand in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")):
        if cand.exists():
            return str(cand)
    return None


def check_subscription(claude_bin: str) -> Tuple[bool, str, Dict]:
    """Return (ok, reason, auth_info). ok only for a claude.ai subscription login."""
    try:
        proc = subprocess.run(
            [claude_bin, "auth", "status"],
            capture_output=True, text=True, timeout=60, env=subscription_env(),
        )
    except Exception as exc:  # pragma: no cover - environment dependent
        return False, f"Gagal menjalankan 'claude auth status': {exc}", {}
    try:
        info = json.loads(proc.stdout.strip() or "{}")
    except json.JSONDecodeError:
        return False, f"Output 'claude auth status' tidak terbaca: {proc.stdout[:200]} {proc.stderr[:200]}", {}

    if not info.get("loggedIn"):
        return False, "Claude Code belum login. Jalankan 'claude' lalu /login dengan akun langganan (Pro/Max).", info
    if info.get("authMethod") != "claude.ai":
        return False, (
            f"Claude Code login dengan metode '{info.get('authMethod')}', bukan langganan claude.ai. "
            "Director dihentikan supaya tidak memakai billing API."
        ), info
    if info.get("apiProvider", "firstParty") != "firstParty":
        return False, f"Provider '{info.get('apiProvider')}' bukan Anthropic langsung. Director dihentikan.", info
    plan = info.get("subscriptionType") or info.get("planTier") or "?"
    return True, f"Login langganan Claude ({plan}) OK", info


def _opus_version(model_name: str) -> Optional[Tuple[int, int]]:
    m = re.search(r"opus-(\d+)(?:-(\d+))?", model_name or "")
    if not m:
        return None
    major = int(m.group(1))
    minor = int(m.group(2)) if m.group(2) and len(m.group(2)) <= 2 else 0
    return (major, minor)


def _primary_model(model_usage: Dict) -> str:
    best, best_out = "", -1
    for name, usage in (model_usage or {}).items():
        out = int((usage or {}).get("outputTokens", 0))
        if out > best_out:
            best, best_out = name, out
    return best


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n", "", t)
        t = re.sub(r"\n```\s*$", "", t)
    return t.strip() + "\n"


def validate_refined(original: str, refined: str) -> List[str]:
    """Structural checks so Step 2 matching keeps working."""
    problems: List[str] = []
    orig_ids = ID_RE.findall(original)
    new_ids = ID_RE.findall(refined)
    if orig_ids != new_ids:
        problems.append(f"ID entri berubah ({len(orig_ids)} -> {len(new_ids)})")
    orig_lines = [m.group(0).strip() for m in LOCKED_LINE_RE.finditer(original)]
    new_lines = [m.group(0).strip() for m in LOCKED_LINE_RE.finditer(refined)]
    if orig_lines != new_lines:
        problems.append("Baris Batch Folder / Suggested File / Aspect Ratio berubah")
    if orig_ids and len(PROMPT_MARKER_RE.findall(refined)) < len(PROMPT_MARKER_RE.findall(original)):
        problems.append("Ada blok PROMPT yang hilang")
    return problems


def director_output_path(src: Path) -> Path:
    return src.with_name(f"{src.stem}_director{src.suffix}")


def refine_file(
    src: Path,
    claude_bin: str,
    model: str = DEFAULT_MODEL,
    timeout_sec: int = 900,
    effort: Optional[str] = None,
) -> Tuple[DirectorResult, bool]:
    """Refine one file. Returns (result, stop_all) - stop_all on usage/auth errors."""
    res = DirectorResult(source=src)
    original = src.read_text(encoding="utf-8")
    if not PROMPT_MARKER_RE.search(original):
        res.message = "Bukan file prompt (tidak ada blok 'PROMPT (COPY ...):'), dilewati"
        return res, False

    cmd = [
        claude_bin, "-p",
        "--model", model,
        "--output-format", "json",
        "--tools", "",
        "--no-session-persistence",
        "--disable-slash-commands",
        "--strict-mcp-config",
        "--system-prompt", DIRECTOR_BRIEF,
    ]
    if effort:
        cmd += ["--effort", effort]
    user_msg = (
        "Refine this Adobe Stock prompt sheet as the AI director. "
        "Return the complete refined sheet only.\n\n" + original
    )
    # Run from an empty temp dir so no project CLAUDE.md / settings are pulled in.
    with tempfile.TemporaryDirectory(prefix="stock_director_") as tmp:
        try:
            proc = subprocess.run(
                cmd, input=user_msg, capture_output=True, text=True,
                timeout=timeout_sec, env=subscription_env(), cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            res.message = f"Timeout setelah {timeout_sec} detik"
            return res, False

    raw = proc.stdout.strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}
    text_blob = f"{raw[:500]} {proc.stderr[:500]}".lower()

    if not payload or payload.get("is_error") or payload.get("subtype") != "success":
        detail = (payload.get("result") if payload else None) or proc.stderr.strip() or raw[:300]
        res.message = f"Claude Code error: {str(detail)[:300]}"
        stop = any(h in text_blob or h in str(detail).lower() for h in USAGE_LIMIT_HINTS)
        return res, stop

    model_used = _primary_model(payload.get("modelUsage", {}))
    res.model = model_used
    try:
        res.notional_cost_usd = float(payload.get("total_cost_usd") or 0.0)
    except (TypeError, ValueError):
        pass
    ver = _opus_version(model_used)
    if ver is None or ver < MIN_OPUS_VERSION:
        res.message = f"Model yang menjawab '{model_used}' di bawah Opus 5.5, hasil dibuang"
        return res, True

    refined = _strip_fences(str(payload.get("result", "")))
    problems = validate_refined(original, refined)
    if problems:
        res.message = "Hasil tidak lolos validasi struktur: " + "; ".join(problems) + " (file asli tetap dipakai)"
        return res, False

    out = director_output_path(src)
    out.write_text(refined, encoding="utf-8")
    # Remove the superseded original .txt so only the refined _director.txt remains.
    if out != src:
        src.unlink(missing_ok=True)
    res.output = out
    res.ok = True
    res.message = "OK"
    return res, False


def run_director(
    files: List[Path],
    model: str = DEFAULT_MODEL,
    claude_bin: Optional[str] = None,
    timeout_sec: int = 900,
    effort: Optional[str] = None,
    log: Callable[[str], None] = print,
) -> DirectorRun:
    """Refine every file with the subscription-only guard. Never raises for normal failures."""
    v = _opus_version(model)
    if model not in ("opus",) and (v is None or v < MIN_OPUS_VERSION):
        return DirectorRun(False, f"Model '{model}' ditolak: minimal Opus 5.5 (mis. {DEFAULT_MODEL}).")

    cli = find_claude_cli(claude_bin)
    if not cli:
        return DirectorRun(False, "Claude Code CLI ('claude') tidak ditemukan. Install Claude Code lalu login.")

    ok, reason, info = check_subscription(cli)
    log(f"🎬 AI Director: {reason}")
    if not ok:
        return DirectorRun(False, reason, auth=info)
    if os.environ.get("ANTHROPIC_API_KEY"):
        log("   ℹ️ ANTHROPIC_API_KEY terdeteksi di environment, tetapi TIDAK diteruskan ke Claude Code (billing tetap langganan).")

    run = DirectorRun(True, reason, auth=info)
    for src in files:
        src = Path(src)
        if not src.exists():
            run.results.append(DirectorResult(source=src, message="File tidak ditemukan"))
            continue
        if src.stem.endswith("_director"):
            continue
        log(f"   ✍️  Director ({model}) memproses: {src.name} ...")
        res, stop = refine_file(src, cli, model=model, timeout_sec=timeout_sec, effort=effort)
        run.results.append(res)
        if res.ok:
            log(f"   ✅ {res.output.name}  [model: {res.model}]")
        else:
            log(f"   ⚠️ {src.name}: {res.message}")
        if stop:
            run.ok = False
            run.message = f"Dihentikan: {res.message}"
            log(f"   ⛔ {run.message}. Sisa file tidak diproses (tidak ada fallback ke API berbayar).")
            break
    return run
