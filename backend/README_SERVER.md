# Server Batch Harian dan API

Bagian sistem yang berjalan di VPS (subbab 3.5.7): proses batch harian, basis data, dan
layanan API yang dibaca antarmuka Next.js.

Model **tidak** dilatih di sini. Model dilatih di Colab (notebook 03), lalu berkasnya
disalin ke server. Ini sesuai Batasan Masalah: model dilatih secara luring, tanpa pelatihan
ulang otomatis.

---

## Isi paket

| Berkas | Isi |
|---|---|
| `skripsi_server/pengaturan.py` | semua setelan. Nilai metodologis dikunci di sini |
| `skripsi_server/ambil_data.py` | ambil OHLCV Binance dan Fear and Greed Index (candle yang sudah ditutup saja) |
| `skripsi_server/fitur.py` | 17 fitur, rumusnya sama persis dengan notebook 02 dan 03 |
| `skripsi_server/model_dasar.py` | muat LSTM, GRU, XGBoost, scaler; hitung bobot ensemble |
| `skripsi_server/risiko.py` | GARCH(1,1), HS, FHS, FHS + drift, MDD |
| `skripsi_server/batch_harian.py` | proses batch harian |
| `skripsi_server/api.py` | API FastAPI untuk antarmuka |
| `skripsi_server/periksa_kesamaan.py` | bukti bahwa hasil sistem sama dengan hasil penelitian |
| `deploy/` | berkas systemd (batch dan API) dan Nginx |

---

## Cara kerja batch

Setiap hari pukul 00:05 UTC (07:05 WIB), batch menjalankan urutan berikut:

1. Ambil OHLCV harian dari 3 September 2020 sampai **kemarin**. Candle hari ini belum ditutup, jadi tidak dipakai.
2. Hitung 17 fitur dengan rumus yang sama seperti di Colab.
3. LSTM, GRU, dan XGBoost meramal persen perubahan harga untuk 90 hari terakhir plus 31 hari untuk jendela bobot.
4. Hitung bobot kebalikan MAPE dengan jendela t−30 sampai t−1, lalu bentuk ramalan ensemble.
5. Estimasi GARCH(1,1) di setiap titik estimasi (akhir data latih, lalu tiap 30 hari). Setelah itu hitung VaR dan CVaR 95% tiga varian untuk portofolio acuan sepertiga tiap pair, ditambah MDD.
6. Ambil kurs USDT/IDR satu kali dari Indodax untuk tampilan rupiah. Kalau gagal, pakai kurs tersimpan terakhir, lalu `KURS_USDT_IDR_CADANGAN`. Kegagalan kurs tidak menggagalkan batch.
7. Simpan semuanya ke basis data dalam satu transaksi, lalu catat hasilnya (berhasil atau gagal) di tabel `log_batch`.

Semuanya dihitung ulang dari data lengkap setiap hari. Karena model dan rumusnya tetap,
hasil untuk hari-hari lama selalu sama.

**Kalau batch gagal** (misalnya Binance tidak merespons, atau galat di tengah penyimpanan), isi basis data tidak diubah.
Dasbor tetap menampilkan hasil terakhir beserta waktu pembaruannya (kebutuhan non-fungsional
3.5.6). Kegagalan tercatat di `log_batch` dan tampil di halaman administrator (KF-16).

**Yang dikunci dan yang boleh diubah.** Tingkat kepercayaan, jendela bobot, jendela risiko,
dan jadwal estimasi ulang GARCH dikunci di `pengaturan.py`. Batch hanya membaca dua nilai
dari tabel `konfigurasi`, yaitu `nilai_portofolio` dan `waktu_batch`, sesuai keputusan
subbab 3.5.3. Daftar pair dibaca dari tabel `pair_dipantau` (kolom `pair`, `aktif`). Pair
yang belum punya berkas model otomatis dilewati.

---

## Pasang di VPS Ubuntu 22.04

Susunannya: systemd menjalankan API, antarmuka web, dan batch; Nginx dan Certbot melayani HTTPS;
PostgreSQL menyimpan hasil batch. Tidak memakai Docker. VPS harus **di luar wilayah Amerika
Serikat**, misalnya Singapura atau Indonesia, karena Binance menolak wilayah tertentu dengan
HTTP 451. Sediakan RAM minimal 2 GB. Kalau pelatihan ulang KF-17 dijalankan di VPS yang sama,
sediakan 4 GB atau tambahkan *swap*.

Jalankan dari komputer Anda untuk menyalin berkas, lalu sisanya di VPS.

### 1. Pengguna, folder, dan firewall

