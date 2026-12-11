"""Layanan API untuk antarmuka web (lapis layanan, subbab 3.5.7).

API ini hanya membaca hasil yang sudah disimpan batch harian. Satu-satunya
perhitungan yang dilakukan di sini adalah risiko portofolio masukan pengguna
(KF-09 sampai KF-11), dan itu memakai bahan yang sudah disiapkan batch.

Model dan seluruh perhitungan tetap dalam USDT. Rupiah hanya lapisan tampilan
di sini: satu jawaban memakai satu kurs, yaitu kurs batch terakhir.

Jalankan:  uvicorn skripsi_server.api:app --host 127.0.0.1 --port 8000
Dokumentasi otomatis: http://alamat-server:8000/docs
"""
import math
import os
import re
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import basis_data as bd
from . import evaluasi
from . import pengaturan as P
from . import risiko, ticker


def panaskan_cache():
    """Isi penyimpanan sementara saat API menyala, supaya permintaan pertama tidak lambat.
    Basis data yang belum siap tidak boleh menggagalkan API: cache terisi di permintaan berikutnya."""
    try:
        _dari_cache("ringkasan", lambda: bd.baca_keadaan("ringkasan"))
        _dari_cache("bahan_risiko", lambda: bd.baca_keadaan("bahan_risiko"))
        _dari_cache("kurs", bd.kurs_terakhir)
    except Exception as e:  # noqa: BLE001
        print(f"pemanasan cache dilewati: {type(e).__name__}", flush=True)


@asynccontextmanager
async def _masa_hidup(_):
    panaskan_cache()
    if P.SERVERLESS:
        # Vercel: tanpa tugas latar, ticker disegarkan saat /api/pairs diminta
        yield
        return
    berhenti = ticker.mulai()
    yield
    berhenti.set()


_DOKUMENTASI = {"docs_url": None, "redoc_url": None, "openapi_url": None} if P.PRODUKSI else {}

app = FastAPI(title="API Platform Peramalan dan Risiko Kripto",
              description="Membaca hasil batch harian untuk dasbor. Bukan rekomendasi finansial.",
              version="1.0", lifespan=_masa_hidup, **_DOKUMENTASI)
app.add_middleware(CORSMiddleware,
                   allow_origins=os.getenv("CORS_ORIGIN", "http://localhost:3000").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["*"])

PENYANGKALAN = ("Seluruh angka merupakan hasil pemodelan statistik untuk keperluan penelitian, "
                "bukan saran atau rekomendasi investasi.")

NAMA_PAIR = {"BTCUSDT": "Bitcoin", "ETHUSDT": "Ethereum", "BNBUSDT": "BNB"}
NAMA_VARIAN = {"HS": "Simulasi historis dasar",
               "FHS": "FHS tanpa penyesuaian rata-rata",
               "FHS + drift": "FHS dengan penyesuaian rata-rata"}
VARIAN_SISTEM = "FHS + drift"
URUTAN_MODEL = ["LSTM", "GRU", "XGBoost", "Ensemble", "ARIMA", "Naive"]
NAMA_MODEL = {"Naive": "Naive Random Walk"}
KATEGORI_SENTIMEN = {"Extreme Fear": "Sangat Takut", "Fear": "Takut", "Neutral": "Netral",
                     "Greed": "Serakah", "Extreme Greed": "Sangat Serakah"}
RENTANG_HARGA = (30, 90, 180)
UMUR_CACHE_DETIK = 60    # hasil batch baru terlihat paling lambat 60 detik sesudah tersimpan
_sementara = {}
HARI_RIWAYAT_SENTIMEN = 30

