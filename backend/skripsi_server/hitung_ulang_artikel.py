"""Hitung ulang Tabel 4 sampai 7 artikel Equivalent dengan kode server, lalu cocokkan dengan artikel.

Sumbernya berkas penelitian di data/olahan (keluaran notebook 02 sampai 04). Model tidak
dijalankan: ramalan LSTM, GRU, XGBoost, ARIMA, dan naive diambil dari prediksi.csv. Yang
dihitung ulang memakai kode server:
  - bobot dan ramalan ensemble, persamaan (2)                model_dasar.gabung_ensemble
  - metrik, uji arah, DM, dan Clark-West, persamaan (3)-(8)  evaluasi.py
  - GARCH, FHS, drift, VaR, CVaR, persamaan (9)-(12)         risiko.py, periode validasi dan uji
  - Kupiec dan Christoffersen, persamaan (13)-(15)           evaluasi.uji_var

Setiap angka dibandingkan dengan angka tercetak di artikel pada ketelitian yang sama
(misalnya MAPE empat desimal). Kesimpulan SAMA hanya keluar kalau semuanya cocok, dan
hanya saat itu berkas berikut ditulis ke hasil/:
  risiko_harian_validasi.csv   deret risiko periode validasi, untuk /api/validasi/kupiec?periode=validasi
  tabel_uji_var.csv            Tabel 7 lengkap kedua periode

Jalankan:  python -m skripsi_server.hitung_ulang_artikel > hasil/bukti_rumus_artikel.txt
"""
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import evaluasi as E
from . import model_dasar, risiko
from . import pengaturan as P
from .periksa_kesamaan import AMBANG_VAR_FHS, AMBANG_VAR_HS

URUTAN_MODEL = ["LSTM", "GRU", "XGBoost", "Ensemble", "ARIMA", "Naive"]
P_HARAPAN = 1 - P.TINGKAT_KEPERCAYAAN

# ---------------- angka tercetak di artikel ----------------
# Tabel 4: MAPE (4 desimal), RMSE, MAE, DA (2 desimal). DA naive tidak berlaku.
ARTIKEL_TABEL_4 = {
    "BTCUSDT": {"LSTM": (1.4370, 2010.82, 1478.10, 51.82), "GRU": (1.4457, 2016.20, 1488.10, 47.45),
                "XGBoost": (1.4335, 2009.78, 1473.14, 50.73), "Ensemble": (1.4356, 2007.92, 1476.26, 49.27),
                "ARIMA": (1.4350, 2012.24, 1477.25, 50.00), "Naive": (1.4359, 2006.34, 1477.50, None)},
    "ETHUSDT": {"LSTM": (2.5941, 122.41, 83.08, 50.36), "GRU": (2.5956, 122.44, 83.12, 50.00),
                "XGBoost": (2.5891, 122.26, 83.03, 51.09), "Ensemble": (2.5911, 122.30, 83.03, 51.82),
                "ARIMA": (2.6143, 123.17, 83.63, 50.73), "Naive": (2.5935, 122.44, 83.06, None)},
    "BNBUSDT": {"LSTM": (1.8277, 26.50, 16.15, 55.84), "GRU": (1.8282, 26.50, 16.15, 55.84),
                "XGBoost": (1.8214, 26.51, 16.09, 56.20), "Ensemble": (1.8252, 26.50, 16.12, 55.84),
                "ARIMA": (1.8434, 26.98, 16.27, 55.47), "Naive": (1.8324, 26.42, 16.20, None)},
}
# Tabel 5: (statistik, nilai-p), tiga desimal. CW untuk model dasar, DM untuk ARIMA dan naive.
ARTIKEL_TABEL_5 = {
    "LSTM": {"BTCUSDT": (0.866, 0.193), "ETHUSDT": (0.795, 0.213), "BNBUSDT": (0.156, 0.438)},
    "GRU": {"BTCUSDT": (1.632, 0.051), "ETHUSDT": (1.105, 0.135), "BNBUSDT": (0.158, 0.437)},
    "XGBoost": {"BTCUSDT": (0.881, 0.189), "ETHUSDT": (0.301, 0.382), "BNBUSDT": (0.292, 0.385)},
    "ARIMA": {"BTCUSDT": (-0.403, 0.687), "ETHUSDT": (-1.425, 0.154), "BNBUSDT": (-1.898, 0.058)},
    "Naive": {"BTCUSDT": (0.217, 0.828), "ETHUSDT": (-0.432, 0.666), "BNBUSDT": (0.353, 0.724)},
}
# Tabel 6: rata-rata, minimum, maksimum bobot harian data uji, tiga desimal.
ARTIKEL_TABEL_6 = {
    "BTCUSDT": {"LSTM": (0.334, 0.327, 0.341), "GRU": (0.331, 0.323, 0.338), "XGBoost": (0.335, 0.323, 0.347)},
    "ETHUSDT": {"LSTM": (0.333, 0.327, 0.338), "GRU": (0.333, 0.327, 0.337), "XGBoost": (0.334, 0.325, 0.346)},
    "BNBUSDT": {"LSTM": (0.333, 0.330, 0.338), "GRU": (0.333, 0.329, 0.338), "XGBoost": (0.334, 0.325, 0.337)},
}
# Tabel 7: pelanggaran, LR_POF (p), LR_ind (p), LR_cc (p) tiga desimal, rata-rata VaR dua desimal.
ARTIKEL_TABEL_7 = {
    "uji": {"HS": (11, 0.599, 0.439, 0.575, 0.448, 1.174, 0.556, 4.23),
            "FHS": (12, 0.231, 0.631, 0.375, 0.540, 0.606, 0.739, 4.18),
            "FHS + drift": (14, 0.007, 0.934, 0.111, 0.739, 0.118, 0.943, 4.04)},
    "validasi": {"HS": (18, 1.299, 0.254, 2.613, 0.106, 3.911, 0.141, 4.24),
                 "FHS": (18, 1.299, 0.254, 2.613, 0.106, 3.911, 0.141, 4.65),
                 "FHS + drift": (19, 1.936, 0.164, 4.751, 0.029, 6.688, 0.035, 4.49)},
}
# angka di teks Hasil dan Pembahasan
ARTIKEL_CVAR_UJI = {"HS": 6.05, "FHS": 6.04, "FHS + drift": 5.89}
ARTIKEL_KEPARAHAN = {("uji", "HS"): 1.99, ("uji", "FHS"): 1.95, ("uji", "FHS + drift"): 1.80,
                     ("validasi", "HS"): 1.93, ("validasi", "FHS"): 1.67}
