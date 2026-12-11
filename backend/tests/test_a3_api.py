"""A3: aturan ketersediaan kurs dan batch. Uji kontrak lengkap menyusul di A5."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from skripsi_server import api

RINGKASAN = {"dibuat": "2026-11-02T00:06:00+00:00", "tanggal_data": "2026-11-01", "tanggal_target": "2026-11-02",
             "sumber": "uji", "sentimen": {"tanggal": "2026-11-01", "nilai": 41.0, "kategori": "Fear"},
             "risiko_acuan": {"FHS + drift": {"var_persen": 4.0, "cvar_persen": 6.0, "var_rp": 4e6, "cvar_rp": 6e6}},
             "pair": {"BTCUSDT": {"close_hari_ini": 100.0, "ramal_close": 101.0, "ramal_persen": 1.0, "arah": "naik",
                                  "selisih": 1.0, "mape_30_hari": 2.0, "rentang_bawah": 98.98, "rentang_atas": 103.02,
                                  "model": {m: {"ramal_close": 101.0, "ramal_persen": 1.0, "bobot": 1 / 3}
                                            for m in ("LSTM", "GRU", "XGBoost")}}}}
BAHAN = {"tanggal": "2026-11-01", "pair": ["BTCUSDT"], "tanggal_jendela": ["2026-10-31", "2026-11-01"],
         "close_terakhir": {"BTCUSDT": 100.0}, "jendela": [[-0.02], [0.01]], "z": [[-1.0], [0.5]],
         "sigma_besok": [0.02], "mu": [0.001]}
BUTUH_KURS = ["/api/pairs", "/api/prediksi/BTCUSDT", "/api/prediksi/BTCUSDT/rincian",
              "/api/harga/BTCUSDT?rentang=30"]
TANPA_KURS = ["/api/performa?pair=BTCUSDT", "/api/performa/bobot?pair=BTCUSDT", "/api/validasi/kupiec"]


@pytest.fixture
def klien(db):
    # tanpa blok with supaya tugas latar ticker tidak berjalan dan uji tidak menghubungi Binance
    return TestClient(api.app)


def isi_ringkasan(db):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", RINGKASAN)
        db.simpan_keadaan(k, "bahan_risiko", BAHAN)


@pytest.mark.parametrize("url", BUTUH_KURS + ["/api/sentimen", "/api/risiko/acuan"])
def test_tanpa_batch_503(klien, url):
    r = klien.get(url)
    assert r.status_code == 503
    assert "data_belum_tersedia" in r.text


@pytest.mark.parametrize("url", BUTUH_KURS)
def test_ada_batch_tanpa_kurs_503(klien, db, url):
    isi_ringkasan(db)
    r = klien.get(url)
    assert r.status_code == 503
    assert "data_belum_tersedia" in r.text


def test_kalkulator_tanpa_kurs_503(klien, db):
    isi_ringkasan(db)
    r = klien.post("/api/risiko/portofolio", json={"kepemilikan": {"BTCUSDT": 1}})
    assert r.status_code == 503


@pytest.mark.parametrize("url", TANPA_KURS)
def test_data_penelitian_berjalan_tanpa_batch_dan_kurs(klien, url):
    assert klien.get(url).status_code == 200


def test_risiko_acuan_tidak_butuh_kurs(klien, db):
    isi_ringkasan(db)
    r = klien.get("/api/risiko/acuan")
    assert r.status_code == 200
    assert r.json()["var_rupiah"] == pytest.approx(-4_000_000)
    assert "kurs_usdt_idr" not in r.json()


def test_sentimen_tidak_butuh_kurs(klien, db):
    isi_ringkasan(db)
    with db.transaksi() as k:
        db.ganti_semua(k, "sentimen_harian", pd.DataFrame({"tanggal": ["2026-11-01"], "fng": [41.0]}))
    assert klien.get("/api/sentimen").status_code == 200


def test_naive_tidak_punya_akurasi_arah(klien):
    model = klien.get("/api/performa?pair=BTCUSDT").json()["model"]
    assert [m["nama"] for m in model] == ["LSTM", "GRU", "XGBoost", "Ensemble", "ARIMA", "Naive Random Walk"]
    assert model[-1]["akurasi_arah"] is None
    assert all(m["akurasi_arah"] is not None for m in model[:-1])


@pytest.mark.parametrize("url", ["/api/ringkasan", "/api/pair", "/api/harga-terkini/BTCUSDT", "/api/bobot/BTCUSDT",
                                 "/api/validasi", "/api/status-batch"])
def test_endpoint_lama_sudah_dihapus(klien, url):
    assert klien.get(url).status_code == 404
