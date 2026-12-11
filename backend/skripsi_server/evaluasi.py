"""Rumus evaluasi artikel Equivalent: Jurnal Ilmiah Sosial Teknik (2026).

Letak setiap persamaan artikel di kode server:

  (1)  harga ramalan dari persen perubahan     model_dasar.PaketModel.ramal
  (2)  bobot kebalikan MAPE, jendela 30 hari   model_dasar.gabung_ensemble
  (3)  MAPE                                    evaluasi.mape
  (4)  RMSE                                    evaluasi.rmse
  (5)  MAE                                     evaluasi.mae
  (6)  akurasi arah (DA)                       evaluasi.akurasi_arah, evaluasi.uji_arah_binomial
  (7)  Diebold-Mariano                         evaluasi.uji_dm
  (8)  Clark-West                              evaluasi.uji_cw
  (9)  GARCH(1,1) rata-rata nol                risiko.estimasi_garch, risiko.saring
  (10) residual terstandar dan skala ulang     risiko.bahan_hari
  (11) return portofolio FHS dan drift         risiko.hitung_portofolio
  (12) VaR dan CVaR                            risiko.var_cvar
  (13) Kupiec POF                              evaluasi.kupiec
  (14) Christoffersen independensi             evaluasi.christoffersen
  (15) Christoffersen cakupan bersyarat        evaluasi.christoffersen

Kriteria penerimaan varian VaR mengikuti artikel: varian diterima hanya kalau lolos
uji Kupiec dan kedua uji Christoffersen pada taraf 5 persen. LR_POF tidak dipakai
sendirian untuk memeringkat varian. Varian yang diterima dibandingkan dengan
keparahan pelanggaran dan kerugian kuantil (lebih kecil lebih baik).

Modul ini hanya memakai numpy dan scipy, jadi aman diimpor API yang tidak memuat torch.
Bukti bahwa rumus di sini menghasilkan angka artikel: python -m skripsi_server.hitung_ulang_artikel
"""
import math

import numpy as np
from scipy.stats import binomtest, chi2, norm

TARAF_NYATA = 0.05
KRITIS_DF1 = float(chi2.ppf(1 - TARAF_NYATA, 1))   # 3,841: Kupiec dan independensi
KRITIS_DF2 = float(chi2.ppf(1 - TARAF_NYATA, 2))   # 5,991: cakupan bersyarat


def _larik(x):
    return np.asarray(x, dtype=float)


def _atau_none(x):
    """NaN tidak bisa dikirim sebagai JSON, jadi diganti None."""
    x = float(x)
    return None if math.isnan(x) else x


# ---------------- persamaan (3) sampai (6): akurasi pada skala harga ----------------

def mape(aktual, ramal):
    a, f = _larik(aktual), _larik(ramal)
    return float(np.mean(np.abs(a - f) / np.abs(a)) * 100)


def rmse(aktual, ramal):
    a, f = _larik(aktual), _larik(ramal)
    return float(np.sqrt(np.mean((a - f) ** 2)))


def mae(aktual, ramal):
    a, f = _larik(aktual), _larik(ramal)
    return float(np.mean(np.abs(a - f)))


def benar_arah(aktual, ramal, harga_kemarin):
    """Indikator persamaan (6): sign(A_t - A_{t-1}) = sign(F_t - A_{t-1})."""
    a, f, h = _larik(aktual), _larik(ramal), _larik(harga_kemarin)
    return np.sign(a - h) == np.sign(f - h)


def akurasi_arah(aktual, ramal, harga_kemarin):
    return float(benar_arah(aktual, ramal, harga_kemarin).mean() * 100)


def uji_arah_binomial(aktual, ramal, harga_kemarin):
    """DA dibandingkan 50 persen dengan uji binomial satu sisi. Mengembalikan (benar, n, nilai-p)."""
    benar = benar_arah(aktual, ramal, harga_kemarin)
    k, n = int(benar.sum()), len(benar)
    return k, n, float(binomtest(k, n, 0.5, alternative="greater").pvalue)


# ---------------- persamaan (7) dan (8): uji signifikansi ----------------

def uji_dm(aktual, ramal_ensemble, ramal_pembanding):
    """Diebold-Mariano dua sisi dengan kerugian galat kuadrat, persamaan (7).

    d_t = e_E,t^2 - e_B,t^2, statistik = rata-rata d / akar(ragam sampel d / n).
    Statistik negatif berarti galat kuadrat ensemble lebih kecil.
    """
    a = _larik(aktual)
    d = (a - _larik(ramal_ensemble)) ** 2 - (a - _larik(ramal_pembanding)) ** 2
    stat = d.mean() / np.sqrt(d.var(ddof=1) / len(d))
    return float(stat), float(2 * (1 - norm.cdf(abs(stat))))


