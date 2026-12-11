"""Periksa apakah sistem yang berjalan memberi hasil yang sama dengan penelitian di Colab.

Skrip ini menjalankan batch sendiri pada basis data sementara, dengan riwayat yang
dihitung otomatis supaya mencakup seluruh periode uji mulai 2025-04-02. Basis data
sistem tidak disentuh. Hasilnya dibandingkan dengan berkas notebook 03, 04, dan 05.

Kesimpulan SAMA hanya keluar kalau keempat syarat berikut terpenuhi:
  1. beda relatif ramalan terbesar paling banyak 1e-6
  2. beda VaR HS terbesar paling banyak 1e-9 poin persen
  3. beda VaR FHS dan FHS + drift terbesar paling banyak 0,05 poin persen,
     karena optimasi GARCH dijalankan ulang dan bisa sedikit berbeda
  4. jumlah pelanggaran tiap varian selama 274 hari periode uji sama persis
     dengan tabel_uji_kupiec.csv

Jalankan:  python -m skripsi_server.periksa_kesamaan > hasil/bukti_kesamaan.txt

Isi PERIKSA_DATABASE_URL untuk memeriksa di PostgreSQL. Arahkan ke basis data khusus
pemeriksaan, jangan ke basis data sistem.
"""
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from . import basis_data as bd
from . import batch_harian
from . import pengaturan as P

AWAL_UJI = pd.Timestamp("2025-04-02")
AMBANG_RAMALAN = 1e-6
AMBANG_VAR_HS = 1e-9
AMBANG_VAR_FHS = 0.05
MARGIN_HARI = 5
_VERSI = {"postgresql": text("SHOW server_version"), "sqlite": text("SELECT sqlite_version()")}


def hari_riwayat_perlu(sekarang):
    """Jumlah hari ke belakang supaya batch mencakup hari pertama periode uji."""
    return (pd.Timestamp(sekarang).normalize() - AWAL_UJI).days + MARGIN_HARI


def nilai_syarat(beda_ramalan, beda_var, pelanggaran_sistem, pelanggaran_tabel):
    """Keempat syarat sebagai daftar (nama, angka, ambang, lolos). Tanpa data = tidak lolos."""
    syarat = [("ramalan, beda relatif terbesar", beda_ramalan, AMBANG_RAMALAN,
               beda_ramalan is not None and beda_ramalan <= AMBANG_RAMALAN)]
    for v in P.VARIAN:
        ambang = AMBANG_VAR_HS if v == "HS" else AMBANG_VAR_FHS
        b = beda_var.get(v)
        syarat.append((f"VaR {v}, beda terbesar (poin persen)", b, ambang, b is not None and b <= ambang))
    for v in P.VARIAN:
        s, t = pelanggaran_sistem.get(v), pelanggaran_tabel.get(v)
        selisih = None if s is None or t is None else abs(s - t)
        syarat.append((f"pelanggaran {v}: sistem {s}, tabel {t}", selisih, 0, selisih == 0))
    return syarat


