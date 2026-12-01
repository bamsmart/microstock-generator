---
name: microstock-video-flow
description: Commercial-grade Google Flow (Veo) AI video prompt engineering, high-demand Adobe Stock video niches, anti-rejection motion/cinematography guardrails, H-60..H-120 seasonal planning, 5th-second thumbnail QC, FFmpeg audio stripping/normalization, and 3-tier video SEO metadata for Adobe Stock (35% royalty). Use whenever generating AI video prompts for Flow/Veo, auditing raw AI clips, stripping native Veo audio, or preparing Adobe Stock video metadata.
---

# Adobe Stock Commercial-Grade Video AI Skill (Google Flow / Veo)

Follow these commercial, technical, and legal standards for every Generative AI video asset targeting **Adobe Stock** (35% video royalty) as well as Shutterstock, Freepik, and Getty/iStock.

Buyers (ad agencies, YouTube editors, corporate presentation teams, and e-commerce brands) do **not** buy weird or over-dramatic AI videos. They buy **functional, clean, artifact-free B-roll, motion backgrounds, VFX overlays, product podiums, and seasonal loops**.

---

## 1. Zero-Tolerance Legal & IP Guardrails

Never allow any of the following in Google Flow prompts, video frames, titles, or keywords:
- **Trademarks & Brands**: Zero logos, product packaging, brand names (`Apple`, `iPhone`, `Nike`, `Coca-Cola`, `Starbucks`, `Tesla`, etc.), or recognizable designer electronics/vehicles.
- **Artists & Styles**: Never reference living or deceased artists or use `"in the style of [artist]"`.
- **Protected Landmarks & Architecture**: Avoid recognizable copyrighted buildings or famous landmarks (`Eiffel Tower`, `Burj Khalifa`, `Louvre`, `Sydney Opera House`, `Hollywood Sign`, `Empire State Building`, etc.).
- **People & Releases**: Avoid recognizable human faces, celebrities, or complex hands/crowds. Favor faceless scenes, botanicals, architecture details, objects, landscapes, macro physics, and 3D motion abstracts.
- **Visible Watermarks & Garbled Text**: Visible corner watermarks or garbled pseudo-text cause automatic refusal. *(Note: Invisible SynthID watermarks from Google Flow/Veo are permitted on Adobe Stock as long as you check **"Created using generative AI tools"** on submission.)*
- **Zero Audio Track**: Native Veo audio is noisy/unnatural for commercial B-roll and triggers rejections. **Always strip 100% of audio tracks (`-an`) before upload.**

---

## 2. Five High-Demand Commercial Video Categories

### A. Motion Backgrounds & Seamless Loops (`motion_bg` | `16:9`)
Safest, evergreen corporate & presentation sellers with minimal AI anatomy risk:
- **Abstract 3D Waves & Silk**: Slow flowing satin/silk waves, frosted glassmorphism ribbons, or brushed liquid metal in corporate palettes (`navy blue`, `emerald green`, `warm beige`, `champagne gold`).
- **Tech, Data & Cybersecurity**: Glowing digital nodes, abstract geometric nexus, cyan/blue particle streams, or sleek futuristic server corridors with a slow dolly or pan.
- **Ambient Bokeh & Light Leaks**: Soft warm golden/amber bokeh circles drifting gently for events, weddings, and commercial overlays.

### B. VFX Overlays on Solid Pure Black (`vfx_overlay` | `16:9`)
High-demand editor utility clips designed for **Screen / Add** blending mode in Premiere Pro, DaVinci Resolve, and CapCut:
- **Mandatory Backdrop**: `isolated on a solid pitch-black background (#000000), zero floor, zero horizon, clean high-contrast luminous particles`.
- **Top Sellers**: Slow-motion golden sparks/embers rising, rising delicate white smoke wisps, falling soft snow, floating rose petals, magical golden dust motes, gentle warm fire flames.

