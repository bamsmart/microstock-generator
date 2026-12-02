# Improvement Plan & Task — Microstock Generator (Similar Content & Quality Issues)
**Termasuk update SKILL.md v3.2**

Dokumen ini berisi:
1. Analisis celah yang menyebabkan *similar content rejection* dan *quality issue*
2. Task perbaikan yang detail, prioritas, dan effort
3. Update SKILL.md (konten baru untuk anti-similar & quantitative QC pipeline)

---

## A. Analisis Celah

### A.1 Similar Content
| # | Celah | Dampak |
|---|-------|--------|
| 1 | Histori dedup hanya menggunakan prompt hash (Jaccard), tidak memeriksa kemiripan visual antar gambar yang dihasilkan dari prompt berbeda. | Gambar dengan komposisi, warna, atau objek mirip dari event berbeda tidak terdeteksi → “similar content” lintas batch. |
| 2 | Rule “Max 3 variations per konsep” hanya ditulis di SKILL, tidak di-enforce otomatis di pipeline. | User bisa memproses 10+ varian hampir identik dalam satu batch, langsung terkena flag. |
| 3 | Tidak ada penjadwalan upload bertahap (staggered). | Batch besar (20 file mirip) masuk dalam satu hari → Adobe Stock curiga spam. |

### A.2 Quality Issue
| # | Celah | Dampak |
|---|-------|--------|
| 1 | Vision QC hanya mengandalkan deskripsi verbal LLM, tanpa pengukuran kuantitatif (sharpness, halo, white noise). | Banyak gambar dengan soft focus, halo tipis, background gradien lolos QC → rejection. |
| 2 | Tidak ada deteksi otomatis halo pada isolated PNG. | *Celah pixel* dan *white fringing* tidak terdeteksi → “Quality Issue”. |
| 3 | Tidak ada pemeriksaan keseragaman background putih (`#FFFFFF`). | Background abu-abu/gradien tidak selalu diflatten → hasil kotor. |
| 4 | Tidak ada pre-upscale quality gate. | Gambar lolos QC tapi masih soft di-upscale tanpa perbaikan → artefak makin jelas. |
| 5 | Step 1 tidak melakukan validasi prompt terhadap aturan SKILL. | Prompt isolated bisa mengandung larangan (glass, shadow, dll) → kualitas turun. |

---

## B. Task Perbaikan

### Task 1: Similar Content Prevention

| ID | Task | Prioritas | Effort | Keterangan |
|----|------|-----------|--------|------------|
| T1.1 | Implementasi Global Perceptual Hash (pHash) untuk deteksi kemiripan visual antar batch | 🔴 Tinggi | 3 hari | Setiap gambar yang lolos Step 2 simpan pHash-nya di `portfolio_index.json` (global). Sebelum proses raw hitung pHash dan bandingkan dengan semua history (Hamming distance < 10 → reject ke `rejected_similar/`). |
| T1.2 | Enforce otomatis Max 3 Variations per konsep menggunakan clustering visual | 🟡 Sedang | 4 hari | Setelah dedup, lakukan feature matching (ORB + ratio test) antar file raw dalam satu batch. Jika >3 file masuk cluster sama → proses hanya 3 terbaik, sisanya skip dengan log. |
| T1.3 | Implementasi staggered upload scheduler | 🟢 Rendah | 2 hari | Tambahkan opsi di Step 2 untuk split batch menjadi sub-batch (max 5 file per hari) dan jadwalkan upload otomatis via `launchd` dengan jeda 24 jam. Gunakan `config.yaml` → `upload.staggered_max_files_per_day`. |

### Task 2: Quality Issue Prevention

| ID | Task | Prioritas | Effort | Keterangan |
|----|------|-----------|--------|------------|
| T2.1 | Tambahkan Quantitative Quality Checks di Vision QC (sebelum upscale) | 🔴 Tinggi | 4 hari | Setelah gambar di-load, jalankan: (a) Laplacian variance (threshold 100 untuk 4MP), (b) White background uniformity (std dev < 10), (c) Halo detection menggunakan morphological dilation di luar alpha mask (intensitas rata-rata > 0.1 → reject). Jika gagal → reject ke `rejected_ai_qa/` tanpa upscale. |
| T2.2 | Automatic White Matte Correction untuk Isolated | 🟡 Sedang | 1 hari | Sebelum PyMatting, flatten semua pixel dengan nilai >250 di semua channel menjadi `#FFFFFF`. Hilangkan gradien halus. |
| T2.3 | Pre-upscale Sharpening untuk gambar lolos QC tapi masih soft | 🟢 Rendah | 0.5 hari | Jika Laplacian variance < 300, terapkan Unsharp Mask (radius=1, amount=0.5) sebelum Upscayl. |
| T2.4 | Prompt Validation di Step 1 | 🟡 Sedang | 2 hari | Setelah `--research-all`, parse setiap prompt isolated: deteksi kata terlarang (glass, fur, shadow, dll). Jika terdeteksi → tampilkan peringatan dan minta revisi. Simpan log. |

### Task 3: Update SKILL.md

| ID | Task | Prioritas | Effort | Keterangan |
|----|------|-----------|--------|------------|
| T3.1 | Tambahkan aturan anti-similar content baru (global pHash, min 7 hari antar tema, dll) | 🔴 Tinggi | 2 jam | Lihat konten SKILL.md di bawah. |
| T3.2 | Buat seksi “Automated QC Pipeline Rules” di SKILL | 🟡 Sedang | 1 jam | Daftar quantitative checks + threshold. |
| T3.3 | Integrasikan contoh konfigurasi di SKILL | 🟢 Rendah | 0.5 jam | Tambahkan snippet config.yaml untuk thresholds. |