ARTIKEL_KUANTIL = {("uji", "HS"): 0.299, ("uji", "FHS"): 0.303, ("uji", "FHS + drift"): 0.302,
                   ("validasi", "HS"): 0.339, ("validasi", "FHS"): 0.343}
ARTIKEL_DITERIMA = {"uji": {"HS": True, "FHS": True, "FHS + drift": True},
                    "validasi": {"HS": True, "FHS": True, "FHS + drift": False}}
ARTIKEL_PERSISTENSI_GARCH = {"BTCUSDT": 0.977, "ETHUSDT": 0.983, "BNBUSDT": 0.998}
ARTIKEL_MDD_UJI = (-35.26, "2025-10-08", "2025-11-21")


class Pencatat:
    """Kumpulkan hasil pencocokan, satu baris per angka."""

    def __init__(self):
        self.baris = []
        self.catatan = []

    def catat(self, teks):
        """Hal yang perlu diketahui tentang naskah artikel, bukan perbedaan rumus."""
        self.catatan.append(teks)

    def cocok(self, nama, hitung, artikel, desimal):
        if artikel is None or hitung is None:
            lolos = artikel is None and hitung is None
        else:
            lolos = abs(hitung - artikel) <= 0.5 * 10 ** -desimal + 1e-9
        self.baris.append((nama, hitung, artikel, lolos))
        return lolos

    def paling_besar(self, nama, hitung, batas, desimal):
        """Untuk kalimat artikel berbentuk 'tidak lebih dari'."""
        self.baris.append((nama, hitung, f"<= {batas}", hitung <= batas + 0.5 * 10 ** -desimal))

    def sama(self, nama, hitung, artikel):
        self.baris.append((nama, hitung, artikel, hitung == artikel))

    def cetak_bagian(self, judul, mulai):
        print(f"\n{judul}")
        for nama, h, a, lolos in self.baris[mulai:]:
            tampil = f"{h:.6f}" if isinstance(h, float) else str(h)
            print(f"  [{'COCOK' if lolos else 'BEDA '}] {nama}: hitung {tampil}, artikel {a}")
        return len(self.baris)

    @property
    def semua_cocok(self):
        return all(b[3] for b in self.baris)


