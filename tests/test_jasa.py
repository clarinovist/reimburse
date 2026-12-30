"""Jasa (mis. jasa pilah): talangan yang berdiri sendiri, tidak menempel ke nota."""

import sqlite3
from contextlib import closing

import httpx
import pytest
from bantu import (bayar_jadi, berkas_foto, buat_gambar, nota_jadi, pasang,
                   simpan_keluar, unggah, unggah_pengeluaran)
from bantu_deposit import (isian_ongkir, ongkir_lepas, ringkasan,
                           unggah_ongkir)
from bantu_server import masuk
from fastapi.testclient import TestClient
from test_migrasi import nilai
from test_migrasi_v2 import bentuk

from app import db
from app.main import buat_app

ALAMAT = "http://127.0.0.1:8090"
KUNCI = {"id", "nota_id", "jenis", "urutan", "cara", "nominal", "tanggal", "penerima",
         "pembayaran_id", "tanggal_reimburse", "otomatis", "diperiksa", "layak",
         "ada_foto", "catatan", "status", "nama"}


def isian_jasa(nominal=1000, nama="Jasa pilah", **lain) -> dict:
    """Body POST /api/jasa/tunai dan PUT /api/pengeluaran/{id}."""
    return {**isian_ongkir(nominal, **lain), "nama": nama}


def unggah_jasa(klien, isi=None):
    isi = buat_gambar() if isi is None else isi
    return klien.post("/api/jasa", files={"foto": ("foto.jpg", isi, "image/jpeg")})


def jasa_tunai(klien, nominal, nama="Jasa pilah") -> int:
    jawab = klien.post("/api/jasa/tunai", json=isian_jasa(nominal, nama))
    assert jawab.status_code == 201, jawab.text
    return jawab.json()["id"]


def satu(klien, nomor) -> dict:
    return klien.get(f"/api/jasa/{nomor}").json()


def test_tambah_tunai_langsung_masuk_hitungan(klien, pengaturan):
    jawab = klien.post("/api/jasa/tunai", json=isian_jasa(
        150_000, "  Jasa pilah  ", penerima="Bu Pilah", catatan="karung"))

    assert jawab.status_code == 201
    isi = jawab.json()
    assert set(isi) == KUNCI
    assert isi == {**isi, "jenis": "jasa", "nota_id": None, "urutan": 1, "cara": "tunai",
                   "nama": "Jasa pilah", "nominal": 150_000, "penerima": "Bu Pilah",
                   "catatan": "karung", "diperiksa": True, "layak": True,
                   "ada_foto": False, "status": "belum"}
    assert satu(klien, isi["id"]) == isi
    assert ringkasan(klien)["total_belum"] == 150_000
    assert berkas_foto(pengaturan) == []


def test_daftar_jasa_dan_ongkir_terpisah(klien):
    jasa = jasa_tunai(klien, 10)
    angkut = ongkir_lepas(klien, 20)

    assert [k["id"] for k in klien.get("/api/jasa").json()] == [jasa]
    assert [k["id"] for k in klien.get("/api/ongkir").json()] == [angkut]
    assert klien.get(f"/api/ongkir/{jasa}").status_code == 404
    tidak_ada = klien.get(f"/api/jasa/{angkut}")
    assert tidak_ada.status_code == 404 and "Jasa" in tidak_ada.json()["pesan"]


@pytest.mark.parametrize("isi", [
    isian_ongkir(5), isian_jasa(5, ""), isian_jasa(5, "   "),
], ids=["tanpa-nama", "kosong", "spasi"])
def test_tunai_tanpa_nama_ditolak_dengan_jelas(klien, isi):
    jawab = klien.post("/api/jasa/tunai", json=isi)

    assert (jawab.status_code, jawab.json()["pesan"]) == (422, "Isi nama jasa dulu.")
    assert klien.get("/api/jasa").json() == []


