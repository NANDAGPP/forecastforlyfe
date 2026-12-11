"""A4: bentuk galat dan validasi KF-09. Kasus di sini menjadi bahan tabel black box di Bab IV."""
import pytest
from fastapi.testclient import TestClient

from skripsi_server import api

URL = "/api/risiko/portofolio"
PAIR = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
RINGKASAN = {"dibuat": "2026-11-02T00:06:00+00:00", "tanggal_data": "2026-11-01", "tanggal_target": "2026-11-02",
             "pair": {p: {} for p in PAIR}}
BAHAN = {"tanggal": "2026-11-01", "pair": PAIR, "tanggal_jendela": ["2026-10-30", "2026-10-31", "2026-11-01"],
         "close_terakhir": {"BTCUSDT": 100.0, "ETHUSDT": 10.0, "BNBUSDT": 1.0},
         "jendela": [[-0.02, -0.03, -0.01], [0.01, 0.02, 0.0], [0.03, 0.01, 0.02]],
         "z": [[-1.0, -1.5, -0.5], [0.5, 1.0, 0.0], [1.5, 0.5, 1.0]],
         "sigma_besok": [0.02, 0.02, 0.02], "mu": [0.001, 0.001, 0.001]}

KOSONG = ("kepemilikan_kosong", "Isi jumlah kepemilikan minimal satu aset untuk menghitung risiko.")
NEGATIF = ("kepemilikan_negatif", "Jumlah kepemilikan tidak boleh negatif. Isi 0 jika Anda tidak memiliki aset ini.")
BUKAN_ANGKA = ("bukan_angka", "Gunakan angka, dengan koma sebagai pemisah desimal. Contoh: 0,25")
PAIR_ASING = ("pair_tidak_dikenal", "Pilih aset dari BTC/USDT, ETH/USDT, atau BNB/USDT.")


@pytest.fixture
def klien(db):
    with db.transaksi() as k:
        db.simpan_keadaan(k, "ringkasan", RINGKASAN)
        db.simpan_keadaan(k, "bahan_risiko", BAHAN)
        db.simpan_kurs(k, "2026-11-02", 18000.0, "indodax")
    # raise_server_exceptions=False supaya galat 500 terlihat seperti yang diterima klien
    return TestClient(api.app, raise_server_exceptions=False)


def cocok(r, status, galat):
    assert r.status_code == status
    assert r.json() == {"galat": galat[0], "pesan": galat[1]}


# ---------------- tujuh baris tabel KF-09 ----------------

@pytest.mark.parametrize("badan", [{"kepemilikan": {"BTCUSDT": "", "ETHUSDT": "", "BNBUSDT": ""}},
                                   {"kepemilikan": {}}, {}],
                         ids=["semua_kosong", "objek_kosong", "kepemilikan_tidak_ada"])
def test_baris_1_semua_isian_kosong(klien, badan):
    cocok(klien.post(URL, json=badan), 422, KOSONG)


def test_baris_2_ada_nilai_negatif(klien):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": -1}}), 422, NEGATIF)


@pytest.mark.parametrize("nilai", ["abc", True, "NaN", "Infinity"])
def test_baris_3_bukan_angka(klien, nilai):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": nilai}}), 422, BUKAN_ANGKA)


def test_baris_4_nol_semua(klien):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": 0, "ETHUSDT": 0, "BNBUSDT": 0}}), 422, KOSONG)


def test_baris_5_satu_aset_terisi_diterima(klien):
    r = klien.post(URL, json={"kepemilikan": {"BTCUSDT": 1, "ETHUSDT": 0, "BNBUSDT": 0}})
    assert r.status_code == 200
    assert r.json()["bobot_terhitung"] == {"BTCUSDT": 1.0, "ETHUSDT": 0.0, "BNBUSDT": 0.0}


def test_baris_6_angka_sangat_kecil_diterima(klien):
    r = klien.post(URL, json={"kepemilikan": {"BTCUSDT": 0.00000001}})
    assert r.status_code == 200
    assert r.json()["nilai_portofolio"] == pytest.approx(0.00000001 * 100 * 18000)


def test_baris_7_pair_di_luar_tiga_pair(klien):
    cocok(klien.post(URL, json={"kepemilikan": {"XRPUSDT": 1}}), 422, PAIR_ASING)


# ---------------- kasus khusus ----------------

@pytest.mark.parametrize("nilai", [True, False])
def test_true_false_bukan_angka(klien, nilai):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": nilai, "ETHUSDT": 1}}), 422, BUKAN_ANGKA)


@pytest.mark.parametrize("nilai", ["1.000,5", "1,000.5", "1.2.3", "1 000", "1e5", "+1", "-abc", "-1.000,5", ".", "-",
                                   "-Infinity", [1], {"a": 1}, "9" * 400, 10 ** 400])
def test_teks_dan_tipe_lain_bukan_angka(klien, nilai):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": nilai}}), 422, BUKAN_ANGKA)


@pytest.mark.parametrize("nilai", ["-1", " -1 ", "-0,25", "-0.25"])
def test_teks_diawali_minus_negatif(klien, nilai):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": nilai}}), 422, NEGATIF)


@pytest.mark.parametrize("teks", ['"-0"', '"-0,0"', "-0", "-0.0"])
def test_nol_bertanda_minus_dihitung_nol(klien, teks):
    """Dinilai dari angkanya: nilainya nol, jadi bukan negatif."""
    badan = '{"kepemilikan": {"BTCUSDT": %s}}' % teks
    cocok(klien.post(URL, content=badan, headers={"Content-Type": "application/json"}), 422, KOSONG)
    badan = '{"kepemilikan": {"BTCUSDT": %s, "ETHUSDT": 1}}' % teks
    r = klien.post(URL, content=badan, headers={"Content-Type": "application/json"})
    assert r.status_code == 200
    assert r.json()["bobot_terhitung"]["BTCUSDT"] == 0.0