PESAN_PAIR = "Pilih aset dari BTC/USDT, ETH/USDT, atau BNB/USDT."
PESAN_BELUM_ADA = "Data belum tersedia. Data akan muncul setelah proses harian berikutnya selesai."
PESAN_RENTANG = "Pilih rentang 30, 90, atau 180 hari."
PESAN_KOSONG = "Isi jumlah kepemilikan minimal satu aset untuk menghitung risiko."
PESAN_NEGATIF = "Jumlah kepemilikan tidak boleh negatif. Isi 0 jika Anda tidak memiliki aset ini."
PESAN_BUKAN_ANGKA = "Gunakan angka, dengan koma sebagai pemisah desimal. Contoh: 0,25"
PESAN_JSON = "Data yang dikirim tidak terbaca. Muat ulang halaman, lalu coba lagi."
PESAN_SERVER = "Terjadi kendala pada server. Muat ulang halaman, lalu coba lagi beberapa saat lagi."
PESAN_PERIODE = "Pilih periode uji atau validasi."

# deret risiko harian tiap periode: uji dari notebook 05, validasi dari hitung_ulang_artikel
BERKAS_RISIKO_PERIODE = {"uji": "risiko_harian.csv", "validasi": "risiko_harian_validasi.csv"}
KRITERIA_VAR = ("Varian diterima hanya kalau lolos uji Kupiec, uji independensi Christoffersen, dan uji cakupan "
                "bersyarat Christoffersen pada taraf 5 persen. Varian yang diterima dibandingkan dengan keparahan "
                "pelanggaran dan kerugian kuantil; nilai yang lebih kecil lebih baik.")

# galat dari kerangka kerja sendiri, misalnya alamat yang tidak ada
GALAT_UMUM = {404: ("tidak_ditemukan", "Alamat yang diminta tidak ditemukan. Periksa kembali alamatnya."),
              405: ("metode_tidak_diizinkan", "Cara pemanggilan ini tidak didukung. Gunakan metode yang tersedia.")}


def _galat(status, kode, pesan):
    return HTTPException(status, {"galat": kode, "pesan": pesan})


def _jawaban_galat(status, kode, pesan, headers=None):
    return JSONResponse({"galat": kode, "pesan": pesan}, status_code=status, headers=headers)


@app.exception_handler(StarletteHTTPException)
def _tangani_http(_, e):
    if isinstance(e.detail, dict):
        return JSONResponse(e.detail, status_code=e.status_code, headers=e.headers)
    kode, pesan = GALAT_UMUM.get(e.status_code, ("galat_server", PESAN_SERVER))
    return _jawaban_galat(e.status_code, kode, pesan, e.headers)


@app.exception_handler(RequestValidationError)
def _tangani_validasi(_, e):
    """Pesan bawaan Pydantic berbahasa Inggris, jadi tidak pernah diteruskan ke klien.

    Hanya tiga parameter yang divalidasi kerangka kerja: rentang, pair, dan badan JSON.
    Isi kepemilikan diperiksa sendiri, jadi yang tersisa hanya JSON yang tidak terbaca.
    """
    for g in e.errors():
        if "rentang" in g["loc"]:
            return _jawaban_galat(422, "rentang_tidak_sah", PESAN_RENTANG)
        if "pair" in g["loc"]:
            return _jawaban_galat(422, "pair_tidak_dikenal", PESAN_PAIR)
    return _jawaban_galat(422, "json_tidak_sah", PESAN_JSON)


@app.exception_handler(Exception)
def _tangani_tak_terduga(_, e):
    # rincian galat tetap masuk log server lewat uvicorn, tetapi tidak dikirim ke klien
    return _jawaban_galat(500, "galat_server", PESAN_SERVER)


def _dari_cache(kunci, ambil):
    """Penyimpanan sementara pada subbab 3.5.7: data yang sering diminta ditahan di memori
    supaya permintaan berulang tidak selalu mencapai basis data. Nilai kosong tidak ditahan,
    supaya hasil batch pertama langsung terlihat."""
    sekarang = time.monotonic()
    ada = _sementara.get(kunci)
    if ada is not None and sekarang - ada[0] < UMUR_CACHE_DETIK:
        return ada[1]
    nilai = ambil()
    if nilai is not None:
        _sementara[kunci] = (sekarang, nilai)
    return nilai


