"""Proses batch harian. Dijalankan sekali sehari, setelah candle harian Binance ditutup (00:05 UTC).

Urutannya mengikuti subbab 3.5.7:
  1. ambil data OHLCV dan indeks sentimen
  2. praproses dan rekayasa fitur
  3. inferensi LSTM, GRU, XGBoost
  4. hitung ulang bobot ensemble
  5. hitung tiga varian ukuran risiko untuk portofolio acuan
  6. simpan semuanya ke basis data, lalu catat keberhasilannya di log_batch

Semua dihitung ulang dari data lengkap setiap kali jalan. Karena model dan
rumusnya tetap, hasil untuk hari-hari lama selalu sama, jadi aman ditimpa.

Cara menjalankan:  python -m skripsi_server.batch_harian
"""
import sys
import traceback
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import ambil_data, basis_data as bd, model_dasar, risiko
from . import pengaturan as P
from .fitur import susun_fitur

TANGGAL_MULAI_PENELITIAN = pd.Timestamp("2021-01-01")


def _log(pesan):
    print(f"[{datetime.now(timezone.utc):%H:%M:%S}] {pesan}", flush=True)


def tentukan_kurs():
    """Kurs untuk batch ini. Tidak pernah melempar galat: kurs hanya untuk tampilan,
    jadi Indodax yang bermasalah tidak boleh menggagalkan ramalan harian."""
    try:
        return ambil_data.ambil_kurs(), bd.SUMBER_KURS_ASLI
    except Exception as e:  # noqa: BLE001
        _log(f"kurs Indodax gagal ({type(e).__name__}: {e}), memakai pengganti")
    lama = bd.kurs_terakhir()
    if lama is not None:
        # tanggal asal ikut dicatat supaya kurs yang sudah lama bisa dikenali
        return float(lama["kurs"]), f"kurs tersimpan {lama['tanggal']}"
    try:
        cadangan = float(P.KURS_USDT_IDR_CADANGAN)
        if np.isfinite(cadangan) and cadangan > 0:
            return cadangan, "KURS_USDT_IDR_CADANGAN"
    except (TypeError, ValueError):
        pass
    _log("PERINGATAN: belum ada kurs sama sekali. Isi KURS_USDT_IDR_CADANGAN di .env")
    return None, None


def simpan_hasil(h):
    """Seluruh penyimpanan batch dalam satu transaksi. Kalau satu langkah gagal, semua
    tabel kembali seperti sebelum batch dan dasbor tetap menampilkan hasil terakhir."""
    with bd.transaksi() as k:
        bd.ganti_semua(k, "harga_harian", h["harga"])
        bd.ganti_semua(k, "sentimen_harian", h["sentimen"])
        bd.ganti_rentang(k, "prediksi_harian", h["prediksi"])
        bd.ganti_rentang(k, "bobot_harian", h["bobot"])
        bd.ganti_rentang(k, "risiko_harian", h["risiko"])
        bd.ganti_semua(k, "parameter_garch", h["garch"])
        bd.ganti_semua(k, "mdd", h["mdd"])
        if h["kurs"] is not None:
            bd.simpan_kurs(k, h["tanggal_kurs"], h["kurs"], h["sumber_kurs"])
        bd.simpan_keadaan(k, "ringkasan", h["ringkasan"])
        bd.simpan_keadaan(k, "bahan_risiko", h["bahan_risiko"])