def test_nama_terlalu_panjang_ditolak(klien):
    jawab = klien.post("/api/jasa/tunai", json=isian_jasa(5, "a" * 101))

    assert jawab.status_code == 422 and "nama" in jawab.json()["pesan"]


def test_unggah_lalu_periksa(klien, pengaturan):
    jawab = unggah_jasa(klien)

    assert jawab.status_code == 201
    isi = jawab.json()
    assert set(isi) == KUNCI | {"pesan"}
    assert (isi["jenis"], isi["nama"], isi["nominal"], isi["penerima"], isi["status"]) == (
        "jasa", "", 41000, "Toko Penerima", "perlu_dicek")
    assert berkas_foto(pengaturan) == ["jasa/0001/bukti.jpg"]
    assert klien.get(f"/api/foto/pengeluaran/{isi['id']}").status_code == 200
    assert ringkasan(klien)["total_belum"] == 0

    tanpa_nama = simpan_keluar(klien, isi["id"], isian_ongkir(41000))
    assert (tanpa_nama.status_code, tanpa_nama.json()["pesan"]) == (
        422, "Isi nama jasa dulu.")
    hasil = simpan_keluar(klien, isi["id"], isian_jasa(41000)).json()

    assert set(hasil) == KUNCI
    assert (hasil["nama"], hasil["status"]) == ("Jasa pilah", "belum")
    assert ringkasan(klien)["total_belum"] == 41000


def test_nama_tidak_dikirim_dipertahankan_dan_tidak_bisa_dikosongkan(klien):
    nomor = jasa_tunai(klien, 5)

    assert simpan_keluar(klien, nomor, isian_ongkir(6)).json()["nama"] == "Jasa pilah"
    assert simpan_keluar(klien, nomor, isian_jasa(6, "")).status_code == 422
    assert simpan_keluar(klien, nomor, isian_jasa(6, "Sortir")).json()["nama"] == "Sortir"


def test_nama_diabaikan_untuk_ongkir(klien, pengaturan):
    nomor = ongkir_lepas(klien, 5)

    assert simpan_keluar(klien, nomor, isian_jasa(6)).status_code == 200

    assert nilai(pengaturan, "SELECT nama FROM pengeluaran") == [""]


def test_dipasang_terkunci_lalu_dibatalkan(klien):
    jasa, angkut = jasa_tunai(klien, 100), ongkir_lepas(klien, 200)
    bayar = bayar_jadi(klien, 300)
    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()
    assert sorted(usul["pengeluaran_ids"]) == [jasa, angkut]

    assert pasang(klien, bayar, usul["pengeluaran_ids"]).status_code == 200

    assert ringkasan(klien)["total_belum"] == 0
    assert (satu(klien, jasa)["status"], satu(klien, jasa)["pembayaran_id"]) == (
        "sudah", bayar)
    milik = klien.get(f"/api/pembayaran/{bayar}").json()["ongkir"]
    assert [(k["jenis"], k["nama"]) for k in milik] == [
        ("jasa", "Jasa pilah"), ("ongkir", "")]
    assert simpan_keluar(klien, jasa, isian_jasa(1)).status_code == 409
    assert klien.delete(f"/api/pengeluaran/{jasa}").status_code == 409

    assert klien.post(f"/api/pembayaran/{bayar}/batal").status_code == 200

    assert satu(klien, jasa)["status"] == "belum"
    assert ringkasan(klien)["total_belum"] == 300


def test_hapus_membalas_butir_dan_membuang_foto(klien, pengaturan):
    nomor = unggah_jasa(klien).json()["id"]

    jawab = klien.delete(f"/api/pengeluaran/{nomor}")

    assert (jawab.status_code, jawab.json()["id"], jawab.json()["jenis"]) == (
        200, nomor, "jasa")
    assert klien.get("/api/jasa").json() == []
    assert berkas_foto(pengaturan) == []


