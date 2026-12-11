"""Ambil OHLCV harian dari Binance dan Fear and Greed Index dari Alternative.me.

Caranya sama dengan notebook 01. Bedanya, di sini yang diambil hanya candle
yang sudah ditutup, yaitu sampai kemarin (UTC). Candle hari ini belum selesai,
jadi tidak boleh ikut dihitung.
"""
import math
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from . import pengaturan as P

KOLOM_KLINE = ["waktu_buka", "open", "high", "low", "close", "volume",
               "waktu_tutup", "volume_quote", "jumlah_transaksi",
               "beli_taker_base", "beli_taker_quote", "abaikan"]


def _minta(url, params=None, percobaan=4):
    galat = None
    for ke in range(1, percobaan + 1):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code == 451:
                raise RuntimeError("HTTP 451: alamat IP server diblokir Binance berdasarkan wilayah")
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            galat = e
            time.sleep(2 ** ke)
    raise RuntimeError(f"gagal mengambil {url}: {galat}")


def _host_hidup():
    for host in P.HOST_BINANCE:
        try:
            r = requests.get(f"https://{host}/api/v3/ping", timeout=10)
            if r.status_code == 200:
                return host
        except Exception:  # noqa: BLE001
            continue
    raise RuntimeError("tidak ada host Binance yang bisa dihubungi")


def hari_terakhir_lengkap():
    """Tanggal candle harian terakhir yang sudah ditutup (kemarin, UTC)."""
    return (datetime.now(timezone.utc) - timedelta(days=1)).date()


def ambil_ohlcv(pair, host, sampai):
    mulai_ms = int(datetime.strptime(P.TANGGAL_MULAI_UNDUH, "%Y-%m-%d")
                   .replace(tzinfo=timezone.utc).timestamp() * 1000)
    selesai_ms = int(datetime.combine(sampai, datetime.min.time())
                     .replace(tzinfo=timezone.utc).timestamp() * 1000) + 86_399_000
    semua, kursor = [], mulai_ms
    while kursor <= selesai_ms:
        data = _minta(f"https://{host}/api/v3/klines",
                      {"symbol": pair, "interval": "1d", "startTime": kursor,
                       "endTime": selesai_ms, "limit": 1000})
        if not data:
            break
        semua.extend(data)
        if len(data) < 1000:
            break
        kursor = data[-1][0] + 86_400_000
        time.sleep(0.3)
    d = pd.DataFrame(semua, columns=KOLOM_KLINE)
    d["tanggal"] = pd.to_datetime(d["waktu_buka"], unit="ms", utc=True).dt.tz_localize(None).dt.normalize()
    for k in ["open", "high", "low", "close", "volume"]:
        d[k] = pd.to_numeric(d[k], errors="coerce")
    d = d[["tanggal", "open", "high", "low", "close", "volume"]]
    d = d[d["tanggal"].dt.date <= sampai]
    d = d.drop_duplicates("tanggal").sort_values("tanggal").reset_index(drop=True)
    d.insert(1, "pair", pair)
    return d


def ambil_sentimen():
    hasil = _minta(P.URL_SENTIMEN, {"limit": 0, "format": "json"})
    d = pd.DataFrame(hasil.get("data", []))
    if d.empty:
        raise RuntimeError("API sentimen tidak mengembalikan data")
    d["tanggal"] = pd.to_datetime(d["timestamp"].astype(int), unit="s", utc=True).dt.tz_localize(None).dt.normalize()
    d["fng"] = pd.to_numeric(d["value"], errors="coerce")
    d["fng_kategori"] = d["value_classification"]
    d = d[["tanggal", "fng", "fng_kategori"]].drop_duplicates("tanggal").sort_values("tanggal")
    return d.reset_index(drop=True)


def ambil_kurs():
    """Kurs USDT/IDR terakhir dari ticker publik Indodax.

    Hanya satu kali percobaan. Kurs bukan bahan perhitungan, jadi Indodax yang
    lambat tidak boleh menahan batch; penggantinya diurus batch_harian.
    Indodax mengirim angkanya sebagai teks, misalnya {"ticker": {"last": "18135"}}.
    """
    r = requests.get(P.URL_KURS, timeout=15)
    r.raise_for_status()
    kurs = float(r.json()["ticker"]["last"])
    if not math.isfinite(kurs) or kurs <= 0:
        raise ValueError(f"kurs tidak masuk akal: {kurs}")
    return kurs


def _dari_csv(pairs):
    ohlcv = []
    for p in pairs:
        d = pd.read_csv(P.FOLDER_CSV / f"ohlcv_{p}.csv", parse_dates=["tanggal"])
        ohlcv.append(d[["tanggal", "pair", "open", "high", "low", "close", "volume"]])
    s = pd.read_csv(P.FOLDER_CSV / "sentimen.csv", parse_dates=["tanggal"])
    return pd.concat(ohlcv, ignore_index=True), s[["tanggal", "fng", "fng_kategori"]]


def ambil_semua(pairs):
    """Kembalikan (ohlcv, sentimen, sumber). Kalau API gagal, pakai cadangan terakhir."""
    if P.SUMBER_DATA == "csv":
        o, s = _dari_csv(pairs)
        return o, s, f"csv ({P.FOLDER_CSV})"

    sampai = hari_terakhir_lengkap()
    host = _host_hidup()
    ohlcv = pd.concat([ambil_ohlcv(p, host, sampai) for p in pairs], ignore_index=True)
    sentimen = ambil_sentimen()
    sentimen = sentimen[sentimen["tanggal"].dt.date <= sampai]

    P.FOLDER_CADANGAN.mkdir(parents=True, exist_ok=True)
    for p, g in ohlcv.groupby("pair"):
        g.to_csv(P.FOLDER_CADANGAN / f"ohlcv_{p}.csv", index=False)
    sentimen.to_csv(P.FOLDER_CADANGAN / "sentimen.csv", index=False)
    return ohlcv, sentimen, f"api ({host})"