---

## C. Update SKILL.md (Konten Tambahan untuk v3.2)

Berikut adalah bagian-bagian baru yang harus ditambahkan ke file SKILL.md yang sudah ada. Ganti atau sisipkan sesuai petunjuk.

### C.1 Perbaikan Bagian 3 (Anti-Similar Content Rules)

**Tambahkan setelah poin 3.5 yang lama (atau jadikan sub-bagian baru):**

#### 3.x Aturan Anti-Similar Otomatis (Pipeline)

Seluruh aturan di bawah ini **dijalankan secara otomatis oleh pipeline** (Step 2). Jangan mengubahnya tanpa memodifikasi kode.

1. **Global Perceptual Hash Enforcement**  
   Setiap gambar yang selesai diproses menyimpan pHash (64-bit) di `portfolio_index.json` (global). Sebelum memproses gambar baru, pipeline menghitung pHash raw image dan membandingkan dengan semua history. Jika **Hamming distance < 10** → gambar dianggap duplikat visual → langsung reject ke `rejected_similar/` tanpa diproses lebih lanjut. Tidak ada pengecualian untuk konsep ulang dalam jarak 120 hari.

2. **Max 3 Variations dengan Clustering Visual**  
   Setelah dedup, pipeline menjalankan *feature matching* (ORB + ratio test) antar semua raw file dalam satu batch. Setiap cluster hanya boleh menghasilkan **maksimal 3 file final**. Jika lebih, hanya 3 terbaik (berdasarkan skor QC) yang diproses, sisanya di-skip dengan log.

3. **Staggered Auto-Upload (jika diaktifkan)**  
   Batch akan dipecah menjadi sub-batch maksimal 5 file per hari. Upload dijadwalkan dengan jeda minimal 24 jam antar sub-batch. Lihat `config.yaml` → `upload.staggered_max_files_per_day`.

4. **Diversifikasi Batch**  
   Setiap batch minimal mengandung **4 konsep berbeda** (berdasarkan objek utama dan komposisi). Jika pipeline mendeteksi semua file berasal dari 1 atau 2 konsep, batch ditolak dan user diminta menambah konsep (opsi: merge dengan batch lain).

### C.2 Seksi Baru: “Automated Quantitative QC Pipeline Rules”

Tambahkan seksi ini setelah bagian technical specs (sebelum portal submission checklist).

#### 4.0 Automated Quantitative QC Pipeline Rules (v3.2)

Sebelum upscale dan post-processing, pipeline menjalankan pengukuran berikut pada setiap raw image untuk memastikan kualitas minimal.

| Check | Metode | Threshold untuk Lolos (4 MP) | Tindakan jika Gagal |
|-------|--------|------------------------------|---------------------|
| **Sharpness** | Laplacian variance (grayscale) | ≥ 100.0 (semakin tinggi > 200 direkomendasikan) | Reject ke `rejected_ai_qa/` dengan label `blurry` |
| **White Background Uniformity** (isolated only) | Mean & std dev pixel di area putih (alpha=1 & nilai > 250) | std dev rata-rata < 10 (0-255) | Reject `dirty_background` |
| **Halo Detection** (isolated only) | Dapatkan contour alpha mask, ukur rata-rata intensitas pixel pada area 3px di luar contour (RGB) | rata-rata < 0.15 (skala 0-1) | Reject `halo_detected` |
| **Noise in White** (isolated only) | Variance pixel putih murni (nilai > 250) | variance < 5.0 | Reject `noisy_white` |
| **Color Profile** (all) | Periksa embedded ICC profile (prodid 0x0001 = sRGB) | Harus sRGB atau tidak ada | Warning (tetap diproses, tercatat di log) |

> Pipeline akan **selalu menolak** jika salah satu check kritis gagal (sharpness, halo, white uniformity). Gagal pada check non-kritis hanya memicu warning di log.

Integrasi dengan AI Vision (jika diaktifkan): hasil checks kuantitatif akan ditambahkan sebagai konteks ke prompt LLM, misalnya:  
`“Sharpness score: 80 (below threshold), background std: 8.2 (pass). Assess: …”` → LLM dapat memutuskan reject jika multiple warning.

### C.3 Perbaikan Bagian 2 (Why Isolated AI Assets Get Rejected)

**Tambahkan kalimat penutup setelah poin 5 yang lama:**

> ... (poin 5 yang lama)  
> **Catatan v3.2**: Sejak pipeline dilengkapi automated halo dan white uniformity checks (lihat seksi 4.0), banyak gambar yang sebelumnya lolos manual kini langsung ditolak oleh sistem. Jika gambar yang sudah diproses tetap memiliki halo tipis, segera laporkan ke developer untuk pengetatan threshold.

---

## D. Urutan Eksekusi yang Direkomendasikan

| Minggu | Task |
|--------|------|
| 1 | T2.1 (Quantitative QC) + T1.1 (Global pHash) → **paling kritis** |
| 2 | T2.2 (White correction) + T1.2 (Clustering) + T3.1 (Update SKILL) |
| 3 | T2.4 (Prompt validation) + T3.2 (QC rules section) |
| 4 | T1.3 (Staggered upload) + T2.3 (Sharpening) + T3.3 |

Setelah semua task selesai, lakukan benchmark dengan mengirim 5 batch (masing-masing 10 file) ke Adobe Stock dan catat rejection rate.

---

*File ini adalah satu-satunya dokumen referensi untuk implementasi improvement. Pastikan untuk mengintegrasikan perubahan kode dengan dokumentasi SKILL yang sudah diperbarui.*
