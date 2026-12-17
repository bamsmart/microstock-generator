# Microstock Generator 🚀

[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-green.svg)](#quick-start-1-click-launchers)
[![Stock Compliance](https://img.shields.io/badge/compliance-Adobe%20Stock%20%7C%20Shutterstock%20%7C%20Freepik%20%7C%20Getty-orange.svg)](#microstock-compliance--skills)
[![Cost](https://img.shields.io/badge/cost-100%25%20Free--Tier%20%2F%20%240-brightgreen.svg)](#free-tier-ai-setup-optional-0)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](#license)

A **$0 / Free-Tier Hybrid Microstock Automation Pipeline (v3.3)** covering **high-demand seasonal research**, **tool-separated prompt generation**, **Quantitative QC + ORB visual clustering**, **Free-Tier Vision QC & 3-tier Adobe Stock SEO metadata**, **pre-upscale sharpening + 4x AI super-resolution**, **enclosed-window & anti-halo transparent cutouts**, **FFmpeg ProRes `.mov` / H.264 video preparation**, **XMP/IPTC & CSV export**, and **staggered SFTP upload**.

> 💡 **1-Click Hybrid Workflow (3 Clean Desktop Launchers):** Double-click `Step1_Research_Prompts.command` (enter a custom topic like `Chinese Lunar New Year` / `April Mob` or press Enter for default daily events) to export **4 tool-specific `.txt` files** (`gemini_illustration_asset_*`, `flow_isolated_asset_*`, `flow_banner_background_and_etc_*`, and **2 best** `flow_video_asset_*`) refined with **Adobe Stock AI Director (Claude Opus 5.5)** into `*_director.txt` → drop raw assets into `<batch>/raw/` → double-click `Step2_Process_And_Metadata.command` → upload `result/` + `adobe_stock_metadata.csv` manually or via `Step3_Upload_SFTP.command` (`--staggered`, max `5/day`). Run `./run.sh --report` anytime for offline portfolio analytics.

---

## 📑 Table of Contents
1. [Project Purpose & Mission](#project-purpose--mission)
2. [End-to-End Pipeline Architecture](#end-to-end-pipeline-architecture)
3. [Core v3.3 Capabilities](#core-v33-capabilities)
4. [Quick Start (1-Click Launchers)](#quick-start-1-click-launchers)
5. [Free-Tier AI Setup (Optional, $0)](#free-tier-ai-setup-optional-0)
6. [Folder Structure](#folder-structure)
7. [CLI Reference & Scheduled Automation](#cli-reference--scheduled-automation)
8. [Configuration (`config.yaml`)](#configuration-configyaml)
9. [Global Event Catalog (43 Commercial Events)](#global-event-catalog-43-commercial-events)
10. [Microstock Compliance & Skills](#microstock-compliance--skills)
11. [Security, Troubleshooting & License](#security-troubleshooting--license)

---

## Project Purpose & Mission

**Microstock Generator** is built for one clear goal: **consistently producing the highest-demanded commercial stock assets (photos, transparent PNG cutouts, design assets, and videos) that pass Adobe Stock and major microstock marketplaces with zero rejection and zero quality issues — at $0 operational cost.**

Rather than generating random AI visuals and hoping they survive moderation, the pipeline enforces two strict pillars end to end:

1. **Highest-Demanded Commercial Assets (Sellability First):**
   - Targets buyer demand **3–4 months ahead** (`H-45..H-150`) across 43 Global Commercial Events & evergreen high-value verticals (hard-to-photograph B2B concepts, healthcare/wellness, sustainability, copy-space layouts, isolated everyday/seasonal PNGs, Local Flavor, and VFX/motion loops).
   - Validates demand vs. competition via **Market Signals** (Pixabay / Shutterstock / Pexels / opt-in Apify with persistent hard quota limits, zero-key safe) and feeds real Adobe review outcomes (`--import-review` / `--review-report`) back into Step 1 research.
   - Keeps daily output lean and high-signal (**16 prompts/day** aligned with **5 staggered uploads/day**) with 120-day anti-repeat memory and style rotation (max 3 iterations/subject).
2. **Zero Rejection & Zero Quality Issues (Curator-Grade Guardrails):**
   - **Pre-generation protection (saves Flow/Gemini credits):** Blocks IP/brand/artist/newsworthy risks, CGI buzzwords, and **QA-killer video triggers** (financial charts, dashboards, UI screens, digits, clocks, hands, whip pans) *before* spending 24 credits/clip on Google Flow.
   - **Pre-upload technical & visual gating:** Smart Quantitative QC (border-adaptive sharpness, dark-canvas `#000000` overlay support, smooth-surface `blur_effect` handoff, white background uniformity), **Apple Vision / Tesseract OCR** text-in-image gate (images + video 5s thumbnails), **Gemini/Flow sparkle watermark detection**, **100%-zoom detail-crop Vision QC** with fail-closed outage deferral, anti-similar-content dedup (pHash + ORB clustering + OpenCLIP), accurate **Photos vs. Illustrations** metadata auditing (max 49 keywords), lossless video remuxing, and motion-jump QC.

---

## End-to-End Pipeline Architecture

```mermaid
flowchart TD
    S1["Step 1: Step1_Research_Prompts.command<br>Custom Topic Prompt or 43 Global Events H-45..H-150 + AI Director (Opus 5.5)"] --> P1["prompts/: 4 Separate .txt Files (*_director.txt) + .json<br>gemini_illustration_asset_*_director.txt (Gemini 3:2)<br>flow_isolated_asset_*_director.txt (Google Flow 1:1, Matte Tactile)<br>flow_banner_background_and_etc_*_director.txt (Banner/Bg/Overlay/Texture/Icon)<br>flow_video_asset_*_director.txt (Google Flow .mov, 2 Best QA-Safe)"]
    P1 --> S2["Manual Generate & Drop<br>Save raw 2K/4K .jpg/.png & 1080p/4K .mp4/.mov into <batch>/raw/"]

    S2 --> IMG["Images Pipeline (Step 2)"]
    S2 --> VID["Videos Pipeline (Step 2 - 35% Royalty)"]

    IMG --> B["[1/5] Corrupt Preflight + pHash Dedup<br>Within-batch <=6 & Global Portfolio <=9 -> rejected_similar/"]
    B --> QG["[1b/5] Quantitative QC + OCR + Watermark Gate<br>Border-Adaptive Laplacian, Dark-Overlay ROI, WhiteBG std<14, Apple Vision OCR, Sparkle Check"]
    QG --> ORB["[1c/5] ORB Visual Clustering<br>Max 3 variations/concept + Min 4 concepts/batch"]
    ORB --> V["[2/5] Free-Tier 100%-Zoom Vision QC + 3-Tier SEO<br>Thumbnail + 2x 100% Detail Crops + Fail-Closed Deferral -> rejected_ai_qa/"]
    V --> U["[3/5] Pre-Upscale USM (<300) + Adaptive Upscayl<br>2x when 2x clears 4 MP, 4x only below ~1 MP, Skips >= 4 MP"]
    U --> PP["[4/5] Border-Connected White Matte (>244 -> #FFFFFF)<br>BiRefNet/PyMatting PNG (feather 0.5) or sRGB 95% JPEG | Lanczos <= 20 MP"]
    PP --> QA["[5/5] Hard-Reject IQA + Photos/Illustrations Audit + XMP/CSV<br>blur<=0.40, noise<=12, halo<=0.16, max 49 kw -> rejected_qa/"]

    VID --> VP["5-60s & 1080p/4K Preflight + 5s OCR/Watermark + Motion QC<br>FFmpeg -an + Lossless Remux or H.264 20M/45M .mp4 (default)"]

    QA -->|"PASSED ✅"| RES["<batch>/result/ + Dark-BG QA Sheet<br>Assets + adobe_stock_metadata.csv + manifest.json"]
    VP -->|"PASSED ✅"| RES
    RES --> UP["Step 3: Adobe Stock Upload<br>Drag & Drop + CSV OR Step3_Upload_SFTP.command (--staggered <=5/day)"]
    UP --> LOG["logs/run_*.txt<br>Auto-redacted execution report"]
```

---

## Core v3.3 Capabilities

- **4-File Tool-Specific Step 1 Prompts + Interactive Custom Topic + AI Director (`--research-all --director` & `--import-json`):** Double-clicking `Step1_Research_Prompts.command` prompts for an optional **custom topic** (e.g. `Chinese Lunar New Year`, `April Mob`) or defaults to **43 Global Commercial Events** (`event_history.json` 45-day cooldown, H-45..H-150 window), filters non-commercial sports/news noise from **Google Trends RSS**, enforces **anti-"Quality Issues" matte tactile isolated rules** (blocking reflective/metallic/glossy rim-halo traps and featureless CGI blobs), and writes **4 separate `.txt` files**:
  - `gemini_illustration_asset_<ts>.txt` — **Gemini** Scene & editorial photography (`3:2`, `.jpg` output).
  - `flow_isolated_asset_<ts>.txt` — **Google Flow** Isolated flat digital `#FFFFFF` cutouts (`1:1`, `.png` output, strictly matte non-reflective tactile subjects with 45° directional studio key light, 90mm macro f/11, 75–80% frame fill, zero `"softbox"`/`"studio sweep"`).
  - `flow_banner_background_and_etc_<ts>.txt` — **Google Flow** Design Assets (Screen-blend Overlays on `#000000`, Seamless Textures, Banners, Decor PNGs, and Icons).
  - `flow_video_asset_<ts>.txt` — **Google Flow (Veo)** **2 best** AI motion clips per run (`video_prompts_total: 2`, `16:9` / `9:16`, `.mov`/`.mp4` output) protected by **4-layer pre-generation QA guards** (`assess_video_qa_risk` + `lint_video_prompt` + LLM rules + AI Director brief) that block chart/dashboard/UI/number/hand/whip-pan triggers *before* spending Flow credits.
  - **Adobe Stock AI Director (Claude Opus >= 5.5, Subscription-Only):** `Step1_Research_Prompts.command` runs `--director` via the local `claude -p` CLI using a `claude.ai` subscription (stripping `ANTHROPIC_API_KEY` and cloud billing env vars), refines **all 4 sheets including `flow_video_asset_*.txt`** (`PROMPT (COPY BELOW):` and `PROMPT (COPY TO GOOGLE FLOW):`), rewrites reflective/glossy isolated materials to matte tactile materials, validates locked IDs/filenames, writes `*_director.txt`, and removes the superseded raw `.txt`.
- **Anti-Similar-Content Defense (Global pHash + ORB Clustering + Auto-Diversified SEO + OpenCLIP):** Checks within-batch pHash (`<= 6`), cross-batch `.portfolio_index.json` pHash (`<= 9`, rejecting Hamming distance `< 10`), ORB + Lowe ratio visual clustering (**Max 3 variations per concept**, **Min 4 distinct concepts per batch**, `enforce_batch_diversity: true`), **auto-diversifies keywords** when portfolio overlap exceeds `65%` (promoting unique tags to top-10 slots before XMP/CSV export), and supports optional OpenCLIP `ViT-B-32` cosine similarity (`>= 0.92`).
- **Pre-LLM Smart Quantitative QC, Strict 100%-Zoom Vision QC, Watermark Gate & Fail-Closed Outage Guard:** Measures border-adaptive isolated foreground sharpness & dark-canvas (`#000000`) overlay active-pixel sharpness (`Laplacian >= 100.0`, with smooth minimalist surface handoff to Vision QC when `40 <= lap < 100` & `blur_effect <= 0.38`), `#FFFFFF` floor uniformity (`std < 14.0`, `mean >= 235`) & high-frequency noise (`var < 5.0`), 3px outer-contour halo intensity (`< 0.15`), and ICC presence before Vision QC; checks bottom-right **Gemini/Flow sparkle watermarks** (`watermark_detector.py`, ignoring starfields); builds a composite inspection sheet combining the 1024px thumbnail with **2 native 100%-zoom detail crops** (`qa_detail_crops: 2`); **defers assets in `raw/`** instead of passing them unchecked when Vision APIs hit rate limits (`defer_on_vision_outage: true`); injects Step-1 matched theme/buyer context + quant metrics into **strict Vision QC** (`passed` requires `score >= 0.78` and `0 detected_issues`, strips `"white background"` from transparent PNG titles/keywords); applies gentle Unsharp Mask (`radius=1.0`, `amount=0.5`) when `Laplacian < 300.0`; and **hard-rejects** final outputs failing `blur_effect > 0.45`, `noise_sigma > 12.0`, or `halo_score > 0.25`.
- **Border-Connected Anti-Halo Matting, Enclosed-Window Punching & 16–20 MP Supersampling:** Flattens only **border-connected exterior** near-white pixels (`RGB > 244 -> #FFFFFF`, preserving interior specular highlights) prior to BiRefNet-Lite + Guided Filter + enclosed `#FFFFFF` window/sliver punching + Color-Projection Matting + background-aware `fill_interior_pinholes` + configurable `feather_radius` (`0.5` crisp hard-edge) + PyMatting `estimate_foreground_ml` (MIT), skips Upscayl when raw inputs are already `>= 12 MP`, caps output at `<= 20 MP` via Lanczos, and exports sRGB `IEC61966-2.1` assets + pure-Python lossless Adobe XMP/EXIF.
- **Per-File Incremental Manifest & Prompt Auto-Naming:** SHA-256 `raw_hash` tracking in `result/manifest.json` processes only newly added files; `prompts_*.json` auto-renames random generator filenames to SEO stems (`<= 30 chars`) while strictly preserving `.jpg`/`.png`/`.mov`/`.mp4`.
- **FFmpeg Lossless Remux / H.264 & ProRes Video Processing + Motion QC:** Strips native Veo audio (`-an`), **losslessly remuxes** already-compliant H.264 clips without re-encoding (`remux_if_compliant: true`), normalizes non-standard framerates (e.g. `48 -> 30 fps`), exports **`h264_adobe` CBR `.mp4`** (default: 20M HD / 45M 4K) or optional Apple ProRes 422 HQ `.mov`, runs **frame-to-frame motion consistency QC** (`motion_qc_enabled: true`) to flag mid-clip morph jumps/flicker, checks corner watermarks, caps similar clips at `3` per concept, audits a 3-frame `t=5.0s` thumbnail filmstrip via Vision QC, and renders `qa_video_contact_sheet.jpg`.
- **Event-Prioritized Staggered SFTP Upload Scheduler (`--staggered`):** Distributes uploads capped at `5 files / 24h` (default) using `.upload_schedule_state.json`, prioritizing seasonal batches closest to their upcoming moving/fixed holiday (`priority_by_event_date: true`, `min_lead_days: 21`) while deprioritizing already-too-late events.
- **Adobe Stock Gen-AI Rulebook (`adobe_stock_rules.py`):** Unified compliance guard across prompts (photo & video) and metadata (`max_keywords: 49`, accurate **Photos vs. Illustrations** content-type detection so illustration/design keywords like `illustration` and `3d render` are preserved for non-photo assets, targeted IP/government/fictional-character/newsworthy/AI-label stripping without over-stripping legitimate words like `gemini`), style rotation (max `3` iterations per subject), niche drilling, and adaptive upscale-ratio checks (`adaptive_scale: true`).
- **Market Signals & Niche Filter (Zero Adobe Stock API Key Needed):** Evaluates niche demand vs. competition using free alternatives (**Pixabay API** → **Shutterstock API** → **Pexels API**, plus opt-in **Apify Adobe Stock Scraper**) with a persistent **Hard Quota & Rate-Limit Guard** (`.market_signal_quota.json`), **24-hour disk cache** (`.market_signal_cache.json`, 0 quota on cache hit), per-run query cap (`12`), and HTTP `429` / header auto-lockout. Works **as-is with zero keys** (0 HTTP calls).
- **Adobe Review Outcomes Feedback Loop (`--import-review` / `--review-report`):** Automatically logs uploaded files as `pending` in `.review_outcomes.json`, imports portal review results (CSV or pasted text), reports acceptance rate by asset type, batch/niche, style, and top refusal reasons, and **feeds winning/weak styles & refusal insights back into Step 1 research**.
- **Sales Feedback Loop (`sales.py`, `--import-sales` / `--import-adobe-counts`):** Computes revenue per asset by event, type and style; writes `keyword_performance.json` (keywords that sell move up, keywords that never sold move down; nothing is added); and scores events as `0.4 catalog + 0.3 RPA + 0.2 opportunity + 0.1 acceptance` over whatever data exists. Daily rotation is a weighted draw on that score, and the strongest event of the day gets one extra prompt per type from the weakest. Each import replaces a file's earlier totals, so use all-time figures.
- **Similar-Content Guards:** With `open-clip-torch` installed, Step 1 skips subjects that mean the same as earlier prompts, and Step 2 moves cross-batch lookalikes and anything past 3 files per concept per 30 days to `rejected_similar/`. Staggered uploads send at most 2 files per event and one file per concept per day.
- **Local OCR Text-in-Image Gate (`text_detector.py`):** Detects garbled or readable AI lettering (ignoring standalone years like `2027`) via Apple Vision (`pip install pyobjc-framework-Vision`) or Tesseract (`brew install tesseract`); gracefully skipped without rejecting if neither backend is installed.

---

## Quick Start (1-Click Launchers)

### Step 0: Prerequisites
1. **Python 3.10, 3.11, or 3.12** (`brew install python@3.11` on macOS).
2. **Upscayl** (4x local upscaler): [upscayl.org](https://www.upscayl.org/) or `brew install --cask upscayl`.
3. **FFmpeg** (required for Video processing): `brew install ffmpeg` (macOS) / `winget install Gyan.FFmpeg` (Windows) / `sudo apt install ffmpeg` (Linux).
4. *(Optional)* **ExifTool**: `brew install exiftool`.

### 1-Click Launchers (Strictly 3 Step Launchers on Desktop)

Only the **3 canonical step launchers** are synced to `~/Desktop/microstock_generator/` (all other utility launchers like `Reset_Generated_Files.command` and `run.command` stay in the repo root only):

| Step | Launcher | Action |
|---|---|---|
| **Step 1** | `Step1_Research_Prompts.command` | Prompts for an optional custom topic (e.g. `Chinese Lunar New Year`, `April Mob`) or Enter for default rotation → generates **4 separate `.txt` files** (`gemini_illustration_asset_*`, `flow_isolated_asset_*`, `flow_banner_background_and_etc_*`, and **2 best** `flow_video_asset_*`) + `prompts_*.json` refined with **AI Director (Claude Opus 5.5)** (`--no-director` to skip). |
| *(Manual)* | *Generate & Drop Raw* | Generate Illustration/Scene in Gemini (`3:2`), Isolated & Banner/Bg & Video (`16:9` / `9:16`, 8s, upscale 720p→1080p/4K in Flow) and drop raw files into `<batch>/raw/`. |
| **Step 2** | `Step2_Process_And_Metadata.command` | Runs unified Image + Video QC, dedup, ORB clustering, Upscayl/PyMatting/FFmpeg processing, CSV/XMP embedding, and opens Dark-BG QA contact sheets (`caffeinate -i`). |
| **Step 3** | `Step3_Upload_SFTP.command` | *(Optional)* Pushes pending `result/` files to Adobe Stock SFTP when SFTP is unlocked (otherwise drag & drop + **Upload CSV** in browser). |
| **Reset** *(Repo Root Only)* | `Reset_Generated_Files.command` | Previews & clears generated artifacts (`upscaled/`, `result/`, `rejected_*`, QA sheets, caches, `prompts/`, run logs) with `y/N` confirmation (`raw/` kept unless `--include-raw`). |

> 🪟 **Windows / Linux:** Run `run.bat` (Windows) or `./run.sh` (Linux/macOS). Launchers auto-create and self-heal `.venv`.

---

## Free-Tier AI Setup (Optional, $0)

Without API keys, Step 1 uses the offline curated library + compliance validator and Step 2 uses `LocalMetadataEngine`. To enable live **Free-Tier LLM research** and **Vision QC + SEO**:

```bash
cp .env.example .env
```

Set any available free keys in `.env` (**Text & Vision chain:** Gemini `gemini-3.5-flash-lite` → Groq → NVIDIA NIM → GitHub Models → OpenRouter `:free`):
- `GEMINI_API_KEY` — Primary Step 1 Concept Synthesis & Vision QC + SEO Metadata ([Google AI Studio](https://aistudio.google.com/apikey))
- `GROQ_API_KEY` — Fast Fallback #1 for Step 1 Research & Vision `qwen/qwen3.8-27b` ([Groq Console](https://console.groq.com/keys))
- `NVIDIA_API_KEY` *(optional)* — Free-tier Vision (`Nemotron VL` / `Gemma 4`) & text fallback, zero credit card ([NVIDIA Build](https://build.nvidia.com))
- `GITHUB_TOKEN` *(optional)* — GitHub Models (`models:read` PAT) fallback ([GitHub Tokens](https://github.com/settings/tokens))
- `OPENROUTER_API_KEY` *(optional)* — `:free` Vision & text fallback ([OpenRouter](https://openrouter.ai/keys))
- `ADOBE_SFTP_USER` & `ADOBE_SFTP_PASS` *(optional, Step 3)* — Adobe Stock SFTP credentials
- **Market Signals *(optional, zero-key safe)*:**
  - `PIXABAY_API_KEY` *(recommended #1, 100% free)* — Raw views, downloads, likes, tags & `totalHits` ([Pixabay API](https://pixabay.com/api/docs/))
  - `SHUTTERSTOCK_API_TOKEN` *(or `SHUTTERSTOCK_CLIENT_ID` + `SHUTTERSTOCK_CLIENT_SECRET`, optional)* — Commercial `sort=popular` & `total_count` ([Shutterstock Developers](https://www.shutterstock.com/developers))
  - `PEXELS_API_KEY` *(optional, 100% free)* — `total_results` supply proxy ([Pexels API](https://www.pexels.com/api/))
  - `APIFY_API_TOKEN` *(optional, opt-in only)* — Adobe Stock scraper via Apify (`market_signals.apify_enabled: true`)

---

## Folder Structure

```text
~/Desktop/microstock_generator/
├── .portfolio_index.json                 # Cross-batch pHash + OpenCLIP + Keyword index
├── .upload_schedule_state.json           # Staggered 24h SFTP upload quota state
├── prompts/
│   ├── gemini_illustration_asset_<ts>_director.txt      # Scene / Illustration (.jpg) prompts for Gemini (3:2)
│   ├── flow_isolated_asset_<ts>_director.txt            # Matte Isolated (.png) prompts for Google Flow (1:1)
│   ├── flow_banner_background_and_etc_<ts>_director.txt # Banner/Bg/Overlay/Texture/Decor/Icon prompts (Flow)
│   ├── flow_video_asset_<ts>_director.txt               # 2 Best Video (.mov) prompts for Google Flow (Veo)
│   ├── prompts_<ts>.json                 # Unified structured manifest for Step 2 auto-naming
│   ├── prompt_validation_log.jsonl       # Automated prompt QC audit trail
│   ├── event_history.json                # 45-day Global Event cooldown memory
│   └── prompt_history.json               # 120-day subject anti-repeat memory
└── <batch_name>/                         # e.g., lunar_new_year/
    ├── raw/                              # Drop raw .jpg/.png/.mp4/.mov inputs here
    ├── rejected_similar/                 # Filtered by within-batch / global pHash or ORB cap
    ├── rejected_ai_qa/                   # Failed Quantitative QC Gate or Vision QC
    ├── rejected_qa/                      # Failed technical IQA / corrupt preflight
    ├── qa_contact_sheet.jpg              # Dark #181818 QA sheet (outside result/)
    ├── qa_video_contact_sheet.jpg        # 3-frame t=5.0s video QA sheet (outside result/)
    └── result/                           # Ready for Adobe Stock
        ├── <stem>_scn_01.jpg             # sRGB JPEG + XMP/EXIF
        ├── <stem>_iso_01.png             # White-matte-free RGBA PNG + sRGB ICC
        ├── <stem>_vid_01.mov             # Silent (-an) ProRes 422 HQ .mov (or H.264 .mp4)
        ├── adobe_stock_metadata.csv      # Upload CSV for Adobe Stock
        └── manifest.json                 # Per-file SHA-256 & SFTP upload state
```

Run reports are stored in `logs/run_<mode>_YYYY-MM-DD_HHMMSS.txt` with secrets automatically masked as `[REDACTED]`.

---

## CLI Reference & Scheduled Automation

```bash
# Environment & diagnostics
./run.sh --dry-run
./run.sh --report                               # Offline portfolio analytics
./run.sh --market-quota                         # Show market API usage & remaining hard limits
./run.sh --market-check "solar panel,eco kitchen,sunset" # Check demand vs competition & opportunity score
./run.sh --market-check "abstract loop" --market-media video

# Step 1: Research, AI Director & Prompt Validation
./run.sh --research-all --director              # 5 Global Events -> 4 .txt files + AI Director (*_director.txt)
./run.sh --research-all --no-director           # Skip AI Director refinement
./run.sh --research-all --no-market-signals     # Run research without calling market signal APIs
./run.sh --research-all --market-provider pixabay # Force specific market signal provider
./run.sh --research-all --events 3 --per-type 3 --design 5 # Custom event/prompt/design counts
./run.sh --research-all --topic "April Mob"     # Custom topic across all 4 asset files (alias: --niche)
./run.sh --research-all --video-count 2         # Override total best video prompts (default: 2)
./run.sh --director-files prompts/*_asset_*.txt # Run AI Director only on existing .txt files
./run.sh --validate-prompts                     # Audit latest prompts_*.json compliance
./run.sh --import-json batch.json --batch-slug cny_2027 --theme "Chinese New Year 2027"
./run.sh --research --count 12 --niche "Coffee" # Image-only pack (~67% Isolated PNG / 33% Scene)
./run.sh --research-video --video-category vfx_overlay --count 8

# Step 2: Process Batches (Images + Videos)
./run.sh                                        # Default unified run
./run.sh --input /path/to/batches --output /path/to/out
./run.sh --only-video                           # Process only .mp4/.mov clips
./run.sh --skip-video                           # Process only images
./run.sh --skip-quant-qc                        # Skip Quantitative QC pre-gate
./run.sh --skip-clip                            # Skip OpenCLIP cosine audit
./run.sh --skip-upscale                         # Bypass 4x Upscayl
./run.sh --skip-ai-qa                           # Offline deterministic metadata & QC
./run.sh --no-remove-bg                         # Keep original backgrounds
./run.sh --type isolated                        # Force transparent PNG output

# Step 3: SFTP Upload (Standard or Staggered)
./run.sh --upload --dry-run                     # Preview pending files
./run.sh --upload                               # Upload all pending files
./run.sh --upload --staggered                   # Upload <= staggered_max_files_per_day (default 5)
./run.sh --upload --staggered --max-per-day 8   # Custom daily cap

# Step 4: Adobe Review Outcomes Tracking
./run.sh --import-review results.txt            # Import CSV or '<filename> <accepted|refused> [reason]'
./run.sh --import-review refused.txt --review-status refused # Import pasted Refused page
./run.sh --review-report --days 14              # Acceptance rate by type, niche, style & refusal reasons
./run.sh --import-sales sales.csv               # All-time downloads/earnings per file -> RPA report, event scores, keyword order
./run.sh --import-adobe-counts counts.txt       # 'keyword, results, gen-AI results' noted by hand -> event scores

# Cleanup
./run.sh --reset --dry-run                      # Preview cleanable outputs (preserves raw/)
./run.sh --reset --keep-prompts                 # Keep prompts/ & anti-repeat history
./run.sh --reset --include-raw --yes            # Non-interactive full reset including raw/
```

### Optional macOS `launchd` Schedules (Zero Idle Daemon)
Both installers use `RunAtLoad = false` with no `KeepAlive` (0% CPU/RAM when idle):

```bash
# Daily Step 1 Research at 20:00 WIB
./scripts/install_research_schedule.sh          # --remove to uninstall

# Daily Staggered SFTP Upload at 02:00 AM (max 5 files / 24h)
./scripts/install_staggered_upload.sh           # Add --with-process to run Step 2 first, --hour H, or --remove
```

---

## Configuration (`config.yaml`)

See [config.example.yaml](config.example.yaml) for all defaults. Key v3.3 sections:

```yaml
paths:
  base_dir: "~/Desktop/microstock_generator"

upscaling:
  model: "high-fidelity-4x"
  adaptive_scale: true               # 2-4 MP sources use 2x instead of 4x (less invented GAN texture)
  min_upscale_threshold_mp: 12.0     # Skip 4x Upscayl when raw >= 12 MP
  max_output_megapixels: 20.0        # Lanczos supersampling cap
  pre_upscale_sharpen: true          # Gentle USM on staging copy when Laplacian < 300
  pre_upscale_sharpen_laplacian_threshold: 300.0

segmentation:
  bg_model: "birefnet-general-lite"
  use_pymatting_foreground: true
  white_matte_threshold: 244         # Border-connected exterior RGB > 244 -> #FFFFFF
  feather_radius: 0.5                # Crisp hard-edge smoothing for craft PNGs

validation:
  dedup_phash_threshold: 6           # Within-batch duplicate threshold
  portfolio_dedup_threshold: 9       # Cross-batch pHash threshold (reject distance < 10)
  max_keyword_overlap_ratio: 0.65    # Auto-diversify keywords when overlap >= 65%
  max_blur_effect: 0.40              # Hard-reject blurry outputs when quant QC enabled
  max_noise_sigma: 12.0              # Hard-reject noisy outputs when quant QC enabled
  max_halo_score: 0.16               # Hard-reject cutout edge halo > 0.16 (anti-Quality Issues)
  enable_quantitative_qc: true       # Border-adaptive Laplacian>=100, Dark-Overlay ROI, WhiteBG std<14 / var<5, Halo<0.15, ICC
  quant_max_white_bg_std: 14.0       # Isolated white background max std dev (tolerates subtle studio shadows removed by BiRefNet)
  text_detection_enabled: true       # Local OCR gate (Apple Vision / Tesseract; skipped if neither)
  text_reject: true                  # Reject images with detected text/garbled lettering
  watermark_check_enabled: true      # Detect bottom-right Gemini/Flow sparkle watermark on images & video
  watermark_reject: true             # false = warning only
  enable_visual_clustering: true     # ORB feature clustering (max 3 variations/concept)
  max_variations_per_cluster: 3
  min_batch_concepts: 4
  enforce_batch_diversity: true

free_tier:
  defer_on_vision_outage: true       # Keep asset in raw/ when all Vision APIs are rate-limited (never export unchecked)
  qa_detail_crops: 2                 # 100%-zoom detail crops added to the Vision QC inspection sheet

metadata:
  gemini_text_model: "gemini-3.5-flash-lite"
  max_keywords: 49                   # Adobe Stock hard limit

research:
  events_per_day: 2                  # 2 events x (2 Illustration + 2 Isolated + 2 Banner/Bg/Etc) + 2 Best Video = 14 prompts/day
  prompts_per_type_per_event: 2
  video_prompts_total: 2             # Total best Flow Video prompts per run (2 best only)
  design_assets_per_event: 2         # 2 rotating Design Assets per event (aligned with 5 uploads/day)

market_signals:
  enabled: true                      # Auto-skipped (0 HTTP calls) when no market API key is set
  provider: "auto"                   # auto (pixabay -> shutterstock -> pexels) | pixabay | shutterstock | pexels | apify
  filter_enabled: true               # Filter out weak/saturated niches (keeps min_keep fallback)
  min_opportunity_score: 42.0
  max_queries_per_run: 12            # Hard per-run live query cap
  cache_ttl_hours: 24.0              # 24h persistent disk cache (0 quota on cache hit)
  pixabay_max_per_min: 60            # Hard cap (official: 100/60s)
  pixabay_max_per_day: 300
  shutterstock_max_per_day: 15       # Hard cap (official free tier: ~500/mo)
  shutterstock_max_per_month: 400
  pexels_max_per_day: 500
  apify_enabled: false               # Opt-in only (hard cap: 3/day, 25/mo)

director:
  enabled: false                     # true = run AI Director automatically after --research-all
  model: "claude-opus-5-5"           # Subscription-only Claude Code CLI (minimum Opus 5.5)
  timeout_sec: 900                   # Per prompt file

upload:
  staggered_enabled: true
  staggered_max_files_per_day: 5
  staggered_interval_hours: 24
  priority_by_event_date: true       # Nearest reachable seasonal event uploads first
  min_lead_days: 21                  # Events closer than 21 days move to the back

video:
  export_profile: "h264_adobe"       # 20M HD / 45M 4K CBR .mp4 (default) or "prores_hq" .mov
  remux_if_compliant: true           # Lossless copy for already-compliant H.264 sources (no re-encode)
  strip_audio: true                  # FFmpeg -an removes native Veo audio
  thumbnail_check_sec: 5.0           # Audits t=5.0s Adobe Stock preview frame
  motion_qc_enabled: true            # Flags mid-clip morph jumps / flicker
  max_variations_per_concept: 3      # Adobe: > 3 similar clips = spam
```

---

## Global Event Catalog (43 Commercial Events)

<details>
<summary><b>📅 View All 43 Global Commercial Events (H-45..H-150 Buyer Horizon)</b></summary>

| Month | Event ID | Event Name & Niche | Tier & Score | Primary Target Buyers |
| :--- | :--- | :--- | :--- | :--- |
| **Jan** | `q1_corporate_finance` | Q1 Corporate Finance & Fresh Start | Tier 1 (95) | SaaS, fintech, consulting decks |
| **Jan** | `dry_january_wellness` | Dry January & Holistic Wellness | Tier 2 (85) | Wellness apps, supplements, clean nutrition |
| **Jan** | `winter_alpine_sports` | Winter Alpine & Snow Adventure | Tier 2 (82) | Outdoor apparel, ski resorts, winter travel |
| **Jan** | `data_privacy_cyber` | Data Privacy Day & Cybersecurity | Tier 1 (92) | B2B SaaS, enterprise security, cloud keynotes |
| **Feb** | `lunar_new_year` | Lunar Chinese New Year | Tier 1 (98) | Retail promos, greeting cards, e-commerce, F&B |
| **Feb** | `valentines_romance` | Valentine's Day Minimalist Romance | Tier 1 (95) | Florists, luxury gifts, beauty brands |
| **Feb** | `ramadan_kareem` | Ramadan Kareem & Geometric Lanterns | Tier 1 (98) | MENA/SEA e-commerce, hospitality, greetings |
| **Feb** | `world_cancer_care` | World Cancer Day & Preventive Care | Tier 2 (88) | Hospitals, biotech, wellness insurance, NGOs |
| **Mar** | `holi_colors` | Holi Festival of Colors | Tier 2 (85) | Cultural campaigns, creative agencies, drinks |
| **Mar** | `international_womens_day` | International Women's Day & Leadership | Tier 1 (94) | Corporate HR, editorial headers, brand tributes |
| **Mar** | `eid_mubarak` | Eid al-Fitr Luxury Tableware & Crescent | Tier 1 (98) | Eid hampers, luxury retail, hospitality |
| **Mar** | `spring_cherry_blossom` | Spring Cherry Blossom & Botanicals | Tier 2 (88) | Cosmetics, skincare packaging, travel ads |
| **Apr** | `world_health_day` | World Health Day & Digital Healthcare | Tier 1 (93) | Telehealth, medical devices, health insurance |
| **Apr** | `earth_day_esg` | Earth Day, Renewable Energy & ESG | Tier 1 (96) | Corporate ESG reports, clean-tech, eco packaging |
| **Apr** | `easter_spring_brunch` | Easter Pastel Crafts & Spring Table | Tier 2 (90) | Supermarkets, bakeries, greeting cards |
| **Apr** | `tax_personal_finance` | Tax Season & Personal Finance | Tier 1 (95) | Fintech apps, accounting software, wealth |
| **Apr** | `songkran_water_festival` | Songkran Water Festival | Tier 2 (84) | Tourism boards, airlines, summer wellness |
| **May** | `mothers_day_botanicals` | Mother's Day Luxury Botanicals | Tier 1 (96) | Gift shops, fragrance brands, greeting cards |
| **May** | `mental_health_awareness` | Mental Health & Mindfulness Month | Tier 1 (92) | Therapy apps, HR employee wellness, apps |
| **May** | `summer_travel_prep` | Outdoor Summer Travel & Luggage | Tier 1 (94) | Airlines, booking apps, luggage, insurance |
| **Jun** | `pride_diversity_inclusion` | Pride Month & Corporate DEI | Tier 1 (95) | Corporate HR, DEI reports, inclusion banners |
| **Jun** | `world_environment_day` | World Environment Day & Sustainability | Tier 1 (94) | Eco-branding, corporate ESG reports, clean-tech |
| **Jun** | `fathers_day_heritage` | Father's Day Craft & Heritage Gifts | Tier 2 (88) | Menswear, leather goods, specialty coffee |
| **Jun** | `summer_solstice_drinks` | Summer Solstice & Cafe Beverages | Tier 2 (86) | Cafes, beverage brands, summer menus |
| **Jun** | `international_yoga_day` | International Yoga & Outdoor Mindfulness | Tier 2 (87) | Fitness apps, activewear brands, retreats |
| **Jul** | `midyear_ecommerce_sale` | Mid-Year E-Commerce Sales & 3D Podiums | Tier 1 (96) | Online marketplaces, UI designers, retail ads |
| **Jul** | `summer_fitness_hydration` | Summer Fitness & Active Hydration | Tier 2 (88) | Sportswear, nutrition brands, gym memberships |
| **Jul** | `outdoor_camping_vanlife` | Outdoor Camping & Nature Retreat | Tier 2 (86) | Outdoor gear, eco tourism, campervan rentals |
| **Aug** | `back_to_school_edtech` | Back to School & EdTech Learning | Tier 1 (98) | Education platforms, stationery retail |
| **Aug** | `late_summer_harvest` | Farmers Market & Culinary Harvest | Tier 2 (85) | Grocery chains, recipe apps, organic food |
| **Aug** | `creator_workspace_economy` | Creator Economy & Remote Workspace | Tier 1 (93) | Productivity tools, creator platforms, audio gear |
| **Sep** | `mid_autumn_mooncake` | Mid-Autumn Lantern & Mooncake Festival | Tier 1 (92) | Bakery hampers, luxury hotels, cultural cards |
| **Sep** | `autumn_hygge_interiors` | Autumn Cozy Hygge Interiors & Coffee | Tier 2 (88) | Interior decor, specialty coffee, hospitality |
| **Sep** | `enterprise_cloud_ai` | Enterprise Cloud AI & Tech Keynotes | Tier 1 (96) | B2B SaaS, cloud conferences, dev platforms |
| **Oct** | `diwali_festival_lights` | Diwali Festival of Lights | Tier 1 (97) | Festive retail promos, gold & jewelry ads |
| **Oct** | `halloween_editorial` | Halloween Editorial Autumn Decor | Tier 1 (93) | Retail banners, party planners, POD, F&B |
| **Oct** | `world_mental_health_oct` | World Mental Health Day & Workspaces | Tier 1 (92) | Healthcare platforms, HR wellness, apps |
| **Nov** | `black_friday_cyber_monday` | Black Friday & Cyber Monday Luxury | Tier 1 (99) | E-commerce banners, luxury retail ads |
| **Nov** | `thanksgiving_harvest` | Thanksgiving Harvest Table & Culinary | Tier 1 (94) | Grocery chains, recipe platforms, hospitality |
| **Nov** | `singles_day_logistics` | Singles Day 11.11 & Global Logistics | Tier 1 (95) | Logistics platforms, courier apps, e-commerce |
| **Dec** | `christmas_holiday_botanicals` | Christmas Holiday Botanicals & Gifts | Tier 1 (99) | Retail holiday ads, greeting cards, packaging |
| **Dec** | `new_years_eve_celebration` | New Year's Eve Celebration & Gold Bokeh | Tier 1 (97) | Year-end corporate reports, hospitality |
| **Dec** | `winter_solstice_cabin` | Winter Solstice & Cozy Cabin Retreat | Tier 2 (85) | Hospitality, winter wellness, home fragrance |

</details>

---

## Microstock Compliance & Skills

| Agency | Core Technical Specifications | Pipeline Defense |
|---|---|---|
| **Adobe Stock (Images)** | 4–100 MP, ≤ 45 MB, sRGB, filename ≤ 30 chars, Title ≤ 70 chars (no commas), ≤ 50 keywords | Quantitative QC + Vision QC, ORB clustering, 3-tier SEO, PyMatting cutouts, XMP/CSV |
| **Adobe Stock (Video)** | 5–60s, ≤ 3.9 GB, HD/2K/UHD/4K (16:9 / 9:16), 24/25/30/50/60 fps, ProRes/H.264, silent, Rec. 709 | FFmpeg `-an`, **ProRes 422 HQ `.mov`** (`yuv422p10le`, `bt709`) or `h264_adobe` `.mp4`, `t=5.0s` QC |
| **Shutterstock / Freepik / Getty** | ≥ 4 MP, zero blur/fringe, strict `sRGB IEC61966-2.1`, tight crop, anti-spam | Pre-upscale USM + Upscayl 4x, global pHash (`<= 9`), ICC embedding, 3% crop |

**30-Second Adobe Stock Submission:**
1. Drag & drop `result/*.jpg`, `*.png`, and `*.mov` into Adobe Stock Contributor (or run `Step3_Upload_SFTP.command` when SFTP is unlocked).
2. Click **Upload CSV** → select `result/adobe_stock_metadata.csv`.
3. Select all assets → check **"Created using generative AI tools"** (+ **"People and Property are fictional"** when applicable) → **Submit**.

**Workspace Skills (Single Source of Truth):**
- [microstock-adobe-stock](.agent/skills/microstock-adobe-stock/SKILL.md) — Commercial rules, v3.3 ultimate anti-rejection prompting, 3-file prompt formulas, and SEO standards.
- [microstock-analyst-qa](.agent/skills/microstock-analyst-qa/SKILL.md) — Quantitative QC thresholds, PyMatting/halo hygiene, and portfolio dedup standards.
- [microstock-video-flow](.agent/skills/microstock-video-flow/SKILL.md) — Google Flow (Veo) prompting, ProRes `.mov` standards, and 5th-second QC.

---

## Security, Troubleshooting & License

- **Security:** `.env`, `logs/`, and `output/` are gitignored; Gemini REST uses `x-goog-api-key` headers; `RunLogger` redacts secrets as `[REDACTED]`; `curl` SFTP uses temporary `0600` `.netrc` credentials.

<details>
<summary><b>Troubleshooting FAQ (Gatekeeper, SFTP visibility, Incremental Re-runs)</b></summary>
<br>
<b>1. macOS Gatekeeper blocks <code>.command</code> launchers:</b> Right-click → <b>Open</b> on first run, or run <code>chmod +x *.command run.sh</code>.<br><br>
<b>2. SFTP missing in Adobe Stock Contributor:</b> Adobe Stock unlocks SFTP only after sufficient approval history; use browser Drag & Drop + <b>Upload CSV</b> until unlocked.<br><br>
<b>3. Adding files vs. re-processing a batch:</b> Drop new raw files into <code>&lt;batch&gt;/raw/</code> and re-run Step 2 — processed <code>raw_hash</code> entries in <code>result/manifest.json</code> are skipped automatically. Delete <code>result/</code> to force a full re-process.
</details>

### License
Distributed under the **MIT License**.