def muat_penelitian():
    o = P.FOLDER_OLAHAN_PENELITIAN
    prediksi = pd.read_csv(o / "prediksi.csv", parse_dates=["tanggal"])
    ens_riset = pd.read_csv(o / "ensemble.csv", parse_dates=["tanggal"])
    fitur = pd.read_csv(o / "fitur.csv", parse_dates=["tanggal"], usecols=["tanggal", "pair", "return", "target_return"])
    return prediksi, ens_riset, fitur


def hitung_ensemble(prediksi, ens_riset, c):
    """Persamaan (2) dengan fungsi yang sama yang dipakai batch harian."""
    dasar = prediksi[prediksi["model"].isin(P.MODEL_DASAR)]
    bobot, ens = model_dasar.gabung_ensemble(dasar)
    bagian = ens_riset[["tanggal", "pair", "bagian"]]
    ens = ens.merge(bagian, on=["tanggal", "pair"])
    bobot = bobot.merge(bagian, on=["tanggal", "pair"])
    g = ens.merge(ens_riset[["tanggal", "pair", "ramal_close"]], on=["tanggal", "pair"], suffixes=("", "_riset"))
    beda = float(((g["ramal_close"] - g["ramal_close_riset"]).abs() / g["ramal_close_riset"]).max())
    c.sama(f"ramalan ensemble validasi dan uji terbentuk ({len(g)} baris)", len(g), len(ens_riset))
    c.cocok("beda relatif terbesar dengan ensemble.csv", beda, 0.0, 9)
    return bobot, ens


