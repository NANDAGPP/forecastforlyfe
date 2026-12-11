"""Rekayasa fitur. Isinya HARUS sama persis dengan notebook 02 dan 03.

Kalau rumus di sini berbeda sedikit saja dari notebook, model akan menerima
masukan yang tidak sama dengan saat dilatih, dan ramalannya jadi tidak sah.
"""
import numpy as np
import pandas as pd


def wilder(seri, n):
    return seri.ewm(alpha=1 / n, adjust=False).mean()


def hitung_rsi(close, n=14):
    selisih = close.diff()
    naik = selisih.clip(lower=0)
    turun = -selisih.clip(upper=0)
    rs = wilder(naik, n) / wilder(turun, n).replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def hitung_macd(close, cepat=12, lambat=26, sinyal=9):
    ema_cepat = close.ewm(span=cepat, adjust=False).mean()
    ema_lambat = close.ewm(span=lambat, adjust=False).mean()
    macd = ema_cepat - ema_lambat
    garis_sinyal = macd.ewm(span=sinyal, adjust=False).mean()
    return macd, garis_sinyal, macd - garis_sinyal


def true_range(high, low, close):
    sebelum = close.shift(1)
    return pd.concat([high - low, (high - sebelum).abs(), (low - sebelum).abs()], axis=1).max(axis=1)


def hitung_atr(high, low, close, n=14):
    return wilder(true_range(high, low, close), n)


def hitung_bollinger(close, n=20, k=2.0):
    tengah = close.rolling(n).mean()
    simpangan = close.rolling(n).std(ddof=0)
    atas = tengah + k * simpangan
    bawah = tengah - k * simpangan
    lebar = (atas - bawah) / tengah
    posisi = (close - bawah) / (atas - bawah).replace(0, np.nan)
    return atas, bawah, lebar, posisi


def hitung_adx(high, low, close, n=14):
    gerak_naik = high.diff()
    gerak_turun = -low.diff()
    dm_plus = pd.Series(np.where((gerak_naik > gerak_turun) & (gerak_naik > 0), gerak_naik, 0.0), index=high.index)
    dm_minus = pd.Series(np.where((gerak_turun > gerak_naik) & (gerak_turun > 0), gerak_turun, 0.0), index=high.index)
    atr = wilder(true_range(high, low, close), n)
    di_plus = 100 * wilder(dm_plus, n) / atr.replace(0, np.nan)
    di_minus = 100 * wilder(dm_minus, n) / atr.replace(0, np.nan)
    dx = 100 * (di_plus - di_minus).abs() / (di_plus + di_minus).replace(0, np.nan)
    return wilder(dx, n), di_plus, di_minus


def rekayasa_satu_pair(df):
    d = df.sort_values("tanggal").copy()
    h, l, c, v = d["high"], d["low"], d["close"], d["volume"]
    d["return"] = c.pct_change()
    d["return_log"] = np.log(c / c.shift(1))
    d["rentang_harian"] = (h - l) / c
    d["volume_relatif"] = v / v.rolling(20).mean()
    d["rsi_14"] = hitung_rsi(c, 14)
    d["macd"], d["macd_sinyal"], d["macd_histogram"] = hitung_macd(c)
    d["atr_14"] = hitung_atr(h, l, c, 14)
    d["atr_relatif"] = d["atr_14"] / c
    _, _, d["bb_lebar"], d["bb_posisi"] = hitung_bollinger(c, 20, 2.0)
    d["sma_20"] = c.rolling(20).mean()
    d["sma_50"] = c.rolling(50).mean()
    d["jarak_sma_20"] = c / d["sma_20"] - 1
    d["jarak_sma_50"] = c / d["sma_50"] - 1
    d["adx_14"], d["di_plus"], d["di_minus"] = hitung_adx(h, l, c, 14)
    # versi relatif, sama seperti notebook 03
    d["macd_rel"] = d["macd"] / c
    d["macd_hist_rel"] = d["macd_histogram"] / c
    return d


def susun_fitur(ohlcv, sentimen):
    """Gabungkan OHLCV dan sentimen, lalu hitung seluruh fitur per pair."""
    hasil = []
    for _, g in ohlcv.groupby("pair"):
        hasil.append(rekayasa_satu_pair(g))
    f = pd.concat(hasil, ignore_index=True)
    f = f.merge(sentimen[["tanggal", "fng", "fng_kategori"]], on="tanggal", how="left")
    f = f.sort_values(["pair", "tanggal"]).reset_index(drop=True)
    f["fng"] = f.groupby("pair")["fng"].ffill()
    f["fng_lag1"] = f.groupby("pair")["fng"].shift(1)
    f["fng_perubahan"] = f.groupby("pair")["fng_lag1"].diff()
    f["target_close"] = f.groupby("pair")["close"].shift(-1)
    f["target_return"] = f["target_close"] / f["close"] - 1
    return f
