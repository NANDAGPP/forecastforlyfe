"""A6a: cache memori, dokumentasi tertutup di produksi, dan ketentuan berkas pemasangan."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skripsi_server import api

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"


# ---------------- penyimpanan sementara (subbab 3.5.7) ----------------

def test_permintaan_berulang_tidak_mencapai_basis_data(db, monkeypatch):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", {"nilai": 1})
    panggilan = []
    asli = db.baca_keadaan
    monkeypatch.setattr(db, "baca_keadaan", lambda kunci: panggilan.append(kunci) or asli(kunci))
    assert api._ringkasan() == api._ringkasan() == {"nilai": 1}
    assert panggilan == ["ringkasan"]


def test_cache_kedaluwarsa_sesudah_60_detik(db, monkeypatch):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", {"nilai": 1})
    api._ringkasan()
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", {"nilai": 2})
    assert api._ringkasan() == {"nilai": 1}

    sekarang = api.time.monotonic()
    monkeypatch.setattr(api.time, "monotonic", lambda: sekarang + api.UMUR_CACHE_DETIK + 1)
    assert api._ringkasan() == {"nilai": 2}


def test_nilai_kosong_tidak_ditahan(db):
    """Hasil batch pertama harus langsung terlihat, tidak menunggu 60 detik."""
    with pytest.raises(api.HTTPException):
        api._ringkasan()
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", {"nilai": 1})
    assert api._ringkasan() == {"nilai": 1}


# ---------------- /docs ----------------

@pytest.mark.parametrize("produksi,harapan", [("1", [404, 404, 404]), ("", [200, 200, 200])])
def test_dokumentasi_mengikuti_produksi(produksi, harapan):
    """Proses terpisah, karena PRODUKSI dibaca saat modul dimuat."""
    kode = ("from fastapi.testclient import TestClient\n"
            "from skripsi_server import api\n"
            "k = TestClient(api.app)\n"
            "print([k.get(u).status_code for u in ('/docs', '/redoc', '/openapi.json')])\n")
    hasil = subprocess.run([sys.executable, "-W", "ignore", "-c", kode], capture_output=True, text=True,
                           env={**os.environ, "PRODUKSI": produksi}, cwd=DEPLOY.parent)
    assert hasil.stdout.strip() == str(harapan), hasil.stderr


# ---------------- berkas pemasangan ----------------

def test_api_satu_worker_tanpa_access_log():
    isi = (DEPLOY / "skripsi-api.service").read_text(encoding="utf-8")
    exec_start = next(b for b in isi.splitlines() if b.startswith("ExecStart="))
    assert "--workers 1" in exec_start and "--no-access-log" in exec_start


def test_nginx_privasi_dan_pembatas_laju():
    isi = (DEPLOY / "nginx-skripsi.conf").read_text(encoding="utf-8")
    assert "access_log off;" in isi
    assert "rate=10r/s" in isi
    assert "limit_req zone=kalkulator" in isi


def test_semua_layanan_menyala_sesudah_reboot():
    for nama in ("skripsi-api.service", "skripsi-web.service"):
        assert "WantedBy=multi-user.target" in (DEPLOY / nama).read_text(encoding="utf-8")
    assert "WantedBy=timers.target" in (DEPLOY / "skripsi-batch.timer").read_text(encoding="utf-8")


def test_nginx_log_galat_tingkat_crit():
    assert "error_log /var/log/nginx/error.log crit;" in (DEPLOY / "nginx-skripsi.conf").read_text(encoding="utf-8")


# ---------------- pemanasan cache ----------------

def test_pemanasan_mengisi_cache_tanpa_permintaan(db):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", {"nilai": 1})
        db.simpan_keadaan(k, "bahan_risiko", {"nilai": 2})
        db.simpan_kurs(k, "2026-11-02", 18000.0, "indodax")
    api.panaskan_cache()
    assert set(api._sementara) == {"ringkasan", "bahan_risiko", "kurs"}


def test_pemanasan_tidak_menggagalkan_api_kalau_basis_data_mati(db, monkeypatch):
    def mati(_):
        raise ConnectionError("basis data mati")

    monkeypatch.setattr(db, "baca_keadaan", mati)
    api.panaskan_cache()


# ---------------- KODE_VERSI ----------------

def test_commit_dibaca_dari_kode_versi_kalau_tidak_ada_git(tmp_path):
    from skripsi_server.periksa_kesamaan import commit_kode
    (tmp_path / "KODE_VERSI").write_text("abc1234\n", encoding="utf-8")
    assert commit_kode(tmp_path) == "abc1234"


def test_commit_tidak_diketahui_kalau_tidak_ada_keduanya(tmp_path):
    from skripsi_server.periksa_kesamaan import commit_kode
    assert commit_kode(tmp_path) == "tidak diketahui"