### C. Seasonal & Event H-60..H-120 Window (`seasonal_video` | `16:9` or `9:16`)
Upload **60–120 days before peak seasonal search**:
- **Lunar New Year**: Gently swaying red paper lanterns in warm evening breeze, slow rotating 3D gold coins/ingots, red-and-gold paper-cut motifs with clean center copy space.
- **Ramadan & Eid**: Moroccan `fanoos` brass lantern with soft flickering candlelight in a warm dark room, minimalist mosque silhouette at dawn/dusk with drifting clouds, golden crescent particle shimmer.
- **Valentine & Spring**: Slow-motion floating rose petals, warm morning sunlight passing through botanical leaves (gobo shadow play).
- **Rolling 12-Month Calendar**: Autumn harvest/cozy cafe, Black Friday luxury podiums, Christmas golden bokeh & wreaths, Q1 corporate finance & ESG clean energy.

### D. Product Display Podiums & Copy Space (`podium_video` | `16:9` or `9:16`)
High conversion for e-commerce, skincare, beverage, and UMKM promos:
- Empty travertine stone, warm marble, or oak wood podium on a neutral plaster/linen backdrop.
- Subtle moving morning sunlight and drifting palm/olive leaf shadows (`gobo` shadows).
- **Mandatory Rule**: Keep the podium top and center frame completely **empty** (`clean negative copy space`) with **zero products, zero bottles, zero text** so buyers can composite their own product or promo typography.

### E. Macro, Aerial & Vertical Social B-Roll (`macro_aerial` `16:9` | `vertical_broll` `9:16`)
Visuals that are expensive to film in real life:
- **Aerial / Drone**: Smooth forward flight through white cumulus clouds, snow-covered Nordic/Greenland mountain ridges (high demand, lower supply), misty pine forests at dawn.
- **Macro Slow-Motion**: Single water droplet rippling on calm water, velvety melted chocolate/coffee/milk waves (food commercial vibe), 3D translucent medical/biological cellular structures.
- **Vertical 9:16 Social B-Roll**: Aesthetic vertical backgrounds for Reels, TikTok, and Shorts (cozy minimalist desk with morning sunlight, raindrops sliding down a night window with warm city bokeh, gentle steam rising from a ceramic coffee cup).

---

## 3. Google Flow (Veo) 6-Part Commercial Prompt Architecture

Structure every Flow/Veo prompt in this exact 6-part order:

```text
[1. Shot Scale & Controlled Camera Motion] +
[2. Primary Subject & Material Physics] +
[3. Smooth Continuous Action] +
[4. Lighting, Editorial/Corporate Palette & Atmosphere] +
[5. Composition, Copy Space & Loop/Blend Cue] +
[6. Anti-Artifact & Commercial Guardrails]
```

### Camera Motion Whitelist vs Blacklist
- **USE (Buyer-Friendly)**: `locked-off static tripod shot`, `ultra-slow smooth forward dolly`, `gentle steady horizontal pan`, `slow smooth orbital arc`, `steady aerial drone forward glide`.
- **AVOID (Causes Morphing/Rejections)**: `whip pan`, `handheld shaky cam`, `fast cuts`, `montage`, `rapid zoom`, `chaotic camera`, `flash transitions`, `time-lapse jitter`.

### 5th-Second Thumbnail Stability Rule (CRITICAL)
Adobe Stock **automatically extracts the frame at `t = 5.0s`** as the search preview thumbnail:
- Keep camera motion smooth, continuous, and predictable across the full clip (`t = 0s` to `t = 8s`).
- Avoid delayed reveals where the subject only appears at `t = 7s`, and avoid explosions/transitions right at `t = 5s` that turn the thumbnail into motion blur.

