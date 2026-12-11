"""A2: kurs USDT/IDR, penyimpanan satu transaksi, dan ticker yang tidak menahan pengguna."""
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import inspect

from skripsi_server import ambil_data, batch_harian, ticker
from skripsi_server import pengaturan as P


def hasil_batch(nilai, tanggal="2026-11-02"):
    """Hasil batch tiruan kecil. Nilainya beda tiap pemanggilan supaya perubahan terlihat."""
    baris = pd.DataFrame({"tanggal": [tanggal], "pair": ["BTCUSDT"], "nilai": [nilai]})
    return {"harga": baris, "sentimen": baris, "prediksi": baris, "bobot": baris, "risiko": baris,
            "garch": baris, "mdd": baris, "kurs": 18000.0 + nilai, "tanggal_kurs": tanggal,
            "sumber_kurs": "indodax", "ringkasan": {"nilai": nilai}, "bahan_risiko": {"nilai": nilai}}


def _galat_kurs():
    raise ConnectionError("indodax mati")


# ---------------- kurs ----------------

def test_ambil_kurs_membaca_ticker_last(monkeypatch):
    tanggapan = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"ticker": {"last": "18135"}})
    monkeypatch.setattr(ambil_data.requests, "get", lambda *a, **k: tanggapan)
    assert ambil_data.ambil_kurs() == 18135.0


@pytest.mark.parametrize("nilai", ["0", "-5", "nan", "inf"])
def test_ambil_kurs_menolak_nilai_tidak_masuk_akal(monkeypatch, nilai):
    tanggapan = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"ticker": {"last": nilai}})
    monkeypatch.setattr(ambil_data.requests, "get", lambda *a, **k: tanggapan)
    with pytest.raises(ValueError):
        ambil_data.ambil_kurs()


def test_kurs_indodax_dipakai_kalau_berhasil(db, monkeypatch):
    monkeypatch.setattr(ambil_data, "ambil_kurs", lambda: 18135.0)
    assert batch_harian.tentukan_kurs() == (18135.0, "indodax")


def test_kurs_gagal_memakai_kurs_tersimpan(db, monkeypatch):
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-10-30", 18000.0, "indodax")
        db.simpan_kurs(k, "2026-11-01", 18100.0, "indodax")
    monkeypatch.setattr(ambil_data, "ambil_kurs", _galat_kurs)
    monkeypatch.setattr(P, "KURS_USDT_IDR_CADANGAN", "17000")
    assert batch_harian.tentukan_kurs() == (18100.0, "kurs tersimpan 2026-11-01")


def test_kurs_gagal_tanpa_simpanan_memakai_cadangan(db, monkeypatch):
    monkeypatch.setattr(ambil_data, "ambil_kurs", _galat_kurs)
    monkeypatch.setattr(P, "KURS_USDT_IDR_CADANGAN", "17000")
    assert batch_harian.tentukan_kurs() == (17000.0, "KURS_USDT_IDR_CADANGAN")


@pytest.mark.parametrize("cadangan", [None, "bukan angka", "0", "-1", "nan"])
def test_tanpa_kurs_sama_sekali_tidak_melempar_galat(db, monkeypatch, cadangan):
    monkeypatch.setattr(ambil_data, "ambil_kurs", _galat_kurs)
    monkeypatch.setattr(P, "KURS_USDT_IDR_CADANGAN", cadangan)
    assert batch_harian.tentukan_kurs() == (None, None)


def test_batch_ulang_di_hari_yang_sama_tidak_menggandakan_kurs(db):
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18000.0, "indodax")
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18200.0, "indodax")
    assert len(db.baca("SELECT * FROM kurs_harian")) == 1
    assert db.kurs_terakhir()["kurs"] == 18200.0


# ---------------- satu transaksi ----------------

def test_simpan_hasil_menulis_semua_tabel(db):
    batch_harian.simpan_hasil(hasil_batch(1))
    for tabel in ["harga_harian", "sentimen_harian", "prediksi_harian", "bobot_harian",
                  "risiko_harian", "parameter_garch", "mdd", "kurs_harian"]:
        assert len(db.baca(f"SELECT * FROM {tabel}")) == 1
    assert db.baca_keadaan("ringkasan") == {"nilai": 1}
    assert db.baca_keadaan("bahan_risiko") == {"nilai": 1}


@pytest.mark.parametrize("sasaran", ["ganti_semua", "ganti_rentang", "simpan_kurs", "simpan_keadaan"])
@pytest.mark.parametrize("ke", [1, 2])
def test_galat_di_tengah_penyimpanan_mengembalikan_isi_basis_data(db, potret, monkeypatch, sasaran, ke):
    """Inti temuan 4. Batch kedua dipaksa gagal saat sudah menimpa sebagian tabel,
    termasuk tabel yang diganti lewat DROP dan CREATE oleh to_sql."""
    batch_harian.simpan_hasil(hasil_batch(1))
    sebelum = potret()

    asli = getattr(db, sasaran)
    panggilan = {"n": 0}

    def gagal_pada_panggilan_ke(*a, **k):
        panggilan["n"] += 1
        asli(*a, **k)
        if panggilan["n"] == ke:
            raise RuntimeError("galat paksaan di tengah penyimpanan")

    monkeypatch.setattr(db, sasaran, gagal_pada_panggilan_ke)
    if sasaran == "simpan_kurs" and ke == 2:
        pytest.skip("simpan_kurs hanya dipanggil sekali per batch")
    with pytest.raises(RuntimeError, match="galat paksaan"):
        batch_harian.simpan_hasil(hasil_batch(2, tanggal="2026-11-03"))

    assert potret() == sebelum


