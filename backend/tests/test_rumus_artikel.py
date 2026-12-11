"""Rumus server sama dengan artikel Equivalent (2026): Kupiec, Christoffersen, dan Tabel 7 lewat API."""
import math
import shutil

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from skripsi_server import api, evaluasi
from skripsi_server import pengaturan as P

P_HARAPAN = 1 - P.TINGKAT_KEPERCAYAAN
# Tabel 7 artikel: pelanggaran, LR_POF, LR_ind, LR_cc, diterima
TABEL_7 = {
    "uji": {"HS": (11, 0.599, 0.575, 1.174, True), "FHS": (12, 0.231, 0.375, 0.606, True),
            "FHS + drift": (14, 0.007, 0.111, 0.118, True)},
    "validasi": {"HS": (18, 1.299, 2.613, 3.911, True), "FHS": (18, 1.299, 2.613, 3.911, True),
                 "FHS + drift": (19, 1.936, 4.751, 6.688, False)},
}


def _deret(periode):
    return pd.read_csv(P.FOLDER_HASIL_PENELITIAN / api.BERKAS_RISIKO_PERIODE[periode])


@pytest.fixture
def klien(db):
    return TestClient(api.app)


def test_christoffersen_menghitung_transisi_dengan_benar():
    # pasangan hari berurutan: 01 11 10 00 00 01 10, jadi n00=2, n01=2, n10=2, n11=1
    lr_ind, p_ind, lr_cc, p_cc = evaluasi.christoffersen([0, 1, 1, 0, 0, 0, 1, 0], 0.05)
    pi0, pi1, pi = 2 / 4, 1 / 3, 3 / 7
    ln_h0 = 4 * math.log(1 - pi) + 3 * math.log(pi)
    ln_h1 = 2 * math.log(1 - pi0) + 2 * math.log(pi0) + 2 * math.log(1 - pi1) + 1 * math.log(pi1)
    assert lr_ind == pytest.approx(-2 * (ln_h0 - ln_h1), abs=1e-12)
    assert lr_cc == pytest.approx(evaluasi.kupiec(3, 8, 0.05)[0] + lr_ind, abs=1e-12)


def test_christoffersen_tanpa_pelanggaran_beruntun_tidak_galat():
    lr_ind, p_ind, _, _ = evaluasi.christoffersen([0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 0.05)
    assert lr_ind >= 0 and 0 <= p_ind <= 1


def test_kupiec_sama_dengan_tabel_notebook_05():
    k = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "tabel_uji_kupiec.csv").set_index("Varian")
    for v in P.VARIAN:
        lr, p = evaluasi.kupiec(int(k.loc[v, "Pelanggaran"]), int(k.loc[v, "n"]), P_HARAPAN)
        assert lr == pytest.approx(k.loc[v, "LR_POF"], abs=1e-12)
        assert p == pytest.approx(k.loc[v, "Nilai-p"], abs=1e-12)


@pytest.mark.parametrize("periode", ["uji", "validasi"])
def test_tabel_7_artikel(periode):
    d = _deret(periode)
    assert len(d) == 274
    for v, (x, lr_pof, lr_ind, lr_cc, diterima) in TABEL_7[periode].items():
        u = evaluasi.uji_var(d["return_sebenarnya"], d[f"VaR {v}"], P_HARAPAN)
        assert u["pelanggaran"] == x
        assert round(u["lr_pof"], 3) == lr_pof
        assert round(u["lr_ind"], 3) == lr_ind
        assert round(u["lr_cc"], 3) == lr_cc
        assert u["diterima"] is diterima
        # hari pelanggaran yang dihitung ulang sama dengan kolom yang tersimpan
        assert (u["langgar"] == d[f"langgar {v}"].to_numpy()).all()


def test_api_kupiec_tetap_sama_dengan_kontrak_lama(klien):
    """Kolom lama tetap berarti uji Kupiec, jadi frontend yang sudah ada tidak berubah tampilannya."""
    k = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "tabel_uji_kupiec.csv").set_index("Varian")
    r = klien.get("/api/validasi/kupiec").json()
    assert r["periode"] == {"nama": "uji", "mulai": "2025-04-02", "selesai": "2025-12-31", "jumlah_hari": 274}
    for v, h in zip(P.VARIAN, r["hasil"]):
        assert h["pelanggaran"] == int(k.loc[v, "Pelanggaran"])
        assert h["statistik_lr"] == pytest.approx(k.loc[v, "LR_POF"], abs=1e-12)
        assert h["kesimpulan"] == ("diterima" if k.loc[v, "Keputusan"] == "lolos" else "ditolak")


@pytest.mark.parametrize("periode", ["uji", "validasi"])
def test_api_kriteria_gabungan_artikel(klien, periode):
    r = klien.get(f"/api/validasi/kupiec?periode={periode}").json()
    assert r["periode"]["nama"] == periode and r["periode"]["jumlah_hari"] == 274
    assert "Christoffersen" in r["kriteria"]
    for v, h in zip(P.VARIAN, r["hasil"]):
        x, lr_pof, lr_ind, lr_cc, diterima = TABEL_7[periode][v]
        assert h["pelanggaran"] == x == len(h["tanggal_pelanggaran"])
        assert round(h["christoffersen"]["statistik_lr_ind"], 3) == lr_ind
        assert round(h["christoffersen"]["statistik_lr_cc"], 3) == lr_cc
        assert h["kesimpulan_gabungan"] == ("diterima" if diterima else "ditolak")
        for kunci in ("rata_var_persen", "rata_cvar_persen", "keparahan_pelanggaran_persen", "kerugian_kuantil"):
            assert isinstance(h[kunci], float)


def test_api_validasi_fhs_drift_gagal_christoffersen(klien):
    """Temuan artikel: pada periode validasi hanya FHS + drift yang gagal uji independensi."""
    h = klien.get("/api/validasi/kupiec?periode=validasi").json()["hasil"]
    assert [x["christoffersen"]["kesimpulan_ind"] for x in h] == ["diterima", "diterima", "ditolak"]
    assert [x["kesimpulan"] for x in h] == ["diterima"] * 3


def test_api_periode_tidak_sah(klien):
    r = klien.get("/api/validasi/kupiec?periode=latih")
    assert r.status_code == 422
    assert r.json() == {"galat": "periode_tidak_sah", "pesan": api.PESAN_PERIODE}


def test_hitung_ulang_artikel_sama(tmp_path, monkeypatch):
    """Skrip pembuktian lolos penuh. Ditulis ke folder sementara supaya hasil/ tidak berubah."""
    from skripsi_server import hitung_ulang_artikel

    tersimpan = _deret("validasi")
    shutil.copy(P.FOLDER_HASIL_PENELITIAN / "risiko_harian.csv", tmp_path)
    monkeypatch.setattr(P, "FOLDER_HASIL_PENELITIAN", tmp_path)
    assert hitung_ulang_artikel.main() == 0
    # FHS boleh bergeser sangat sedikit antarversi arch, karena optimasi GARCH dijalankan ulang
    baru = pd.read_csv(tmp_path / "risiko_harian_validasi.csv")
    pd.testing.assert_frame_equal(baru, tersimpan, check_exact=False, atol=1e-6, rtol=0)
