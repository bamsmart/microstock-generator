---
name: microstock-adobe-stock
description: Commercial-grade Adobe Stock rules, Opus 5.5 AI Director prompt enhancement (subscription-only), anti-"Quality Issues" resolution/upscaling policy, GenAI category priority matrix (Tier S/A/C), anti-rejection isolated studio prompt engineering, anti-similar-content curation, 3-4 month daily anti-repeat research strategy, 3-tier SEO metadata, and technical/legal compliance guardrails for Generative AI microstock assets. Use whenever researching niches, crafting image generation prompts, auditing Vision QC, post-processing transparent PNGs, curating upload batches, or optimizing titles/keywords for Adobe Stock.
---

# Adobe Stock Commercial-Grade Microstock Skill (v3.5 — Natural-Photo Prompting, Native-Resolution Policy, Opus 5.5 AI Director, Anti-Similar Content & Quantitative QC Pipeline)

Follow these strict commercial, technical, and legal standards for every Generative AI asset targeting **Adobe Stock** (plus Freepik, Vecteezy, and Dreamstime). Every asset is reviewed at **100%–300% zoom** under Adobe's Quality & Technical Standards.

---

## 1. Mandatory Adobe Stock Legal & IP Rules (Zero Tolerance)
Never allow any of the following in prompts, images, titles, or keywords:
- **Trademarks & Brands**: No logos, product packaging, brand names (`Apple`, `iPhone`, `Nike`, `Lego`, `Coca-Cola`, `Starbucks`, `Tesla`, etc.), or recognizable designer electronics/furniture/toys.
- **Artists & Styles**: Never use living or deceased artist names or `"in the style of [artist]"` (strictly prohibited by Adobe Stock Generative AI policy).
- **Protected Landmarks & Architecture**: Avoid recognizable landmarks or modern copyrighted buildings (`Eiffel Tower`, `Burj Khalifa`, `Louvre`, `Sydney Opera House`, `Hollywood Sign`, `Empire State Building`, etc.).
- **People & Releases**: Avoid recognizable faces, celebrities, or complex hand/crowd scenes. Prefer **faceless/hands-free editorial compositions**, tangible objects, botanicals, food, workspaces, interiors, podiums, and 3D clay icons.
- **No Embedded Text**: Keep all assets 100% text-free so global buyers can add localized copy (only exception: standalone 3D year numerals like `2027` for New Year assets).
- **No Illustrative Editorial**: Generative AI is never submitted as Editorial or Illustrative Editorial; keep concepts 100% commercial evergreen or seasonal.
- **No Real Entities or News**: No government agency names, fictional/copyrighted characters, artist or real-person names, and no wording that ties the asset to a newsworthy real event (in prompts, titles and keywords).

---

## 2. Why Isolated AI Assets Get Rejected for "Quality Issues" (And How to Prevent It)
Adobe Stock rejects isolated AI assets at 3–5× higher rates than scenes because flat white/transparent backdrops expose every micro-defect at 100% zoom:
1. **Halos, Fringing & Pixel Gaps (*celah pixel*)**: Caused by low contrast against white, translucent materials (glass/ice/water), fuzzy edges (fur/hair/feathers/smoke/steam/watercolor bleed), or shallow depth-of-field blur along the silhouette.
2. **Dirty / Gradient White Space**: AI generates off-white vignettes, studio curves, or noisy gray patches instead of flat `#FFFFFF`, causing messy masks and jagged edges.
3. **Messy Cast Shadows**: Harsh or smudged gray shadows confuse background removal and leave gray fringes.
4. **Soft Focus & Plastic Over-Smoothing**: Shallow aperture (`f/1.8`) blurs back edges of the object; buzzwords like `8k`/`photorealistic`/`octane render` produce waxy plastic surfaces that moderators reject as over-processed artifacts.
5. **Missing sRGB ICC Profile or Sub-4MP Resolution**: Transparent PNGs missing an embedded **sRGB IEC61966-2.1** profile or cropped under 4 MP trigger technical refusals.
6. **1K Source + 4x AI Upscale = "Excessive Filtering" (root cause of the Dec 2026 mass reject, 86 files)**: Gemini/Flow default downloads are **1024×1024 (1 MP)**. Upscaling them 4x with GAN models (`ultramix-balanced`, `upscayl-standard`, `remacri`, `ultrasharp`) invents fake texture: shoelaces turn into crosshatch "snakeskin", leather goes waxy, filigree becomes mush. Adobe's reject text lists exactly this: *exposure issues, soft focus, excessive filtering or artifacts/noise*. Adobe also forbids quality-degrading upscaling. Fix: download natively at **2K+** (≥ 4 MP, no AI upscale) — see Section 12.
7. **Over-Processing Prompt Words**: `razor-sharp`, `crisp tactile micro-texture`, `high tonal contrast`, `shadowless high-key`, `hyper-detailed`, `vivid` push the generator into an oversharpened, CGI-looking render that reviewers treat as excessive filtering. Use natural photographic language instead (Section 5A).