def test_batch_berikutnya_tetap_berhasil_sesudah_gagal(db, monkeypatch):
    batch_harian.simpan_hasil(hasil_batch(1))
    # context, bukan monkeypatch.undo(): undo juga membatalkan tambalan fixture db,
    # sehingga uji pindah ke basis data sistem
    with monkeypatch.context() as m:
        m.setattr(db, "simpan_kurs", lambda *a, **k: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            batch_harian.simpan_hasil(hasil_batch(2))

    batch_harian.simpan_hasil(hasil_batch(3))
    assert db.baca_keadaan("ringkasan") == {"nilai": 3}
    assert db.kurs_terakhir()["kurs"] == 18003.0


# ---------------- ticker ----------------

def isi_binance(*a, **k):
    data = [{"symbol": p, "lastPrice": "100.5", "priceChangePercent": "-1.25"} for p in P.PAIR_PENELITIAN]
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: data)


@pytest.fixture
def cache_kosong(monkeypatch):
    monkeypatch.setattr(ticker, "_cache", {})
    monkeypatch.setattr(ticker.time, "sleep", lambda _: None)


def test_ticker_satu_permintaan_untuk_tiga_pair(cache_kosong, monkeypatch):
    panggilan = []

    def rekam(url, params=None, timeout=None):
        panggilan.append((url, params))
        return isi_binance()

    monkeypatch.setattr(ticker.requests, "get", rekam)
    assert ticker.perbarui() is True
    assert len(panggilan) == 1
    assert panggilan[0][1] == {"symbols": '["BTCUSDT","ETHUSDT","BNBUSDT"]'}
    for p in P.PAIR_PENELITIAN:
        assert ticker.baca(p)["harga_usdt"] == 100.5
        assert ticker.baca(p)["perubahan_24j_persen"] == -1.25


def test_ticker_tiga_percobaan_dengan_jeda_makin_panjang(cache_kosong, monkeypatch):
    jeda, percobaan = [], {"n": 0}

    def gagal():
        percobaan["n"] += 1
        raise ConnectionError("binance mati")

    monkeypatch.setattr(ticker, "_minta_binance", gagal)
    monkeypatch.setattr(ticker.time, "sleep", jeda.append)
    assert ticker.perbarui() is False
    assert percobaan["n"] == 3
    assert jeda == sorted(jeda) and len(jeda) == 2 and jeda[0] < jeda[1]


def test_ticker_gagal_membiarkan_cache_lama(cache_kosong, monkeypatch):
    monkeypatch.setattr(ticker.requests, "get", isi_binance)
    ticker.perbarui()
    lama = ticker.baca("BTCUSDT")

    def gagal(*a, **k):
        raise ConnectionError("binance mati")

    monkeypatch.setattr(ticker.requests, "get", gagal)
    assert ticker.perbarui() is False
    assert ticker.baca("BTCUSDT") == lama


def test_cache_kosong_mengembalikan_none_tanpa_menghubungi_binance(cache_kosong, monkeypatch):
    def terlarang(*a, **k):
        raise AssertionError("permintaan pengguna tidak boleh memanggil Binance")

    monkeypatch.setattr(ticker.requests, "get", terlarang)
    assert ticker.baca("BTCUSDT") is None


# ---------------- keputusan sesudah A2 ----------------

def test_kurs_pengganti_tidak_menimpa_baris_indodax(db):
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18135.0, "indodax")
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18000.0, "KURS_USDT_IDR_CADANGAN")
    baris = db.kurs_terakhir()
    assert (baris["kurs"], baris["sumber"]) == (18135.0, "indodax")


def test_batch_ulang_saat_indodax_gagal_mempertahankan_baris_asli(db, monkeypatch):
    batch_harian.simpan_hasil({**hasil_batch(1), "kurs": 18135.0, "sumber_kurs": "indodax"})
    monkeypatch.setattr(ambil_data, "ambil_kurs", _galat_kurs)
    kurs, sumber = batch_harian.tentukan_kurs()
    batch_harian.simpan_hasil({**hasil_batch(2), "kurs": kurs, "sumber_kurs": sumber})
    baris = db.baca("SELECT * FROM kurs_harian")
    assert len(baris) == 1 and baris.iloc[0]["sumber"] == "indodax"


def test_indodax_boleh_memperbaiki_baris_pengganti(db):
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18000.0, "KURS_USDT_IDR_CADANGAN")
    with db.transaksi() as k:
        db.simpan_kurs(k, "2026-11-02", 18135.0, "indodax")
    assert db.kurs_terakhir()["sumber"] == "indodax"


def test_ganti_semua_tidak_membuat_ulang_tabel(db):
    """Indeks yang dibuat tangan akan hilang kalau tabelnya di-DROP."""
    batch_harian.simpan_hasil(hasil_batch(1))
    with db.transaksi() as k:
        k.exec_driver_sql("CREATE INDEX idx_uji ON harga_harian (pair)")
    batch_harian.simpan_hasil(hasil_batch(2))
    with db.mesin().connect() as k:
        assert "idx_uji" in [i["name"] for i in inspect(k).get_indexes("harga_harian")]
    assert len(db.baca("SELECT * FROM harga_harian")) == 1


def test_gagal_pada_batch_pertama_tidak_meninggalkan_tabel_baru(db, potret, monkeypatch):
    """Alasan _transaksi_sqlite_penuh tetap diperlukan sesudah ganti_semua tidak memakai DROP."""
    sebelum = potret()
    monkeypatch.setattr(db, "simpan_keadaan", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        batch_harian.simpan_hasil(hasil_batch(1))
    assert potret() == sebelum
