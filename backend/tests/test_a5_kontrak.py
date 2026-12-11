"""A5: bentuk JSON tiap endpoint sesuai kontrak, memakai data tiruan kecil.

Uji ini tidak membutuhkan berkas model. KF-12 sampai KF-14 membaca hasil penelitian asli.
"""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from skripsi_server import api, batch_harian, ticker
from skripsi_server import pengaturan as P

PAIR = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
KURS = 18000.0
CLOSE = {"BTCUSDT": 100.0, "ETHUSDT": 10.0, "BNBUSDT": 1.0}
TANGGAL = "2026-11-01"
ANGKA = (int, float)


def _ringkasan(kategori="Fear"):
    pair = {}
    for p, c in CLOSE.items():
        ramal = c * 1.01
        pair[p] = {"close_hari_ini": c, "ramal_close": ramal, "ramal_persen": 1.0, "arah": "naik", "selisih": ramal - c,
                   "mape_30_hari": 2.0, "rentang_bawah": ramal * 0.98, "rentang_atas": ramal * 1.02,
                   "model": {"LSTM": {"ramal_close": ramal, "ramal_persen": 1.0, "bobot": 0.5},
                             "GRU": {"ramal_close": ramal, "ramal_persen": 1.0, "bobot": 0.3},
                             "XGBoost": {"ramal_close": ramal, "ramal_persen": 1.0, "bobot": 0.2}}}
    return {"dibuat": "2026-11-02T00:06:00+00:00", "tanggal_data": TANGGAL, "tanggal_target": "2026-11-02",
            "sumber": "uji", "pair": pair, "sentimen": {"tanggal": TANGGAL, "nilai": 41.0, "kategori": kategori},
            "risiko_acuan": {"FHS + drift": {"var_persen": 4.0, "cvar_persen": 6.0, "var_rp": 4e6, "cvar_rp": 6e6}}}


def _bahan():
    jendela = np.random.default_rng(42).normal(0, 0.02, (250, 3))
    tanggal = pd.date_range(end=TANGGAL, periods=250).strftime("%Y-%m-%d").tolist()
    return {"tanggal": TANGGAL, "pair": PAIR, "tanggal_jendela": tanggal, "close_terakhir": CLOSE,
            "jendela": jendela.tolist(), "z": (jendela / 0.02).tolist(), "sigma_besok": [0.02] * 3, "mu": [0.001] * 3}


@pytest.fixture
def klien(db, tmp_path, monkeypatch):
    for p in PAIR:
        for nama in (f"lstm_{p}.pt", f"gru_{p}.pt", f"xgb_{p}.json", f"scaler_{p}.pkl"):
            (tmp_path / nama).touch()
    monkeypatch.setattr(P, "FOLDER_MODEL", tmp_path)
    monkeypatch.setattr(ticker, "_cache", {})
    hari = pd.date_range(end=TANGGAL, periods=200).strftime("%Y-%m-%d")
    harga = pd.concat([pd.DataFrame({"tanggal": hari, "pair": p, "close": np.linspace(c * 0.8, c, 200)})
                       for p, c in CLOSE.items()])
    sen = pd.DataFrame({"tanggal": pd.date_range(end=TANGGAL, periods=40).strftime("%Y-%m-%d"), "fng": 41.0})
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", _ringkasan())
        db.simpan_keadaan(k, "bahan_risiko", _bahan())
        db.simpan_kurs(k, "2026-11-02", KURS, "indodax")
        db.ganti_semua(k, "harga_harian", harga)
        db.ganti_semua(k, "sentimen_harian", sen)
    return TestClient(api.app)


def jenis(d, skema):
    """Kunci wajib ada dan bertipe sesuai kontrak. Kunci tambahan yang diizinkan boleh ada."""
    for k, t in skema.items():
        assert k in d, f"kunci {k} tidak ada"
        assert isinstance(d[k], t), f"{k} bertipe {type(d[k]).__name__}"
        assert not isinstance(d[k], bool) or t is bool


# ---------------- KF-02 ----------------

def test_pairs_bentuk_dan_urutan(klien):
    r = klien.get("/api/pairs").json()
    assert [(x["pair"], x["nama"]) for x in r["data"]] == [("BTCUSDT", "Bitcoin"), ("ETHUSDT", "Ethereum"), ("BNBUSDT", "BNB")]
    for x in r["data"]:
        jenis(x, {"pair": str, "nama": str, "harga": ANGKA, "perubahan_24j_persen": ANGKA, "diperbarui": str})


