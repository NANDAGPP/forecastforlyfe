"""Simpan dan baca hasil batch. Bisa SQLite (bawaan) atau PostgreSQL."""
import json
from contextlib import contextmanager
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import create_engine, event, inspect, text

from . import pengaturan as P

_mesin = None
SUMBER_KURS_ASLI = "indodax"


def mesin():
    global _mesin
    if _mesin is None:
        # Neon menutup koneksi yang lama menganggur, jadi koneksi diperiksa sebelum dipakai ulang
        opsi = {} if P.DATABASE_URL.startswith("sqlite") else {"pool_pre_ping": True}
        _mesin = create_engine(P.DATABASE_URL, future=True, **opsi)
        if P.DATABASE_URL.startswith("sqlite"):
            _transaksi_sqlite_penuh(_mesin)
        siapkan_tabel()
    return _mesin


def _transaksi_sqlite_penuh(m):
    """Bawaan driver sqlite3 baru membuka transaksi saat INSERT, jadi CREATE TABLE dari
    to_sql pada batch pertama lolos dari rollback dan meninggalkan tabel kosong. Di sini
    BEGIN dikirim sendiri supaya DDL ikut terbungkus (resep dari dokumentasi SQLAlchemy).
    PostgreSQL tidak perlu ini."""
    @event.listens_for(m, "connect")
    def _matikan_autobegin(koneksi, _):
        koneksi.isolation_level = None

    @event.listens_for(m, "begin")
    def _mulai(koneksi):
        koneksi.exec_driver_sql("BEGIN")


def siapkan_tabel():
    sql = [
        """CREATE TABLE IF NOT EXISTS log_batch (
            id INTEGER PRIMARY KEY {auto}, mulai TEXT, selesai TEXT, status TEXT,
            tanggal_data TEXT, sumber TEXT, pesan TEXT)""",
        """CREATE TABLE IF NOT EXISTS konfigurasi (kunci TEXT PRIMARY KEY, nilai TEXT)""",
        """CREATE TABLE IF NOT EXISTS pair_dipantau (pair TEXT PRIMARY KEY, aktif INTEGER)""",
        """CREATE TABLE IF NOT EXISTS keadaan (kunci TEXT PRIMARY KEY, nilai TEXT)""",
        """CREATE TABLE IF NOT EXISTS kurs_harian (tanggal TEXT PRIMARY KEY, kurs REAL, sumber TEXT)""",
    ]
    auto = "AUTOINCREMENT" if P.DATABASE_URL.startswith("sqlite") else ""
    with _mesin.begin() as k:
        for s in sql:
            if not auto and "INTEGER PRIMARY KEY {auto}" in s:
                s = s.replace("id INTEGER PRIMARY KEY {auto}", "id SERIAL PRIMARY KEY")
            k.execute(text(s.format(auto=auto)))


@contextmanager
def transaksi():
    """Satu transaksi untuk seluruh penyimpanan batch: semuanya masuk, atau tidak sama sekali."""
    with mesin().begin() as k:
        yield k


def ganti_rentang(k, nama, df, kolom_tanggal="tanggal"):
    """Hapus baris lama untuk tanggal yang sama, lalu tulis yang baru (upsert sederhana)."""
    if df is None or df.empty:
        return
    df = df.copy()
    df[kolom_tanggal] = pd.to_datetime(df[kolom_tanggal]).dt.strftime("%Y-%m-%d")
    if inspect(k).has_table(nama):
        awal, akhir = df[kolom_tanggal].min(), df[kolom_tanggal].max()
        k.execute(text(f'DELETE FROM {nama} WHERE {kolom_tanggal} >= :a AND {kolom_tanggal} <= :b'),
                  {"a": awal, "b": akhir})
    df.to_sql(nama, k, if_exists="append", index=False)


def ganti_semua(k, nama, df):
    """DELETE lalu append, bukan if_exists="replace", supaya skema dan indeks tabel
    tidak dibuat ulang setiap hari."""
    if inspect(k).has_table(nama):
        k.execute(text(f"DELETE FROM {nama}"))
    df.to_sql(nama, k, if_exists="append", index=False)


def baca(sql, **param):
    with mesin().connect() as k:
        return pd.read_sql(text(sql), k, params=param)


def ada_tabel(nama):
    with mesin().connect() as k:
        return inspect(k).has_table(nama)


def simpan_keadaan(k, kunci, isi):
    k.execute(text("DELETE FROM keadaan WHERE kunci = :k"), {"k": kunci})
    k.execute(text("INSERT INTO keadaan (kunci, nilai) VALUES (:k, :v)"),
              {"k": kunci, "v": json.dumps(isi, default=str)})


def simpan_kurs(k, tanggal, kurs, sumber):
    """Kurs Indodax boleh menimpa baris hari yang sama. Kurs pengganti tidak boleh menimpa
    baris yang sudah ada, supaya batch ulang saat Indodax gagal tidak menghapus kurs asli."""
    ada = k.execute(text("SELECT 1 FROM kurs_harian WHERE tanggal = :t"), {"t": tanggal}).first()
    if ada is not None and sumber != SUMBER_KURS_ASLI:
        return
    k.execute(text("DELETE FROM kurs_harian WHERE tanggal = :t"), {"t": tanggal})
    k.execute(text("INSERT INTO kurs_harian (tanggal, kurs, sumber) VALUES (:t, :k, :s)"),
              {"t": tanggal, "k": kurs, "s": sumber})


def kurs_terakhir():
    """Kurs dari batch terakhir. Satu nilai ini dipakai untuk seluruh isi satu jawaban API,
    termasuk deret harga lama, supaya bentuk grafiknya tidak berubah oleh pergerakan kurs."""
    d = baca("SELECT tanggal, kurs, sumber FROM kurs_harian ORDER BY tanggal DESC LIMIT 1")
    return None if d.empty else d.iloc[0].to_dict()


def baca_keadaan(kunci):
    d = baca("SELECT nilai FROM keadaan WHERE kunci = :k", k=kunci)
    return None if d.empty else json.loads(d.iloc[0, 0])


def konfigurasi():
    """Nilai yang boleh diubah super administrator. Sisanya dikunci di pengaturan.py."""
    nilai = {"nilai_portofolio": P.NILAI_PORTOFOLIO_BAWAAN, "waktu_batch": P.WAKTU_BATCH_BAWAAN}
    d = baca("SELECT kunci, nilai FROM konfigurasi")
    for _, b in d.iterrows():
        if b["kunci"] == "nilai_portofolio":
            nilai["nilai_portofolio"] = float(b["nilai"])
        elif b["kunci"] == "waktu_batch":
            nilai["waktu_batch"] = str(b["nilai"])
    return nilai


def pair_aktif(tersedia):
    d = baca("SELECT pair, aktif FROM pair_dipantau")
    if d.empty:
        return tersedia
    aktif = set(d.loc[d["aktif"] == 1, "pair"])
    return [p for p in tersedia if p in aktif]


def catat_log(mulai, status, tanggal_data=None, sumber=None, pesan=""):
    with mesin().begin() as k:
        k.execute(text("INSERT INTO log_batch (mulai, selesai, status, tanggal_data, sumber, pesan) "
                       "VALUES (:m, :s, :st, :t, :su, :p)"),
                  {"m": mulai, "s": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "st": status, "t": tanggal_data, "su": sumber, "p": pesan[:4000]})
