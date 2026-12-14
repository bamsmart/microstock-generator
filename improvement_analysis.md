# Analisis Mendalam & Rekomendasi Peningkatan — Microstock Generator

Dasar analisis: kode di `main` (`5516530`) dan log run terakhir ([run_process_2026-12-06_154935.txt](file:///Users/bambangtryono/PycharmProjects/microstock_generator/logs/run_process_2026-12-06_154935.txt)).

## Ringkasan

| Pilar | Kondisi sekarang | Kelemahan utama |
|---|---|---|
| 1. Highest demand | Kalender event H-45..H-150, niche ladder, market signals, anti-repeat | Skor demand ditulis manual dan tidak pernah belajar. Rotasi harian mengabaikan skor itu. Tidak ada data penjualan. |
| 2. Bebas quality issue & similar content | Paling kuat: quant QC, OCR, watermark, Vision QC 100% zoom, pHash + ORB | Audit semantik (OpenCLIP) tidak terpasang. Sumber 1 MP masih lolos. Crop kecil di-rescale naik. Model Vision QC versi *lite*. |
| 3. Metadata & SEO yang menjual | Formula judul, urutan keyword, audit IP, Photos vs Illustrations | **Judul terpotong di tengah kata.** Keyword diisi sampai 25 dengan kata generik. Judul dan keyword top-10 tidak dicek keselarasannya. Tidak belajar dari keyword aset yang laku. |

Kesimpulan: sisi **"tidak ditolak"** sudah matang. Yang paling kurang adalah sisi **"laku"**. Sistem belum tahu aset mana yang benar-benar terjual, jadi riset dan SEO masih berdasarkan tebakan, bukan data.

---

## A. Bug & celah yang sudah terverifikasi

> [!WARNING]
> Keempat poin ini terbukti dari kode atau log, bukan dugaan.

1. **Judul terpotong di tengah kata (langsung merugikan SEO dan kesan kualitas).**
   - Bukti di log: `"...on dark backgroun"` dan `"...lines on dark ba"`.
   - Penyebab: [compliance.py](file:///Users/bambangtryono/PycharmProjects/microstock_generator/src/pipeline/compliance.py#L106-L107) memotong `cleaned[:max_chars]` tanpa memperhatikan batas kata. `audit_metadata()` sebenarnya sudah memotong di batas kata, tapi ia menerima judul yang sudah dipotong jadi 70 karakter, jadi tidak memotong ulang.
   - Perbaikan: potong di spasi terakhir, buang kata sambung di ujung (`on`, `and`, `with`), dan minta LLM menulis judul ≤ 65 karakter.

2. **Rotasi event harian mengabaikan `demand_score`.**
   - Di [global_events.py](file:///Users/bambangtryono/PycharmProjects/microstock_generator/src/pipeline/global_events.py#L1681-L1688), pool memang diurutkan berdasarkan demand, tapi lalu digeser sebanyak `toordinal() % len`. Akibatnya event Tier 1 (98) dan Tier 2 (82) punya peluang terpilih yang sama.
   - Dengan hanya 2 event per hari, slot produksi yang mahal juga dipakai untuk event berdemand rendah.

3. **Audit semantik OpenCLIP tidak aktif.**
   - Log: `Semantic Audit : SKIPPED/OFFLINE`, dan `import open_clip` gagal (modul tidak terpasang).
   - Akibatnya, deteksi "konsep sama dengan sudut berbeda" (penyebab utama refusal *Similar content*) hanya mengandalkan pHash dan ORB, yang menangkap duplikat visual, bukan duplikat konsep.

4. **Sumber resolusi rendah hanya diberi warning.**
   - Log run pertama: `Source only 1.0 MP ... Upscaled 4.0x linear` tetap berstatus READY.
   - Log run kedua: tight-crop 1.39 MP di-rescale naik ke 4.2 MP (`wooden_capsule_wood.png`, halo 0.183). Ini pola klasik penyebab refusal *Quality issues* di Adobe.

---

## B. Pilar 1 — Menghasilkan aset dengan demand global tertinggi

### B1. Loop data penjualan (dampak paling besar) ⭐
- **Masalah:** [outcomes.py](file:///Users/bambangtryono/PycharmProjects/microstock_generator/src/pipeline/outcomes.py) hanya mencatat accepted/refused. Lolos review tidak sama dengan laku. Saat ini sistem belajar "apa yang lolos", bukan "apa yang menghasilkan uang".
- **Usulan:** tambah `--import-sales` yang membaca salinan atau export halaman Earnings/Insights di Contributor portal (nama file, jumlah download, pendapatan). Data itu dihubungkan ke batch/event, gaya, tipe aset, kategori, dan keyword top-10 yang tercatat di `.review_outcomes.json` dan `.portfolio_index.json`.
- **Yang dihasilkan:**
  - *Revenue per asset* (RPA) per event, niche, tipe aset, dan gaya.
  - Daftar keyword yang sering muncul di aset laku vs aset yang tidak pernah terjual.
  - Masukan otomatis ke Step 1 berupa satu baris di prompt riset, mirip `feedback_prompt_line()` yang sudah ada.

### B2. Skor demand yang belajar sendiri
- Ganti `demand_score` statis dengan skor gabungan:
  `skor = 0.4 × skor_katalog + 0.3 × RPA_aktual (B1) + 0.2 × opportunity market signal + 0.1 × acceptance rate`.
- Pilih event dengan **sampling berbobot** (tetap ada variasi, tapi Tier 1 lebih sering), menggantikan pergeseran ordinal.
- Alokasi prompt juga berbobot: event dengan skor tertinggi dapat 3 prompt per tipe, event terendah 1 prompt, total tetap sekitar 16 per hari.
- Cooldown adaptif: event Tier 1 boleh kembali setelah sekitar 21 hari **dengan sudut baru** (niche drilling), event lemah setelah 60 hari.

### B3. Sinyal kompetisi dari Adobe sendiri (manual, aman ToS)
- Pixabay/Pexels adalah audiens foto gratis, jadi hanya proxy lemah untuk pembeli Adobe.
- Sinyal terbaik adalah **jumlah hasil pencarian di Adobe Stock** (supply) untuk keyword niche. Saya **tidak menyarankan scraping** halaman Adobe karena berisiko melanggar ToS.
- **Usulan:** `--import-adobe-counts` untuk file yang ditempel manual (`keyword, jumlah_hasil, jumlah_hasil_genAI`). Rasio demand/supply dipakai sebagai faktor kompetisi di B2. Cukup 10–20 keyword per minggu.

### B4. Komposisi portofolio yang disengaja
- Tetapkan target mix mingguan, misalnya 50% evergreen niche, 35% seasonal (H-60..H-120), dan 15% video. Angka ini bisa disesuaikan dengan data B1.
- Video sangat mahal (24 kredit per klip). Prioritaskan video hanya untuk niche dengan RPA video terbukti tinggi atau kategori yang paling sedikit risiko QA (VFX overlay di `#000000`, motion background tanpa teks).

---

## C. Pilar 2 — Bebas Quality Issues & Similar Content

### C1. Aktifkan audit semantik dua tingkat
- **Sebelum generate (hemat kredit):** embedding teks prompt (OpenCLIP text encoder, gratis dan lokal) dibandingkan dengan riwayat 120 hari. Tolak prompt dengan cosine ≥ 0.90 terhadap subjek lama, menggantikan pencocokan string `is_duplicate`.
- **Sesudah generate:** pasang `open-clip-torch` agar `semantic_audit` aktif (cosine image-to-portfolio ≥ 0.92 masuk `rejected_similar/`).
- Batasi per konsep semantik, bukan per cluster visual: maksimal 3 aset per konsep per 30 hari, sesuai aturan Adobe soal iterasi mirip.

### C2. Gerbang resolusi sumber yang tegas
- `min_source_mp: 2.0` jadi **hard reject** untuk foto/scene (pesan: "download 2K/4K ulang"). Ilustrasi dan overlay dikecualikan.
- Larang rescale naik setelah tight-crop. Jika crop < 4 MP, pakai margin lebih besar atau kanvas penuh, atau tandai `needs_higher_res`. Ini sekaligus mengatasi halo 0.18–0.19 di log.

### C3. Model Vision QC yang lebih kuat untuk gerbang lolos/tolak
- Saat ini QC dan SEO memakai satu panggilan `gemini-3.5-flash-lite`. Usulan pemisahan:
  - **QC pass/fail:** model non-lite (Flash), dan hanya untuk aset yang lolos quant QC (jumlahnya sedikit, jadi kuota cukup).
  - **SEO:** tetap lite, atau digabung jika kuota terbatas.
- Tambah dua cek di prompt QC: *exposure/clipping* (log mencatat crushed shadows 92.8% hanya sebagai warning) dan *aesthetic commercial appeal* (alasan refusal "low commercial appeal").

### C4. Penjadwalan upload anti-similar
- Staggered upload sudah ada. Tambahkan aturan **tidak ada 2 aset dari konsep semantik yang sama di hari yang sama**, dan maksimal 2 aset per event per hari, supaya reviewer tidak melihat rangkaian mirip sekaligus.

---

## D. Pilar 3 — Metadata & SEO yang menjual

### D1. Perbaiki pemotongan judul (bug A1) dan tulis ulang aturan judul
- Ikuti cara kerja pencarian Adobe: judul dan keyword sama-sama diindeks, dan **frasa di judul memperkuat relevansi**.
- Formula: `[Subjek utama spesifik] + [detail pembeda] + [konteks/penggunaan]`, ≤ 65 karakter, frasa paling penting di awal.
- Hindari kata yang tidak menambah nilai pencarian (`beautiful`, `isolated` di akhir setiap judul PNG, karena semua kompetitor memakainya).

### D2. Keselarasan judul dan keyword
- Cek otomatis: minimal 3 kata inti judul ada di keyword slot 1–5, dan keyword slot 1 = subjek utama.
- Jika tidak selaras, urutkan ulang keyword (jangan diganti).

### D3. Kualitas di atas kuantitas keyword
- Saat ini, jika keyword < 25, sistem menambahkan keyword dari `LocalMetadataEngine` yang bisa generik dan tidak relevan. Adobe menganggap keyword tidak relevan sebagai spam dan itu menurunkan ranking.
- Usulan: target 25–35 keyword yang semuanya relevan. Tambahan hanya boleh dari sinonim subjek, material, warna, atau konsep yang benar-benar terlihat, bukan kata tema umum.
- Struktur yang disarankan:
  1. Slot 1–10: subjek literal, material, konteks event/tahun (`chinese new year 2027`, `year of the goat`), dan tipe (`transparent background` untuk PNG).
  2. Slot 11–25: warna, gaya, komposisi (`copy space`, `top view`), mood.
  3. Slot 26–35: **konsep buyer intent** (`growth`, `wellness`, `sustainability`, `celebration`) dan use case (`banner`, `packaging`, `social media`).

### D4. Belajar keyword dari penjualan (lanjutan B1)
- Bangun `keyword_performance.json`: keyword → jumlah aset, aset terjual, RPA.
- Keyword dengan performa tinggi dinaikkan ke top-10 jika relevan. Keyword yang di banyak aset tidak pernah menjual diturunkan prioritasnya.

### D5. Kategori dan tipe konten yang akurat
- Validasi silang kategori dari LLM dengan `infer_category()` lokal. Jika berbeda, gunakan aturan prioritas: event/kultur → Culture & Religion, ikon/overlay → Graphic Resources.
- Kategori yang salah membuat aset muncul di filter yang tidak dicari pembeli.

---

## E. Roadmap prioritas

| # | Item | Pilar | Dampak | Effort |
|---|---|---|---|---|
| 1 | Fix pemotongan judul di batas kata (A1/D1) | 3 | Tinggi | Kecil |
| 2 | Hard gate sumber < 2 MP + larang rescale naik setelah crop (C2) | 2 | Tinggi | Kecil |
| 3 | Keselarasan judul–keyword + hentikan padding keyword generik (D2, D3) | 3 | Tinggi | Kecil |
| 4 | Sampling event berbobot demand + alokasi prompt berbobot (A2/B2 tahap awal) | 1 | Sedang–Tinggi | Kecil |
| 5 | `--import-sales` + laporan RPA + feedback ke Step 1 (B1) | 1, 3 | **Sangat tinggi** | Sedang |
| 6 | Pasang OpenCLIP + dedup semantik prompt pra-generate (C1) | 2 | Tinggi | Sedang (dependensi torch) |
| 7 | Pisahkan model QC (non-lite) dari SEO + cek exposure/appeal (C3) | 2 | Sedang | Kecil |
| 8 | `--import-adobe-counts` untuk rasio demand/supply (B3) | 1 | Sedang | Kecil |
| 9 | `keyword_performance.json` dari data penjualan (D4) | 3 | Tinggi (butuh data B1) | Sedang |
| 10 | Aturan upload: 1 konsep per hari, maks 2 per event per hari (C4) | 2 | Sedang | Kecil |

> [!TIP]
> Item 1–4 bisa selesai dalam satu sesi dan langsung terasa di batch berikutnya. Item 5 adalah fondasi agar sistem benar-benar belajar "apa yang laku". Item ini butuh data penjualan dari portal Adobe, jadi semakin cepat mulai mencatat, semakin cepat hasilnya.

## Keputusan yang dibutuhkan

1. Kerjakan **paket cepat (item 1–4)** dulu, atau langsung termasuk item 5 (import data penjualan)?
2. Untuk item 6, OpenCLIP butuh `torch` (sekitar 1–2 GB disk). Boleh dipasang di `.venv`?
3. Untuk item 5, format apa yang bisa kamu ambil dari Contributor portal: export CSV, atau salin-tempel tabel dari halaman Insights/Earnings?