def _ringkasan():
    r = _dari_cache("ringkasan", lambda: bd.baca_keadaan("ringkasan"))
    if r is None:
        raise _galat(503, "data_belum_tersedia", PESAN_BELUM_ADA)
    return r


def _kurs():
    """Dipanggil sekali per jawaban, supaya seluruh angka rupiah di dalamnya memakai kurs yang sama."""
    k = _dari_cache("kurs", bd.kurs_terakhir)
    if k is None:
        raise _galat(503, "data_belum_tersedia", PESAN_BELUM_ADA)
    return float(k["kurs"])


def _cek_pair(pair, r):
    pair = pair.upper().replace("/", "")
    if pair not in r["pair"]:
        raise _galat(404, "pair_tidak_dikenal", PESAN_PAIR)
    return pair


def _cek_pair_penelitian(pair):
    """Hasil penelitian tersedia untuk ketiga pair, terlepas dari status pemantauannya."""
    pair = pair.upper().replace("/", "")
    if pair not in P.PAIR_PENELITIAN:
        raise _galat(422, "pair_tidak_dikenal", PESAN_PAIR)
    return pair


def _bungkus(isi, r, kurs=None):
    tambahan = {} if kurs is None else {"kurs_usdt_idr": kurs, "satuan_harga": "IDR"}
    return {"diperbarui": r["dibuat"], "tanggal_data": r["tanggal_data"], "penyangkalan": PENYANGKALAN,
            **tambahan, **isi}


def _waktu_close(r):
    """Candle harian ditutup pukul 00:00 UTC pada hari sesudah tanggalnya."""
    return f"{r['tanggal_target']}T00:00:00Z"


def _model_lengkap(pair):
    # sengaja tidak memanggil model_dasar.pair_tersedia: modul itu memuat torch, padahal
    # API tidak melakukan inferensi dan tidak perlu menanggung memori sebesar itu
    berkas = [f"lstm_{pair}.pt", f"gru_{pair}.pt", f"xgb_{pair}.json", f"scaler_{pair}.pkl"]
    return all((P.FOLDER_MODEL / b).exists() for b in berkas)


def _bahan():
    b = _dari_cache("bahan_risiko", lambda: bd.baca_keadaan("bahan_risiko"))
    if b is None:
        raise _galat(503, "data_belum_tersedia", PESAN_BELUM_ADA)
    return b


def _mdd_jendela(jendela, alokasi):
    """MDD pada jendela 250 hari yang sama dengan VaR, supaya KF-07 dan KF-10 sebanding."""
    return risiko.mdd(np.cumprod(1 + jendela @ alokasi))[0]


@lru_cache(maxsize=None)
def _csv(nama):
    """Hasil penelitian tidak berubah selama sistem berjalan, jadi cukup dibaca sekali."""
    f = P.FOLDER_HASIL_PENELITIAN / nama
    if not f.exists():
        raise _galat(503, "data_belum_tersedia", PESAN_BELUM_ADA)
    return pd.read_csv(f)


@app.get("/api/kesehatan")
def kesehatan():
    return {"status": "hidup"}


@app.get("/api/pairs")
def daftar_pair():
    """KF-02: pair yang dipantau dan berkas modelnya lengkap, dengan harga saat ini."""
    r = _ringkasan()
    kurs = _kurs()
    lengkap = [p for p in P.PAIR_PENELITIAN if _model_lengkap(p)]
    if P.SERVERLESS:
        ticker.segarkan_bila_basi()
    data = []
    for p in bd.pair_aktif(lengkap):
        if p not in r["pair"]:
            continue
        t = ticker.baca(p)
        if t is not None:
            harga, perubahan, waktu = t["harga_usdt"], t["perubahan_24j_persen"], t["diperbarui"]
        else:
            # ticker belum pernah berhasil: pakai dua close terakhir, dan diperbarui menunjukkan waktu data itu
            d = bd.baca("SELECT close FROM harga_harian WHERE pair = :p AND tanggal <= :t "
                        "ORDER BY tanggal DESC LIMIT 2", p=p, t=r["tanggal_data"])["close"]
            harga, waktu = float(d.iloc[0]), _waktu_close(r)
            perubahan = (harga / float(d.iloc[1]) - 1) * 100 if len(d) == 2 else 0.0
        data.append({"pair": p, "nama": NAMA_PAIR[p], "harga": harga * kurs,
                     "perubahan_24j_persen": perubahan, "diperbarui": waktu})
    return _bungkus({"data": data}, r, kurs)