> **Catatan v3.2**: Sejak pipeline dilengkapi automated halo, white uniformity, dan sharpness quantitative checks (lihat Section 8), gambar yang sebelumnya lolos inspeksi manual kini langsung ditolak secara otomatis sebelum masuk tahap Vision LLM dan Upscayl. Jika aset yang lolos masih memperlihatkan halo tipis atau background kotor, perketat threshold terkait di `config.yaml`.

---

## 3. Anti-"Similar Content" Rejection Rules (Curation & Batching)
Apply these rules alongside `prompt_history.json` so high-demand assets do not trigger Adobe Stock's "Similar Content" or spam filters:
1. **Micro-Niche Differentiation**: Avoid generic, oversaturated concepts and default AI aesthetics. Add specific commercial angles, functional copy-space placement (e.g., left-side negative space for promo banners), distinct tactile styles (`papercut`, `macro photography`, `3D matte clay`, `ceramic`), or intentional lighting setups.
2. **Max 3 Variations Rule**: Limit output to a **maximum of 3 variations** per concept/scenario. Valid variations must differ drastically in camera angle (`wide shot`, `close-up`, `top-down`), visual style, or object interaction—never mere color swaps, flips/rotations, slight crops, or near-duplicate AI generations.
3. **Distinct Sets, Not Look-Alike Sets**: Adobe compares every file with its whole collection, and files that share one palette, lighting look and framing are grouped as *Similar content*. Give each file in a batch its own object, dominant palette and camera viewpoint, prefer specific named objects (material, origin, use) over generic clichés (plain ornament, pine sprig, single fruit, kraft gift box), and keep at most 2-3 variations per concept.
4. **Metadata Diversification**: Never copy-paste identical titles or keyword sequences across multiple assets. Every file must have a unique title and distinct **top-10 keywords** describing visual details exclusive to that file.
5. **Mixed-Concept Batching & Staggered Uploads**: Mix **4–5 distinct concepts/micro-niches** inside a single upload batch instead of submitting 20 files of the same theme at once. Stagger seasonal series uploads across several weeks.

### 3.x Automated Pipeline Anti-Similar Enforcement (v3.2)
Seluruh aturan di bawah ini **dijalankan secara otomatis oleh pipeline** (`Step 2` & `Step 3` / `--upload`):
1. **Global Perceptual Hash Enforcement**: Setiap aset yang selesai diproses menyimpan 64-bit pHash di `.portfolio_index.json` (global across batches). Sebelum memproses raw image baru, pipeline menghitung pHash dan membandingkan dengan seluruh history. Jika **Hamming distance < 10** (`dist <= 9`, `validation.portfolio_dedup_threshold: 9`), aset otomatis ditolak ke `rejected_similar/` tanpa pengecualian dalam jendela 120 hari.
2. **Max 3 Variations dengan Clustering Visual (ORB + Ratio Test)**: Setelah dedup pHash, pipeline mengekstrak fitur ORB (`cv2.ORB`) + Lowe's ratio test antar seluruh raw file dalam satu batch. Setiap cluster visual hanya boleh meloloskan **maksimal 3 file terbaik** (berdasarkan composite Quantitative QC `quality_score`); sisanya dipindahkan otomatis ke `rejected_similar/`.
3. **Staggered Auto-Upload Scheduler (`--staggered` / `launchd`)**: Jika diaktifkan, antrean upload SFTP dipecah menjadi sub-batch harian (interleaved antar batch agar tiap hari berisi konsep beragam) maksimal `upload.staggered_max_files_per_day` (default **5 file/hari**) dengan jeda minimal **24 jam** (`upload.staggered_interval_hours: 24`). Gunakan `./scripts/install_staggered_upload.sh` untuk penjadwalan otomatis macOS `launchd`.
4. **Batch Diversification & Theme Cooldown**: Setiap batch direkomendasikan mengandung minimal **4 konsep visual berbeda** (`validation.min_batch_concepts: 4`; set `enforce_batch_diversity: true` untuk hard-block) serta menjaga jarak minimal **7 hari** antar pengulangan tema visual yang berdekatan.

---