def _bandingkan():
    uji = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "bobot_harian.csv", parse_dates=["tanggal"])
    uji = uji.loc[uji["bagian"] == "uji", "tanggal"].drop_duplicates()
    akhir_uji = uji.max()

    srv = bd.baca("SELECT tanggal, pair, model, ramal_close FROM prediksi_harian")
    srv["tanggal"] = pd.to_datetime(srv["tanggal"])
    riset = pd.concat([pd.read_csv(P.FOLDER_OLAHAN_PENELITIAN / "prediksi.csv", parse_dates=["tanggal"]),
                       pd.read_csv(P.FOLDER_OLAHAN_PENELITIAN / "ensemble.csv", parse_dates=["tanggal"])])
    g = srv.merge(riset[["tanggal", "pair", "model", "ramal_close"]], on=["tanggal", "pair", "model"],
                  suffixes=("_sistem", "_penelitian"))
    g = g[(g["tanggal"] >= AWAL_UJI) & (g["tanggal"] <= akhir_uji)]
    beda_ramalan = None
    print("RAMALAN")
    if len(g):
        g["beda_relatif"] = (g["ramal_close_sistem"] - g["ramal_close_penelitian"]).abs() / g["ramal_close_penelitian"]
        beda_ramalan = float(g["beda_relatif"].max())
        print(f"  dibandingkan: {len(g)} baris, {g['tanggal'].min().date()} sampai {g['tanggal'].max().date()}")
        print(g.groupby(["pair", "model"])["beda_relatif"].max().rename("beda relatif terbesar").to_string())
    harapan = len(uji) * len(P.PAIR_PENELITIAN) * (len(P.MODEL_DASAR) + 1)
    if len(g) != harapan:
        print(f"  CATATAN: yang dibandingkan {len(g)} baris, seharusnya {harapan} baris")
        beda_ramalan = None

    rs = bd.baca("SELECT tanggal, varian, var_persen, langgar FROM risiko_harian")
    rs["tanggal"] = pd.to_datetime(rs["tanggal"])
    rr = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "risiko_harian.csv", parse_dates=["tanggal"])
    kupiec = pd.read_csv(P.FOLDER_HASIL_PENELITIAN / "tabel_uji_kupiec.csv").set_index("Varian")

    beda_var, pelanggaran_sistem, pelanggaran_tabel = {}, {}, {}
    print("\nVaR dan pelanggaran")
    for v in P.VARIAN:
        b = rs[rs["varian"] == v].merge(rr[["tanggal", f"VaR {v}"]], on="tanggal")
        pelanggaran_tabel[v] = int(kupiec.loc[v, "Pelanggaran"])
        if len(b) != len(rr):
            print(f"  VaR {v:<12}: hanya {len(b)} dari {len(rr)} hari bertumpuk")
            continue
        beda_var[v] = float((b["var_persen"] - b[f"VaR {v}"] * 100).abs().max())
        pelanggaran_sistem[v] = int(b["langgar"].astype(float).sum())
        print(f"  VaR {v:<12}: {len(b)} hari, beda terbesar {beda_var[v]:.12f} poin persen, "
              f"pelanggaran sistem {pelanggaran_sistem[v]}, tabel {pelanggaran_tabel[v]}")
    return nilai_syarat(beda_ramalan, beda_var, pelanggaran_sistem, pelanggaran_tabel)


def commit_kode(folder=None):
    """Commit dari git. Di server tidak ada .git, jadi dibaca dari KODE_VERSI yang ditulis saat pengemasan."""
    folder = folder or Path(__file__).resolve().parent.parent
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=folder,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        f = Path(folder) / "KODE_VERSI"
        return f.read_text(encoding="utf-8").strip() if f.exists() else "tidak diketahui"


def _cetak_lingkungan():
    import arch
    import numpy
    import scipy
    import sklearn
    import torch
    import xgboost
    print(f"Waktu pemeriksaan : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print(f"Commit kode       : {commit_kode()}")
    print(f"Python            : {platform.python_version()}")
    print(f"pandas            : {pd.__version__}")
    print(f"numpy             : {numpy.__version__}")
    print(f"scikit-learn      : {sklearn.__version__}")
    print(f"torch             : {torch.__version__}")
    print(f"xgboost           : {xgboost.__version__}")
    print(f"arch              : {arch.__version__}")
    print(f"scipy             : {scipy.__version__}")
    print(f"Folder model      : {P.FOLDER_MODEL}")


def main():
    for f in (P.FOLDER_OLAHAN_PENELITIAN / "prediksi.csv", P.FOLDER_OLAHAN_PENELITIAN / "ensemble.csv",
              P.FOLDER_HASIL_PENELITIAN / "risiko_harian.csv", P.FOLDER_HASIL_PENELITIAN / "tabel_uji_kupiec.csv"):
        if not f.exists():
            print(f"berkas penelitian tidak ada: {f}")
            return 1

    _cetak_lingkungan()
    P.HARI_RIWAYAT = hari_riwayat_perlu(datetime.now(timezone.utc).date())
    print(f"HARI_RIWAYAT      : {P.HARI_RIWAYAT} (dihitung otomatis supaya mencakup {AWAL_UJI.date()})\n")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # basis data terpisah, supaya riwayat panjang ini tidak mengisi basis data sistem
        P.DATABASE_URL = os.getenv("PERIKSA_DATABASE_URL") or f"sqlite:///{Path(tmp) / 'periksa.db'}"
        bd._mesin = None
        print(f"Basis data        : {bd.mesin().dialect.name} {bd.mesin().connect().scalar(_VERSI[bd.mesin().dialect.name])}\n")
        if batch_harian.jalankan() != 0:
            print("\nBATCH GAGAL: pemeriksaan tidak bisa dilanjutkan.")
            return 1
        print()
        syarat = _bandingkan()
        bd.mesin().dispose()

    print("\nSYARAT")
    for nama, angka, ambang, lolos in syarat:
        print(f"  [{'LOLOS' if lolos else 'TIDAK'}] {nama}: {angka} (ambang {ambang})")
    print()
    ok = all(s[3] for s in syarat)
    print("SAMA: sistem memakai model dan rumus yang sama dengan penelitian." if ok
          else "BERBEDA: ada syarat yang tidak terpenuhi, lihat daftar di atas.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
