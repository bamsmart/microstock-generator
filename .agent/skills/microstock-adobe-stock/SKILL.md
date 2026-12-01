---
name: microstock-adobe-stock
description: Commercial-grade Adobe Stock rules, GenAI category priority matrix (Tier S/A/C), anti-rejection isolated studio prompt engineering, anti-similar-content curation, 3-4 month daily anti-repeat research strategy, 3-tier SEO metadata, and technical/legal compliance guardrails for Generative AI microstock assets. Use whenever researching niches, crafting image generation prompts, auditing Vision QC, post-processing transparent PNGs, curating upload batches, or optimizing titles/keywords for Adobe Stock.
---

# Adobe Stock Commercial-Grade Microstock Skill (v3.1 — Zero-Rejection, Anti-Similar Content & GenAI Category Priority)

Follow these strict commercial, technical, and legal standards for every Generative AI asset targeting **Adobe Stock** (plus Freepik, Vecteezy, and Dreamstime). Every asset is reviewed at **100%–300% zoom** under Adobe's Quality & Technical Standards.

---

## 1. Mandatory Adobe Stock Legal & IP Rules (Zero Tolerance)
Never allow any of the following in prompts, images, titles, or keywords:
- **Trademarks & Brands**: No logos, product packaging, brand names (`Apple`, `iPhone`, `Nike`, `Lego`, `Coca-Cola`, `Starbucks`, `Tesla`, etc.), or recognizable designer electronics/furniture/toys.
- **Artists & Styles**: Never use living or deceased artist names or `"in the style of [artist]"` (strictly prohibited by Adobe Stock Generative AI policy).
- **Protected Landmarks & Architecture**: Avoid recognizable landmarks or modern copyrighted buildings (`Eiffel Tower`, `Burj Khalifa`, `Louvre`, `Sydney Opera House`, `Hollywood Sign`, `Empire State Building`, etc.).
- **People & Releases**: Avoid recognizable faces, celebrities, or complex hand/crowd scenes. Prefer **faceless/hands-free editorial compositions**, tangible objects, botanicals, food, workspaces, interiors, podiums, and 3D clay icons.
- **No Embedded Text**: Keep all assets 100% text-free so global buyers can add localized copy (only exception: standalone 3D year numerals like `2027` for New Year assets).
- **No Illustrative Editorial**: Generative AI cannot be submitted as editorial; keep concepts 100% commercial evergreen or seasonal.

---

## 2. Why Isolated AI Assets Get Rejected for "Quality Issues" (And How to Prevent It)
Adobe Stock rejects isolated AI assets at 3–5× higher rates than scenes because flat white/transparent backdrops expose every micro-defect at 100% zoom:
1. **Halos, Fringing & Pixel Gaps (*celah pixel*)**: Caused by low contrast against white, translucent materials (glass/ice/water), fuzzy edges (fur/hair/feathers/smoke/steam/watercolor bleed), or shallow depth-of-field blur along the silhouette.
2. **Dirty / Gradient White Space**: AI generates off-white vignettes, studio curves, or noisy gray patches instead of flat `#FFFFFF`, causing messy masks and jagged edges.
3. **Messy Cast Shadows**: Harsh or smudged gray shadows confuse background removal and leave gray fringes.
4. **Soft Focus & Plastic Over-Smoothing**: Shallow aperture (`f/1.8`) blurs back edges of the object; buzzwords like `8k`/`photorealistic`/`octane render` produce waxy plastic surfaces that moderators reject as over-processed artifacts.
5. **Missing sRGB ICC Profile or Sub-4MP Resolution**: Transparent PNGs missing an embedded **sRGB IEC61966-2.1** profile or cropped under 4 MP trigger technical refusals.

---

## 3. Anti-"Similar Content" Rejection Rules (Curation & Batching)
Apply these rules alongside `prompt_history.json` so high-demand assets do not trigger Adobe Stock's "Similar Content" or spam filters:
1. **Micro-Niche Differentiation**: Avoid generic, oversaturated concepts and default AI aesthetics. Add specific commercial angles, functional copy-space placement (e.g., left-side negative space for promo banners), distinct tactile styles (`papercut`, `macro photography`, `3D matte clay`, `ceramic`), or intentional lighting setups.
2. **Max 3 Variations Rule**: Limit output to a **maximum of 3 variations** per concept/scenario. Valid variations must differ drastically in camera angle (`wide shot`, `close-up`, `top-down`), visual style, or object interaction—never mere color swaps, flips/rotations, slight crops, or near-duplicate AI generations.
3. **Cohesive Sets Across Different Subjects**: To encourage multi-asset buyer licensing without triggering similarity flags, maintain consistent lighting/palette across *different objects* (e.g., a lantern, a ceramic bowl, and a gift box) rather than repeating the same object.
4. **Metadata Diversification**: Never copy-paste identical titles or keyword sequences across multiple assets. Every file must have a unique title and distinct **top-10 keywords** describing visual details exclusive to that file.
5. **Mixed-Concept Batching & Staggered Uploads**: Mix **4–5 distinct concepts/micro-niches** inside a single upload batch instead of submitting 20 files of the same theme at once. Stagger seasonal series uploads across several weeks.

---

## 4. Workflow Modes & Batch Structure
- **Full Batch Mode (Default when given a theme/niche)**: Generate **10 distinct concepts** (no visual duplicates) split into **7 Isolated Assets (`1:1`)** + **3 Full-Scene Commercial Backgrounds (`3:2`)**.
- **Niche & Strategy Research Mode**: Automatically prioritize **Tier S & Tier A GenAI categories** (Section 6A) to recommend high-converting micro-niche isolated PNGs and copy-space JPEGs aligned with the H-90 to H-120 seasonal window.
- **Single Concept / Metadata-Only Mode**: Generate prompt (if needed), filename, title, and 35–45 ranked keywords for one specific asset.

