"""Semua setelan server di satu tempat.

Nilai yang menentukan hasil penelitian (tingkat kepercayaan, jendela bobot,
jendela risiko, dan seterusnya) sengaja dikunci di sini. Super administrator
hanya boleh mengubah nilai portofolio ilustratif dan waktu batch, sesuai
subbab 3.5.3.
"""
import os
from pathlib import Path

AKAR = Path(os.getenv("SKRIPSI_AKAR", Path(__file__).resolve().parent.parent))

# folder model hasil notebook 03 (salin dari Google Drive SkripsiCollab/model)
FOLDER_MODEL = Path(os.getenv("FOLDER_MODEL", AKAR / "model"))
# folder hasil penelitian (salin dari Google Drive SkripsiCollab/hasil), dipakai halaman Performa dan Validasi
FOLDER_HASIL_PENELITIAN = Path(os.getenv("FOLDER_HASIL_PENELITIAN", AKAR / "hasil"))
# cadangan data mentah terakhir yang berhasil diambil
FOLDER_CADANGAN = Path(os.getenv("FOLDER_CADANGAN", AKAR / "data_server"))

# PRODUKSI=1 di VPS: dokumentasi otomatis API ditutup. Di laptop tetap terbuka.
PRODUKSI = os.getenv("PRODUKSI") == "1"

# Vercel mengisi VERCEL=1. Di sana tidak ada proses yang hidup terus, jadi ticker
# disegarkan saat /api/pairs diminta, bukan oleh tugas latar.
SERVERLESS = bool(os.getenv("VERCEL"))


def _url_basis_data(url):
    """Neon dan penyedia lain memberi alamat postgres:// atau postgresql://, sedangkan
    SQLAlchemy perlu nama driver. Driver yang dipasang adalah psycopg versi 3."""
    for awalan in ("postgres://", "postgresql://"):
        if url.startswith(awalan):
            return "postgresql+psycopg://" + url[len(awalan):]
    return url


# sqlite dipakai kalau DATABASE_URL tidak diisi. Untuk VPS, isi dengan PostgreSQL:
#   postgresql+psycopg://user:sandi@localhost:5432/skripsi
DATABASE_URL = _url_basis_data(os.getenv("DATABASE_URL") or f"sqlite:///{AKAR / 'skripsi.db'}")

# "api" = ambil dari Binance dan Alternative.me
# "csv" = baca dari FOLDER_CSV (dipakai untuk uji coba, atau kalau API sedang diblokir)
SUMBER_DATA = os.getenv("SUMBER_DATA") or "api"
FOLDER_CSV = Path(os.getenv("FOLDER_CSV", AKAR / "data" / "mentah"))
# ramalan penelitian dari Colab (data/olahan), hanya untuk periksa_kesamaan.py
FOLDER_OLAHAN_PENELITIAN = Path(os.getenv("FOLDER_OLAHAN_PENELITIAN", AKAR / "data" / "olahan"))

# ---------------- dikunci, mengikuti naskah ----------------
PAIR_PENELITIAN = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
TANGGAL_MULAI_UNDUH = "2020-09-03"      # 1 Jan 2021 dikurangi 120 hari pemanasan
AKHIR_DATA_LATIH = "2024-07-01"         # titik estimasi GARCH pertama (Tabel 3.3)

FITUR = [
    "return", "return_log", "rentang_harian", "volume_relatif",
    "rsi_14", "macd_rel", "macd_hist_rel",
    "atr_relatif", "bb_lebar", "bb_posisi",
    "jarak_sma_20", "jarak_sma_50", "adx_14", "di_plus", "di_minus",
    "fng_lag1", "fng_perubahan",
]
MODEL_DASAR = ["LSTM", "GRU", "XGBoost"]
PANJANG_JENDELA = 30          # jendela LSTM dan GRU
UNIT_TERSEMBUNYI = 64
DROPOUT = 0.2

JENDELA_BOBOT = 30            # subbab 3.11.4
EPSILON = 1e-6
TINGKAT_KEPERCAYAAN = 0.95    # subbab 3.8.2
JENDELA_RISIKO = 250          # subbab 3.11.5
ULANG_ESTIMASI_GARCH = 30     # subbab 3.11.5
VARIAN = ["HS", "FHS", "FHS + drift"]

# ---------------- boleh diubah super administrator ----------------
NILAI_PORTOFOLIO_BAWAAN = 100_000_000   # Rp100 juta, ilustrasi di dasbor
WAKTU_BATCH_BAWAAN = "00:05"            # UTC

# berapa hari ke belakang yang dihitung ulang setiap batch (untuk grafik riwayat)
HARI_RIWAYAT = int(os.getenv("HARI_RIWAYAT") or "90")

# alamat Binance yang dicoba berurutan
HOST_BINANCE = ["api.binance.com", "data-api.binance.vision", "api1.binance.com", "api2.binance.com"]
URL_SENTIMEN = "https://api.alternative.me/fng/"

# Kurs hanya untuk tampilan. Model dan perhitungan tetap dalam USDT.
URL_KURS = "https://indodax.com/api/ticker/usdtidr"
# dipakai kalau Indodax gagal dan basis data belum punya kurs sama sekali
KURS_USDT_IDR_CADANGAN = os.getenv("KURS_USDT_IDR_CADANGAN") or None
