# Cara Menjalankan — Pemodelan Skripsi

Platform Web Peramalan Harga Cryptocurrency untuk Trader Pemula
Menggunakan Multi-Model Ensemble dan Penilaian Risiko Portofolio

Nanda Gustisyah Putra Pratama — 23051214128

---

## Tempat menjalankan: Google Colab

Semua notebook dijalankan di Google Colab, dan semua berkas tersimpan di Google Drive
folder `MyDrive/SkripsiCollab/`. Ini sesuai dengan subbab 3.2.1 dan 3.5.8 naskah setelah
revisi 28 Oktober.

Susunan folder di Drive setelah semua notebook jalan:

```
SkripsiCollab/
├── data/
│   ├── mentah/       ← notebook 01 (OHLCV + Fear and Greed)
│   ├── olahan/       ← notebook 02, 03, 04 (fitur, pembagian data, ramalan)
│   └── kuesioner/    ← Anda unggah sendiri: sus.csv dari Google Forms
├── model/            ← notebook 03 (LSTM, GRU, XGBoost, scaler)
├── hasil/            ← semua tabel Bab IV + rekap_bab4.xlsx
└── grafik/           ← Gambar 4.1 sampai 4.11 (PNG 300 dpi)
```

---

## Urutan notebook

| No | Notebook | Isi | Lama | GPU |
|---|---|---|---|---|
| 01 | `01_ambil_data.ipynb` | Unduh OHLCV Binance dan Fear and Greed Index | 1–3 menit | tidak |
| 02 | `02_praproses_dan_fitur.ipynb` | 17 fitur, penskalaan, pembagian 70/15/15 | < 1 menit | tidak |
| 03 | `03_pelatihan_model.ipynb` | LSTM, GRU, XGBoost, ARIMA(1,0,1), naive | 10–20 menit | **ya** |
| 04 | `04_ensemble_dan_evaluasi.ipynb` | bobot ensemble, metrik, uji DM/Clark-West, uji binomial, Gambar 4.1–4.4 | < 1 menit | tidak |
| 05 | `05_risiko_dan_validasi.ipynb` | GARCH(1,1), HS, FHS, FHS + drift, uji Kupiec, MDD, Gambar 4.5–4.9 | 1–3 menit | tidak |
| 06 | `06_analisis_sus.ipynb` | skor SUS, Cronbach Alpha, validitas butir, Gambar 4.10–4.11 | < 1 menit | tidak |
| 07 | `07_rekap_bab4.ipynb` | satukan semua tabel ke Excel + draf kalimat temuan | < 1 menit | tidak |
| — | `SKRIPSI_LENGKAP.ipynb` | notebook 01–05 dan 07 dalam satu berkas | 15–25 menit | **ya** |

Setiap notebook membaca keluaran notebook sebelumnya, jadi **urutannya tidak boleh
diloncat**. Pengecualian: notebook 06 baru dijalankan setelah kuesioner terkumpul, dan
notebook 07 boleh dijalankan sebelum maupun sesudah notebook 06.

**Notebook 04 versi baru wajib dijalankan ulang**, karena uji akurasi arahnya sekarang
memakai uji binomial eksak (batas 55,47% untuk 274 hari), sesuai teks naskah yang baru.
Notebook 01–03 tidak perlu diulang.

---

## Langkah menjalankan satu notebook

1. Buka [colab.research.google.com](https://colab.research.google.com) → **File → Upload notebook** → pilih notebooknya.
2. Untuk notebook 03 (dan SKRIPSI_LENGKAP): **Runtime → Change runtime type → T4 GPU**.
3. Jalankan **Runtime → Restart and run all**.
4. Saat diminta, izinkan Colab mengakses Google Drive.
5. Tunggu sampai sel terakhir mencetak `SELESAI`.
6. Setelah selesai, **Runtime → Disconnect and delete runtime** supaya kuota GPU tidak habis.
   Berkasnya tetap aman di Drive.

Kalau muncul tulisan *too many sessions*, tutup dulu notebook lain yang masih tersambung
lewat **Runtime → Manage sessions → Terminate**.

---

## Notebook 06: menyiapkan data kuesioner

1. Google Forms → tab **Jawaban** → ikon Spreadsheet → buka di Google Sheets.
2. Google Sheets → **File → Download → Comma-separated values (.csv)**.
3. Ganti nama berkasnya menjadi `sus.csv`.
4. Unggah ke `SkripsiCollab/data/kuesioner/`.
5. Jalankan notebook 06, lalu jalankan ulang notebook 07.

Kalau `sus.csv` belum ada, notebook 06 berhenti dan membuat `templat_sus.csv` kosong
sebagai contoh bentuk kolomnya. Notebook ini **tidak pernah membuat data contoh**.

---

## Untuk naskah

**Versi pustaka (subbab 3.5.8).** Sel awal notebook 05 mencetak versi semua pustaka
dan menyimpannya ke `hasil/versi_pustaka.txt`. Salin angkanya ke naskah.

**Nomor subbab.** Notebook 04–07 memakai nomor subbab naskah **setelah** subbab baru
3.11.1 Praproses Data dan Konfigurasi Model disisipkan:

| Subbab | Isi | Notebook |
|---|---|---|
| 3.6 | sumber data, hari pemanasan dan hari ekor | 01, 02 |
| 3.11.1 | praproses, 17 fitur, konfigurasi model | 02, 03 |
| 3.11.2 | MAPE, RMSE, MAE, akurasi arah, uji binomial | 04 |
| 3.11.3 | uji Diebold-Mariano dan Clark-West | 04 |
| 3.11.4 | bobot ensemble | 04 |
| 3.11.5 | GARCH, FHS, drift, VaR, CVaR, MDD | 05 |
| 3.11.6 | portofolio acuan | 05 |
| 3.11.7 | uji Kupiec | 05 |
| 3.11.8 | skor SUS | 06 |
| 3.10.2 | Cronbach Alpha | 06 |

**Gambar Bab IV** ada di folder `grafik/`. Usulan judulnya ada di sheet *Daftar Gambar*
pada `hasil/rekap_bab4.xlsx`.

---

## Saat sidang

Hasil dan gambar tidak perlu dibuat ulang. Buka notebook yang sudah pernah dijalankan
(keluarannya tersimpan di dalam notebook), atau buka folder `hasil/` dan `grafik/` di Drive.
Kalau penguji meminta proses dijalankan ulang, pakai `SKRIPSI_LENGKAP.ipynb`. Hasilnya sama
atau sangat dekat, karena benih acak dikunci di 42.

**Buat cadangan** folder `SkripsiCollab` ke flashdisk atau akun lain setelah semua notebook
selesai.