def test_di_server_foto_di_r2_dan_hapus_hanya_admin(server, r2):
    admin, budi = masuk(server), masuk(server, "budi")
    nomor = unggah_jasa(budi).json()["id"]

    assert r2.foto() == ["jasa/0001/bukti.jpg"]
    assert budi.get(f"/api/foto/pengeluaran/{nomor}").status_code == 200
    assert budi.delete(f"/api/pengeluaran/{nomor}").status_code == 403
    assert admin.delete(f"/api/pengeluaran/{nomor}").status_code == 200
    assert r2.foto() == []


TEMPAT = {
    "jasa": lambda klien, isi, _: unggah_jasa(klien, isi),
    "ongkir_lepas": lambda klien, isi, _: unggah_ongkir(klien, isi),
    "nota": lambda klien, isi, _: unggah(klien, "nota", isi),
    "bayar": lambda klien, isi, nota: unggah_pengeluaran(klien, nota, "bayar", isi),
}


@pytest.mark.parametrize(("pertama", "kedua"), [
    ("jasa", "jasa"), ("jasa", "ongkir_lepas"), ("jasa", "nota"), ("jasa", "bayar"),
    ("ongkir_lepas", "jasa"), ("nota", "jasa"), ("bayar", "jasa"),
])
def test_foto_ganda_ditolak(klien, pertama, kedua):
    induk = nota_jadi(klien, 100)
    isi = buat_gambar()
    assert TEMPAT[pertama](klien, isi, induk).status_code == 201

    jawab = TEMPAT[kedua](klien, isi, induk)

    assert (jawab.status_code, jawab.json()["dipakai"]) == (409, pertama)
    if pertama == "jasa":
        nomor = jawab.json()["id"]
        assert f"sebagai jasa nomor {nomor}" in jawab.json()["pesan"]


def test_jejak_berjenis_jasa(klien, pengaturan):
    nomor = unggah_jasa(klien).json()["id"]
    simpan_keluar(klien, nomor, isian_jasa(5))
    tunai = jasa_tunai(klien, 7)
    bayar = bayar_jadi(klien, 5)
    pasang(klien, bayar, [nomor])
    klien.delete(f"/api/pengeluaran/{tunai}")

    with db.buka(pengaturan.berkas_db) as kon:
        jejak = [tuple(r) for r in kon.execute(
            "SELECT aksi, nomor FROM jejak WHERE jenis = 'jasa' ORDER BY id")]

    assert jejak == [("unggah", nomor), ("ubah", nomor), ("tambah", tunai),
                     ("pasang", nomor), ("hapus", tunai)]


def test_jasa_tidak_bisa_menempel_ke_nota(klien):
    induk = nota_jadi(klien, 100)

    assert unggah_pengeluaran(klien, induk, "jasa").status_code == 422


@pytest.mark.parametrize("ubahan", [
    "nota_id = 1", "nama = ''", "cara = 'transfer'"])
def test_basis_data_menjaga_bentuk_jasa(klien, pengaturan, ubahan):
    nota_jadi(klien, 100)
    nomor = jasa_tunai(klien, 5)

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute(f"UPDATE pengeluaran SET {ubahan} WHERE id = ?", (nomor,))


