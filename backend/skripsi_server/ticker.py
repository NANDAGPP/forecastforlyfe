"""Harga berjalan ketiga pair, diperbarui di latar setiap 60 detik.

Permintaan pengguna hanya membaca cache di memori, tidak pernah menunggu Binance.
Dengan begitu lambat atau matinya Binance tidak terasa di halaman. Kalau cache
masih kosong, /api/pairs memakai close terakhir dari basis data.
"""
import json
import threading
import time
from datetime import datetime, timezone

import requests

from . import pengaturan as P

JEDA_DETIK = 60
JEDA_ULANG = [1, 2]    # jeda sebelum percobaan kedua dan ketiga, makin panjang

_cache = {}
_kunci = threading.Lock()


def _minta_binance():
    """Satu permintaan untuk ketiga pair sekaligus, supaya beban ke Binance tetap kecil."""
    simbol = json.dumps(P.PAIR_PENELITIAN, separators=(",", ":"))
    galat = None
    for host in P.HOST_BINANCE:
        try:
            r = requests.get(f"https://{host}/api/v3/ticker/24hr", params={"symbols": simbol}, timeout=5)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            galat = e
    raise RuntimeError(f"semua host Binance gagal: {galat}")


def perbarui():
    """Paling banyak tiga percobaan. Kalau semuanya gagal, cache lama dibiarkan."""
    for ke in range(len(JEDA_ULANG) + 1):
        if ke > 0:
            time.sleep(JEDA_ULANG[ke - 1])
        try:
            isi = _minta_binance()
            waktu = datetime.now(timezone.utc).isoformat(timespec="seconds")
            baru = {t["symbol"]: {"harga_usdt": float(t["lastPrice"]),
                                  "perubahan_24j_persen": float(t["priceChangePercent"]),
                                  "diperbarui": waktu} for t in isi}
            with _kunci:
                _cache.update(baru)
            return True
        except Exception:  # noqa: BLE001
            continue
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
