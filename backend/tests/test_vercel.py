"""Penyesuaian untuk Vercel: alamat basis data Neon dan ticker tanpa tugas latar."""
from types import SimpleNamespace

import pytest

from skripsi_server import pengaturan as P
from skripsi_server import ticker


@pytest.mark.parametrize("masuk, keluar", [
    ("postgres://u:s@h/db?sslmode=require", "postgresql+psycopg://u:s@h/db?sslmode=require"),
    ("postgresql://u:s@h/db", "postgresql+psycopg://u:s@h/db"),
    ("postgresql+psycopg://u:s@h/db", "postgresql+psycopg://u:s@h/db"),
    ("sqlite:///skripsi.db", "sqlite:///skripsi.db"),
])
def test_url_basis_data_memakai_driver_psycopg(masuk, keluar):
    assert P._url_basis_data(masuk) == keluar


def isi_binance(*a, **k):
    data = [{"symbol": p, "lastPrice": "200", "priceChangePercent": "2.5"} for p in P.PAIR_PENELITIAN]
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: data)


@pytest.fixture
def ticker_bersih(monkeypatch):
    monkeypatch.setattr(ticker, "_cache", {})
    monkeypatch.setattr(ticker, "_coba_terakhir", None)


def test_segarkan_paling_sering_sekali_per_jeda(ticker_bersih, monkeypatch):
    panggilan, jam = [], {"t": 1000.0}

    def rekam(url, params=None, timeout=None):
        panggilan.append(timeout)
        return isi_binance()

    monkeypatch.setattr(ticker.requests, "get", rekam)
    monkeypatch.setattr(ticker.time, "monotonic", lambda: jam["t"])
    assert ticker.segarkan_bila_basi() is True
    assert ticker.baca("BTCUSDT")["harga_usdt"] == 200.0
    jam["t"] += ticker.JEDA_DETIK - 1
    assert ticker.segarkan_bila_basi() is False
    jam["t"] += 2
    assert ticker.segarkan_bila_basi() is True
    assert panggilan == [ticker.BATAS_WAKTU_SERVERLESS] * 2


def test_segarkan_gagal_tidak_mengulang_dan_membiarkan_cache(ticker_bersih, monkeypatch):
    monkeypatch.setattr(ticker.requests, "get", isi_binance)
    ticker.segarkan_bila_basi()
    lama = ticker.baca("BTCUSDT")
    monkeypatch.setattr(ticker, "_coba_terakhir", None)
    panggilan = []

    def gagal(*a, **k):
        panggilan.append(1)
        raise ConnectionError("binance mati")

    monkeypatch.setattr(ticker.requests, "get", gagal)
    monkeypatch.setattr(ticker.time, "sleep", lambda _: pytest.fail("tidak boleh ada jeda ulang"))
    assert ticker.segarkan_bila_basi() is False
    assert len(panggilan) == len(P.HOST_BINANCE)    # satu percobaan per host, tanpa ulangan
    assert ticker.baca("BTCUSDT") == lama
