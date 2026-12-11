# Daftar Periksa Sebelum Responden Pertama

Centang hanya yang sudah benar-benar dibuktikan.

## Data dan batch
- [ ] Batch berhasil minimal satu kali dengan data Binance asli di VPS (prasyarat KF-09: sebelum itu kalkulator menjawab 503, bukan galat validasi)
- [ ] `periksa_kesamaan.py` lolos pada data asli
- [ ] `KURS_USDT_IDR_CADANGAN` sudah diisi di `.env` VPS
- [ ] Baris terakhir `kurs_harian` bersumber Indodax, bukan cadangan
- [ ] Selama masa uji SUS, sistem memakai model penelitian

## Frontend
- [ ] Ketujuh rute frontend terbuka dengan `SAMPLE_MODE = false`, dan pita "DATA CONTOH" sudah tidak muncul
- [ ] `ConsentGate` (KF-01) tidak bisa dilewati dengan membuka URL halaman langsung
- [ ] Pernyataan penyangkalan terlihat di semua halaman pengguna
- [ ] Halaman terbaca di layar ponsel selebar 360 px

## Server
- [ ] Waktu tanggap seluruh endpoint GET di bawah 100 ms, diukur di server (cantumkan angkanya)
- [ ] Tidak ada *access log* yang tertulis setelah halaman dibuka
- [ ] `/docs`, `/redoc`, dan `/openapi.json` tertutup (`PRODUKSI=1`)
- [ ] `sudo nginx -t` lolos, dan `POST /api/risiko/portofolio` dibatasi sekitar 10 permintaan per detik (jawaban 429 berbentuk `{galat, pesan}`)
- [ ] Layanan menyala kembali setelah `sudo reboot`

## Catatan
- `/admin` dan `/super-admin` belum berfungsi sampai Tahap B selesai, karena login masih berada di Next.js sedangkan Nginx meneruskan `/api/` ke FastAPI. Halaman ini bukan objek uji SUS.
- Uji *black box* KF-17 dijalankan sesudah SUS, lalu `python -m skripsi_server.pakai_model_penelitian` dijalankan untuk mengembalikan model penelitian.