## 4. Workflow Modes & Batch Structure
- **Full Batch Mode (Default when given a theme/niche)**: Generate **10 distinct concepts** (no visual duplicates) split into **7 Isolated Assets (`1:1`)** + **3 Full-Scene Commercial Backgrounds (`3:2`)**.
- **Niche & Strategy Research Mode**: Automatically prioritize **Tier S & Tier A GenAI categories** (Section 6A) to recommend high-converting micro-niche isolated PNGs and copy-space JPEGs aligned with the H-90 to H-120 seasonal window.
- **Single Concept / Metadata-Only Mode**: Generate prompt (if needed), filename, title, and 35–45 ranked keywords for one specific asset.

---

## 5. Commercial-Grade Prompt Formulas (Always in English)

### A. Edge-Safe Isolated Assets (`isolated`, Aspect Ratio `1:1` — Google Flow / Imagen 4 Ultimate Formula)
**Subject Selection Rule (CRITICAL — Proven by Quantitative QC Telemetry)**:
- **CHOOSE (High-Pass Winners — Laplacian `900–4000+`, WhiteBG `std < 3.0`)**: Solid, **opaque**, **true-to-life medium-to-dark colored** objects with large clean surfaces and a clearly defined silhouette (avoid intricate filigree, embossing, tiny repeating patterns — AI renders them as mush):
  - Forest green / cognac leather, cobalt/navy/terracotta matte ceramics, hammered brass & brushed gold, walnut/oak wood, black cast iron, deep red/emerald fruits & pastries, kraft cardboard, compact succulents, bold jewel-tone matte 3D clay icons.
- **STRICTLY AVOID (High-Reject Traps)**:
  - Translucent / thin materials: **glass**, **plastic or plant-based film**, **cellophane**, **membrane**, **ice cubes**, **water droplets**, **steam/smoke/mist**.
  - Fuzzy / complex holes: **fur/hair/feathers**, **tassels/lace/mesh/strings**, **watercolor bleed**, **glitter/confetti/crumbs**.
  - Low-contrast / blurry smooth surfaces: **white/ivory/cream-on-white** objects, **pale pastels** (`pastel bunny sugar cookie`, `pastel Easter egg`), smooth icing, and pale white/blush petals that drop Laplacian `< 100` or force Google Flow to render a gray studio sweep (`std > 10`).

**Mandatory Ultimate Isolated Formula (NEVER use `"softbox"` or `"studio sweep"` — they cause gray floor vignettes in Imagen 4)**:
1. **Flat Digital Canvas**: `isolated on a flat pure solid white background (#FFFFFF), uniform digital white canvas with zero gradient, zero gray tint, and zero vignette`
2. **Natural Opaque Subject**: `solid opaque subject with true-to-life color and natural, unretouched material detail, clearly defined silhouette that separates cleanly from the #FFFFFF`
3. **Soft Even Light, Correct Exposure**: `soft even diffused studio lighting with gentle natural shading that shows the form, correct exposure with no blown highlights and no crushed shadows, clean edge separation, no studio sweep floor, no backdrop falloff`
4. **Natural Sharp Optics**: `shot with a 100mm lens at f/11 so the whole object is in natural sharp focus edge-to-edge, true photographic detail, not oversharpened`
5. **Framing & Margin**: `centered and fully in frame, full uncropped silhouette with about 12% clean pure-white margin on all sides` (NEVER touching borders)
6. **Zero Shadows / Zero Noise / Zero CGI Look**: `no drop shadows, no cast shadows, no contact shadow, no floor reflection, clean noise-free photographic surfaces, realistic material texture, no plastic CGI render look, no grain, no haze, no floating particles, no loose fragments, no props, no text, no logos, no watermarks`

**Recommended Negative Prompt (Isolated)**:
`shadow, cast shadow, drop shadow, contact shadow, studio sweep, cyclorama floor, gradient background, gray background, off-white tint, vignette, halo, fringe, soft edges, blur, depth of field, pastel washout, noise, grain, jpeg artifacts, oversharpened, over-processed, plastic CGI render, waxy smeared texture, blown highlights, cropped, cut off, out of frame, props, text, letters, logo, watermark, glass, film, cellophane, transparency, smoke, steam, fur, hair strands, floating particles, reflection`