def test_pairs_memakai_ticker_kalau_ada(klien):
    ticker._cache["BTCUSDT"] = {"harga_usdt": 200.0, "perubahan_24j_persen": -1.82, "diperbarui": "2026-11-02T10:00:00+00:00"}
    x = klien.get("/api/pairs").json()["data"][0]
    assert x["harga"] == 200.0 * KURS
    assert x["perubahan_24j_persen"] == -1.82
    assert x["diperbarui"] == "2026-11-02T10:00:00+00:00"


def test_pairs_cache_kosong_memakai_dua_close_terakhir(klien):
    x = klien.get("/api/pairs").json()["data"][0]
    assert x["harga"] == 100.0 * KURS
    assert x["perubahan_24j_persen"] == pytest.approx((100.0 / (100.0 - 20.0 / 199) - 1) * 100)
    assert x["diperbarui"] == "2026-11-02T00:00:00Z"


def test_pairs_melewati_pair_nonaktif_dan_model_tidak_lengkap(klien, db, tmp_path):
    (tmp_path / "gru_BNBUSDT.pt").unlink()
    with db.transaksi() as k:
        db.ganti_semua(k, "pair_dipantau", pd.DataFrame({"pair": ["BTCUSDT", "ETHUSDT", "BNBUSDT"], "aktif": [1, 0, 1]}))
    assert [x["pair"] for x in klien.get("/api/pairs").json()["data"]] == ["BTCUSDT"]


# ---------------- KF-03 sampai KF-05 ----------------

def test_prediksi_bentuk_dan_rupiah(klien):
    r = klien.get("/api/prediksi/BTCUSDT").json()
    jenis(r, {"pair": str, "tanggal_prediksi": str, "harga_terakhir": ANGKA, "harga_prediksi": ANGKA, "arah": str,
              "selisih_absolut": ANGKA, "selisih_persen": ANGKA, "mape_30h": ANGKA, "rentang_bawah": ANGKA,
              "rentang_atas": ANGKA, "basis_rentang": str, "kurs_usdt_idr": ANGKA})
    assert r["harga_terakhir"] == 100.0 * KURS
    assert r["harga_prediksi"] == pytest.approx(101.0 * KURS)
    assert r["tanggal_prediksi"] == "2026-11-02"


@pytest.mark.parametrize("arah,selisih,persen", [("turun", -3.0, -3.0), ("datar", 0.0, 0.0)])
def test_arah_dan_selisih_mutlak(klien, db, arah, selisih, persen):
    r = _ringkasan()
    r["pair"]["BTCUSDT"].update(arah=arah, selisih=selisih, ramal_persen=persen)
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", r)
    j = klien.get("/api/prediksi/BTCUSDT").json()
    assert j["arah"] == arah
    assert j["selisih_absolut"] == abs(selisih) * KURS and j["selisih_persen"] == abs(persen)


def test_rincian_bentuk_dan_bobot_berjumlah_satu(klien):
    r = klien.get("/api/prediksi/BTCUSDT/rincian").json()
    jenis(r, {"pair": str, "tanggal_prediksi": str, "model": list, "ensemble": dict, "jendela_bobot": str})
    assert [m["nama"] for m in r["model"]] == ["LSTM", "GRU", "XGBoost"]
    for m in r["model"]:
        jenis(m, {"nama": str, "harga_prediksi": ANGKA, "bobot": ANGKA})
    assert abs(sum(m["bobot"] for m in r["model"]) - 1) <= 1e-9
    jenis(r["ensemble"], {"harga_prediksi": ANGKA})


# ---------------- KF-06 ----------------

@pytest.mark.parametrize("rentang", [30, 90, 180])
def test_harga_rentang_sah(klien, rentang):
    r = klien.get(f"/api/harga/BTCUSDT?rentang={rentang}").json()
    jenis(r, {"pair": str, "rentang_hari": int, "deret": list, "titik_prediksi": dict})
    assert r["rentang_hari"] == rentang and len(r["deret"]) == rentang
    jenis(r["deret"][0], {"tanggal": str, "penutupan": ANGKA})
    jenis(r["titik_prediksi"], {"tanggal": str, "harga": ANGKA, "rentang_bawah": ANGKA, "rentang_atas": ANGKA})
    assert r["deret"][-1] == {"tanggal": TANGGAL, "penutupan": 100.0 * KURS}


@pytest.mark.parametrize("rentang", ["0", "29", "31", "45", "181", "-30", "abc", "30.5"])
def test_harga_rentang_lain_ditolak(klien, rentang):
    r = klien.get(f"/api/harga/BTCUSDT?rentang={rentang}")
    assert r.status_code == 422
    assert r.json()["galat"] == "rentang_tidak_sah"