```bash
sudo adduser --system --group --home /opt/skripsi skripsi
sudo mkdir -p /opt/skripsi/server /opt/skripsi/web /opt/skripsi/model /opt/skripsi/hasil /opt/skripsi/data/olahan
sudo chown -R skripsi:skripsi /opt/skripsi

sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

Port 3000, 8000, dan 5432 tidak dibuka, karena ketiganya hanya mendengarkan di 127.0.0.1.

### 2. Salin berkas

Di laptop, kemas kedua folder lalu kirim ke VPS. Perintah `tar` dan `scp` tersedia di macOS, Linux, dan Windows 11. Jalankan dari folder `forecatforlyfeapp`, yang berisi `backend/` dan `forecatforlyfe-app/`.

```bash
cd ~/Downloads/SKRIPSI/SKRIPSI/forecatforlyfeapp     # sesuaikan dengan letak folder Anda
git -C backend rev-parse --short HEAD > backend/KODE_VERSI     # commit kode, dibaca periksa_kesamaan.py
tar --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache --exclude=.git -czf server.tgz -C backend .
tar --exclude=node_modules --exclude=.next --exclude=.git --exclude=.vercel --exclude=app.db -czf web.tgz -C forecatforlyfe-app .
scp server.tgz web.tgz pengguna@alamat-vps:/tmp/
```

Di VPS, buka kemasan lalu pindahkan `model/`, `hasil/`, dan `data/olahan/` ke `/opt/skripsi/`:

```bash
sudo tar -xzf /tmp/server.tgz -C /opt/skripsi/server
sudo tar -xzf /tmp/web.tgz -C /opt/skripsi/web
sudo cp -r /opt/skripsi/server/model/. /opt/skripsi/model/
sudo cp -r /opt/skripsi/server/hasil/. /opt/skripsi/hasil/
sudo cp -r /opt/skripsi/server/data/olahan/. /opt/skripsi/data/olahan/
sudo rm -rf /opt/skripsi/server/model /opt/skripsi/server/hasil /opt/skripsi/server/data
sudo chown -R skripsi:skripsi /opt/skripsi
```

### 3. Python 3.13 dan pustaka

Versinya dikunci sama dengan Colab, karena scaler disimpan dengan pickle dan hanya aman dibaca
versi scikit-learn yang sama. Python dipasang di `/opt/skripsi/python` supaya bisa dibaca pengguna
`skripsi`, bukan di folder rumah pengguna lain.

```bash
sudo apt update && sudo apt install -y python3-pip
sudo pip3 install uv

cd /opt/skripsi/server
sudo -u skripsi env UV_PYTHON_INSTALL_DIR=/opt/skripsi/python uv venv --python 3.13 /opt/skripsi/venv
sudo -u skripsi uv pip install --python /opt/skripsi/venv/bin/python \
    --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match \
    -r requirements-kunci.txt -r requirements-server.txt
```

Di laptop, caranya sama dengan `uv venv --python 3.13 .venv`, ditambah `-r requirements-uji.txt`.
Di Windows, pakai `.venv/Scripts/python.exe`.

### 4. PostgreSQL

```bash
sudo apt install -y postgresql
cd /tmp     # pengguna postgres tidak bisa membaca /opt/skripsi/server
sudo -u postgres psql -c "CREATE USER skripsi WITH PASSWORD 'GANTI_SANDI';"
sudo -u postgres psql -c "CREATE DATABASE skripsi OWNER skripsi;"
```

### 5. Setelan

```bash
sudo cp /opt/skripsi/server/.env.contoh /opt/skripsi/server/.env
sudo nano /opt/skripsi/server/.env     # isi sandi basis data dan KURS_USDT_IDR_CADANGAN
sudo chown skripsi:skripsi /opt/skripsi/server/.env
sudo chmod 600 /opt/skripsi/server/.env
```

`PRODUKSI=1` menutup `/docs`, `/redoc`, dan `/openapi.json`.

### 6. Uji batch sekali

```bash
cd /opt/skripsi/server
sudo -u skripsi bash -c 'set -a; source .env; set +a; /opt/skripsi/venv/bin/python -m skripsi_server.batch_harian'
```

Baris terakhir harus `selesai, tercatat di log_batch sebagai berhasil`.

### 7. Antarmuka web

Versi Node.js dikunci sama persis dengan laptop, yaitu versi di `.nvmrc` frontend (24.18.0).
Paket `nodejs` dari apt tidak dipakai karena versinya terlalu lama, dan checksum diperiksa supaya
berkas yang dipasang sama dengan yang dirilis.

```bash
cd /tmp
V=24.18.0
curl -fsSLO https://nodejs.org/dist/v$V/node-v$V-linux-x64.tar.xz
curl -fsSLO https://nodejs.org/dist/v$V/SHASUMS256.txt
grep " node-v$V-linux-x64.tar.xz\$" SHASUMS256.txt | sha256sum -c -
sudo tar -xJf node-v$V-linux-x64.tar.xz -C /usr/local --strip-components=1
node --version     # harus v24.18.0