@app.get("/api/prediksi/{pair}")
def prediksi(pair: str):
    """KF-03, KF-04: perkiraan besok, arah, selisih, dan rata-rata kesalahan 30 hari."""
    r = _ringkasan()
    pair = _cek_pair(pair, r)
    kurs = _kurs()
    x = r["pair"][pair]
    return _bungkus({"pair": pair, "tanggal_prediksi": r["tanggal_target"],
                     "harga_terakhir": x["close_hari_ini"] * kurs, "harga_prediksi": x["ramal_close"] * kurs,
                     "arah": x["arah"], "selisih_absolut": abs(x["selisih"]) * kurs,
                     "selisih_persen": abs(x["ramal_persen"]), "mape_30h": x["mape_30_hari"],
                     "rentang_bawah": x["rentang_bawah"] * kurs, "rentang_atas": x["rentang_atas"] * kurs,
                     "basis_rentang": "harga_prediksi ± MAPE 30 hari terakhir"}, r, kurs)


@app.get("/api/prediksi/{pair}/rincian")
def rincian_prediksi(pair: str):
    """KF-05: perkiraan tiap model dan bobotnya. Bobot dikirim tanpa pembulatan."""
    r = _ringkasan()
    pair = _cek_pair(pair, r)
    kurs = _kurs()
    x = r["pair"][pair]
    model = [{"nama": m, "harga_prediksi": x["model"][m]["ramal_close"] * kurs, "bobot": x["model"][m]["bobot"]}
             for m in P.MODEL_DASAR]
    return _bungkus({"pair": pair, "tanggal_prediksi": r["tanggal_target"], "model": model,
                     "ensemble": {"harga_prediksi": x["ramal_close"] * kurs},
                     "jendela_bobot": "30 hari terakhir sebelum hari prediksi"}, r, kurs)


@app.get("/api/harga/{pair}")
def harga(pair: str, rentang: int = Query(90)):
    """KF-06: deret harga penutupan dan titik perkiraan ensemble."""
    if rentang not in RENTANG_HARGA:
        raise _galat(422, "rentang_tidak_sah", PESAN_RENTANG)
    r = _ringkasan()
    pair = _cek_pair(pair, r)
    kurs = _kurs()
    x = r["pair"][pair]
    h = bd.baca("SELECT tanggal, close FROM harga_harian WHERE pair = :p AND tanggal <= :t ORDER BY tanggal",
                p=pair, t=r["tanggal_data"]).tail(rentang)
    deret = [{"tanggal": t, "penutupan": float(c) * kurs} for t, c in zip(h["tanggal"], h["close"])]
    return _bungkus({"pair": pair, "rentang_hari": rentang, "deret": deret,
                     "titik_prediksi": {"tanggal": r["tanggal_target"], "harga": x["ramal_close"] * kurs,
                                        "rentang_bawah": x["rentang_bawah"] * kurs,
                                        "rentang_atas": x["rentang_atas"] * kurs}}, r, kurs)