def uji_cw(aktual, ramal_ensemble, ramal_dasar):
    """Clark-West satu sisi untuk model bersarang, persamaan (8).

    f_t = e_B,t^2 - (e_E,t^2 - (y_B,t - y_E,t)^2). H1: E(f_t) > 0, artinya ensemble lebih akurat.
    """
    a, fe, fb = _larik(aktual), _larik(ramal_ensemble), _larik(ramal_dasar)
    f = (a - fb) ** 2 - ((a - fe) ** 2 - (fb - fe) ** 2)
    stat = f.mean() / np.sqrt(f.var(ddof=1) / len(f))
    return float(stat), float(1 - norm.cdf(stat))


# ---------------- persamaan (13) sampai (15): validasi VaR ----------------

def _xlogy(a, b):
    return 0.0 if a == 0 else a * math.log(b)


def kupiec(x, n, p):
    """LR_POF Kupiec, persamaan (13), dan nilai-p chi-kuadrat 1 derajat bebas.

    x = jumlah hari pelanggaran, n = jumlah hari, p = proporsi pelanggaran yang diharapkan.
    """
    ln_h0 = _xlogy(n - x, 1 - p) + _xlogy(x, p)
    ln_h1 = _xlogy(n - x, 1 - x / n) + _xlogy(x, x / n)
    lr = max(0.0, -2 * (ln_h0 - ln_h1))
    return lr, float(1 - chi2.cdf(lr, 1))


def christoffersen(langgar, p):
    """Uji independensi, persamaan (14), dan cakupan bersyarat, persamaan (15).

    langgar: deret 0/1 urut waktu, 1 = hari pelanggaran.
    Mengembalikan (LR_ind, p_ind, LR_cc, p_cc).
    """
    i = np.asarray(langgar, dtype=int)
    a, b = i[:-1], i[1:]
    n00 = int(((a == 0) & (b == 0)).sum())
    n01 = int(((a == 0) & (b == 1)).sum())
    n10 = int(((a == 1) & (b == 0)).sum())
    n11 = int(((a == 1) & (b == 1)).sum())
    pi0 = n01 / (n00 + n01) if n00 + n01 else 0.0
    pi1 = n11 / (n10 + n11) if n10 + n11 else 0.0
    pi = (n01 + n11) / (n00 + n01 + n10 + n11)
    ln_h0 = _xlogy(n00 + n10, 1 - pi) + _xlogy(n01 + n11, pi)
    ln_h1 = _xlogy(n00, 1 - pi0) + _xlogy(n01, pi0) + _xlogy(n10, 1 - pi1) + _xlogy(n11, pi1)
    lr_ind = max(0.0, -2 * (ln_h0 - ln_h1))
    lr_cc = kupiec(int(i.sum()), len(i), p)[0] + lr_ind
    return lr_ind, float(1 - chi2.cdf(lr_ind, 1)), lr_cc, float(1 - chi2.cdf(lr_cc, 2))


def uji_var(return_nyata, var, p):
    """Backtest satu varian VaR seperti Tabel 7 artikel.

    return_nyata dan var dalam pecahan; var berupa besar kerugian (positif).
    Hari pelanggaran: kerugian melampaui VaR, yaitu return < -VaR.
    """
    r, v = _larik(return_nyata), _larik(var)
    langgar = r < -v
    n, x = len(r), int(langgar.sum())
    lr_pof, p_pof = kupiec(x, n, p)
    lr_ind, p_ind, lr_cc, p_cc = christoffersen(langgar, p)
    lolos = {"kupiec": lr_pof < KRITIS_DF1, "independensi": lr_ind < KRITIS_DF1,
             "cakupan_bersyarat": lr_cc < KRITIS_DF2}
    lebih = (-r - v)[langgar]
    return {
        "n": n, "pelanggaran": x, "diharapkan": n * p, "proporsi_persen": x / n * 100,
        "lr_pof": lr_pof, "p_pof": p_pof, "lr_ind": lr_ind, "p_ind": p_ind, "lr_cc": lr_cc, "p_cc": p_cc,
        "lolos": lolos, "diterima": all(lolos.values()),
        "rata_var_persen": float(v.mean() * 100),
        # rata-rata kerugian di atas VaR pada hari pelanggaran saja
        "keparahan_persen": _atau_none(lebih.mean() * 100) if x else None,
        # rata-rata (p - I_t)(r_t + VaR_t) seluruh hari, dalam poin persen
        "kerugian_kuantil": float(np.mean((p - langgar) * (r + v)) * 100),
        "langgar": langgar,
    }