@pytest.mark.parametrize("nilai", ["0,25", "0.25", " 0,25 ", 0.25])
def test_koma_dan_titik_desimal_diterima(klien, nilai):
    r = klien.post(URL, json={"kepemilikan": {"BTCUSDT": nilai}})
    assert r.status_code == 200
    assert r.json()["nilai_portofolio"] == pytest.approx(0.25 * 100 * 18000)


def test_string_kosong_dihitung_nol(klien):
    r = klien.post(URL, json={"kepemilikan": {"BTCUSDT": "   ", "ETHUSDT": 1}})
    assert r.status_code == 200
    assert r.json()["bobot_terhitung"]["BTCUSDT"] == 0.0


def test_pair_tidak_dikirim_dihitung_nol(klien):
    assert klien.post(URL, json={"kepemilikan": {"ETHUSDT": 1}}).json()["bobot_terhitung"]["ETHUSDT"] == 1.0


def test_nilai_json_nan_dan_infinity(klien):
    for teks in ("NaN", "Infinity", "-Infinity"):
        r = klien.post(URL, content='{"kepemilikan": {"BTCUSDT": %s}}' % teks,
                       headers={"Content-Type": "application/json"})
        cocok(r, 422, BUKAN_ANGKA)


def test_angka_sah_tetapi_terlalu_besar(klien):
    cocok(klien.post(URL, json={"kepemilikan": {"BTCUSDT": 1e308, "ETHUSDT": 1e308}}), 422, BUKAN_ANGKA)


# ---------------- urutan pemeriksaan ----------------

@pytest.mark.parametrize("isi,harapan", [
    ({"XRPUSDT": "abc", "BTCUSDT": -1}, PAIR_ASING),
    ({"BTCUSDT": -1, "ETHUSDT": "abc"}, BUKAN_ANGKA),
    ({"BTCUSDT": 0, "ETHUSDT": -1}, NEGATIF),
])
def test_urutan_pemeriksaan(klien, isi, harapan):
    cocok(klien.post(URL, json={"kepemilikan": isi}), 422, harapan)


# ---------------- bentuk galat global ----------------

def test_json_rusak(klien):
    r = klien.post(URL, content='{"kepemilikan": {', headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json()["galat"] == "json_tidak_sah"
    assert set(r.json()) == {"galat", "pesan"}


@pytest.mark.parametrize("cara", ["tanpa_isi", "bukan_objek", "kepemilikan_bukan_objek", "teks_biasa"])
def test_isi_permintaan_tidak_berbentuk_objek(klien, cara):
    r = {"tanpa_isi": lambda: klien.post(URL),
         "bukan_objek": lambda: klien.post(URL, json=[1, 2]),
         "kepemilikan_bukan_objek": lambda: klien.post(URL, json={"kepemilikan": 5}),
         "teks_biasa": lambda: klien.post(URL, content="halo", headers={"Content-Type": "text/plain"})}[cara]()
    cocok(r, 422, KOSONG)


@pytest.mark.parametrize("url,status,kode", [
    ("/api/tidak-ada", 404, "tidak_ditemukan"),
    ("/api/prediksi/XRPUSDT", 404, "pair_tidak_dikenal"),
    ("/api/harga/BTCUSDT?rentang=45", 422, "rentang_tidak_sah"),
    ("/api/harga/BTCUSDT?rentang=abc", 422, "rentang_tidak_sah"),
    ("/api/performa", 422, "pair_tidak_dikenal"),
    ("/api/performa?pair=XRPUSDT", 422, "pair_tidak_dikenal"),
    ("/api/performa/bobot", 422, "pair_tidak_dikenal"),
])
def test_galat_get_berbentuk_seragam(klien, url, status, kode):
    r = klien.get(url)
    assert r.status_code == status
    assert set(r.json()) == {"galat", "pesan"}
    assert r.json()["galat"] == kode


def test_metode_salah(klien):
    r = klien.delete("/api/pairs")
    assert r.status_code == 405
    assert r.json()["galat"] == "metode_tidak_diizinkan"


def test_data_belum_tersedia_tanpa_pembungkus(db):
    r = TestClient(api.app).get("/api/pairs")
    assert r.status_code == 503
    assert r.json()["galat"] == "data_belum_tersedia"
    assert "detail" not in r.json()


def test_galat_tak_terduga_tidak_membocorkan_isi(klien, monkeypatch):
    def rusak():
        raise RuntimeError("Traceback rahasia: sambungan ke /opt/skripsi gagal")

    monkeypatch.setattr(api, "_kurs", rusak)
    r = klien.post(URL, json={"kepemilikan": {"BTCUSDT": 1}})
    assert r.status_code == 500
    assert r.json()["galat"] == "galat_server"
    assert "Traceback" not in r.text and "opt/skripsi" not in r.text


@pytest.mark.parametrize("badan", ['{"kepemilikan": {', "[", "", "nul"])
def test_tidak_ada_pesan_inggris_yang_lolos(klien, badan):
    r = klien.post(URL, content=badan, headers={"Content-Type": "application/json"})
    teks = r.text.lower()
    assert r.status_code == 422
    for kata in ("field required", "json decode", "expecting", "input should", "value error", "traceback", "detail"):
        assert kata not in teks
