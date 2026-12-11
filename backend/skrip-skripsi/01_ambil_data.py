"""
01_ambil_data.py
================
TAHAP 1 - Mengambil data OHLCV harian dan indeks sentimen pasar.

Skrip ini menjalankan apa yang tertulis pada subbab 3.6 dan 3.9.2 naskah:
  - Data OHLCV harian tiga pair dari Binance API
  - Crypto Fear and Greed Index dari Alternative.me API
  - Periode 1 Januari 2021 sampai 31 Desember 2025 (1.826 hari per pair)

Skrip ini TIDAK mengolah apa pun. Dia cuma mengambil dan menyimpan data
mentah apa adanya, lalu memeriksa kelengkapannya. Pengolahan ada di skrip 02.

Cara menjalankan:
    python 01_ambil_data.py

Keluaran (di dalam folder data/mentah/):
    ohlcv_BTCUSDT.csv     ohlcv_ETHUSDT.csv     ohlcv_BNBUSDT.csv
    sentimen.csv
    gabungan.csv          <- ini yang dipakai skrip 02
    laporan_pemeriksaan.txt

Penulis : Nanda Gustisyah Putra Pratama (23051214128)
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

# ============================================================================
# PENGATURAN - ubah di sini kalau perlu, jangan di tengah-tengah kode
# ============================================================================

PAIR = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]

TANGGAL_MULAI = "2021-01-01"
TANGGAL_SELESAI = "2025-12-31"

# Periode pemanasan (warm-up).
#
# Indikator teknikal tidak bisa dihitung pada hari-hari pertama data.
# SMA(50) misalnya baru punya nilai pada hari ke-50, MACD pada hari ke-35.
# Kalau data diambil tepat mulai 1 Januari 2021, maka sekitar 50 hari pertama
# akan kosong dan terbuang, sehingga jumlah barisnya tidak lagi 1.826 seperti
# yang tertulis pada Tabel 3.3 naskah.
#
# Solusinya: ambil data lebih awal sebagai bahan pemanasan saja. Data pemanasan
# ini TIDAK ikut dianalisis dan TIDAK dihitung sebagai data penelitian. Dia cuma
# dipakai supaya indikator pada 1 Januari 2021 sudah punya nilai yang sah.
HARI_PEMANASAN = 120

# Periode ekor.
#
# Setiap baris dipakai untuk meramal harga penutupan HARI BERIKUTNYA. Artinya
# baris terakhir (31 Desember 2025) membutuhkan harga 1 Januari 2026 sebagai
# jawaban yang sebenarnya. Tanpa itu, baris terakhir tidak punya target dan
# data uji menyusut dari 274 menjadi 273 hari.
#
# Data ekor ini HANYA dipakai sebagai jawaban bagi ramalan hari terakhir.
# Dia tidak pernah dipakai sebagai masukan model.
HARI_EKOR = 7

def di_colab() -> bool:
    """Deteksi apakah skrip sedang berjalan di Google Colab."""
    return "google.colab" in sys.modules or Path("/content").is_dir()


def tentukan_folder_data() -> Path:
    """
    Tentukan folder keluaran secara otomatis.

    Di laptop  : data/mentah (relatif terhadap folder skrip)
    Di Colab   : di dalam Google Drive, supaya datanya tidak ikut hilang
                 ketika sesi Colab terputus.

    Jadi kamu tidak perlu mengubah apa pun saat berpindah tempat jalan.
    """
    if not di_colab():
        return Path("data/mentah")

    if Path("/content/drive/MyDrive").is_dir():
        return Path("/content/drive/MyDrive/skripsi/data/mentah")

    print("  PERINGATAN: Google Drive belum di-mount.")
    print("  Data akan disimpan di /content dan HILANG saat sesi terputus.")
    print("  Sebaiknya hentikan skrip ini, jalankan dulu:")
    print("      from google.colab import drive; drive.mount('/content/drive')")
    return Path("/content/skripsi/data/mentah")


FOLDER_DATA = tentukan_folder_data()

# Binance kadang diblokir di jaringan tertentu. Skrip akan mencoba host ini
# satu per satu sampai ada yang berhasil.
# Catatan: data-api.binance.vision sengaja ditaruh paling atas kalau berjalan
# di Colab, karena api.binance.com sering menolak alamat IP milik layanan awan.
HOST_BINANCE = [
    "data-api.binance.vision",
    "api.binance.com",
    "api1.binance.com",
    "api2.binance.com",
] if di_colab() else [
    "api.binance.com",
    "data-api.binance.vision",
    "api1.binance.com",
    "api2.binance.com",
]

URL_SENTIMEN = "https://api.alternative.me/fng/"

JEDA_ANTAR_PERMINTAAN = 0.3   # detik, supaya tidak kena pembatasan laju
BATAS_PERCOBAAN = 4           # berapa kali mencoba ulang kalau gagal


# ============================================================================
# FUNGSI BANTU
# ============================================================================

def ke_tanggal(teks: str):
    return datetime.strptime(teks, "%Y-%m-%d").date()


def ke_milidetik(tanggal: str) -> int:
    """Ubah '2021-01-01' menjadi milidetik Unix UTC, sesuai yang diminta Binance."""
    dt = datetime.strptime(tanggal, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def tanggal_mulai_unduh() -> str:
    """Tanggal awal pengunduhan, yaitu tanggal mulai penelitian dikurangi pemanasan."""
    awal = ke_tanggal(TANGGAL_MULAI) - timedelta(days=HARI_PEMANASAN)
    return awal.strftime("%Y-%m-%d")


def tanggal_selesai_unduh() -> str:
    """Tanggal akhir pengunduhan, yaitu akhir penelitian ditambah ekor."""
    akhir = ke_tanggal(TANGGAL_SELESAI) + timedelta(days=HARI_EKOR)
    return akhir.strftime("%Y-%m-%d")


def minta(url: str, params: dict | None = None):
    """Permintaan HTTP dengan percobaan ulang. Mengembalikan hasil JSON."""
    galat_terakhir = None
    for percobaan in range(1, BATAS_PERCOBAAN + 1):
        try:
            tanggapan = requests.get(url, params=params, timeout=30)
            tanggapan.raise_for_status()
            return tanggapan.json()
        except Exception as e:                      # noqa: BLE001
            galat_terakhir = e
            jeda = 2 ** percobaan
            print(f"    percobaan {percobaan} gagal ({e}), menunggu {jeda} detik...")
            time.sleep(jeda)
    raise RuntimeError(f"Gagal mengambil {url} setelah {BATAS_PERCOBAAN} percobaan: {galat_terakhir}")


def cari_host_yang_hidup() -> str:
    """Coba tiap host Binance, kembalikan yang pertama berhasil."""
    kena_blokir_wilayah = False

    for host in HOST_BINANCE:
        try:
            tanggapan = requests.get(
                f"https://{host}/api/v3/klines",
                params={"symbol": "BTCUSDT", "interval": "1d", "limit": 1},
                timeout=15,
            )
            if tanggapan.status_code == 451:
                kena_blokir_wilayah = True
                print(f"  Host {host} menolak: alamat IP ini diblokir "
                      f"berdasarkan wilayah (HTTP 451)")
                continue
            tanggapan.raise_for_status()
            print(f"  Host Binance yang dipakai: {host}")
            return host
        except Exception as e:                       # noqa: BLE001
            print(f"  Host {host} tidak bisa dihubungi ({type(e).__name__}), "
                  f"mencoba yang lain...")

    if kena_blokir_wilayah:
        raise RuntimeError(
            "Binance menolak alamat IP ini berdasarkan wilayah (HTTP 451).\n\n"
            "Kalau kamu menjalankan ini di Google Colab, itu memang sering terjadi,\n"
            "karena komputer Colab biasanya berada di wilayah yang diblokir Binance.\n\n"
            "Solusinya: JALANKAN SKRIP 01 INI DI LAPTOPMU SENDIRI.\n"
            "Dari jaringan Indonesia, Binance bisa diakses tanpa masalah.\n"
            "Setelah datanya terkumpul, unggah folder data/ ke Google Drive,\n"
            "lalu lanjutkan skrip berikutnya di Colab kalau mau."
        )

    raise RuntimeError(
        "Tidak ada host Binance yang bisa dihubungi.\n"
        "Periksa koneksi internet, atau coba jaringan lain."
    )


# ============================================================================
# PENGAMBILAN DATA OHLCV
# ============================================================================

# Urutan kolom yang dikirim Binance untuk endpoint /api/v3/klines
KOLOM_KLINE = [
    "waktu_buka", "open", "high", "low", "close", "volume",
    "waktu_tutup", "volume_quote", "jumlah_transaksi",
    "beli_taker_base", "beli_taker_quote", "abaikan",
]


def ambil_ohlcv(symbol: str, host: str) -> pd.DataFrame:
    """
    Ambil seluruh kline harian satu pair pada rentang yang ditetapkan.

    Binance membatasi 1.000 baris per permintaan, sedangkan kita butuh 1.826.
    Jadi permintaannya diulang sambil menggeser titik mulai.
    """
    mulai_ms = ke_milidetik(tanggal_mulai_unduh())
    selesai_ms = ke_milidetik(tanggal_selesai_unduh()) + 86_399_000

    semua_baris: list = []
    kursor = mulai_ms

    while kursor <= selesai_ms:
        data = minta(
            f"https://{host}/api/v3/klines",
            {
                "symbol": symbol,
                "interval": "1d",
                "startTime": kursor,
                "endTime": selesai_ms,
                "limit": 1000,
            },
        )
        if not data:
            break

        semua_baris.extend(data)
        print(f"    {symbol}: terkumpul {len(semua_baris)} baris")

        if len(data) < 1000:
            break

        # geser ke hari berikutnya setelah baris terakhir
        kursor = data[-1][0] + 86_400_000
        time.sleep(JEDA_ANTAR_PERMINTAAN)

    df = pd.DataFrame(semua_baris, columns=KOLOM_KLINE)

    # Ubah tipe data. Binance mengirim angka dalam bentuk teks.
    df["tanggal"] = pd.to_datetime(df["waktu_buka"], unit="ms", utc=True).dt.date
    for kolom in ["open", "high", "low", "close", "volume"]:
        df[kolom] = pd.to_numeric(df[kolom], errors="coerce")

    df = df[["tanggal", "open", "high", "low", "close", "volume"]]
    df = df.drop_duplicates(subset="tanggal").sort_values("tanggal").reset_index(drop=True)
    df.insert(1, "pair", symbol)

    # Tandai baris mana yang termasuk periode penelitian, dan mana yang cuma
    # bahan pemanasan indikator. Kolom ini dipakai notebook 02 untuk memotong.
    awal = ke_tanggal(TANGGAL_MULAI)
    akhir = ke_tanggal(TANGGAL_SELESAI)
    df["periode_penelitian"] = (df["tanggal"] >= awal) & (df["tanggal"] <= akhir)
    return df


# ============================================================================
# PENGAMBILAN INDEKS SENTIMEN
# ============================================================================

def ambil_sentimen() -> pd.DataFrame:
    """
    Ambil seluruh riwayat Crypto Fear and Greed Index.

    limit=0 berarti minta semua data yang tersedia (indeks ini mulai 2018),
    lalu kita saring sendiri sesuai periode penelitian.
    """
    hasil = minta(URL_SENTIMEN, {"limit": 0, "format": "json"})
    data = hasil.get("data", [])
    if not data:
        raise RuntimeError("API sentimen tidak mengembalikan data apa pun.")

    df = pd.DataFrame(data)
    df["tanggal"] = pd.to_datetime(df["timestamp"].astype(int), unit="s", utc=True).dt.date
    df["fng"] = pd.to_numeric(df["value"], errors="coerce")
    df["fng_kategori"] = df["value_classification"]

    df = df[["tanggal", "fng", "fng_kategori"]]
    df = df.drop_duplicates(subset="tanggal").sort_values("tanggal").reset_index(drop=True)

    # Saring sesuai periode penelitian
    awal = ke_tanggal(tanggal_mulai_unduh())
    akhir = ke_tanggal(tanggal_selesai_unduh())
    df = df[(df["tanggal"] >= awal) & (df["tanggal"] <= akhir)].reset_index(drop=True)
    df["periode_penelitian"] = ((df["tanggal"] >= ke_tanggal(TANGGAL_MULAI))
                                & (df["tanggal"] <= ke_tanggal(TANGGAL_SELESAI)))
    return df


# ============================================================================
# PEMERIKSAAN KELENGKAPAN
# ============================================================================

def periksa(ohlcv: dict[str, pd.DataFrame], sentimen: pd.DataFrame) -> list[str]:
    """
    Periksa apakah data yang terkumpul sesuai dengan yang ditulis di naskah.
    Mengembalikan daftar baris laporan.
    """
    awal = datetime.strptime(TANGGAL_MULAI, "%Y-%m-%d").date()
    akhir = datetime.strptime(TANGGAL_SELESAI, "%Y-%m-%d").date()
    tanggal_seharusnya = pd.date_range(awal, akhir, freq="D").date
    jumlah_seharusnya = len(tanggal_seharusnya)

    baris = []
    baris.append("LAPORAN PEMERIKSAAN DATA")
    baris.append("=" * 62)
    baris.append(f"Dibuat         : {datetime.now():%Y-%m-%d %H:%M:%S}")
    baris.append(f"Periode teliti : {TANGGAL_MULAI} sampai {TANGGAL_SELESAI}")
    baris.append(f"Periode unduh  : {tanggal_mulai_unduh()} sampai {tanggal_selesai_unduh()}")
    baris.append(f"                 ({HARI_PEMANASAN} hari pemanasan indikator di awal,")
    baris.append(f"                  {HARI_EKOR} hari ekor di akhir untuk target hari terakhir)")
    baris.append(f"Jumlah hari    : {jumlah_seharusnya} (sesuai Tabel 3.3 naskah: 1.826)")
    baris.append("")

    semua_aman = True

    for symbol, df_penuh in ohlcv.items():
        df = df_penuh[df_penuh["periode_penelitian"]]
        luar = len(df_penuh) - len(df)
        baris.append(f"[{symbol}]")
        baris.append(f"  Baris pemanasan + ekor : {luar} (tidak dianalisis)")
        baris.append(f"  Baris penelitian : {len(df)}")

        if len(df) != jumlah_seharusnya:
            baris.append(f"  PERIKSA LAGI     : seharusnya {jumlah_seharusnya} baris")
            semua_aman = False

        hilang = sorted(set(tanggal_seharusnya) - set(df["tanggal"]))
        if hilang:
            baris.append(f"  Tanggal hilang   : {len(hilang)} hari")
            baris.append(f"    contoh         : {hilang[:5]}")
            semua_aman = False
        else:
            baris.append("  Tanggal hilang   : tidak ada")

        kosong = int(df[["open", "high", "low", "close", "volume"]].isna().sum().sum())
        baris.append(f"  Sel kosong       : {kosong}")
        if kosong:
            semua_aman = False

        nol = int((df["close"] <= 0).sum())
        if nol:
            baris.append(f"  PERIKSA LAGI     : ada {nol} harga penutupan nol atau negatif")
            semua_aman = False

        baris.append(f"  Harga penutupan  : {df['close'].min():,.2f} sampai {df['close'].max():,.2f}")
        baris.append("")

    baris.append("[SENTIMEN - Fear and Greed Index]")
    sentimen = sentimen[sentimen["periode_penelitian"]]
    baris.append(f"  Baris penelitian : {len(sentimen)}")
    hilang_s = sorted(set(tanggal_seharusnya) - set(sentimen["tanggal"]))
    if hilang_s:
        baris.append(f"  Tanggal hilang   : {len(hilang_s)} hari")
        baris.append(f"    contoh         : {hilang_s[:5]}")
        baris.append("    Catatan: kekosongan kecil wajar dan akan diisi di skrip 02.")
    else:
        baris.append("  Tanggal hilang   : tidak ada")
    baris.append(f"  Rentang nilai    : {sentimen['fng'].min()} sampai {sentimen['fng'].max()}")
    baris.append("")

    baris.append("=" * 62)
    baris.append("HASIL: SEMUA DATA LENGKAP" if semua_aman
                 else "HASIL: ADA YANG PERLU DIPERIKSA, lihat baris 'PERIKSA LAGI' di atas")
    return baris


# ============================================================================
# PROGRAM UTAMA
# ============================================================================

def main() -> int:
    print("=" * 62)
    print("TAHAP 1 - MENGAMBIL DATA")
    print("=" * 62)

    FOLDER_DATA.mkdir(parents=True, exist_ok=True)

    print("\n[1/4] Mencari host Binance yang bisa dihubungi...")
    host = cari_host_yang_hidup()

    print(f"\n[2/4] Mengambil data OHLCV harian "
          f"({HARI_PEMANASAN} hari pemanasan + {HARI_EKOR} hari ekor)...")
    ohlcv: dict[str, pd.DataFrame] = {}
    for symbol in PAIR:
        print(f"  {symbol}")
        df = ambil_ohlcv(symbol, host)
        df.to_csv(FOLDER_DATA / f"ohlcv_{symbol}.csv", index=False)
        ohlcv[symbol] = df
        n_teliti = int(df["periode_penelitian"].sum())
        print(f"    tersimpan: {len(df)} baris "
              f"({n_teliti} penelitian + {len(df)-n_teliti} pemanasan/ekor)")

    print("\n[3/4] Mengambil indeks sentimen pasar...")
    sentimen = ambil_sentimen()
    sentimen.to_csv(FOLDER_DATA / "sentimen.csv", index=False)
    print(f"  tersimpan: {len(sentimen)} baris")

    print("\n[4/4] Menggabungkan dan memeriksa...")
    gabungan = pd.concat(ohlcv.values(), ignore_index=True)
    gabungan = gabungan.merge(
        sentimen.drop(columns=["periode_penelitian"]), on="tanggal", how="left")
    gabungan = gabungan.sort_values(["pair", "tanggal"]).reset_index(drop=True)
    gabungan.to_csv(FOLDER_DATA / "gabungan.csv", index=False)
    n_teliti = int(gabungan["periode_penelitian"].sum())
    print(f"  gabungan.csv: {len(gabungan)} baris, "
          f"{n_teliti} di antaranya periode penelitian "
          f"({len(PAIR)} pair x {n_teliti // max(len(PAIR), 1)} hari)")

    laporan = periksa(ohlcv, sentimen)
    (FOLDER_DATA / "laporan_pemeriksaan.txt").write_text(
        "\n".join(laporan), encoding="utf-8"
    )

    print("\n" + "\n".join(laporan))
    print(f"\nSemua berkas tersimpan di: {FOLDER_DATA.resolve()}")
    print("\nLangkah berikutnya: jalankan 02_praproses_fitur.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