### B. Full-Scene Commercial Assets (`scene`, Aspect Ratio `3:2` — Gemini Ultimate Formula)
Must provide immediate **buyer utility** (hero banners, SaaS headers, presentations, ads, packaging):
1. **Authentic Materials & Natural Light**: Tangible textures (`warm oak wood`, `matte travertine`, `raw linen`, `fresh ingredients`) lit by natural window daylight or golden hour.
2. **Editorial Optics**: `shot on a 50mm prime lens, crisp focus on primary subject with realistic editorial color grading and authentic surface micro-textures`.
3. **Deliberate Copy Space**: Explicitly reserve clean negative space (`generous clean negative copy space on the left/right/upper third for designer typography`).
4. **Hard Exclusions**: `no people, no hands, no text, no logos, no watermarks`.

**Recommended Negative Prompt (Scene)**:
`text, letters, logo, watermark, signature, people faces, hands, distorted anatomy, blur, noise, grain, jpeg artifacts, oversaturated, overprocessed, oversharpened, plastic look, waxy smeared texture, blown highlights, crushed shadows, cluttered composition, cropped subject`

### C. Banned Prompt Spam (Causes "AI Plastic" Rejections)
Never include: `8k`, `4k`, `hd`, `photorealistic`, `hyperrealistic`, `unreal engine`, `octane render`, `masterpiece`, `award winning`, `ultra detailed`, `trending on artstation`, `midjourney`, `generative ai`, `hdr`, `razor-sharp`, `hyper-detailed`, `ultra-detailed`, `micro-texture`, `high tonal contrast`, `shadowless high-key` (the pipeline's `compliance.py` hard-bans `hdr` even inside "no HDR").

### D. 5-Second Self-Audit Before Generating (Tool-Separated Workflow)
- **Tool Routing**: Use `gemini_illustration_asset_*.txt` (`3:2`) in **Gemini**, `flow_isolated_asset_*.txt` (`1:1`) in **Google Flow (Image)**, `flow_banner_background_and_etc_*.txt` in **Google Flow**, and `flow_video_asset_*.txt` (`16:9`/`9:16`, 2 best prompts) in **Google Flow (Veo)**.
- **Never use ad-hoc multi-object batch prompts** (e.g., *"buat 20 asset sejenis ini"*): generating 1 single hero object per prompt guarantees `WhiteBG mean >= 253`, `std < 3.0`, and `Laplacian >= 500`.
- **Contrast Check (Isolated)**: Ask *"Does this object have a medium-to-dark true color and a clear silhouette against `#FFFFFF`?"* If it is pale pastel, white, smooth icing, or translucent film → **replace the color/material before generating**.

---

## 6. Daily High-Demand Research Strategy (GenAI Category Priority + 3–4 Months Ahead + Zero Repeats)

### A. GenAI Category Priority Matrix (Buyer Demand vs. Curation Safety)
Always weight niche selection toward categories with the highest commercial demand and lowest AI rejection/IP risk:
- **Tier S — Primary Focus (Highest Demand & Lowest Rejection Risk)**:
  1. **Graphic Resources (#1 for GenAI)**: Ready-to-use design assets. Focus on solid/opaque **Isolated PNGs (`1:1`)** (3D matte clay icons, ceramics, botanicals, bakery/food, seasonal ornaments on `#FFFFFF`) and **Commercial Backgrounds (`3:2`)** (travertine, raw linen, wood textures, smooth abstract gradients, product display podiums, hero banners with generous copy space).
  2. **Business**: High-budget B2B, SaaS, fintech, and corporate buyers. Focus on abstract 3D/isometric tech concepts (AI, cybersecurity, data flow, financial growth), minimalist faceless workspaces, and **ESG / Green Business** visuals.
  3. **The Environment**: Rising global demand for sustainability and climate-tech campaigns. Focus on clean renewable energy (solar panels, aesthetic wind turbines), eco-packaging, circular economy concepts, and macro botanicals/nature.
- **Tier A — High Demand (Requires Strict AI Guardrails)**:
  1. **Lifestyle**: Strictly **faceless / hands-free** compositions (flat-lay coffee & desk setups, cozy minimalist interiors, skincare/wellness arrangements, natural-light food styling). Never include human faces or hands.
  2. **Industry**: Smart factory, logistics, agritech, and energy tech. **Guardrail**: Avoid overly dense machinery, tangled cables, or intricate mechanical joints that break down at 100% zoom inspection.
- **Tier C — Avoid for GenAI (High Rejection & IP/Release Risk)**:
  - **People**: Highest AI rejection rate due to anatomy artifacts (fingers, eyes, teeth, plastic skin) and Model Release risks.
  - **Buildings and Architecture & Travel**: High risk of copyrighted landmark/Property Release flags and warped perspective lines/windows at 100% zoom.
  - **Transport**: High Trademark/IP risk (vehicle silhouettes resembling real brands) plus wheel/rim and license plate distortions.

### B. Rolling Seasonal Window & Anti-Repeat History
Buyers, agencies, and brands license seasonal assets **90–120 days (3–4 months) in advance**:
- Always target the **H-90 to H-120 rolling calendar window** (e.g., Dec → Mar–Apr: Ramadan/Eid, Spring Botanicals, Tax Season, Earth Day, Easter, Q2 Business/ESG) combined with **daily rotating evergreen niches** (24 commercial verticals), prioritized through the **Tier S & Tier A** matrix above.
- **Mandatory 120-Day Anti-Repeat History (`prompt_history.json`)**: Log every generated subject & prompt signature; reject exact or fuzzy-similar duplicates (Jaccard ≥ 0.50) across at least 120 days so daily generation always produces fresh, non-spammy portfolio coverage.
- **Cross-Event Repeat Gate (v3.6)**: the signature above includes the event name, so the same look under another event used to slip through ("golden bokeh" overlay every day). LLM isolated and design prompts are now also compared by subject motif across ALL events of the same asset type (`PromptHistory.is_cross_event_repeat`: motif overlap ≥ 0.67), and overused motifs (`bokeh`, `glitter`, `sparkle(s)`, `light particles`, `gradient`, `silk wave`, `terracotta`) rest 21 days per format. The last subjects of each design format are shown to the LLM as looks to avoid.
- **Daily Volume (v3.6)**: per event 2 scene + **3 isolated** (`research.isolated_per_event`) + **3 design** (`research.design_assets_per_event`), plus 2 best videos per run → 18 prompts/day with 2 events (upload stays 5/day; the extra prompts are spares for rejects).
- **Isolated Material Rotation (v3.6)**: each isolated slot gets a different cutout-safe matte material family (`ISOLATED_MATERIAL_FAMILIES`, rotated by date, recently used families pushed back), so the sheet is not "matte terracotta X" every day. LLM isolated prompts with reflective finishes (`polished`, `metallic`, `gilded`, `glossy`, `shiny`, `chrome`, `mirror`, `lacquered`; negations ignored) are rejected.
- **Google Trends regions (v3.6)**: `US` (target market) is always fetched; the second region rotates daily.

---

## 7. Page-1 Adobe Stock SEO Metadata Standards
- **Filename**: ASCII `snake_case`, specific to main subject, **≤ 30 characters** including extension (`.jpg` / `.png`).
- **Title**: **under 70 characters**, plain English phrase, **zero commas**, zero brands/buzzwords, unique per asset. Formula:
  `[Specific Style/Material] + [Exact Main Subject] + [Key Visual Detail/Color] + [Setting/Copy Space or Isolated]`
- **Keywords (35–45, hard max 49, lowercase, comma-separated, strictly ranked — the first 10 carry the most search weight)**:
  - **#1–#10 (Highest Weight)**: Exact literal subject, medium/style, and primary commercial concept. Must be uniquely tailored per file.
  - **#11–#25 (Visual Specifics)**: Exact colors, materials/textures, lighting, camera angle/framing.
  - **#26–#45 (Buyer Intent)**: Target industries and commercial uses (`skincare`, `packaging`, `hero banner`, `branding`, `e-commerce`).
  - **Ban Generic Filler Spam**: Strip weak fillers (`beautiful`, `nice`, `creative`, `artistic`, `visual`, `element`, `object`, `image`, `high quality`).
- **No File-Derived / Generic Metadata (v3.7 — `metadata_hygiene.py`)**: Images downloaded from Gemini (any account), ChatGPT or a phone arrive named `Gemini_Generated_Image_<hash>` / `IMG_20261219_…`. The file name and its embedded EXIF/IPTC/XMP captions are **never** a metadata source — title & keywords come only from the image (Vision) or the matched Step-1 prompt.
  - Banned in title/keywords: `generated image`, `gemini`, `chatgpt`, `untitled`, `stock asset`, `screenshot`, file extensions, hash/id/date/counter tokens (`deba3325c71001c4`, `img_0001`). Event years like `2027` stay allowed.
  - Gate (`repair_metadata`, after `audit_metadata` on images, videos and CSV recovery): strip junk → rebuild the title from the Step-1 prompt / top keywords → if still generic, the file is **blocked** to `rejected_metadata/` and never exported to the CSV. Old cached/CSV/manifest rows with generic titles are rebuilt on the next run.
  - Tool-default stems are replaced by a slug from the title for the output file name; on embed, source captions (`IPTC:Headline`, `EXIF:XPComment/UserComment`, PNG `Description`) are cleared before our title/keywords are written.

---

## 8. Automated Quantitative QC Pipeline Rules (v3.2)

Sebelum AI Vision QC, Upscayl 4x, dan post-processing dijalankan, pipeline menjalankan pemeriksaan kuantitatif pada setiap raw image untuk mencegah *Quality Issue* rejection sejak dini:

| Check | Metode | Threshold Lolos | Tindakan jika Gagal / Lanjutan |
|---|---|---|---|
| **Sharpness** | Laplacian variance (grayscale / ROI non-putih untuk isolated) | `>= 100.0` (target `>= 300.0`) | `< 100.0` → Reject ke `rejected_ai_qa/` label `blurry`. **Pre-Upscale Unsharp Mask sekarang OFF (v3.5)**: sharpen sebelum upscale AI memperbesar artefak → reject "excessive filtering" |
| **White Background Uniformity** *(isolated only)* | Mean luminance & channel std dev pada area background putih eksterior | `mean >= 235.0` dan `std < 10.0` (skala 0–255) | Reject ke `rejected_ai_qa/` label `dirty_background` |
| **Automatic White Matte Correction** *(isolated only)* | Pre-PyMatting studio flattening | Pixel dengan `R,G,B > 250` | Otomatis di-flatten menjadi `#FFFFFF` murni sebelum segmentasi & PyMatting |
| **Halo Detection** *(isolated RGBA)* | Dilation `3px` di luar contour alpha (`alpha > 128`) & pengukuran spill/fringe RGB | Rata-rata intensitas `< 0.15` (skala 0–1) | Reject ke `rejected_ai_qa/` label `halo_detected` |
| **Noise in White** *(isolated only)* | High-frequency noise variance pada area putih background | `variance < 5.0` | Reject ke `rejected_ai_qa/` label `noisy_white` |
| **Color Profile** *(all)* | Inspeksi embedded ICC profile via `PIL.ImageCms` | `sRGB` atau tanpa profile | Non-sRGB → Warning non-kritis di log (tetap diproses & di-embed `sRGB IEC61966-2.1` saat export) |

- **Integrasi AI Vision QC**: Ringkasan skor kuantitatif (mis. `Sharpness Laplacian=80.0 (BELOW THRESHOLD) | WhiteBG mean=254.2, std=8.2 (pass)`) disuntikkan ke prompt Vision LLM agar LLM ikut menimbang kombinasi warning sebelum meloloskan aset.
- **Step 1 Automated Prompt Validation**: Setiap selesai `--research` atau `--research-all`, pipeline mem-parse seluruh prompt (terutama `isolated`) untuk mendeteksi edge-risk (`glass`, `fur`, `steam`, `droplets`), istilah cacat studio (`shadow`, `gradient`, `reflection`, `depth of field`), kontras putih-di-atas-putih, dan banned terms, lalu menampilkan peringatan revisi dan mencatatnya ke `prompts/prompt_validation_log.jsonl`.

### Snippet Konfigurasi `config.yaml` (v3.2)

```yaml
upscaling:
  skip_upscale_if_above_mp: 4.0      # v3.5: native >= 4 MP (2K download) is never AI-upscaled
  target_max_megapixels: 9.0         # v3.5: 4x output Lanczos-downsampled to ~9 MP
  models: {isolated: high-fidelity-4x, scene: high-fidelity-4x, fallback: high-fidelity-4x}
  pre_upscale_sharpen_enabled: false # v3.5: OFF
  pre_upscale_sharpen_laplacian_threshold: 300.0
  pre_upscale_sharpen_radius: 1.0
  pre_upscale_sharpen_amount: 0.5

segmentation:
  flatten_white_matte: true
  white_matte_threshold: 250

validation:
  portfolio_dedup_threshold: 9       # Hamming distance < 10 blocked globally
  enable_quantitative_qc: true
  quant_min_laplacian_var: 100.0
  quant_max_white_bg_std: 10.0
  quant_min_white_bg_mean: 235.0
  quant_max_white_bg_noise_var: 5.0
  quant_max_halo_intensity: 0.15
  quant_reject_on_critical: true
  enable_visual_clustering: true
  max_variations_per_cluster: 3
  orb_min_good_matches: 25
  orb_ratio_test: 0.75
  orb_min_match_ratio: 0.18
  min_batch_concepts: 4
  enforce_batch_diversity: false

upload:
  staggered_enabled: false
  staggered_max_files_per_day: 5
  staggered_interval_hours: 24
```

---

## 9. Technical & Portal Submission Checklist
- **Resolution**: `4 MP` to `100 MP`, **≤ 45 MB**, embedded **sRGB IEC61966-2.1** ICC profile on BOTH JPEGs and transparent PNGs.
- **Isolated PNG Cleanup**: Fill tiny interior alpha pinholes (≤ 64 px), strip white matte fringes, zero RGB on transparent pixels, tight crop with 3% margin, auto-reupscale if under 4.0 MP.
- **100% Zoom QC**: Reject soft edges, gray halos, pixel cracks, noise in white space, extra fingers, garbled text, and over-sharpened artifacts *before* upscaling.
- **Portal Submission**: Submit as **Photos** only if the image is camera-plausible photoreal; otherwise **Illustrations**. Never Editorial / Illustrative Editorial. Always tick **"Created using generative AI tools"** and **"People and Property are fictional"**.
- **Upscaling**: No quality-degrading upscaling (Section 12). Video: never upscale HD to 4K.
- **AI Vectors**: Traced/AI vector files need an artboard of at least **15 MP**.
- **Similar Content**: Max **3** similar iterations per concept.
---

## 10. Design Resource Formats (v3.4 — Overlay, Texture, Banner, Decor PNG, Icon)
Step 1 (`--research-all`) now also writes `flow_banner_background_and_etc_*.txt` with design-resource prompts per event (`research.design_assets_per_event`, CLI `--design N`, `0` = off). These are cheap-to-make designer raw materials that sell steadily alongside scenes and isolated objects:

| Format | Output | Ratio | Recipe essentials | Batch folder |
|---|---|---|---|---|
| `overlay` | JPG | 16:9 | Event-specific particles/snow/sparks/light leaks (no generic golden bokeh) evenly spread on pure solid black `#000000` for Screen blend | `<event>_fx/raw/` |
| `texture` | JPG | 1:1 | Seamless tileable, uniform edge to edge, no focal point, flat even light | `<event>_fx/raw/` |
| `banner_bg` | JPG | 16:9 | Decorative elements on one side + large empty copy-space area | `<event>/raw/` |
| `decor_png` | PNG | 3:2 / 1:1 | Several TOUCHING elements forming one connected silhouette (corner border, garland, cluster) on flat `#FFFFFF` | `<event>/raw/` |
| `vector_icon` | PNG | 1:1 | One flat / line / doodle icon, 2–4 flat colors, no gradients/shading, on `#FFFFFF` (optionally Image Trace to EPS/SVG) | `<event>/raw/` |

- **Format rotation (v3.6)**: `banner_bg` is always the first design slot; the remaining slots rotate daily through overlay / texture / decor_png / vector_icon (`design_formats_for_count(n, rotation_seed)`). Before v3.6 the seed was ignored and 2 slots were always overlay + texture, so the banner sheet had no banners. Overlay motifs must be event-specific (snow, dust motes, sparks, confetti shapes, light leaks, petals, rain), never the generic golden bokeh look.
- Folders ending in `_fx` are always processed as JPG scenes; grain/bokeh blur failures become warnings instead of hard rejects (they are the product).
- `decor_png` relaxes the single-object "no props" rule but keeps every edge-risk, contrast and shadow check of isolated PNGs.
- Isolated subjects no longer have to be "ornate luxury": simple, clearly recognizable everyday/seasonal objects are valid as long as they are opaque and contrast strongly with `#FFFFFF`.
- Scene prompts pick a recipe from the subject: `tabletop` (window light, 50mm), `outdoor` (aerial/landscape, wide angle, no window light) or `abstract` (bokeh/gradient backgrounds).
- `--niche "<event>"` for an event already in season (e.g. Christmas in December) targets next year (backlog mode).

---

## 11. Step 1 AI Director Pass (Claude Opus 5.5 via Claude Code — subscription only)
After Step 1 writes the 4 prompt files, `src/pipeline/stock_director.py` refines each one with the local `claude -p --model claude-opus-5-5` acting as an **Adobe Stock AI director** (commercial appeal, acceptance, IP/genAI compliance, copy space, anti-"Quality Issues" wording, title/keyword quality).
- **Output**: `<file>_director.txt` next to the original (original kept). Entry IDs and `Batch Folder` / `Suggested File` / `Aspect Ratio` lines must stay byte-identical (Step 2 matches files by them); if validation fails the original is used.
- **Language**: The whole output is **English** (prompts, notes, workflow text, `DIRECTOR NOTE :` lines).
- **Run**: Double-clicking `Step1_Research_Prompts.command` runs `--research-all --director` and opens the `_director.txt` files. Add `--no-director` to skip. Existing files: `./run.sh --director-files <file.txt>`. Config: `director:` block in `config.yaml`.
- **Billing guard (never beyond the monthly Claude subscription)**: requires `claude auth status` → `authMethod: claude.ai`, `apiProvider: firstParty`; strips `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` / Bedrock / Vertex / Foundry vars from the subprocess; no fallback model; discards answers not from Opus ≥ 5.5; stops cleanly on usage-limit or auth errors. Each full Step 1 run = 4 Opus calls from the subscription quota. Turn off "extra usage" in claude.ai settings so overage can never be billed.

---

## 12. Resolution & Upscaling Policy (v3.5 — anti "Quality Issues")
1. **Generate/download natively at 2K or higher**: Gemini → Nano Banana Pro + "Download full size"; Google Flow → 2K/4K download. 2K (≈2048×2048 ≈ 4.2 MP) already passes Adobe's 4 MP minimum with zero AI upscaling. Never use screenshots.
2. **Step 2 rules**: raw ≥ 4 MP → no AI upscale (`skip_upscale_if_above_mp: 4.0`); raw < 2 MP → Step 2 logs a `LOW-RES SOURCE` warning (regenerate/re-download at 2K).
3. **If a 1K source must be upscaled**: use only `high-fidelity-4x` (most faithful in a 4-model comparison; ultramix/standard/remacri invent crosshatch & waxy texture), no pre-sharpen, then Lanczos-downsample to **~9 MP** so leftover artifacts disappear at 100% zoom while staying > 4 MP after tight crop.
4. **Before saving any generation**: inspect at 100–200% zoom; regenerate if textures look smeared, waxy, plastic, noisy, or highlights are blown.


## 13. Top-Seller Formulas (v3.6 — learned from Adobe Stock "Recent top sellers")

**Source:** Adobe Stock Contributor portal → *Recent top sellers*, week Dec 7–13 2026 (Photos tab). Code: `src/pipeline/top_seller_formulas.py`.

**Ultimate formula:** ONE instantly readable concept + ONE bold/solid color field + LOTS of empty copy space (or a seamless tileable layout) + template utility (buyer drops in their own product/headline) + no people + no text.

| # | Formula | Observed best seller | Our format |
|---|---|---|---|
| 1 | `presenting_glove` | Santa sleeve, white glove palm-up, solid red, big copy space | `banner_bg` (image only, never video) |
| 2 | `corner_accent` | Sparkler in one corner on dark wood, ~85% empty | `banner_bg` + static video loop |
| 3 | `playful_pattern` | Pool floats pattern on turquoise water (250k+ downloads) | `texture` + static overhead video |
| 4 | `watercolor_wash` | Beige/gold watercolor texture (100k+) | `texture` + pigment-bloom video |
| 5 | `stripe_pattern` | Seamless black/green/orange geometric stripes | `texture` (trace to vector) |
| 6 | `solid_color` | Plain solid pink background | `texture` + light-sweep video |
| 7 | `mosaic_banner` | Flat geometric mosaic band of holiday icons under dark sky | `banner_bg` (NO baked-in greeting text) |
| 8 | `geometric_shapes` | Abstract flat polygons on white | `vector_icon` (trace to vector) |

**Rules**
- **Event-agnostic, no hardcoded event list.** Every fill is derived from the selected event's own data by `adaptation_for(event)`: palette = colors named in the event name/seeds (`event_palette`), objects = the event's isolated seeds, mosaic motifs = its vector-icon seeds, overlay = its overlay seed. Events with no colors (custom `--niche`, demand niches) get a stable hash-picked palette, and generic templated seeds fall back to "iconic objects that symbolize <topic>". So it works for all catalog events, every demand niche and any custom topic.
- Objects that break Veo QA or carry hand/text risk (charts, calendars, clocks, screens, hands) are filtered out before they reach a formula. Shapes on white never use white/cream/pastel colors.
- Never copy the observed Christmas/New Year look (Similar content risk).
- Offline mode: top-seller seeds lead the banner_bg / texture / vector_icon rotation (`overlay` and `decor_png` keep event seeds); the first event video is a top-seller static-camera loop. LLM mode: `TOP_SELLER_PROMPT_LINE` + `top_seller_event_line(event)` are injected into Step 1 prompts.
- Production volume, 49-keyword cap and default config are unchanged: formulas only fill existing slots.
- `presenting_glove`: check the glove at 100% zoom (exactly 5 glove fingers, no fused seams). Never use gloves/hands in video.
- Mosaic/banner: OCR gate must find zero text; the buyer adds the greeting.
