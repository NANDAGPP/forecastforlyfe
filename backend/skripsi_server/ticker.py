"""Harga berjalan ketiga pair, diperbarui di latar setiap 60 detik.

Permintaan pengguna hanya membaca cache di memori, tidak pernah menunggu Binance.
Dengan begitu lambat atau matinya Binance tidak terasa di halaman. Kalau cache
masih kosong, /api/pairs memakai close terakhir dari basis data.

Di Vercel tidak ada proses yang hidup terus, sehingga tugas latar tidak dipakai.
Sebagai gantinya segarkan_bila_basi() dipanggil /api/pairs: paling sering sekali
per JEDA_DETIK tiap instance, dengan satu percobaan dan batas waktu pendek.
"""
import json
import threading
import time
from datetime import datetime, timezone

import requests

from . import pengaturan as P

JEDA_DETIK = 60
JEDA_ULANG = [1, 2]    # jeda sebelum percobaan kedua dan ketiga, makin panjang

BATAS_WAKTU_SERVERLESS = 3    # detik per host, supaya permintaan pengguna tidak lama tertahan

_cache = {}
_kunci = threading.Lock()
_coba_terakhir = None    # waktu monotonic penyegaran serverless terakhir, berhasil atau gagal


def _minta_binance(batas_waktu=5):
    """Satu permintaan untuk ketiga pair sekaligus, supaya beban ke Binance tetap kecil."""
    simbol = json.dumps(P.PAIR_PENELITIAN, separators=(",", ":"))
    galat = None
    for host in P.HOST_BINANCE:
        try:
            r = requests.get(f"https://{host}/api/v3/ticker/24hr", params={"symbols": simbol},
                             timeout=batas_waktu)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            galat = e
    raise RuntimeError(f"semua host Binance gagal: {galat}")


def _simpan(isi):
    waktu = datetime.now(timezone.utc).isoformat(timespec="seconds")
    baru = {t["symbol"]: {"harga_usdt": float(t["lastPrice"]),
                          "perubahan_24j_persen": float(t["priceChangePercent"]),
                          "diperbarui": waktu} for t in isi}
    with _kunci:
        _cache.update(baru)


def perbarui():
    """Paling banyak tiga percobaan. Kalau semuanya gagal, cache lama dibiarkan."""
    for ke in range(len(JEDA_ULANG) + 1):
        if ke > 0:
            time.sleep(JEDA_ULANG[ke - 1])
        try:
            _simpan(_minta_binance())
            return True
        except Exception:  # noqa: BLE001
            continue
    return False


def segarkan_bila_basi():
    """Pengganti tugas latar di Vercel. Paling sering sekali per JEDA_DETIK tiap instance,
    satu percobaan tanpa jeda ulang. Kalau gagal, cache lama (atau close terakhir dari
    basis data) tetap dipakai, dan percobaan berikutnya menunggu JEDA_DETIK."""
    global _coba_terakhir
    sekarang = time.monotonic()
    with _kunci:
        if _coba_terakhir is not None and sekarang - _coba_terakhir < JEDA_DETIK:
            return False
        _coba_terakhir = sekarang
    try:
        _simpan(_minta_binance(BATAS_WAKTU_SERVERLESS))
        return True
    except Exception:  # noqa: BLE001
        return False


def baca(pair):
    """Isi cache untuk satu pair, atau None kalau belum pernah berhasil diambil."""
    with _kunci:
        return _cache.get(pair)


def _putaran(berhenti):
    while not berhenti.is_set():
        perbarui()
        berhenti.wait(JEDA_DETIK)


def mulai():
    """Jalankan tugas latar. Kembalikan event untuk menghentikannya."""
    berhenti = threading.Event()
    threading.Thread(target=_putaran, args=(berhenti,), daemon=True, name="ticker").start()
    return berhenti