def jalankan():
    mulai = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sumber, tanggal_data = None, None
    try:
        tersedia = model_dasar.pair_tersedia()
        if not tersedia:
            raise RuntimeError(f"berkas model tidak ditemukan di {P.FOLDER_MODEL}")
        pairs = bd.pair_aktif(tersedia)
        if not pairs:
            raise RuntimeError("tidak ada pair aktif yang punya model")
        konf = bd.konfigurasi()
        nilai = konf["nilai_portofolio"]
        _log(f"pair: {pairs}, nilai portofolio ilustratif Rp{nilai:,.0f}")

        # 1. data
        ohlcv, sentimen, sumber = ambil_data.ambil_semua(pairs)
        _log(f"data dari {sumber}: {len(ohlcv)} baris OHLCV, {len(sentimen)} baris sentimen")

        # 2. fitur
        fitur = susun_fitur(ohlcv, sentimen)
        akhir_tiap_pair = fitur.groupby("pair")["tanggal"].max()
        T = akhir_tiap_pair.min()
        tanggal_data = T.strftime("%Y-%m-%d")
        fitur = fitur[fitur["tanggal"] <= T]
        _log(f"hari data terakhir yang lengkap: {tanggal_data}")

        # 3. inferensi untuk hari-hari terakhir (riwayat + jendela bobot)
        semua_tgl = sorted(fitur["tanggal"].unique())
        butuh = P.HARI_RIWAYAT + P.JENDELA_BOBOT + 1
        tgl_hitung = [pd.Timestamp(t) for t in semua_tgl[-butuh:]]
        prediksi = []
        for p in pairs:
            paket = model_dasar.PaketModel(p)
            prediksi.append(paket.ramal(fitur[fitur["pair"] == p], tgl_hitung))
        prediksi = pd.concat(prediksi, ignore_index=True)

        # 4. bobot ensemble
        bobot, ens = model_dasar.gabung_ensemble(prediksi)
        batas_riwayat = pd.Timestamp(semua_tgl[-P.HARI_RIWAYAT])
        semua_pred = pd.concat([prediksi, ens], ignore_index=True)
        semua_pred = semua_pred[semua_pred["tanggal"] >= batas_riwayat].copy()
        semua_pred["tanggal_target"] = semua_pred["tanggal"] + pd.Timedelta(days=1)
        bobot = bobot[bobot["tanggal"] >= batas_riwayat]
        _log(f"ramalan ensemble terbaru: {len(ens[ens['tanggal'] == T])} pair")

        # 5. risiko portofolio acuan
        ret = fitur.pivot(index="tanggal", columns="pair", values="return")[pairs]
        ret = ret[ret.index >= TANGGAL_MULAI_PENELITIAN].dropna()
        ret_besok = fitur.pivot(index="tanggal", columns="pair", values="target_return")[pairs].reindex(ret.index)
        mu = ens.pivot(index="tanggal", columns="pair", values="ramal_persen")[pairs] / 100
        titik, par, ragam = risiko.siapkan_garch(ret)
        alokasi = np.full(len(pairs), 1 / len(pairs))

        baris_r, bahan_T = [], None
        for t in mu.dropna().index:
            if t < batas_riwayat or t not in ret.index:
                continue
            b = risiko.bahan_hari(ret, mu.loc[t].to_numpy(), t, titik, ragam)
            h, _ = risiko.hitung_portofolio(b, alokasi, nilai)
            nyata = ret_besok.loc[t].to_numpy() @ alokasi
            for v in P.VARIAN:
                baris_r.append({"tanggal": t, "tanggal_target": t + pd.Timedelta(days=1), "varian": v,
                                **h[v], "nilai_portofolio": nilai,
                                "tingkat_kepercayaan": P.TINGKAT_KEPERCAYAAN,
                                "return_sebenarnya": None if np.isnan(nyata) else float(nyata) * 100,
                                "langgar": None if np.isnan(nyata) else bool(nyata * 100 < -h[v]["var_persen"])})
            if t == T:
                bahan_T = b
        risiko_harian = pd.DataFrame(baris_r)
        if bahan_T is None:
            raise RuntimeError("bahan risiko untuk hari terakhir tidak terbentuk")

        tabel_par = pd.DataFrame([{"pair": k[0], "tanggal_estimasi": ret.index[k[1]], **v} for k, v in par.items()])

        baris_m = []
        for nama, awal in [("365 hari terakhir", T - pd.Timedelta(days=364)), ("sejak 2021", TANGGAL_MULAI_PENELITIAN)]:
            r = ret[ret.index >= awal]
            for p in pairs:
                hrg = fitur[(fitur["pair"] == p) & (fitur["tanggal"] >= awal)].set_index("tanggal")["close"]
                m, a, z = risiko.mdd(hrg.to_numpy())
                baris_m.append({"periode": nama, "objek": p, "mdd_persen": m,
                                "puncak": str(hrg.index[a].date()), "lembah": str(hrg.index[z].date())})
            v = risiko.nilai_portofolio(r, alokasi)
            m, a, z = risiko.mdd(v.to_numpy())
            baris_m.append({"periode": nama, "objek": "Portofolio acuan", "mdd_persen": m,
                            "puncak": str(v.index[a].date()), "lembah": str(v.index[z].date())})
        tabel_mdd = pd.DataFrame(baris_m)

        # ringkasan untuk dasbor
        ringkasan = {"tanggal_data": tanggal_data,
                     "tanggal_target": (T + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                     "dibuat": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "sumber": sumber, "pair": {}}
        for p in pairs:
            e_p = ens[ens["pair"] == p].set_index("tanggal")
            e_T = e_p.loc[T]
            sudah = e_p.dropna(subset=["close_sebenarnya"]).tail(P.JENDELA_BOBOT)
            mape30 = float(np.mean(np.abs((sudah["close_sebenarnya"] - sudah["ramal_close"]) / sudah["close_sebenarnya"])) * 100)
            b_T = bobot[(bobot["pair"] == p) & (bobot["tanggal"] == T)].iloc[0]
            per_model = prediksi[(prediksi["pair"] == p) & (prediksi["tanggal"] == T)].set_index("model")
            ringkasan["pair"][p] = {
                "close_hari_ini": float(e_T["close_hari_ini"]),
                "ramal_close": float(e_T["ramal_close"]),
                "ramal_persen": float(e_T["ramal_persen"]),
                "arah": "naik" if e_T["ramal_persen"] > 0 else ("turun" if e_T["ramal_persen"] < 0 else "datar"),
                "selisih": float(e_T["ramal_close"] - e_T["close_hari_ini"]),
                "mape_30_hari": mape30,
                "rentang_bawah": float(e_T["ramal_close"] * (1 - mape30 / 100)),
                "rentang_atas": float(e_T["ramal_close"] * (1 + mape30 / 100)),
                "model": {m: {"ramal_close": float(per_model.loc[m, "ramal_close"]),
                              "ramal_persen": float(per_model.loc[m, "ramal_persen"]),
                              "bobot": float(b_T[m])} for m in P.MODEL_DASAR},
            }
        sen = sentimen.dropna(subset=["fng"]).sort_values("tanggal")
        sen = sen[sen["tanggal"] <= T]
        ringkasan["sentimen"] = {"tanggal": str(sen.iloc[-1]["tanggal"].date()),
                                 "nilai": float(sen.iloc[-1]["fng"]), "kategori": sen.iloc[-1]["fng_kategori"]}
        ringkasan["risiko_acuan"] = {v: risiko_harian[(risiko_harian["tanggal"] == T) & (risiko_harian["varian"] == v)]
                                     .iloc[0][["var_persen", "cvar_persen", "var_rp", "cvar_rp"]].astype(float).to_dict()
                                     for v in P.VARIAN}

        # 6. simpan
        harga = ohlcv[ohlcv["tanggal"] >= T - pd.Timedelta(days=400)]
        sen_simpan = sen[sen["tanggal"] >= T - pd.Timedelta(days=400)]
        semua_pred["tanggal_target"] = semua_pred["tanggal_target"].dt.strftime("%Y-%m-%d")
        risiko_harian["tanggal_target"] = risiko_harian["tanggal_target"].dt.strftime("%Y-%m-%d")
        kurs, sumber_kurs = tentukan_kurs()
        _log(f"kurs USDT/IDR: {kurs} ({sumber_kurs})")
        simpan_hasil({
            "harga": harga.assign(tanggal=harga["tanggal"].dt.strftime("%Y-%m-%d")),
            "sentimen": sen_simpan.assign(tanggal=sen_simpan["tanggal"].dt.strftime("%Y-%m-%d")),
            "prediksi": semua_pred, "bobot": bobot, "risiko": risiko_harian,
            "garch": tabel_par.assign(tanggal_estimasi=tabel_par["tanggal_estimasi"].dt.strftime("%Y-%m-%d")),
            "mdd": tabel_mdd, "kurs": kurs, "tanggal_kurs": mulai[:10], "sumber_kurs": sumber_kurs,
            "ringkasan": ringkasan,
            "bahan_risiko": {
                "tanggal": tanggal_data, "pair": bahan_T["pair"],
                "tanggal_jendela": [d.strftime("%Y-%m-%d") for d in
                                    ret.index[ret.index.get_loc(T) - P.JENDELA_RISIKO + 1: ret.index.get_loc(T) + 1]],
                "close_terakhir": {p: float(ringkasan["pair"][p]["close_hari_ini"]) for p in pairs},
                "jendela": bahan_T["jendela"].tolist(), "z": bahan_T["z"].tolist(),
                "sigma_besok": bahan_T["sigma_besok"].tolist(), "mu": bahan_T["mu"].tolist(),
            },
        })

        bd.catat_log(mulai, "berhasil", tanggal_data, sumber,
                     f"{len(pairs)} pair, {len(semua_pred)} ramalan, {len(risiko_harian)} baris risiko")
        _log("selesai, tercatat di log_batch sebagai berhasil")
        return 0

    except Exception as e:  # noqa: BLE001
        bd.catat_log(mulai, "gagal", tanggal_data, sumber, f"{type(e).__name__}: {e}\n{traceback.format_exc()}")
        _log(f"GAGAL: {type(e).__name__}: {e}")
        _log("data lama di basis data tidak diubah, dasbor tetap menampilkan hasil terakhir")
        return 1


if __name__ == "__main__":
    sys.exit(jalankan())