cd /opt/skripsi/web
sudo -u skripsi npm ci
sudo -u skripsi env NEXT_PUBLIC_SAMPLE_MODE=false npm run build
```

`NEXT_PUBLIC_SAMPLE_MODE=false` menyalakan data asli dan penjagaan rute. Nilainya tertanam saat build,
jadi ubah nilainya berarti build ulang.

### 8. Layanan dan jadwal

```bash
sudo cp /opt/skripsi/server/deploy/skripsi-*.service /opt/skripsi/server/deploy/skripsi-batch.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now skripsi-api.service skripsi-web.service skripsi-batch.timer

systemctl list-timers | grep skripsi        # jadwal berikutnya
curl http://127.0.0.1:8000/api/kesehatan    # harus {"status":"hidup"}
journalctl -u skripsi-batch -n 50           # catatan batch terakhir
```

Ketiga unit menyala otomatis sesudah VPS dinyalakan ulang. API sengaja satu worker, alasannya
tertulis di `deploy/skripsi-api.service`.

### 9. Nginx dan HTTPS

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
sudo cp /opt/skripsi/server/deploy/nginx-skripsi.conf /etc/nginx/sites-available/skripsi
sudo nano /etc/nginx/sites-available/skripsi     # ganti domain-anda.com
sudo ln -s /etc/nginx/sites-available/skripsi /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d domain-anda.com
```

Domain harus sudah mengarah ke alamat IP VPS sebelum `certbot` dijalankan. Nginx meneruskan
`/api/` ke FastAPI dan sisanya ke Next.js, dengan log akses mati dan kalkulator dibatasi sekitar
10 permintaan per detik per IP. Lalu kerjakan `DAFTAR_PERIKSA_SUS.md`.

### Kalau Binance menolak alamat VPS (HTTP 451)

Beberapa wilayah server diblokir Binance. Pilih VPS di Singapura atau Indonesia. Kalau tetap
ditolak, isi `SUMBER_DATA=csv` dan `FOLDER_CSV`, lalu kirim CSV OHLCV terbaru ke folder itu.
Bentuk CSV-nya sama dengan keluaran notebook 01.

### Menguji dengan PostgreSQL

Uji dan pemeriksaan memakai basis data sendiri, jadi basis data sistem tidak tersentuh. Skema basis
data uji dikosongkan setiap kali uji mulai, karena itu pemiliknya harus pengguna uji. Di laptop
Windows, jalankan ini di WSL Ubuntu 22.04, yang sekaligus menjadi gladi bersih VPS.

```bash
cd /tmp
sudo -u postgres psql -c "CREATE USER skripsi_uji WITH PASSWORD 'uji';"
sudo -u postgres psql -c "CREATE DATABASE skripsi_uji OWNER skripsi_uji;"
sudo -u postgres psql -d skripsi_uji -c "ALTER SCHEMA public OWNER TO skripsi_uji;"
sudo -u postgres psql -c "CREATE DATABASE skripsi_periksa OWNER skripsi_uji;"
sudo -u postgres psql -d skripsi_periksa -c "ALTER SCHEMA public OWNER TO skripsi_uji;"

# pustaka uji dipasang terpisah supaya venv produksi tetap bersih
cd /opt/skripsi/server
sudo -u skripsi uv pip install --python /opt/skripsi/venv/bin/python --target /tmp/pustaka-uji -r requirements-uji.txt

sudo -u skripsi bash -c 'set -a; source .env; set +a
  PYTHONPATH=/tmp/pustaka-uji UJI_DATABASE_URL=postgresql+psycopg://skripsi_uji:uji@127.0.0.1:5432/skripsi_uji \
  /opt/skripsi/venv/bin/python -m pytest tests -p no:cacheprovider'
sudo -u skripsi bash -c 'set -a; source .env; set +a
  PERIKSA_DATABASE_URL=postgresql+psycopg://skripsi_uji:uji@127.0.0.1:5432/skripsi_periksa \
  /opt/skripsi/venv/bin/python -m skripsi_server.periksa_kesamaan'
```

---

## Daftar endpoint API