# Salinan persis tabel pengeluaran pada commit 59ed968 (versi 2).
PENGELUARAN_V2 = """
CREATE TABLE pengeluaran (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nota_id INTEGER REFERENCES nota (id) ON DELETE CASCADE,
    jenis TEXT NOT NULL CHECK (jenis IN ('bayar', 'ongkir')),
    urutan INTEGER NOT NULL,
    cara TEXT NOT NULL CHECK (cara IN ('transfer', 'tunai')),
    otomatis INTEGER NOT NULL DEFAULT 0 CHECK (otomatis IN (0, 1)),
    nominal INTEGER,
    tanggal TEXT,
    penerima TEXT NOT NULL DEFAULT '',
    foto TEXT,
    sha256 TEXT UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    pembayaran_id INTEGER REFERENCES pembayaran (id),
    dibuat TEXT NOT NULL,
    catatan TEXT NOT NULL DEFAULT '',
    UNIQUE (nota_id, jenis, urutan),
    CHECK (nota_id IS NOT NULL OR jenis = 'ongkir'),
    CHECK ((foto IS NULL) = (cara = 'tunai')),
    CHECK ((foto IS NULL) = (sha256 IS NULL)),
    CHECK (jenis = 'ongkir' OR cara = 'transfer' OR otomatis = 1),
    CHECK (otomatis = 0 OR (jenis = 'bayar' AND cara = 'tunai' AND urutan = 0)),
    CHECK (diperiksa = 0 OR (nominal IS NOT NULL AND nominal > 0 AND tanggal IS NOT NULL)),
    CHECK (pembayaran_id IS NULL OR (diperiksa = 1 AND nominal > 0))
)
"""
_KOLOM_V2 = ("id, nota_id, jenis, urutan, cara, otomatis, nominal, tanggal, penerima, "
             "foto, sha256, diperiksa, pembayaran_id, dibuat, catatan")
_POTRET = f"SELECT {_KOLOM_V2} FROM pengeluaran ORDER BY id"
_URUTAN = "SELECT seq FROM sqlite_sequence WHERE name = 'pengeluaran'"


def potret(berkas):
    with closing(sqlite3.connect(berkas)) as kon:
        return [kon.execute(p).fetchall() for p in (_POTRET, _URUTAN)]


@pytest.fixture
def versi_2(pengaturan):
    """Database versi 2 berisi satu ongkir terpasang dan satu belum diperiksa."""
    pengaturan.folder_data.mkdir(parents=True)
    with closing(sqlite3.connect(pengaturan.berkas_db)) as kon:
        db.buat_tabel(kon)
        kon.execute("DROP TABLE pengeluaran")
        kon.execute(PENGELUARAN_V2)
        kon.execute("INSERT INTO pembayaran (id, nominal, tanggal, foto, sha256, dibuat) "
                    "VALUES (1, 50, '2026-12-24', 'reimburse/0001/bukti.jpg', 'b', 'w')")
        kon.executemany(
            f"INSERT INTO pengeluaran ({_KOLOM_V2}) VALUES ({','.join('?' * 15)})", [
                (3, None, "ongkir", 1, "tunai", 0, 50, "2026-12-01", "Pak A", None,
                 None, 1, 1, "w", "karung"),
                (4, None, "ongkir", 1, "transfer", 0, None, None, "",
                 "ongkir/0004/bukti.jpg", "s", 0, None, "w", "")])
        kon.execute("UPDATE sqlite_sequence SET seq = 9 WHERE name = 'pengeluaran'")
        kon.execute("PRAGMA user_version = 2")
        kon.commit()
    return potret(pengaturan.berkas_db)


def salinan(pengaturan):
    return pengaturan.folder_data / "reimburse.sebelum-v3.sqlite3"


def test_migrasi_v2_ke_v3_mempertahankan_data(pengaturan, versi_2, tmp_path):
    klien = TestClient(buat_app(pengaturan), base_url=ALAMAT)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert potret(pengaturan.berkas_db) == versi_2
    assert potret(salinan(pengaturan)) == versi_2
    assert nilai(pengaturan, "SELECT nama FROM pengeluaran") == ["", ""]
    assert nilai(pengaturan, "PRAGMA foreign_key_check") == []
    baru = tmp_path / "baru.sqlite3"
    with db.transaksi(baru) as kon:
        db.buat_tabel(kon)
    assert bentuk(pengaturan.berkas_db) == bentuk(baru)
    assert jasa_tunai(klien, 5) == 10


def test_migrasi_v3_aman_diulang(pengaturan, versi_2):
    buat_app(pengaturan)
    byte = salinan(pengaturan).read_bytes()

    buat_app(pengaturan)

    assert potret(pengaturan.berkas_db) == versi_2
    assert salinan(pengaturan).read_bytes() == byte
