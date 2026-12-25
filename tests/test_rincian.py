"""Rincian per baris: peringatan hitungan, penggantian, dan penghapusan."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from bantu import baris, isian, nota_menurut_id, unggah

from app import db
from app.rincian import Baris, periksa_hitungan

JS_HITUNG = Path(__file__).parent.parent / "app" / "static" / "js" / "hitung.js"


def b(banyak=None, harga=None, subtotal=None, nama="x"):
    return Baris(nama=nama, banyak=banyak, satuan=None, harga=harga, subtotal=subtotal)


def peringatan(nomor, hasil, tertulis):
    return {"baris": nomor, "hasil": hasil, "tertulis": tertulis,
            "beda": abs(hasil - tertulis)}


# (rincian, total, peringatan yang diharapkan). Dipakai Python dan JavaScript.
KASUS = [
    ([b("682.8", 8000, 5462800)], 5462800, [peringatan(1, 5462400, 5462800)]),
    ([b("5776.99", 5500, 31773445)], 31773445, []),
    ([b("0.5", 1001, 501)], 501, []),
    ([b("1.005", 1000, 1005)], 1005, []),
    ([b(None, 8000, 100), b("2", None, 100), b("2", 8000, None)], 999, []),
    ([b("2", 50, 100), b(None, None, 200)], 350, [peringatan(None, 300, 350)]),
    ([b(subtotal=100), b()], 999, []),
    ([b(subtotal=100)], None, []),
    ([], 999, []),
]


@pytest.mark.parametrize(("rincian", "total", "harapan"), KASUS)
def test_periksa_hitungan(rincian, total, harapan):
    assert periksa_hitungan(rincian, total) == harapan


def test_beda_400_seperti_pada_nota_asli():
    (satu, *_) = periksa_hitungan(*KASUS[0][:2])

    assert satu["beda"] == 400


@pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
def test_hitungan_javascript_sama_dengan_python():
    kasus = [{"rincian": [vars(x) for x in r], "total": t} for r, t, _ in KASUS]
    naskah = (
        f"import {{ periksaHitungan }} from {json.dumps(JS_HITUNG.as_uri())};"
        f"const kasus = {json.dumps(kasus)};"
        "console.log(JSON.stringify("
        "kasus.map((k) => periksaHitungan(k.rincian, k.total))));"
    )

    keluaran = subprocess.run(
        ["node", "--input-type=module", "-e", naskah],
        capture_output=True, text=True, timeout=30, check=True,
    ).stdout

    assert json.loads(keluaran) == [harapan for _, _, harapan in KASUS]


def simpan(klien, nomor, rincian, total=1000):
    return klien.put(f"/api/nota/{nomor}", json=isian(total, rincian=rincian))


def jumlah_baris(pengaturan) -> int:
    with db.buka(pengaturan.berkas_db) as kon:
        return kon.execute("SELECT COUNT(*) FROM barang").fetchone()[0]


def test_unggah_menyimpan_rincian_sebagai_draf(klien, ai):
    ai.nota = {**ai.nota, "rincian": [
        baris("Semen", 682.8, "kg", 8000, 5462800)], "total": 5462800}

    isi = unggah(klien).json()

    assert isi["rincian"] == [baris("Semen", "682.8", "kg", 8000, 5462800)]
    assert isi["peringatan"] == [peringatan(1, 5462400, 5462800)]


def test_peringatan_tidak_menghalangi_simpan_dan_total_tidak_ditimpa(klien):
    nomor = unggah(klien).json()["id"]

    jawab = simpan(klien, nomor, [baris("Besi", "682.8", "kg", 8000, 5462800)], 7)

    assert jawab.status_code == 200
    assert jawab.json()["total"] == 7
    assert [p["baris"] for p in jawab.json()["peringatan"]] == [1, None]
    assert nota_menurut_id(klien)[nomor]["status"] == "belum"


def test_menyimpan_mengganti_seluruh_rincian_sesuai_urutan(klien, pengaturan):
    nomor = unggah(klien).json()["id"]
    simpan(klien, nomor, [baris("A"), baris("B"), baris("C")])

    simpan(klien, nomor, [baris("Z", "2.50", "  ", 100, 250), baris("Y")])

    rincian = nota_menurut_id(klien)[nomor]["rincian"]
    assert rincian == [baris("Z", "2.5", None, 100, 250), baris("Y")]
    assert jumlah_baris(pengaturan) == 2


def test_rincian_boleh_dikosongkan(klien, pengaturan):
    nomor = unggah(klien).json()["id"]

    assert simpan(klien, nomor, []).json()["rincian"] == []
    assert jumlah_baris(pengaturan) == 0


def test_menghapus_nota_ikut_menghapus_rincian(klien, pengaturan):
    nomor = unggah(klien).json()["id"]
    assert jumlah_baris(pengaturan) == 2

    klien.delete(f"/api/nota/{nomor}")

    assert jumlah_baris(pengaturan) == 0


def test_penggantian_yang_gagal_di_tengah_tidak_mengubah_apa_pun(
        aplikasi, klien, pengaturan):
    nomor = unggah(klien).json()["id"]
    sebelum = nota_menurut_id(klien)[nomor]
    with db.buka(pengaturan.berkas_db) as kon:
        kon.execute(
            "CREATE TRIGGER gagal BEFORE INSERT ON barang WHEN NEW.nama = 'gagal' "
            "BEGIN SELECT RAISE(ABORT, 'uji'); END")
    from fastapi.testclient import TestClient

    lunak = TestClient(aplikasi, base_url="http://127.0.0.1:8090",
                       raise_server_exceptions=False)

    jawab = simpan(lunak, nomor, [baris("baru"), baris("gagal")])

    assert jawab.status_code == 500
    assert nota_menurut_id(klien)[nomor] == sebelum


@pytest.mark.parametrize(
    "rincian",
    [[baris("")], [baris("  ")], [baris(None)], [baris("a", "2,5")],
     [baris("a", 2.5)], [baris("a", "0")], [baris("a", "-1")],
     [baris("a", "NaN")], [baris("a", "1e3")], [baris("a", harga=1.5)],
     [baris("a", subtotal=-1)], [baris("a", harga=10_000_000_001)],
     [{**baris("a"), "nota_id": 9}], [baris(f"b{i}") for i in range(101)]],
)
def test_rincian_tidak_sah_ditolak(klien, rincian):
    nomor = unggah(klien).json()["id"]

    jawab = simpan(klien, nomor, rincian)

    assert jawab.status_code == 422
    assert jawab.json()["pesan"]
    assert len(nota_menurut_id(klien)[nomor]["rincian"]) == 2


def test_100_baris_diterima(klien):
    nomor = unggah(klien).json()["id"]

    jawab = simpan(klien, nomor, [baris(f"b{i}") for i in range(100)])

    assert len(jawab.json()["rincian"]) == 100


def test_put_tanpa_rincian_ditolak_agar_tidak_terhapus_diam_diam(klien):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}",
                      json={"total": 1, "tanggal": "2026-12-01"})

    assert jawab.status_code == 422
    assert len(nota_menurut_id(klien)[nomor]["rincian"]) == 2