@app.get("/api/risiko/acuan")
def risiko_acuan():
    """KF-07: risiko portofolio acuan, varian FHS dengan penyesuaian rata-rata."""
    r = _ringkasan()
    b = _bahan()
    # nilai acuan sudah rupiah dan persennya tidak bergantung kurs, jadi tetap berjalan tanpa kurs
    nilai = int(bd.konfigurasi()["nilai_portofolio"])
    x = r["risiko_acuan"][VARIAN_SISTEM]
    alokasi = np.full(len(b["pair"]), 1 / len(b["pair"]))
    # risiko.py menyimpan besar kerugian sebagai angka positif; kontrak memakai negatif
    var_persen, cvar_persen = -x["var_persen"], -x["cvar_persen"]
    return _bungkus({"komposisi": "sepertiga tiap aset, diseimbangkan ulang harian",
                     "nilai_ilustratif": nilai, "tingkat_kepercayaan": P.TINGKAT_KEPERCAYAAN,
                     "var_persen": var_persen, "var_rupiah": var_persen / 100 * nilai,
                     "cvar_persen": cvar_persen, "cvar_rupiah": cvar_persen / 100 * nilai,
                     "mdd_persen": _mdd_jendela(np.array(b["jendela"]), alokasi),
                     "tanggal": r["tanggal_data"]}, r)


@app.get("/api/sentimen")
def sentimen():
    """KF-08: indeks sentimen terkini dan riwayat 30 hari."""
    r = _ringkasan()
    s = r["sentimen"]
    d = bd.baca("SELECT tanggal, fng FROM sentimen_harian ORDER BY tanggal").tail(HARI_RIWAYAT_SENTIMEN)
    return _bungkus({"skor": int(s["nilai"]), "kategori": KATEGORI_SENTIMEN.get(s["kategori"], s["kategori"]),
                     "riwayat": [{"tanggal": t, "skor": int(v)} for t, v in zip(d["tanggal"], d["fng"])]}, r)


# satu angka dengan paling banyak satu pemisah desimal. Teks seperti "1.000,5" sengaja
# tidak cocok, karena sistem tidak menebak mana pemisah ribuan
POLA_ANGKA = re.compile(r"-?([0-9]+[.,]?[0-9]*|[.,][0-9]+)")


def _ke_angka(v):
    """Ubah satu isian mentah menjadi float. Kembalikan None kalau bukan angka.

    Tipe Pydantic tidak dipakai di sini karena ia mengubah true menjadi 1 dan menolak
    "0,25", sedangkan tabel KF-09 menuntut sebaliknya. Isian kosong berarti 0.
    """
    if v is None:
        return 0.0
    if isinstance(v, bool):    # bool turunan int, jadi harus diperiksa lebih dulu
        return None
    if isinstance(v, str):
        teks = v.strip()
        if teks == "":
            return 0.0
        if not POLA_ANGKA.fullmatch(teks):
            return None
        v = teks.replace(",", ".")
    elif not isinstance(v, (int, float)):
        return None
    try:
        x = float(v)
    except OverflowError:
        return None
    return x if math.isfinite(x) else None


def _baca_kepemilikan(isi, daftar_pair):
    """Validasi KF-09. Urutannya: pair tidak dikenal, bukan angka, negatif, kosong."""
    mentah = isi.get("kepemilikan") if isinstance(isi, dict) else None
    if not isinstance(mentah, dict):
        raise _galat(422, "kepemilikan_kosong", PESAN_KOSONG)
    bersih = {k.upper().replace("/", ""): v for k, v in mentah.items()}
    if any(k not in daftar_pair for k in bersih):
        raise _galat(422, "pair_tidak_dikenal", PESAN_PAIR)
    jumlah = {k: _ke_angka(v) for k, v in bersih.items()}
    if any(v is None for v in jumlah.values()):
        raise _galat(422, "bukan_angka", PESAN_BUKAN_ANGKA)
    if any(v < 0 for v in jumlah.values()):
        raise _galat(422, "kepemilikan_negatif", PESAN_NEGATIF)
    if not any(v > 0 for v in jumlah.values()):
        raise _galat(422, "kepemilikan_kosong", PESAN_KOSONG)
    return jumlah