def test_harga_bawaan_90(klien):
    assert klien.get("/api/harga/BTCUSDT").json()["rentang_hari"] == 90


# ---------------- KF-07 dan KF-08 ----------------

def test_risiko_acuan_bentuk_dan_tanda(klien):
    r = klien.get("/api/risiko/acuan").json()
    jenis(r, {"komposisi": str, "nilai_ilustratif": int, "tingkat_kepercayaan": float, "var_persen": ANGKA,
              "var_rupiah": ANGKA, "cvar_persen": ANGKA, "cvar_rupiah": ANGKA, "mdd_persen": ANGKA, "tanggal": str})
    assert r["var_persen"] == -4.0 and r["cvar_persen"] == -6.0
    assert r["var_rupiah"] == pytest.approx(-4_000_000) and r["cvar_rupiah"] == pytest.approx(-6_000_000)
    assert r["mdd_persen"] <= 0


def test_sentimen_bentuk_dan_riwayat_30_hari(klien):
    r = klien.get("/api/sentimen").json()
    jenis(r, {"skor": int, "kategori": str, "riwayat": list})
    assert len(r["riwayat"]) == 30
    jenis(r["riwayat"][0], {"tanggal": str, "skor": int})


@pytest.mark.parametrize("asli,terjemahan", [("Extreme Fear", "Sangat Takut"), ("Fear", "Takut"), ("Neutral", "Netral"),
                                             ("Greed", "Serakah"), ("Extreme Greed", "Sangat Serakah")])
def test_terjemahan_lima_kategori(klien, db, asli, terjemahan):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", _ringkasan(asli))
    assert klien.get("/api/sentimen").json()["kategori"] == terjemahan


# ---------------- KF-09 sampai KF-11 ----------------

@pytest.fixture
def portofolio(klien):
    return klien.post("/api/risiko/portofolio", json={"kepemilikan": {"BTCUSDT": 0.15, "ETHUSDT": 2.5, "BNBUSDT": 0}}).json()


def test_portofolio_bentuk(portofolio):
    jenis(portofolio, {"nilai_portofolio": ANGKA, "bobot_terhitung": dict, "tingkat_kepercayaan": float, "varian": list,
                       "sebaran_harian": list})
    assert portofolio["nilai_portofolio"] == pytest.approx((0.15 * 100 + 2.5 * 10) * KURS)
    assert len(portofolio["sebaran_harian"]) == 250


def test_portofolio_bobot_berjumlah_satu(portofolio):
    assert abs(sum(portofolio["bobot_terhitung"].values()) - 1) <= 1e-9
    assert portofolio["bobot_terhitung"]["BTCUSDT"] == pytest.approx(0.375)


def test_portofolio_nama_urutan_dan_diusulkan(portofolio):
    assert [v["nama"] for v in portofolio["varian"]] == ["Simulasi historis dasar", "FHS tanpa penyesuaian rata-rata",
                                                         "FHS dengan penyesuaian rata-rata"]
    assert ["diusulkan" in v for v in portofolio["varian"]] == [False, False, True]
    assert portofolio["varian"][2]["diusulkan"] is True


def test_portofolio_risiko_negatif_dan_mdd_sama(portofolio):
    for v in portofolio["varian"]:
        assert v["var_persen"] <= 0 and v["cvar_persen"] <= 0 and v["mdd_persen"] <= 0
        assert v["cvar_persen"] <= v["var_persen"]
    assert len({v["mdd_persen"] for v in portofolio["varian"]}) == 1


def test_contoh_pelanggaran_adalah_hari_terburuk(portofolio):
    c = portofolio["contoh_pelanggaran"]
    s = np.array(portofolio["sebaran_harian"])
    assert c["kerugian_persen"] == pytest.approx(s.min() * 100)
    assert c["kerugian_persen"] < portofolio["varian"][2]["var_persen"]
    assert c["tanggal"] == pd.date_range(end=TANGGAL, periods=250).strftime("%Y-%m-%d")[int(s.argmin())]


def test_contoh_pelanggaran_null_kalau_tidak_melampaui(klien, db):
    b = _bahan()
    b["sigma_besok"] = [5.0] * 3    # batas VaR sangat lebar, tidak ada hari yang melampauinya
    with db.transaksi() as k:
        db.simpan_keadaan(k, "bahan_risiko", b)
    r = klien.post("/api/risiko/portofolio", json={"kepemilikan": {"BTCUSDT": 1}}).json()
    assert r["contoh_pelanggaran"] is None


