"""GARCH(1,1), simulasi historis, FHS, FHS + drift, dan MDD.

Rumusnya sama dengan notebook 05. Fungsi hitung_portofolio dipakai dua kali:
oleh batch harian untuk portofolio acuan, dan oleh API untuk portofolio
yang dimasukkan pengguna di halaman Kalkulator (KF-09 sampai KF-11).
"""
import warnings

import numpy as np
import pandas as pd
from arch import arch_model
from arch.utility.exceptions import ConvergenceWarning

warnings.filterwarnings("ignore", category=ConvergenceWarning)

from . import pengaturan as P


def estimasi_garch(r_persen):
    m = arch_model(r_persen, mean="Zero", vol="GARCH", p=1, q=1, dist="normal", rescale=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")      # status konvergensi tetap dicatat di bawah
        h = m.fit(disp="off", show_warning=False)
    par = h.params
    return {"omega": float(par["omega"]), "alpha": float(par["alpha[1]"]), "beta": float(par["beta[1]"]),
            "ragam_awal": float(np.var(r_persen)), "konvergen": int(h.convergence_flag) == 0}


def saring(r_persen, par):
    n = len(r_persen)
    s2 = np.empty(n + 1)
    s2[0] = par["ragam_awal"]
    for k in range(n):
        s2[k + 1] = par["omega"] + par["alpha"] * r_persen[k] ** 2 + par["beta"] * s2[k]
    return s2


def titik_estimasi(indeks_tanggal):
    """Posisi akhir data latih lalu tiap 30 hari sesudahnya."""
    awal = indeks_tanggal.get_loc(pd.Timestamp(P.AKHIR_DATA_LATIH))
    return list(range(awal, len(indeks_tanggal), P.ULANG_ESTIMASI_GARCH))


def siapkan_garch(ret):
    """Estimasi parameter di setiap titik dan simpan rekursi ragamnya.

    ret: tabel return harian (baris = tanggal, kolom = pair), pecahan.
    """
    titik = titik_estimasi(ret.index)
    par, ragam = {}, {}
    for pair in ret.columns:
        r = ret[pair].to_numpy() * 100
        for pos in titik:
            pr = estimasi_garch(r[:pos + 1])
            par[(pair, pos)] = pr
            ragam[(pair, pos)] = saring(r, pr)
    return titik, par, ragam


def var_cvar(deret, p):
    batas = np.quantile(deret, p)
    return float(-batas), float(-deret[deret <= batas].mean())


def bahan_hari(ret, mu, t, titik, ragam):
    """Semua bahan untuk meramal risiko besok dari sudut pandang hari t."""
    pos = ret.index.get_loc(t)
    awal = pos - P.JENDELA_RISIKO + 1
    tpos = max(x for x in titik if x <= pos)
    jendela = ret.iloc[awal:pos + 1].to_numpy()
    z = np.empty_like(jendela)
    sigma_besok = np.empty(len(ret.columns))
    for j, pair in enumerate(ret.columns):
        s2 = ragam[(pair, tpos)]
        z[:, j] = jendela[:, j] / (np.sqrt(s2[awal:pos + 1]) / 100)
        sigma_besok[j] = np.sqrt(s2[pos + 1]) / 100
    return {"tanggal": t, "pair": list(ret.columns), "jendela": jendela, "z": z,
            "sigma_besok": sigma_besok, "mu": np.asarray(mu, dtype=float),
            "titik_estimasi": ret.index[tpos]}


def hitung_portofolio(bahan, alokasi, nilai, p=None):
    """VaR dan CVaR tiga varian untuk bobot alokasi apa pun (jumlah bobot = 1)."""
    p = 1 - P.TINGKAT_KEPERCAYAAN if p is None else p
    a = np.asarray(alokasi, dtype=float)
    hs = bahan["jendela"] @ a
    fhs = (bahan["z"] * bahan["sigma_besok"]) @ a
    fd = fhs + float(bahan["mu"] @ a)
    hasil = {}
    for nama, deret in zip(P.VARIAN, [hs, fhs, fd]):
        v, c = var_cvar(deret, p)
        hasil[nama] = {"var_persen": v * 100, "cvar_persen": c * 100,
                       "var_rp": v * nilai, "cvar_rp": c * nilai}
    return hasil, {"HS": hs, "FHS": fhs, "FHS + drift": fd}


def mdd(nilai):
    nilai = np.asarray(nilai, dtype=float)
    puncak = np.maximum.accumulate(nilai)
    turun = (nilai - puncak) / puncak
    k = int(turun.argmin())
    return float(turun[k] * 100), int(nilai[:k + 1].argmax()), k


def nilai_portofolio(ret, alokasi):
    r = ret.to_numpy() @ np.asarray(alokasi, dtype=float)
    r[0] = 0.0
    return pd.Series(np.cumprod(1 + r), index=ret.index)
