"""Basis data sementara untuk uji, supaya basis data sistem tidak tersentuh.

Bawaannya SQLite. Isi UJI_DATABASE_URL untuk menjalankan uji yang sama di PostgreSQL;
skema public basis data itu dikosongkan setiap kali uji mulai.
"""
import os

import pytest
from sqlalchemy import create_engine, inspect, text

from skripsi_server import api
from skripsi_server import basis_data as bd
from skripsi_server import pengaturan as P

URL_UJI = os.getenv("UJI_DATABASE_URL")


def _kosongkan_postgres():
    m = create_engine(URL_UJI)
    with m.begin() as k:
        k.execute(text("DROP SCHEMA public CASCADE"))
        k.execute(text("CREATE SCHEMA public"))
    m.dispose()


@pytest.fixture
def db(tmp_path, monkeypatch):
    if URL_UJI:
        _kosongkan_postgres()
    monkeypatch.setattr(P, "DATABASE_URL", URL_UJI or f"sqlite:///{tmp_path / 'uji.db'}")
    monkeypatch.setattr(bd, "_mesin", None)
    monkeypatch.setattr(api, "_sementara", {})
    bd.mesin()
    url_uji = P.DATABASE_URL
    yield bd
    assert P.DATABASE_URL == url_uji, "uji keluar dari basis data sementara"
    bd.mesin().dispose()


@pytest.fixture
def potret():
    """Isi seluruh tabel sebagai dict, untuk membandingkan keadaan sebelum dan sesudah."""
    def ambil():
        hasil = {}
        with bd.mesin().connect() as k:
            for t in sorted(inspect(k).get_table_names()):
                baris = k.execute(text(f"SELECT * FROM {t}")).fetchall()
                hasil[t] = sorted(tuple(map(str, b)) for b in baris)
        return hasil
    return ambil