@app.post("/api/risiko/portofolio")
def risiko_portofolio(isi: Any = Body(None)):
    """KF-09 sampai KF-11: risiko untuk portofolio yang dimasukkan pengguna.

    kepemilikan = jumlah koin tiap pair, misalnya {"BTCUSDT": 0.01, "ETHUSDT": 0.5}.
    Isi permintaan tidak ditulis ke mana pun: lembar persetujuan menyatakan sistem
    tidak menyimpan data pengguna.
    """
    r = _ringkasan()
    b = _bahan()
    jumlah = _baca_kepemilikan(isi, b["pair"])
    nilai_tiap = np.array([jumlah.get(p, 0.0) * b["close_terakhir"][p] for p in b["pair"]])
    total = float(nilai_tiap.sum())
    if not math.isfinite(total):    # angka sah, tetapi terlalu besar untuk dihitung
        raise _galat(422, "bukan_angka", PESAN_BUKAN_ANGKA)
    kurs = _kurs()
    alokasi = nilai_tiap / total
    jendela = np.array(b["jendela"])
    bahan = {"jendela": jendela, "z": np.array(b["z"]),
             "sigma_besok": np.array(b["sigma_besok"]), "mu": np.array(b["mu"])}
    hasil, deret = risiko.hitung_portofolio(bahan, alokasi, total * kurs)
    mdd_persen = _mdd_jendela(jendela, alokasi)

    varian = []
    for v in P.VARIAN:
        baris = {"nama": NAMA_VARIAN[v]}
        if v == VARIAN_SISTEM:
            baris["diusulkan"] = True
        varian.append({**baris, "var_persen": -hasil[v]["var_persen"], "cvar_persen": -hasil[v]["cvar_persen"],
                       "mdd_persen": mdd_persen})

    hs = deret["HS"]
    terburuk = int(hs.argmin())
    contoh = None
    if hs[terburuk] * 100 < -hasil[VARIAN_SISTEM]["var_persen"]:
        contoh = {"tanggal": b["tanggal_jendela"][terburuk], "kerugian_persen": float(hs[terburuk] * 100)}
    return _bungkus({"nilai_portofolio": total * kurs,
                     "bobot_terhitung": {p: float(x) for p, x in zip(b["pair"], alokasi)},
                     "tingkat_kepercayaan": P.TINGKAT_KEPERCAYAAN, "varian": varian,
                     "sebaran_harian": hs.tolist(), "contoh_pelanggaran": contoh}, r, kurs)


# KF-12 sampai KF-14 menampilkan hasil penelitian pada 95 persen dan jendela 30 hari. Sumbernya
# berkas CSV, jadi tetap berjalan walaupun batch atau kurs belum tersedia, dan MAE serta RMSE
# tetap dalam USDT supaya angkanya sama dengan tabel di Bab IV.

@app.get("/api/performa")
def performa(pair: str = Query(...)):
    """KF-12: metrik enam pendekatan pada data uji."""
    pair = _cek_pair_penelitian(pair)
    m = _csv("tabel_metrik.csv")
    m = m[m["pair"] == pair].set_index("model")
    u = _csv("bobot_harian.csv")
    u = u[(u["pair"] == pair) & (u["bagian"] == "uji")]["tanggal"]
    model = []
    for nama in URUTAN_MODEL:
        x = m.loc[nama]
        arah = x["Akurasi arah (%)"]
        # ramalan naive menyalin harga hari ini, jadi tidak punya arah: null, bukan 0
        model.append({"nama": NAMA_MODEL.get(nama, nama), "mae": float(x["MAE"]), "rmse": float(x["RMSE"]),
                      "mape": float(x["MAPE (%)"]), "akurasi_arah": None if pd.isna(arah) else float(arah)})
    return {"penyangkalan": PENYANGKALAN, "pair": pair,
            "periode_uji": {"mulai": u.min(), "selesai": u.max(), "jumlah_hari": int(u.nunique())},
            "model": model, "satuan_harga": "USDT",
            "catatan_skala": "MAE, RMSE, dan MAPE dihitung pada skala harga"}