def test_portofolio_tidak_menambah_baris_apa_pun(klien, potret):
    sebelum = potret()
    assert klien.post("/api/risiko/portofolio", json={"kepemilikan": {"BTCUSDT": 0.5}}).status_code == 200
    assert klien.post("/api/risiko/portofolio", json={"kepemilikan": {"BTCUSDT": -1}}).status_code == 422
    assert potret() == sebelum


# ---------------- KF-12 sampai KF-14, data penelitian asli ----------------

@pytest.mark.parametrize("pair", PAIR)
def test_performa_bentuk(klien, pair):
    r = klien.get(f"/api/performa?pair={pair}").json()
    jenis(r, {"pair": str, "periode_uji": dict, "model": list, "satuan_harga": str, "catatan_skala": str})
    assert r["satuan_harga"] == "USDT"
    assert r["periode_uji"] == {"mulai": "2025-04-02", "selesai": "2025-12-31", "jumlah_hari": 274}
    assert [m["nama"] for m in r["model"]] == ["LSTM", "GRU", "XGBoost", "Ensemble", "ARIMA", "Naive Random Walk"]
    for m in r["model"]:
        jenis(m, {"nama": str, "mae": ANGKA, "rmse": ANGKA, "mape": ANGKA})
    assert r["model"][-1]["akurasi_arah"] is None


def test_performa_mengikuti_tabel_penelitian(klien):
    t = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "tabel_metrik.csv")
    b = t[(t["pair"] == "ETHUSDT") & (t["model"] == "GRU")].iloc[0]
    m = klien.get("/api/performa?pair=ETHUSDT").json()["model"][1]
    assert (m["mae"], m["rmse"], m["mape"]) == (b["MAE"], b["RMSE"], b["MAPE (%)"])


def test_performa_bobot_bentuk(klien):
    r = klien.get("/api/performa/bobot?pair=BTCUSDT").json()
    assert len(r["deret"]) == 274 and r["deret"][0]["tanggal"] == "2025-04-02"
    for x in r["deret"]:
        jenis(x, {"tanggal": str, "lstm": ANGKA, "gru": ANGKA, "xgboost": ANGKA})
        assert abs(x["lstm"] + x["gru"] + x["xgboost"] - 1) <= 1e-9


def test_kupiec_bentuk_dan_nama_varian(klien):
    r = klien.get("/api/validasi/kupiec").json()
    jenis(r, {"tingkat_kepercayaan": float, "hasil": list})
    assert [h["varian"] for h in r["hasil"]] == ["Simulasi historis dasar", "FHS tanpa penyesuaian rata-rata",
                                                 "FHS dengan penyesuaian rata-rata"]
    for h in r["hasil"]:
        jenis(h, {"pair": str, "varian": str, "jumlah_hari": int, "pelanggaran": int, "pelanggaran_diharapkan": ANGKA,
                  "statistik_lr": ANGKA, "nilai_p": ANGKA, "kesimpulan": str, "tanggal_pelanggaran": list})
        assert h["pair"] == "PORTOFOLIO_ACUAN"
        assert h["kesimpulan"] in ("diterima", "ditolak")
        assert len(h["tanggal_pelanggaran"]) == h["pelanggaran"]


# ---------------- tidak ada galat yang bocor ----------------

KATA_TERLARANG = ("traceback", "field required", "input should", "not found", "method not allowed",
                  "internal server error", "value error", "detail", 'file "')


@pytest.mark.parametrize("cara,url,badan", [
    ("get", "/api/tidak-ada", None), ("delete", "/api/pairs", None), ("get", "/api/harga/BTCUSDT?rentang=1", None),
    ("get", "/api/prediksi/XRPUSDT", None), ("get", "/api/performa", None),
    ("post", "/api/risiko/portofolio", '{"a":'), ("post", "/api/risiko/portofolio", '{"kepemilikan":{"BTCUSDT":"x"}}'),
    ("post", "/api/risiko/portofolio", '{"kepemilikan":{"BTCUSDT":-1}}'), ("post", "/api/risiko/portofolio", "{}"),
])
def test_jawaban_galat_bersih(klien, cara, url, badan):
    kirim = {"content": badan, "headers": {"Content-Type": "application/json"}} if badan is not None else {}
    r = klien.request(cara.upper(), url, **kirim)
    assert r.status_code >= 400
    assert set(r.json()) == {"galat", "pesan"}
    for kata in KATA_TERLARANG:
        assert kata not in r.text.lower()


def test_batch_menulis_arah_datar():
    with open(batch_harian.__file__, encoding="utf-8") as f:
        assert '"tetap"' not in f.read()