Dokumentasi interaktif tersedia di `http://alamat:8000/docs`. Jawaban yang memuat rupiah
menyertakan `kurs_usdt_idr` dan memakai satu kurs, yaitu kurs batch terakhir. Nilai VaR, CVaR,
dan MDD dikirim negatif (negatif berarti kerugian).

| Endpoint | Untuk | KF |
|---|---|---|
| `GET /api/kesehatan` | pemeriksaan layanan | — |
| `GET /api/pairs` | daftar pair, harga saat ini, perubahan 24 jam | 02 |
| `GET /api/prediksi/{pair}` | perkiraan besok, arah, selisih, MAPE 30 hari, rentang harga | 03, 04 |
| `GET /api/prediksi/{pair}/rincian` | perkiraan tiap model dan bobotnya | 05 |
| `GET /api/harga/{pair}?rentang=30\|90\|180` | deret harga dan titik perkiraan | 06 |
| `GET /api/risiko/acuan` | VaR, CVaR, MDD portofolio acuan | 07 |
| `GET /api/sentimen` | Fear and Greed terkini dan riwayat 30 hari | 08 |
| `POST /api/risiko/portofolio` | risiko portofolio pengguna, tiga varian, sebaran, contoh pelanggaran | 09, 10, 11 |
| `GET /api/performa?pair=` | metrik penelitian enam pendekatan (USDT) | 12 |
| `GET /api/performa/bobot?pair=` | bobot ensemble selama periode pengujian | 13 |
| `GET /api/validasi/kupiec` | uji Kupiec portofolio acuan dan hari pelanggarannya | 14 |

Contoh badan `POST /api/risiko/portofolio` (jumlah koin tiap pair):

```json
{"kepemilikan": {"BTCUSDT": 0.01, "ETHUSDT": 0.5, "BNBUSDT": 0}}
```

Berkas di `hasil/` dibaca sekali lalu disimpan di memori, jadi **API harus dinyalakan ulang
kalau isi `hasil/` diganti** (`sudo systemctl restart skripsi-api`).

Semua galat memakai satu bentuk, `{"galat": "kode", "pesan": "..."}`, dengan pesan berbahasa
Indonesia yang bisa ditampilkan apa adanya.

Harga berjalan diambil tugas latar tiap 60 detik (`ticker.py`), jadi permintaan pengguna tidak
pernah menunggu Binance. Cache itu ada di memori proses, karena itu API dijalankan dengan satu worker.

KF-17 (picu pelatihan ulang), KF-18 (kelola pair), dan KF-19 sampai KF-21 (akun, konfigurasi,
log tindakan) tetap ditangani halaman admin Next.js yang sudah ada. Untuk KF-18 dan KF-20,
halaman admin cukup menulis ke tabel `pair_dipantau` dan `konfigurasi` di basis data yang sama.
Pelatihan ulang yang dipicu KF-17 tetap dijalankan di Colab (notebook 03), lalu berkas model
baru disalin ke `/opt/skripsi/model`.

---

## Bukti hasil sistem sama dengan hasil penelitian

```bash
FOLDER_OLAHAN_PENELITIAN=/opt/skripsi/data/olahan /opt/skripsi/venv/bin/python -m skripsi_server.periksa_kesamaan
```

Skrip ini menjalankan batch sendiri pada basis data sementara, dengan riwayat yang dihitung
otomatis supaya mencakup 2025-04-02. Basis data sistem tidak tersentuh. Kesimpulan SAMA hanya
keluar kalau keempat syarat terpenuhi: beda relatif ramalan paling banyak 10⁻⁶, beda VaR HS
paling banyak 10⁻⁹ poin persen, beda VaR FHS dan FHS + drift paling banyak 0,05 poin persen,
dan jumlah pelanggaran tiap varian selama 274 hari sama persis dengan `tabel_uji_kupiec.csv`.

(`/opt/skripsi/data/olahan` berisi `prediksi.csv` dan `ensemble.csv` dari `SkripsiCollab/data/olahan`.)

Keluaran pada data asli disimpan di `hasil/bukti_kesamaan.txt` (SQLite, Windows) dan
`hasil/bukti_kesamaan_postgresql.txt` (PostgreSQL 14, Ubuntu 22.04). Di server tidak ada folder
`.git`, jadi baris "Commit kode" dibaca dari `KODE_VERSI` yang ditulis saat pengemasan.

---

## Uji di laptop tanpa VPS

```bash
pip install -r requirements-server.txt
export SKRIPSI_AKAR=/folder/berisi/model_dan_hasil
python -m skripsi_server.batch_harian
uvicorn skripsi_server.api:app --reload
```

Lalu buka `http://localhost:8000/docs`.
