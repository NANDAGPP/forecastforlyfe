"""A5: keempat syarat periksa_kesamaan. Kesimpulan SAMA tidak boleh keluar kalau satu saja gagal."""
from datetime import date

import pytest

from skripsi_server import periksa_kesamaan as pk

VAR_BAIK = {"HS": 0.0, "FHS": 0.01, "FHS + drift": 0.02}
LANGGAR = {"HS": 11, "FHS": 12, "FHS + drift": 14}


def semua_lolos(*a):
    return all(s[3] for s in pk.nilai_syarat(*a))


def test_semua_syarat_terpenuhi():
    assert semua_lolos(1e-7, VAR_BAIK, LANGGAR, LANGGAR)


def test_batas_ambang_masih_lolos():
    assert semua_lolos(1e-6, {"HS": 1e-9, "FHS": 0.05, "FHS + drift": 0.05}, LANGGAR, LANGGAR)


@pytest.mark.parametrize("ramalan,var", [
    (1.1e-6, VAR_BAIK),
    (1e-7, {**VAR_BAIK, "HS": 2e-9}),
    (1e-7, {**VAR_BAIK, "FHS": 0.051}),
    (1e-7, {**VAR_BAIK, "FHS + drift": 0.051}),
])
def test_ambang_terlampaui_tidak_lolos(ramalan, var):
    assert not semua_lolos(ramalan, var, LANGGAR, LANGGAR)


@pytest.mark.parametrize("varian", ["HS", "FHS", "FHS + drift"])
def test_pelanggaran_selisih_satu_tidak_lolos(varian):
    assert not semua_lolos(1e-7, VAR_BAIK, {**LANGGAR, varian: LANGGAR[varian] + 1}, LANGGAR)


def test_data_tidak_ada_tidak_lolos():
    assert not semua_lolos(None, VAR_BAIK, LANGGAR, LANGGAR)
    assert not semua_lolos(1e-7, {}, {}, LANGGAR)


def test_hari_riwayat_mencakup_awal_uji():
    assert pk.hari_riwayat_perlu(date(2026, 11, 2)) >= (date(2026, 11, 2) - date(2025, 4, 2)).days
    assert pk.hari_riwayat_perlu(date(2027, 11, 2)) > pk.hari_riwayat_perlu(date(2026, 11, 2))