def periksa_tabel_4_5_6(prediksi, ens, bobot, c):
    uji = pd.concat([prediksi[prediksi["bagian"] == "uji"], ens[ens["bagian"] == "uji"]], ignore_index=True)
    p_dm_dasar, p_dm_rata = [], []
    for pair, model_artikel in ARTIKEL_TABEL_4.items():
        g = uji[uji["pair"] == pair]
        lebar = g.pivot_table(index="tanggal", columns="model", values="ramal_close").sort_index()
        info = g[g["model"] == "Naive"].set_index("tanggal").reindex(lebar.index)
        a, h = info["close_sebenarnya"].to_numpy(float), info["close_hari_ini"].to_numpy(float)
        for model in URUTAN_MODEL:
            f = lebar[model].to_numpy(float)
            mape_a, rmse_a, mae_a, da_a = model_artikel[model]
            c.cocok(f"Tabel 4 {pair} {model} MAPE", E.mape(a, f), mape_a, 4)
            c.cocok(f"Tabel 4 {pair} {model} RMSE", E.rmse(a, f), rmse_a, 2)
            c.cocok(f"Tabel 4 {pair} {model} MAE", E.mae(a, f), mae_a, 2)
            c.cocok(f"Tabel 4 {pair} {model} DA", None if model == "Naive" else E.akurasi_arah(a, f, h), da_a, 2)

        fe = lebar["Ensemble"].to_numpy(float)
        for lawan, per_pair in ARTIKEL_TABEL_5.items():
            fb = lebar[lawan].to_numpy(float)
            stat, p = E.uji_cw(a, fe, fb) if lawan in P.MODEL_DASAR else E.uji_dm(a, fe, fb)
            uji_nama = "CW" if lawan in P.MODEL_DASAR else "DM"
            c.cocok(f"Tabel 5 {pair} Ensemble vs {lawan} ({uji_nama}) statistik", stat, per_pair[pair][0], 3)
            c.cocok(f"Tabel 5 {pair} Ensemble vs {lawan} ({uji_nama}) nilai-p", p, per_pair[pair][1], 3)

        # DM dua sisi terhadap model dasar, karena sifat bersarangnya hanya mendekati
        p_dm_dasar += [E.uji_dm(a, fe, lebar[m].to_numpy(float))[1] for m in P.MODEL_DASAR]
        # pembanding rata-rata sederhana dengan bobot tetap sepertiga
        rata = lebar[P.MODEL_DASAR].mean(axis=1).to_numpy(float)
        c.cocok(f"MAPE ensemble = MAPE rata-rata sederhana {pair} (4 desimal)",
                round(E.mape(a, fe), 4), round(E.mape(a, rata), 4), 4)
        c.paling_besar(f"rata-rata selisih harian ensemble vs rata-rata sederhana {pair} (% harga)",
                       float(np.mean(np.abs(fe - rata) / rata) * 100), 0.0007, 4)
        p_dm_rata.append(E.uji_dm(a, fe, rata)[1])

        if pair == "BNBUSDT":
            c.cocok("uji binomial DA ensemble BNB/USDT nilai-p", E.uji_arah_binomial(a, fe, h)[2], 0.030, 3)

        b = bobot[(bobot["pair"] == pair) & (bobot["bagian"] == "uji")]
        for m in P.MODEL_DASAR:
            rata, mn, mx = ARTIKEL_TABEL_6[pair][m]
            c.cocok(f"Tabel 6 {pair} {m} rata-rata", float(b[m].mean()), rata, 3)
            c.cocok(f"Tabel 6 {pair} {m} minimum", float(b[m].min()), mn, 3)
            c.cocok(f"Tabel 6 {pair} {m} maksimum", float(b[m].max()), mx, 3)

    c.cocok("DM dua sisi ensemble vs model dasar, nilai-p terkecil", min(p_dm_dasar), 0.175, 3)
    # artikel mencetak 0,959. Nilai tepatnya 0,95848: tiga desimalnya 0,958, dan 0,959 muncul
    # karena 0,9585 (empat desimal di lembar jawaban reviewer) dibulatkan sekali lagi
    c.cocok("DM dua sisi ensemble vs model dasar, nilai-p terbesar (4 desimal)", max(p_dm_dasar), 0.9585, 4)
    tepat = f"{max(p_dm_dasar):.5f}".replace(".", ",")
    c.catat(f"Artikel menulis nilai-p DM dua sisi terbesar 0,959. Nilai tepatnya {tepat} "
            "(BNB/USDT, ensemble vs LSTM), jadi tiga desimalnya 0,958. Selisihnya hanya pembulatan ganda "
            "dari 0,9585 dan tidak mengubah kesimpulan.")
    c.cocok("DM ensemble vs rata-rata sederhana, nilai-p terkecil", min(p_dm_rata), 0.302, 3)
    c.cocok("DM ensemble vs rata-rata sederhana, nilai-p terbesar", max(p_dm_rata), 0.896, 3)

    g = ens[ens["bagian"] == "uji"]
    k, n, p_arah = E.uji_arah_binomial(g["close_sebenarnya"], g["ramal_close"], g["close_hari_ini"])
    c.cocok("DA ensemble gabungan 822 hari", k / n * 100, 52.31, 2)
    c.cocok("DA ensemble gabungan nilai-p", p_arah, 0.098, 3)