### Google Flow Export & Post-Processing Workflow
1. **Aspect Ratio**: `16:9` for Horizontal (`motion_bg`, `vfx_overlay`, `podium_video`, `macro_aerial`, `seasonal_video`) or `9:16` for Vertical (`vertical_broll`).
2. **Duration**: Generate `8s` base clips in Flow (guarantees comfortable margin above Adobe Stock's **5.0s minimum** even if 1–2s of tail morphing must be trimmed).
3. **Resolution**: Never upload raw `720p` clips. Use Flow's built-in upscale to **`1080p` (`1920x1080` / `1080x1920`)** or **`4K` (`3840x2160` / `2160x3840`)** before downloading.
4. **Banned Prompt Spam**: Never include `8k`, `4k`, `hd`, `photorealistic`, `hyperrealistic`, `unreal engine`, `octane render`, `masterpiece`, `award winning`, `trending`.

---

## 4. Mandatory Adobe Stock Video Technical Checklist

| Check | Adobe Stock Requirement | Automated Pipeline Enforcement |
|---|---|---|
| **Duration** | **5.0 – 60.0 seconds** (8–15s ideal) | `VideoProcessor.validate_raw_video` rejects `< 5.0s` or `> 60.0s` |
| **Audio Track** | **Zero audio streams** (completely silent) | FFmpeg `-map 0:v:0 -an` strips native Veo audio completely |
| **Resolution** | Exact `1920x1080`, `2048x1080`, `3840x2160`, `4096x2160`, `4096x2304`, `1080x1920`, `2160x3840`, `2160x4096`, or `2304x4096` | Rejects `720p` or non-standard aspect dimensions |
| **Frame Rate (FPS)** | Strictly `24` (`23.976`), `25`, `30` (`29.97`), `50`, or `60` (`59.94`) — **NO 48 fps** | Conforms non-standard FPS (e.g., 48 -> 30 fps) or rejects |
| **Codec & Color** | Apple ProRes 422 HQ (`.mov`, `yuv422p10le`, Rec. 709 `bt709`, `+faststart`) or H.264 MP4 (`20 Mbps` HD / `45 Mbps` 4K, `yuv420p`) | `prores_hq` (default) or `h264_adobe` CBR bitrate floor prevents low-size / macroblocking rejections |
| **File Size & Name** | `<= 3.9 GB` and `<= 30` chars filename (ASCII snake_case `.mov`/`.mp4`) | Sanitized & auto-named from Step 1 prompt pack |
| **5th-Second Frame** | Sharp, artifact-free visual at `t = 5.0s` | Extracted, scored (`blur_effect`, `noise_sigma`), audited by Vision QC & `qa_video_contact_sheet.jpg` |
| **Portal Disclosure** | Mandatory **"Created using generative AI tools"** checkbox | Printed in submission checklist + tracked in `adobe_stock_metadata.csv` |

---

## 5. 3-Tier Video SEO Metadata Formula

- **Filename**: ASCII `snake_case`, `<= 30` chars including `.mov`/`.mp4` (e.g., `navy_silk_wave_loop_01.mov`).
- **Title**: `<= 70` chars, plain English phrase, **zero commas**, zero AI buzzwords/brands:
  `[Camera/Motion] + [Exact Visual Subject & Color/Material] + [Action/Mood] + [Use/Background]`
  - Example: `Slow flowing navy blue silk waves abstract corporate motion background`
  - Example: `Golden sparks rising on solid black background slow motion vfx overlay`
- **Keywords (35–45, ranked by Adobe search weight)**:
  - **#1–#10 (Highest Weight)**: Exact subject, motion verb, format (`motion background`, `overlay`, `slow motion`, `aerial`, `podium`).
  - **#11–#25 (Visual Specifics)**: Colors, materials, lighting, camera movement, orientation (`vertical`, `copy space`, `black background`).
  - **#26–#45 (Buyer Intent)**: Use cases & industries (`presentation`, `corporate`, `premiere`, `screen blend`, `reels`, `e-commerce`, `ramadan`, `lunar new year`).
  - **Forbidden**: `4k`, `8k`, `hd`, `ai generated`, `generative ai`, `veo`, `google flow`, `photorealistic`, `high quality`.

---

## 6. CLI & 1-Click Quick Reference

```bash
# 1-Click Step 1 (double-click Step1_Research_Prompts.command or run):
./run.sh --research-all                                        # 2 Global Events/day x (3 Scene + 3 Isolated + 3 Video) in 1 file
./run.sh --research-all --niche "Lunar Chinese New Year 2027"  # 1 focused Event x (3 Scene + 3 Isolated + 3 Video) in 1 file

# Or target Video-only prompts by category / niche:
./run.sh --research-video --count 10
./run.sh --research-video --video-category vfx_overlay --count 8
./run.sh --research-video --niche "ramadan lantern" --count 8

# 1-Click Step 2 (double-click Step2_Process_And_Metadata.command or run):
./run.sh                 # Processes BOTH Images and Flow Videos in one click
./run.sh --only-video    # Optional: process only videos

# Step 3: SFTP Upload (or drag & drop result/*.mp4 + result/adobe_stock_metadata.csv in portal)
./run.sh --upload
```