---

## 5. Commercial-Grade Prompt Formulas (Always in English)

### A. Edge-Safe Isolated Assets (`isolated`, Aspect Ratio `1:1`)
**Subject Selection Rule (CRITICAL)**:
- **CHOOSE**: Solid, **opaque**, medium-to-dark or rich-colored objects with crisp geometric/organic silhouettes (matte ceramics, leather, cast iron, wood, opaque fruit/bakery, hardcover books, kraft boxes, brass ornaments, matte 3D clay icons, compact succulents).
- **AVOID**: Transparent/frosted **glass**, **ice cubes**, **condensation droplets**, **steam/smoke/mist**, **fur/hair/feathers**, **tassels/lace/mesh/strings**, **watercolor bleed**, **glitter/confetti/crumbs**, or **white-on-white** objects.

**Mandatory Isolated Studio Recipe**:
1. **Backdrop**: `isolated on a seamless pure white background (#FFFFFF), evenly lit background with zero gradient and zero vignette`
2. **Subject Contrast**: `solid opaque subject with a well-defined silhouette and strong tonal contrast against the white`
3. **Edge Separation Lighting**: `large softbox key light with a subtle rim light separating every edge from the background`
4. **Sharp Optics**: `shot with a 100mm macro lens at f/11 for edge-to-edge sharp focus, no depth-of-field blur`
5. **Framing & Margin**: `centered and fully in frame, full uncropped silhouette with about 12% clean margin on all sides` (NEVER touching borders)
6. **Zero Shadows / Zero Noise**: `no drop shadows, no cast shadows, no floor reflection, clean noise-free surfaces with natural micro-texture, no grain, no blur, no floating particles, no loose fragments, no props, no text, no logos, no watermarks`

**Recommended Negative Prompt (Isolated)**:
`shadow, cast shadow, drop shadow, gradient background, gray background, vignette, halo, fringe, soft edges, blur, depth of field, noise, grain, jpeg artifacts, cropped, cut off, out of frame, props, text, letters, logo, watermark, glass, transparency, smoke, steam, fur, hair strands, floating particles, reflection`

### B. Full-Scene Commercial Assets (`scene`, Aspect Ratio `3:2`)
Must provide immediate **buyer utility** (hero banners, SaaS headers, presentations, ads, packaging):
1. **Authentic Materials & Natural Light**: Tangible textures (`warm oak wood`, `matte travertine`, `raw linen`, `fresh ingredients`) lit by natural window daylight or golden hour.
2. **Editorial Optics**: `shot on a 50mm prime lens, realistic editorial color grading, authentic surface micro-textures`.
3. **Deliberate Copy Space**: Explicitly reserve clean negative space (`generous clean negative copy space on the left/right/upper third for designer typography`).
4. **Hard Exclusions**: `no people, no text, no logos, no watermarks`.

**Recommended Negative Prompt (Scene)**:
`text, letters, logo, watermark, signature, people faces, hands, distorted anatomy, blur, noise, grain, jpeg artifacts, oversaturated, overprocessed, plastic look, cluttered composition, cropped subject`

### C. Banned Prompt Spam (Causes "AI Plastic" Rejections)
Never include: `8k`, `4k`, `hd`, `photorealistic`, `hyperrealistic`, `unreal engine`, `octane render`, `masterpiece`, `award winning`, `ultra detailed`, `trending on artstation`, `midjourney`, `generative ai`, `hdr`.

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

---

## 7. Page-1 Adobe Stock SEO Metadata Standards
- **Filename**: ASCII `snake_case`, specific to main subject, **≤ 30 characters** including extension (`.jpg` / `.png`).
- **Title**: **≤ 70 characters**, plain English phrase, **zero commas**, zero brands/buzzwords, unique per asset. Formula:
  `[Specific Style/Material] + [Exact Main Subject] + [Key Visual Detail/Color] + [Setting/Copy Space or Isolated]`
- **Keywords (35–45, lowercase, comma-separated, strictly ranked by Adobe search weight)**:
  - **#1–#10 (Highest Weight)**: Exact literal subject, medium/style, and primary commercial concept. Must be uniquely tailored per file.
  - **#11–#25 (Visual Specifics)**: Exact colors, materials/textures, lighting, camera angle/framing.
  - **#26–#45 (Buyer Intent)**: Target industries and commercial uses (`skincare`, `packaging`, `hero banner`, `branding`, `e-commerce`).
  - **Ban Generic Filler Spam**: Strip weak fillers (`beautiful`, `nice`, `creative`, `artistic`, `visual`, `element`, `object`, `image`, `high quality`).

---

## 8. Technical & Portal Submission Checklist
- **Resolution**: `4 MP` to `100 MP`, **≤ 45 MB**, embedded **sRGB IEC61966-2.1** ICC profile on BOTH JPEGs and transparent PNGs.
- **Isolated PNG Cleanup**: Fill tiny interior alpha pinholes (≤ 64 px), strip white matte fringes, zero RGB on transparent pixels, tight crop with 3% margin, auto-reupscale if under 4.0 MP.
- **100% Zoom QC**: Reject soft edges, gray halos, pixel cracks, noise in white space, extra fingers, garbled text, and over-sharpened artifacts *before* upscaling.
- **Portal Submission**: Classify GenAI assets as **Illustrations**, check **"Created using generative AI tools"**, and check **"People and Property are fictional"** when applicable.