def hitung_risiko(fitur, ens, c):
    """Persamaan (9) sampai (12) dengan fungsi risiko.py, untuk periode validasi dan uji."""
    pairs = sorted(P.PAIR_PENELITIAN)
    ret = fitur.pivot(index="tanggal", columns="pair", values="return")[pairs].sort_index()
    ret_besok = fitur.pivot(index="tanggal", columns="pair", values="target_return")[pairs].sort_index()
    mu =ens.pivot(index="tanggal", columns="pair", values="ramal_persen")[pairs] / 100
    alokasi = np.full(len(pairs), 1 / len(pairs))

    titik, par, ragam = risiko.siapkan_garch(ret)
    awal = titik[0]
    for p in pairs:
        persistensi = par[(p, awal)]["alpha"] + par[(p, awal)]["beta"]
        c.cocok(f"persistensi GARCH data latih {p} (alpha + beta)", persistensi, ARTIKEL_PERSISTENSI_GARCH[p], 3)

    deret = {}
    for periode in ("validasi", "uji"):
        tanggal = sorted(ens.loc[ens["bagian"] == periode, "tanggal"].unique())
        baris = []
        for t in tanggal:
            t = pd.Timestamp(t)
            b = risiko.bahan_hari(ret, mu.loc[t].to_numpy(), t, titik, ragam)
            h, _ = risiko.hitung_portofolio(b, alokasi, 1.0, P_HARAPAN)
            isi = {"tanggal": t, "tanggal_dinilai": t + pd.Timedelta(days=1), "titik_estimasi": b["titik_estimasi"],
                   "mu_p": float(b["mu"] @ alokasi)}
            for v in P.VARIAN:
                isi[f"VaR {v}"] = h[v]["var_persen"] / 100
                isi[f"CVaR {v}"] = h[v]["cvar_persen"] / 100
            isi["return_sebenarnya"] = float(ret_besok.loc[t].to_numpy() @ alokasi)
            baris.append(isi)
        d = pd.DataFrame(baris)
        for v in P.VARIAN:
            d[f"langgar {v}"] = d["return_sebenarnya"] < -d[f"VaR {v}"]
        deret[periode] = d

    # deret uji harus sama dengan hasil notebook 05 yang dipakai API selama ini
    lama = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "risiko_harian.csv", parse_dates=["tanggal"])
    g = deret["uji"].merge(lama, on="tanggal", suffixes=("", "_nb05"))
    c.sama("hari uji yang bertumpuk dengan risiko_harian.csv", len(g), len(lama))
    for v in P.VARIAN:
        # ambang sama dengan periksa_kesamaan: optimasi GARCH dijalankan ulang, jadi FHS boleh sedikit berbeda
        ambang = AMBANG_VAR_HS if v == "HS" else AMBANG_VAR_FHS
        beda = float((g[f"VaR {v}"] - g[f"VaR {v}_nb05"]).abs().max() * 100)
        c.paling_besar(f"VaR {v} uji vs risiko_harian.csv, beda terbesar (poin persen)", beda, ambang, 12)
        c.sama(f"hari pelanggaran {v} uji sama dengan risiko_harian.csv",
               bool((g[f"langgar {v}"] == g[f"langgar {v}_nb05"]).all()), True)

    tgl_uji = pd.DatetimeIndex(deret["uji"]["tanggal"])
    nilai = risiko.nilai_portofolio(ret.loc[tgl_uji], alokasi)
    m, a, z = risiko.mdd(nilai.to_numpy())
    c.cocok("MDD portofolio acuan data uji (%)", m, ARTIKEL_MDD_UJI[0], 2)
    c.sama("MDD puncak", str(nilai.index[a].date()), ARTIKEL_MDD_UJI[1])
    c.sama("MDD lembah", str(nilai.index[z].date()), ARTIKEL_MDD_UJI[2])
    return deret


def periksa_tabel_7(deret, c):
    baris = []
    for periode, d in deret.items():
        for v in P.VARIAN:
            u = E.uji_var(d["return_sebenarnya"], d[f"VaR {v}"], P_HARAPAN)
            x, lr_pof, p_pof, lr_ind, p_ind, lr_cc, p_cc, var_rata = ARTIKEL_TABEL_7[periode][v]
            awalan = f"Tabel 7 {periode} {v}"
            c.sama(f"{awalan} pelanggaran", u["pelanggaran"], x)
            c.cocok(f"{awalan} LR_POF", u["lr_pof"], lr_pof, 3)
            c.cocok(f"{awalan} p_POF", u["p_pof"], p_pof, 3)
            c.cocok(f"{awalan} LR_ind", u["lr_ind"], lr_ind, 3)
            c.cocok(f"{awalan} p_ind", u["p_ind"], p_ind, 3)
            c.cocok(f"{awalan} LR_cc", u["lr_cc"], lr_cc, 3)
            c.cocok(f"{awalan} p_cc", u["p_cc"], p_cc, 3)
            c.cocok(f"{awalan} rata-rata VaR (%)", u["rata_var_persen"], var_rata, 2)
            c.sama(f"{awalan} diterima (lolos ketiga uji)", u["diterima"], ARTIKEL_DITERIMA[periode][v])
            if (periode, v) in ARTIKEL_KEPARAHAN:
                c.cocok(f"{awalan} keparahan pelanggaran (%)", u["keparahan_persen"], ARTIKEL_KEPARAHAN[(periode, v)], 2)
                c.cocok(f"{awalan} kerugian kuantil (poin persen)", u["kerugian_kuantil"], ARTIKEL_KUANTIL[(periode, v)], 3)
            rata_cvar = float(d[f"CVaR {v}"].mean() * 100)
            if periode == "uji":
                c.cocok(f"{awalan} rata-rata CVaR (%)", rata_cvar, ARTIKEL_CVAR_UJI[v], 2)
            baris.append({
                "Periode": periode, "Mulai": str(d["tanggal"].min().date()), "Selesai": str(d["tanggal"].max().date()),
                "Varian": v, "n": u["n"], "Pelanggaran": u["pelanggaran"], "Diharapkan": u["diharapkan"],
                "Proporsi (%)": u["proporsi_persen"], "LR_POF": u["lr_pof"], "p_POF": u["p_pof"],
                "LR_ind": u["lr_ind"], "p_ind": u["p_ind"], "LR_cc": u["lr_cc"], "p_cc": u["p_cc"],
                "Lolos Kupiec": u["lolos"]["kupiec"], "Lolos independensi": u["lolos"]["independensi"],
                "Lolos cakupan bersyarat": u["lolos"]["cakupan_bersyarat"], "Diterima": u["diterima"],
                "Rata-rata VaR (%)": u["rata_var_persen"], "Rata-rata CVaR (%)": rata_cvar,
                "Keparahan pelanggaran (%)": u["keparahan_persen"],
                "Kerugian kuantil (poin persen)": u["kerugian_kuantil"],
            })
    return pd.DataFrame(baris)


