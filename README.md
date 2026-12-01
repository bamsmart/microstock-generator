# Microstock Generator 🚀

[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-green.svg)](#quick-start-1-click-launchers)
[![Stock Compliance](https://img.shields.io/badge/compliance-Adobe%20Stock%20%7C%20Shutterstock%20%7C%20Freepik%20%7C%20Getty-orange.svg)](#microstock-compliance-cheat-sheet)
[![Cost](https://img.shields.io/badge/cost-100%25%20Free--Tier%20%2F%20%240-brightgreen.svg)](#free-tier-ai-setup-optional-0)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A **$0 / Free-Tier Hybrid Microstock Automation Pipeline** that covers **high-demand seasonal research**, **commercial-grade prompt generation**, **Free-Tier Vision QC & ultra-specific Adobe Stock SEO metadata**, **4x AI super-resolution**, **anti-halo transparent cutouts**, **CSV/IPTC export**, **plain-text `.txt` run logs**, and **optional SFTP upload** for **Adobe Stock, Shutterstock, Freepik, Getty Images / iStock**, and more.

> 💡 **1-Click Hybrid Workflow (3 Launchers):** Double-click `Step1_Research_Prompts.command` to get copy-paste commercial prompts → generate & drop images into `<batch>/raw/` → double-click `Step2_Process_And_Metadata.command` for production-ready assets + `adobe_stock_metadata.csv` + auto-opened `qa_contact_sheet.jpg` → upload via Drag & Drop + `Upload CSV` (or `Step3_Upload_SFTP.command` when SFTP is unlocked). Offline analytics anytime: `./run.sh --report`.

---

## 📑 Table of Contents
1. [Core Capabilities](#core-capabilities)
2. [End-to-End Hybrid Workflow](#end-to-end-hybrid-workflow)
3. [Step 1 High-Demand Global Event Engine](#step-1-high-demand-global-event-engine)
4. [Quick Start (1-Click Launchers)](#quick-start-1-click-launchers)
5. [Free-Tier AI Setup (Optional, $0)](#free-tier-ai-setup-optional-0)
6. [Folder Structure Workflows](#folder-structure-workflows)
7. [CLI Reference & Scheduled Automation](#cli-reference--scheduled-automation)
8. [Configuration (`config.yaml`)](#configuration-configyaml)
9. [Microstock Compliance Cheat-Sheet](#microstock-compliance-cheat-sheet)
10. [Security & Secret Protection](#security--secret-protection)
11. [Troubleshooting & FAQ](#troubleshooting--faq)
12. [License](#license)

---

## Core Capabilities

- 📈 **Step 1 — Daily Global Event Rotation & Unified 3-3-3 Prompt Pack (`--research-all`):** Rotates **43 Global Commercial, Cultural & Seasonal Events** ranked by **Commercial Tier & Demand Score (90-99)** across 12 months (`event_history.json` 45-day cooldown so consecutive days never repeat the same event), targets the **45-to-150-Day Forward Buyer Window** (H-45..H-150), pulls live **multi-region Google Trends RSS** (`US`, `GB`, `DE`, `JP`, `AU`, `SG`, `CA`, `FR`, `ID`, `IN`), enforces a **120-day rolling `prompt_history.json`** + edge-safe isolated studio prompt rules (`#FFFFFF` zero-gradient backdrop, `100mm macro f/11`, opaque subjects, zero shadows), and exports **one single unified `.txt` & `.json` file** (`3 Scene + 3 Isolated + 3 Google Flow Video` per event) into `~/Desktop/microstock_generator/prompts/`.
- 🧠 **Free-Tier Cloud AI Router ($0, Zero Credit Card):** Automatically routes text & vision tasks across free-tier providers with built-in RPM throttling, `certifi` SSL support (fixes macOS Python SSL errors), and automatic fallback (**Groq `openai/gpt-oss-120b` → `openai/gpt-oss-20b` → Gemini `gemini-3.8-flash` → Mistral → OpenRouter `:free`**), plus deterministic offline fallbacks when no API key is configured.
- ♻️ **Per-File Incremental Processing:** Tracks raw SHA-256 hashes in `result/manifest.json` so adding new images to an existing `raw/` folder only processes the **new** files, skips already-processed assets (saving Vision quota & GPU time), and appends cleanly to `adobe_stock_metadata.csv`.
- 🔍 **Single-Call Vision QC + Page-1 Adobe Stock SEO:** Audits raw AI images at 100% detail **before** upscaling (rejecting halos, messy shadows, pixel gaps, soft focus, plastic artifacts, bad hands, garbled text into `rejected_ai_qa/`) while simultaneously generating ultra-specific Titles (≤ 70 chars, no commas), 3-tier ranked Keywords (35–45, blocking generic filler spam), Category IDs (1–21), and SEO Filenames (≤ 30 chars).
- 🎯 **Auto Prompt-Pack Naming (Type-Preserving):** Matches raw downloads (even random LLM filenames like `Gemini_Generated_Image_*.png` or `download (1).jpg`) against saved Step 1 `prompts_*.json` packs and automatically renames `result/` outputs using the prompt's `Suggested File` stem (with `_1`, `_2` disambiguation) while strictly keeping the processed file type (`.png` RGBA for isolated, `.jpg` sRGB for scene).
- ✂️ **True Anti-Halo Cutouts + Pixel-Gap Sealing:** Combines BiRefNet-Lite segmentation, edge-aware Guided Filtering, Color-Projection Matting, **PyMatting Multi-Level Foreground Recovery (`estimate_foreground_ml`, MIT)**, interior pinhole sealing (`fill_interior_pinholes` to eliminate *celah pixel*), mathematical white-matte un-premultiplication, and embedded **sRGB IEC61966-2.1** ICC profiles on both transparent PNGs and JPEGs.
- ⚡ **Smart Adaptive Super-Resolution (16–20 MP Sweet Spot):** Integrates with local Upscayl 4x models (`ultramix-balanced-4x` / `high-fidelity-4x`) with an **inactivity/stall watchdog (`600s` default, auto-resets while Upscayl progresses)**, skips unnecessary upscaling when raw inputs are already `>= 12 MP`, and applies **Lanczos supersampling (`<= 20 MP`)** for razor-sharp 100% zoom and ~75% lower RAM usage.
- 🔬 **Scientific IQA + Dark-Canvas QA Sheet:** Evaluates every asset using `scikit-image` resolution-invariant blur (`blur_effect`), wavelet noise (`estimate_sigma`), and an isolated cutout **Halo Rim Detector**, plus exports `<batch>/qa_contact_sheet.jpg` over a charcoal `#181818` checkerboard for 10-second visual inspection (outside `result/`).
- 🛡️ **Portfolio Guard, Lossless Pure-Python XMP/EXIF & `--report`:** Prevents cross-batch *"Similar Content"* bans via `.portfolio_index.json` (pHash + Keyword Overlap Audit `<= 65%` + optional **OpenCLIP ViT-B-32** semantic audit), embeds Adobe Stock **XMP/EXIF** natively in pure Python even when ExifTool is absent (`adobe_stock_metadata.csv` + inline XMP), and provides `--report` offline portfolio analytics.
- 📤 **Step 3 — Optional SFTP Upload & Daily Scheduler:** Supports `sftp.contributor.adobestock.com` (Paramiko or system `curl` SFTP fallback) with anti-duplicate upload tracking and optional macOS `launchd` nightly scheduling.

---

## End-to-End Hybrid Workflow

```mermaid
flowchart TD
    S1["Step 1: Step1_Research_Prompts.command<br>H-90..H-120 (3-4 Mo Ahead) + 120d Anti-Repeat"] --> P1["~/Desktop/microstock_generator/prompts/<br>prompts_*.txt (Copy-Paste + Negative + Filename)"]
    P1 --> S2["Manual Generate & Save<br>Generate images in AI tool & save into <batch>/raw/"]
    S2 --> B["[1/5] Corrupt Preflight + pHash & Portfolio Dedup<br>Filters similar frames -> rejected_similar/"]
    B --> V["[2/5] Free-Tier Vision QC + SEO Metadata<br>Gemini Flash / OpenRouter :free<br>Defective AI -> rejected_ai_qa/"]
    V --> U["[3/5] Smart Adaptive Upscayl 4x<br>Skips >= 12 MP | Supersampling <= 20 MP"]
    U --> PP["[4/5] High-Precision Post-Processing<br>PyMatting Anti-Halo PNG / sRGB 95% JPEG"]
    PP --> QA["[5/5] Scientific IQA + XMP/EXIF + CSV<br>4-100 MP, <= 45 MB, <= 30 char filename"]
    QA -->|"PASSED ✅"| RES["Step 2 Output (result/ + qa_contact_sheet.jpg)<br>Production assets + CSV + Dark-Canvas QA Sheet"]
    QA -->|"FAILED ❌"| REJ["rejected_qa/"]
    RES --> UP["Upload to Adobe Stock<br>Manual Drag & Drop + CSV (or Step3_Upload_SFTP.command)"]
    UP --> LOG["logs/run_*.txt<br>Plain-text summary report"]
```

---

## Step 1 High-Demand Global Event Engine

The Step 1 Research Engine rotates **43 Global Commercial & Cultural Events** across 12 months, specifically engineered to target Adobe Stock's highest-revenue buyer queries.

### Key Capabilities & Strategy

1. **Forward Buyer Horizon (H-45 to H-150 Days)**: Microstock buyers license assets **1.5 to 4 months in advance**. Step 1 dynamically targets upcoming seasonal events to capture peak commercial demand.
2. **Commercial Tier & Demand Score Prioritization**: Every catalog event is ranked with a `demand_score` (90–99 for Tier 1 high-revenue events like Black Friday, Ramadan, Lunar New Year, Earth Day, Christmas, Back-to-School, Corporate Finance).
3. **Multi-Region Live Google Trends RSS**: Pulls live trend signals across 10 global buyer markets (`US`, `GB`, `DE`, `JP`, `AU`, `SG`, `CA`, `FR`, `ID`, `IN`).
4. **3-in-1 Unified Prompt Engine (Scene + Isolated + Video)**:
   - **3:2 Scene**: Natural daylight, 50mm optics, authentic materials, clean negative copy space.
   - **1:1 Edge-Safe Isolated**: Seamless `#FFFFFF` pure white, 100mm macro f/11, solid opaque subjects (ceramics, leather, wood, cast iron, 3D clay icons), zero shadows, zero glass/fur/smoke risk.
   - **16:9 / 9:16 Google Flow (Veo) Video**: Locked tripod, steady dolly/aerial, or `#000000` VFX overlays.
5. **Anti-Repeat & Portfolio Diversity**: 45-day event rotation cooldown (`event_history.json`) + 120-day prompt history duplicate check (`prompt_history.json`).

### Global Event Catalog (43 Commercial Events)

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

---

## Quick Start (1-Click Launchers)

### Step 0: One-Time Prerequisites
1. **Python 3.10, 3.11, or 3.12** (`brew install python@3.11` on macOS).
2. **Upscayl** (free local 4x upscaler): Download from [upscayl.org](https://www.upscayl.org/) or `brew install --cask upscayl`.
3. *(Optional)* **ExifTool** for inline IPTC/XMP embedding: `brew install exiftool`.

### 1-Click Launchers (Codebase Root & Desktop)

| Step | 1-Click Launcher | What It Does |
|---|---|---|
| **Step 1** | `Step1_Research_Prompts.command` | **1-Click Global Event Research:** Rotates 40+ global events (**5 events/day**, 45-day cooldown + multi-region Google Trends) and exports **one single file** (`prompts_*.txt`) with **3 Scene + 3 Isolated + 3 Flow Video** per event (**15 + 15 + 15 = 45 prompts total**). |
| *(Manual)* | *Generate & Save Raw* | Copy prompts into your AI image/video generator and save raw PNG/JPG/MP4 files into `<batch>/raw/` (any filename is fine; Step 2 auto-renames outputs from `prompts_*.json` while keeping `.png`/`.jpg`/`.mp4` types). |
| **Step 2** | `Step2_Process_And_Metadata.command` | **1-Click Unified Processing:** Processes **both** Images (Dedup → Vision QC & SEO → Smart Upscayl → PyMatting Anti-Halo/sRGB) and Google Flow Videos (5–60s & 1080p/4K check → 5s Thumbnail Vision QC → FFmpeg `-an` H.264 `yuv420p` → CSV + QA Sheet) with `caffeinate -i`. |
| **Step 3** | `Step3_Upload_SFTP.command` | *(Optional)* Uploads pending `result/` images & videos to Adobe Stock SFTP (when SFTP is unlocked); otherwise upload via browser Drag & Drop + `Upload CSV`. |
| **Reset** | `Reset_Generated_Files.command` | *(Cleanup)* Previews & deletes all generated outputs (`upscaled/`, `result/`, `rejected_*`, QA sheets, caches, `.portfolio_index.json`, `prompts/`, run logs) with `y/N` confirmation (`raw/` preserved unless `--include-raw`). |

> 💡 Run offline portfolio analytics anytime via CLI: `./run.sh --report`

> 🪟 **Windows / Linux:** Use `run.bat` (Windows) or `./run.sh` (Linux/macOS). Launchers auto-create and self-heal `.venv`, and Desktop `.command` shortcuts automatically stay in sync with the repository.

---

## Free-Tier AI Setup (Optional, $0)

Without API keys, Step 1 uses the curated H-90..H-120 offline commercial library (with 120-day anti-repeat tracking) and Step 4 uses offline `LocalMetadataEngine`. For **live AI prompt synthesis** and **Vision QC + hyper-specific SEO metadata** (at **$0 / no credit card**):

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Add your free-tier keys inside `.env`:
   - `GEMINI_API_KEY` — Primary Vision QC + SEO Metadata ([Google AI Studio](https://aistudio.google.com/apikey))
   - `GROQ_API_KEY` — Primary fast 70B LLM for Step 1 Research ([Groq Console](https://console.groq.com/keys))
   - `MISTRAL_API_KEY` *(optional)* — Fallback text provider ([Mistral](https://console.mistral.ai/))
   - `OPENROUTER_API_KEY` *(optional)* — Fallback `:free` Vision & text provider ([OpenRouter](https://openrouter.ai/keys))
   - `ADOBE_SFTP_USER` & `ADOBE_SFTP_PASS` *(optional, Step 5)* — From Adobe Stock Contributor Portal → Upload → SFTP (for qualified accounts).

---

## Folder Structure Workflows

```text
~/Desktop/microstock_generator/
├── Step1_Research_Prompts.command      # Auto-synced Step 1 shortcut (macOS)
├── Step2_Process_And_Metadata.command  # Auto-synced Step 2 Process + QC + SEO + CSV shortcut
├── Step3_Upload_SFTP.command           # Auto-synced Step 3 SFTP Upload shortcut (optional)
├── prompts/
│   ├── prompts_YYYY-MM-DD_HHMMSS.txt   # Single unified 3-3-3 file (Scene + Isolated + Flow Video per event)
│   ├── prompts_YYYY-MM-DD_HHMMSS.json  # Structured backup used for Step 2 auto-naming
│   ├── event_history.json              # 45-day Global Event rotation memory
│   └── prompt_history.json             # 120-day subject anti-repeat memory
│
└── lunar_new_year/                     # Batch folder (named after the event/theme)
    ├── raw/                            # Drop your generated raw images (.jpg/.png) & Flow videos (.mp4) here
    ├── rejected_similar/               # Filtered pHash duplicates
    ├── rejected_ai_qa/                 # Rejected by Free-Tier Vision QC
    ├── rejected_qa/                    # Failed technical validation
    └── result/                         # 🏁 Ready for Adobe Stock!
        ├── lunar_new_year_scn_01.jpg   # Production-ready sRGB JPEG / PNG / silent H.264 MP4
        ├── lunar_new_year_vid_01.mp4   # Audio-stripped (-an), Rec. 709 yuv420p MP4
        ├── adobe_stock_metadata.csv    # Ready for Adobe Stock "Upload CSV"
        └── manifest.json               # SHA-256 & SFTP upload state tracker
```

All run reports are saved automatically to `<project>/logs/run_<mode>_YYYY-MM-DD_HHMMSS.txt`.

---

## CLI Reference & Scheduled Automation

```bash
# Inspect environment, free-tier APIs, Upscayl, FFmpeg, ExifTool, and SFTP status
./run.sh --dry-run

# Step 1 (1-Click Unified Global Event Research — 1 file: 3 Scene + 3 Isolated + 3 Video per event)
./run.sh --research-all                                        # Auto-rotates 5 distinct Global Events/day (15 Scene + 15 Isolated + 15 Video = 45 prompts)
./run.sh --research-all --events 3 --per-type 3                # Custom event count / prompts per type
./run.sh --research-all --niche "Lunar Chinese New Year 2027"  # Spotlight 1 specific event (3+3+3 = 9 prompts)

# Step 1 (Targeted Image-only or Video-only research)
./run.sh --research --count 12 --niche "Ramadan luxury"
./run.sh --research-video --video-category vfx_overlay --count 8

# Step 2: Process batches (Images + Google Flow Videos in 1 click)
./run.sh
./run.sh --input /path/to/batches --output /path/to/output
./run.sh --only-video            # Process only .mp4/.mov video clips
./run.sh --skip-video            # Process only images
./run.sh --skip-upscale          # Bypass 4x Upscayl
./run.sh --skip-ai-qa            # Force 100% offline metadata/QC
./run.sh --no-remove-bg          # Keep original backgrounds (all scenes)
./run.sh --type isolated         # Force transparent PNG output

# Step 3: Adobe Stock SFTP Upload (Images + Videos)
./run.sh --upload --dry-run      # Preview pending files without uploading
./run.sh --upload                # Upload pending files to SFTP

# Reset & Cleanup (delete upscaled/, result/, rejected_*, QA sheets, prompts/, run logs)
./run.sh --reset --dry-run       # Preview everything that would be deleted
./run.sh --reset                 # Interactive confirmation (preserves raw/)
./run.sh --reset --keep-prompts  # Reset outputs/caches but keep prompts/ & histories
./run.sh --reset --include-raw   # Full reset including raw/ input files
./run.sh --reset --yes           # Non-interactive reset (skip confirmation)
```

### Optional Daily Schedules (macOS `launchd` — Zero Background Daemon)
Both schedules use native macOS `launchd` (`RunAtLoad = false`, no `KeepAlive`), so **no background process stays running** (0% CPU / 0 MB RAM when idle — Python exits immediately after each run):

1. **Daily Step 1 Research at 20:00 WIB** *(runs ONLY if Mac is awake/on during the 20:00 hour)*:
   ```bash
   ./scripts/install_research_schedule.sh          # Install & enable daily 20:00 WIB research
   ./scripts/install_research_schedule.sh --remove # Uninstall & stop completely when not needed
   ```
2. **Daily Step 4 (Process) → Step 5 (SFTP Upload) at 02:00 AM**:
   ```bash
   ./scripts/install_daily_schedule.sh             # Install & enable daily 02:00 job
   ./scripts/install_daily_schedule.sh --remove    # Uninstall scheduled job
   ```

---

## Configuration (`config.yaml`)

Key settings in `config.yaml`:

```yaml
paths:
  base_dir: "~/Desktop/microstock_generator"
  output_dir: null

metadata:
  gemini_text_model: "gemini-3.8-flash"
  max_title_chars: 70
  min_keywords: 25
  max_keywords: 50
  strip_forbidden_words: true
  embed_iptc_metadata: true
  export_csv: true

free_tier:
  groq_model: "openai/gpt-oss-120b"
  mistral_model: "mistral-small-latest"
  openrouter_text_model: "openrouter/free"
  openrouter_vision_model: "openrouter/free"
  min_delay_sec: 4.5
  enable_ai_qa: true
  enable_vision_metadata: true

research:
  prompts_dir: null                  # null -> <base_dir>/prompts
  default_prompt_count: 12
  horizon_min_days: 90               # 3-4 months ahead buyer window
  horizon_max_days: 120
  history_retention_days: 120        # Daily subject anti-repeat history
  events_per_day: 5                  # Distinct Global Events per --research-all run (5x3 = 15 per type)
  prompts_per_type_per_event: 3      # 3 Scene + 3 Isolated + 3 Flow Video per event
  event_cooldown_days: 45            # Days before a Global Event repeats
  event_horizon_min_days: 45
  event_horizon_max_days: 150

logging:
  logs_dir: "logs"

upload:
  sftp_host: "sftp.contributor.adobestock.com"
  sftp_port: 22
  max_retries: 3

video:
  min_duration_sec: 5.0
  max_duration_sec: 60.0
  allowed_fps: [24, 25, 30, 50, 60]  # Excludes 48 fps (auto-conforms to 30 fps)
  allowed_resolutions: ["1920x1080", "2048x1080", "3840x2160", "4096x2160", "4096x2304", "1080x1920", "2160x3840", "2160x4096", "2304x4096"]
  strip_audio: true                  # FFmpeg -an strips native Veo audio
  export_profile: "prores_hq"        # "prores_hq" (Apple ProRes 422 HQ .mov, default) or "h264_adobe" (20M HD / 45M 4K CBR .mp4)
  target_bitrate_hd_mbps: 20         # Prevents low-bitrate/low-size rejections on calm AI videos
  target_bitrate_4k_mbps: 45
  min_bitrate_hd_mbps: 14.0
  min_bitrate_4k_mbps: 30.0
  gop_size: 24
  thumbnail_check_sec: 5.0           # Audits t=5.0s Adobe Stock preview frame
```

---

## Microstock Compliance Cheat-Sheet

| Agency | Core Technical Specifications | Pipeline Solution |
|---|---|---|
| **Adobe Stock (Images)** | 4 – 100 MP, ≤ 45 MB, sRGB, filename ≤ 30 chars, Title ≤ 70 chars (no commas), ≤ 50 ranked keywords. | Vision QC + 3-tier SEO metadata, anti-halo cutouts, strict validator, `adobe_stock_metadata.csv`, ExifTool/Python XMP. |
| **Adobe Stock (Video)** | 5–60s, ≤ 3.9 GB, HD/2K/UHD/4K (horiz. & 9:16), 24/25/30/50/60 fps, ProRes/H.264, silent/no music, Rec. 709, t=5s thumbnail. | FFmpeg `-an` audio strip + Apple ProRes 422 HQ (`.mov`, `yuv422p10le`, `bt709` default) or `h264_adobe` CBR `.mp4`, FPS conform, 3-frame `t=5.0s` filmstrip Vision QC & Video QA Sheet. |
| **Shutterstock** | ≥ 4 MP, no blur/fringing, 8-bit RGB/sRGB. | Upscayl 4x AI models + Laplacian sharpness & exposure clipping checks. |
| **Freepik** | High aesthetic fidelity, clean cutouts, anti-spam. | pHash deduplication + BiRefNet stray-pixel cleanup. |
| **iStock / Getty** | Strict sRGB IEC61966-2.1 color profile, tight framing. | Automatic sRGB ICC embedding + 3% tight subject cropping. |

### 💡 Submitting to Adobe Stock (30-Second Hybrid Finalization)
1. Drag & drop all assets (`.jpg`, `.png`, `.mp4`) from `result/` into the Adobe Stock Contributor upload portal (or push via SFTP if enabled on your account).
2. Click **Upload CSV** and select `result/adobe_stock_metadata.csv` to auto-fill Titles, Keywords, and Categories.
3. Click **Select All** → check **"Created using generative AI tools"** (mandatory for AI assets) → **Submit for Review**.

### 🎬 Video AI (Google Flow / Veo) Workflow (35% Royalty)
1. **Prerequisite**: Install FFmpeg (`brew install ffmpeg` on macOS, `winget install Gyan.FFmpeg` on Windows, `sudo apt install ffmpeg` on Linux).
2. **Step 1 (1-Click Global Event Prompts)**: Double-click `Step1_Research_Prompts.command` (runs `--research-all` to rotate Global Events daily and output **one single file** with 3 Scene + 3 Isolated + 3 Flow Video per event), or focus on a specific event: `./run.sh --research-all --niche "Lunar Chinese New Year 2027"`.
3. **Generate in Flow**: Use `16:9` (or `9:16` for `vertical_broll`), `8s` base duration, and upscale any `720p` results to **`1080p` or `4K`** inside Flow before downloading `.mp4` files into `<batch>/raw/`.
4. **Step 2 (1-Click Clean & QA)**: Double-click `Step2_Process_And_Metadata.command` (or `./run.sh`) — automatically processes both images and videos in one run. For videos, it strips native Veo audio (`-an`), normalizes H.264 `yuv420p` (`CRF 18`, `+faststart`), conforms non-standard FPS (e.g. `48 fps` → `30 fps`), audits the **5th-second thumbnail frame** (`t = 5.0s`) via 3-frame filmstrip Vision QC, generates `adobe_stock_metadata.csv`, and opens the QA contact sheet(s).
5. **Skill Reference**: See [.agent/skills/microstock-video-flow/SKILL.md](.agent/skills/microstock-video-flow/SKILL.md) for Google Flow prompt rules and anti-rejection standards.

---

## Security & Secret Protection

- `.env`, `.env.*` (except empty `.env.example`), `logs/`, and `output/` are strictly gitignored in `.gitignore`.
- Gemini REST fallback sends keys via the `x-goog-api-key` HTTP header (never in URL query strings).
- `RunLogger` automatically redacts configured API keys, SFTP credentials, `Bearer` tokens, and `?key=` strings as `[REDACTED]` before writing to stdout or `logs/*.txt`.
- System `curl` SFTP fallback uses a temporary `0600` `.netrc` file deleted immediately after transfer (credentials never appear in process arguments).
- Built-in workspace skill [SKILL.md](.agent/skills/microstock-adobe-stock/SKILL.md) encodes Adobe Stock Generative AI legal/IP rules, prompt formulas, and 3-tier SEO metadata standards.

---

## Troubleshooting & FAQ

<details>
<summary><b>1. macOS Gatekeeper blocks double-clicking .command files</b></summary>
<br>
Right-click the <code>.command</code> file → <b>Open</b> on first run, or run:
<pre>chmod +x Step1_Research_Prompts.command Step2_Process_And_Metadata.command Step3_Upload_SFTP.command run.sh</pre>
</details>

<details>
<summary><b>2. Why is SFTP not visible in my Adobe Stock Contributor portal?</b></summary>
<br>
Adobe Stock only unlocks SFTP for qualified accounts with established approval history. Use standard browser Drag & Drop + the <b>Upload CSV</b> button (with <code>result/adobe_stock_metadata.csv</code>) until SFTP unlocks on your account.
</details>

<details>
<summary><b>3. How do I add new images to an existing batch or force a full re-process?</b></summary>
<br>
<b>Adding new images:</b> Just drop new raw files into <code>&lt;batch&gt;/raw/</code> and double-click <code>Step2_Process_And_Metadata.command</code>. Already-processed files are automatically skipped (via SHA-256 <code>raw_hash</code> in <code>result/manifest.json</code>), and only the new files are processed and appended to <code>adobe_stock_metadata.csv</code>.<br><br>
<b>Full re-process from scratch:</b> Delete or rename the existing <code>result/</code> folder inside that batch and re-run <code>Step2_Process_And_Metadata.command</code>.
</details>

---

## License

This project is licensed under the [MIT License](LICENSE).