@app.get("/api/performa/bobot")
def performa_bobot(pair: str = Query(...)):
    """KF-13: pergerakan bobot ensemble selama periode pengujian."""
    pair = _cek_pair_penelitian(pair)
    d = _csv("bobot_harian.csv")
    d = d[(d["pair"] == pair) & (d["bagian"] == "uji")].sort_values("tanggal")
    deret = [{"tanggal": t, "lstm": l, "gru": g, "xgboost": x}
             for t, l, g, x in zip(d["tanggal"], d["LSTM"], d["GRU"], d["XGBoost"])]
    return {"penyangkalan": PENYANGKALAN, "pair": pair, "deret": deret}


def _status(lolos):
    return "diterima" if lolos else "ditolak"


@app.get("/api/validasi/kupiec")
def validasi_kupiec(periode: str = Query("uji")):
    """KF-14: validasi VaR portofolio acuan seperti Tabel 7 artikel. Metode ini tidak menguji per aset.

    Statistik dihitung di sini dari deret risiko harian dengan evaluasi.uji_var: Kupiec (persamaan 13),
    lalu Christoffersen independensi dan cakupan bersyarat (persamaan 14 dan 15). Kolom yang sudah ada
    tetap berarti uji Kupiec. Kriteria artikel ada di kesimpulan_gabungan: varian diterima hanya kalau
    lolos ketiga uji pada taraf 5 persen.

    periode=uji (bawaan) untuk data uji, periode=validasi untuk periode kedua. Periode validasi dipakai
    untuk early stopping model dasar, jadi hanya pemeriksaan konsistensi, bukan pengganti data uji.
    """
    if periode not in BERKAS_RISIKO_PERIODE:
        raise _galat(422, "periode_tidak_sah", PESAN_PERIODE)
    d = _csv(BERKAS_RISIKO_PERIODE[periode])
    p_harapan = 1 - P.TINGKAT_KEPERCAYAAN
    hasil = []
    for v in P.VARIAN:
        u = evaluasi.uji_var(d["return_sebenarnya"], d[f"VaR {v}"], p_harapan)
        hasil.append({"pair": "PORTOFOLIO_ACUAN", "varian": NAMA_VARIAN[v], "jumlah_hari": u["n"],
                      "pelanggaran": u["pelanggaran"], "pelanggaran_diharapkan": u["diharapkan"],
                      "statistik_lr": u["lr_pof"], "nilai_p": u["p_pof"],
                      "kesimpulan": _status(u["lolos"]["kupiec"]),
                      "christoffersen": {"statistik_lr_ind": u["lr_ind"], "nilai_p_ind": u["p_ind"],
                                         "kesimpulan_ind": _status(u["lolos"]["independensi"]),
                                         "statistik_lr_cc": u["lr_cc"], "nilai_p_cc": u["p_cc"],
                                         "kesimpulan_cc": _status(u["lolos"]["cakupan_bersyarat"])},
                      "kesimpulan_gabungan": _status(u["diterima"]),
                      "rata_var_persen": u["rata_var_persen"],
                      "rata_cvar_persen": float(d[f"CVaR {v}"].mean() * 100),
                      "keparahan_pelanggaran_persen": u["keparahan_persen"],
                      "kerugian_kuantil": u["kerugian_kuantil"],
                      "tanggal_pelanggaran": d.loc[u["langgar"], "tanggal_dinilai"].tolist()})
    return {"penyangkalan": PENYANGKALAN, "tingkat_kepercayaan": P.TINGKAT_KEPERCAYAAN,
            "periode": {"nama": periode, "mulai": str(d["tanggal"].min()), "selesai": str(d["tanggal"].max()),
                        "jumlah_hari": int(len(d))},
            "kriteria": KRITERIA_VAR, "hasil": hasil}