def main():
    for f in ("prediksi.csv", "ensemble.csv", "fitur.csv"):
        if not (P.FOLDER_OLAHAN_PENELITIAN / f).exists():
            print(f"berkas penelitian tidak ada: {P.FOLDER_OLAHAN_PENELITIAN / f}")
            return 1
    print(f"Waktu pemeriksaan : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print("Artikel           : Equivalent: Jurnal Ilmiah Sosial Teknik (2026), Tabel 4 sampai 7")
    # jalur relatif, supaya berkas bukti tidak memuat nama pengguna komputer
    folder = P.FOLDER_OLAHAN_PENELITIAN
    print(f"Data penelitian   : {folder.relative_to(P.AKAR) if folder.is_relative_to(P.AKAR) else folder.name}")

    c = Pencatat()
    prediksi, ens_riset, fitur = muat_penelitian()
    i = 0
    bobot, ens = hitung_ensemble(prediksi, ens_riset, c)
    i = c.cetak_bagian("PERSAMAAN (2): ENSEMBLE DIHITUNG ULANG DENGAN model_dasar.gabung_ensemble", i)
    periksa_tabel_4_5_6(prediksi, ens, bobot, c)
    i = c.cetak_bagian("PERSAMAAN (3)-(8): TABEL 4, 5, DAN 6", i)
    deret = hitung_risiko(fitur, ens, c)
    i = c.cetak_bagian("PERSAMAAN (9)-(12): GARCH, FHS, DRIFT, VaR, CVaR, MDD", i)
    tabel = periksa_tabel_7(deret, c)
    c.cetak_bagian("PERSAMAAN (13)-(15): TABEL 7, KUPIEC DAN CHRISTOFFERSEN", i)

    if c.catatan:
        print("\nCATATAN UNTUK NASKAH ARTIKEL")
        for teks in c.catatan:
            print(f"  - {teks}")

    jumlah_beda = sum(not b[3] for b in c.baris)
    print(f"\n{len(c.baris)} angka diperiksa, {jumlah_beda} berbeda.")
    if not c.semua_cocok:
        print("BERBEDA: berkas hasil tidak ditulis. Lihat baris BEDA di atas.")
        return 1

    simpan = deret["validasi"].copy()
    for k in ("tanggal", "tanggal_dinilai", "titik_estimasi"):
        simpan[k] = pd.to_datetime(simpan[k]).dt.strftime("%Y-%m-%d")
    simpan.to_csv(P.FOLDER_HASIL_PENELITIAN / "risiko_harian_validasi.csv", index=False)
    tabel.to_csv(P.FOLDER_HASIL_PENELITIAN / "tabel_uji_var.csv", index=False)
    print("SAMA: kode server menghasilkan angka Tabel 4 sampai 7 artikel.")
    print("ditulis: hasil/risiko_harian_validasi.csv, hasil/tabel_uji_var.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
