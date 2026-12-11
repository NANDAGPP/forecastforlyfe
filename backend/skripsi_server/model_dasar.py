"""Muat model hasil notebook 03 dan buat ramalan.

Model tidak dilatih ulang di sini (Batasan Masalah subbab 1.3). Yang dilakukan
hanya inferensi.
"""
import pickle

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import xgboost as xgb

from . import pengaturan as P


class ModelDeret(nn.Module):
    """Sama persis dengan kelas di notebook 03, supaya bobotnya bisa dimuat."""

    def __init__(self, n_fitur, jenis="lstm", unit=64, dropout=0.2):
        super().__init__()
        lapisan = nn.LSTM if jenis == "lstm" else nn.GRU
        self.inti = lapisan(n_fitur, unit, num_layers=1, batch_first=True)
        self.buang = nn.Dropout(dropout)
        self.keluar = nn.Linear(unit, 1)

    def forward(self, x):
        keluaran, _ = self.inti(x)
        return self.keluar(self.buang(keluaran[:, -1, :])).squeeze(-1)


def pair_tersedia():
    """Pair yang berkas modelnya lengkap di FOLDER_MODEL."""
    ada = []
    for p in P.PAIR_PENELITIAN:
        berkas = [f"lstm_{p}.pt", f"gru_{p}.pt", f"xgb_{p}.json", f"scaler_{p}.pkl"]
        if all((P.FOLDER_MODEL / b).exists() for b in berkas):
            ada.append(p)
    return ada


class PaketModel:
    def __init__(self, pair):
        self.pair = pair
        with open(P.FOLDER_MODEL / f"scaler_{pair}.pkl", "rb") as f:
            self.scaler = pickle.load(f)
        n = len(P.FITUR)
        self.nn = {}
        for jenis in ["lstm", "gru"]:
            m = ModelDeret(n, jenis, P.UNIT_TERSEMBUNYI, P.DROPOUT)
            m.load_state_dict(torch.load(P.FOLDER_MODEL / f"{jenis}_{pair}.pt", map_location="cpu"))
            m.eval()
            self.nn[jenis.upper()] = m
        self.xgb = xgb.XGBRegressor()
        self.xgb.load_model(P.FOLDER_MODEL / f"xgb_{pair}.json")

    def ramal(self, fitur_pair, tanggal_diramal):
        """Ramalan persen perubahan harga besok untuk setiap tanggal yang diminta.

        fitur_pair: tabel fitur satu pair (belum diskalakan), urut tanggal.
        tanggal_diramal: daftar tanggal t; ramalan untuk close t+1.
        """
        d = fitur_pair.dropna(subset=P.FITUR).sort_values("tanggal").reset_index(drop=True)
        X = self.scaler.transform(d[P.FITUR]).astype(np.float32)
        posisi = {t: i for i, t in enumerate(d["tanggal"])}

        baris = []
        idx_ok = [posisi[t] for t in tanggal_diramal if t in posisi and posisi[t] >= P.PANJANG_JENDELA - 1]
        if not idx_ok:
            return pd.DataFrame()
        jendela = np.stack([X[i - P.PANJANG_JENDELA + 1: i + 1] for i in idx_ok])
        with torch.no_grad():
            hasil = {k: m(torch.tensor(jendela)).numpy() for k, m in self.nn.items()}
        hasil["XGBoost"] = self.xgb.predict(X[idx_ok])

        for j, i in enumerate(idx_ok):
            c = float(d.loc[i, "close"])
            for model in P.MODEL_DASAR:
                r = float(hasil[model][j])
                baris.append({
                    "tanggal": d.loc[i, "tanggal"], "pair": self.pair, "model": model,
                    "close_hari_ini": c, "ramal_persen": r, "ramal_close": c * (1 + r / 100),
                    "close_sebenarnya": d.loc[i, "target_close"],
                })
        return pd.DataFrame(baris)


def gabung_ensemble(prediksi):
    """Bobot kebalikan MAPE dengan jendela t-30 sampai t-1, sama dengan notebook 04.

    Hari yang jendelanya belum penuh 30 hari tidak diberi ramalan ensemble.
    """
    baris_bobot, baris_ens = [], []
    for pair, g in prediksi.groupby("pair"):
        lebar = g.pivot_table(index="tanggal", columns="model", values="ramal_close").sort_index()
        info = g[g["model"] == "LSTM"].set_index("tanggal")[["close_hari_ini", "close_sebenarnya"]].reindex(lebar.index)
        aktual = info["close_sebenarnya"].to_numpy(dtype=float)
        for i in range(P.JENDELA_BOBOT, len(lebar)):
            a = aktual[i - P.JENDELA_BOBOT:i]
            if np.isnan(a).any():
                continue
            mape = {m: np.mean(np.abs((a - lebar[m].to_numpy()[i - P.JENDELA_BOBOT:i]) / a)) * 100
                    for m in P.MODEL_DASAR}
            balik = {m: 1 / (mape[m] + P.EPSILON) for m in P.MODEL_DASAR}
            tot = sum(balik.values())
            bobot = {m: balik[m] / tot for m in P.MODEL_DASAR}
            t = lebar.index[i]
            c = float(info.loc[t, "close_hari_ini"])
            ramal = sum(bobot[m] * lebar.loc[t, m] for m in P.MODEL_DASAR)
            baris_bobot.append({"tanggal": t, "pair": pair, **bobot,
                                **{f"mape_{m}": mape[m] for m in P.MODEL_DASAR}})
            baris_ens.append({"tanggal": t, "pair": pair, "model": "Ensemble", "close_hari_ini": c,
                              "ramal_close": ramal, "ramal_persen": (ramal / c - 1) * 100,
                              "close_sebenarnya": info.loc[t, "close_sebenarnya"]})
    return pd.DataFrame(baris_bobot), pd.DataFrame(baris_ens)
