"""Ongkir tanpa nota: talangan yang berdiri sendiri dan tetap bisa direimburse."""

import sqlite3

import httpx
import pytest
from bantu import (bayar_jadi, berkas_foto, nota_jadi, ongkir, pasang,
                   simpan_keluar, unggah)
from bantu_deposit import (isian_ongkir, ongkir_lepas, pemasok_jadi, ringkasan,
                           unggah_deposit, unggah_ongkir)
from bantu_server import masuk

from app import db, pengeluaran_api
from app.baca import DraftBayar

KUNCI = {"id", "nota_id", "jenis", "urutan", "cara", "nominal", "tanggal", "penerima",
         "sudah_diganti", "belum_diganti", "penggantian", "tanggal_reimburse", "otomatis",
         "diperiksa", "layak", "ada_foto", "catatan", "status", "nama"}


def satu(klien, nomor) -> dict:
    return klien.get(f"/api/ongkir/{nomor}").json()


def test_tunai_langsung_diperiksa_dan_masuk_hitungan(klien, pengaturan):
    jawab = klien.post("/api/ongkir/tunai", json=isian_ongkir(
        300_000, penerima="Pak Angkut", catatan="  karung  "))

    assert jawab.status_code == 201
    isi = jawab.json()
    assert set(isi) == KUNCI
    assert isi == {**isi, "nota_id": None, "jenis": "ongkir", "urutan": 1,
                   "cara": "tunai", "nominal": 300_000, "penerima": "Pak Angkut",
                   "catatan": "karung", "diperiksa": True, "ada_foto": False,
                   "layak": True, "otomatis": False, "status": "belum"}
    assert satu(klien, isi["id"]) == isi
    assert ringkasan(klien)["total_belum"] == 300_000
    assert berkas_foto(pengaturan) == []
    assert klien.get("/api/nota").json() == []


def test_unggah_bukti_mengisi_draf_dan_menyimpan_foto(klien, pengaturan):
    jawab = unggah_ongkir(klien)

    assert jawab.status_code == 201
    isi = jawab.json()
    assert set(isi) == KUNCI | {"pesan"}
    assert (isi["pesan"], isi["nominal"], isi["tanggal"], isi["penerima"]) == (
        None, 41000, "2026-12-19", "Toko Penerima")
    assert (isi["cara"], isi["diperiksa"], isi["status"], isi["catatan"]) == (
        "transfer", False, "perlu_dicek", "")
    assert berkas_foto(pengaturan) == ["ongkir/0001/bukti.jpg"]
    assert klien.get(f"/api/foto/pengeluaran/{isi['id']}").status_code == 200
    assert ringkasan(klien)["total_belum"] == 0


def test_ai_gagal_foto_tetap_tersimpan(klien, ai):
    ai.penangan = lambda _: httpx.Response(503)

    isi = unggah_ongkir(klien).json()

    assert "manual" in isi["pesan"]
    assert (isi["nominal"], isi["tanggal"]) == (None, None)
    assert klien.get(f"/api/foto/pengeluaran/{isi['id']}").status_code == 200


def test_draf_ai_tidak_menimpa_isian_pengguna(klien, pengaturan):
    nomor = unggah_ongkir(klien).json()["id"]
    simpan_keluar(klien, nomor, isian_ongkir(777))

    pengeluaran_api.isi_draf(pengaturan.berkas_db, nomor,
                             DraftBayar(1, "2026-01-01", "AI"))

    assert satu(klien, nomor)["nominal"] == 777


def test_simpan_membalas_butir_dan_catatan_lama_dipertahankan(klien):
    nomor = ongkir_lepas(klien, 100, catatan="karung")

    tanpa = simpan_keluar(klien, nomor, isian_ongkir(150))

    assert tanpa.status_code == 200
    assert set(tanpa.json()) == KUNCI
    assert (tanpa.json()["nominal"], tanpa.json()["catatan"]) == (150, "karung")
    ganti = simpan_keluar(klien, nomor, isian_ongkir(150, catatan=""))
    assert ganti.json()["catatan"] == ""


@pytest.mark.parametrize("isi", [
    isian_ongkir(0), isian_ongkir(1.5), isian_ongkir(tanggal="2026-02-30"),
    isian_ongkir(catatan="a" * 501), {**isian_ongkir(), "nota_id": 1},
], ids=["nol", "pecahan", "tanggal", "catatan-panjang", "isian-asing"])
def test_isian_tidak_sah_ditolak(klien, isi):
    assert klien.post("/api/ongkir/tunai", json=isi).status_code == 422
    assert klien.get("/api/ongkir").json() == []


def test_daftar_urut_tanggal_lalu_id_tanpa_ongkir_nota(klien):
    ongkir(klien, nota_jadi(klien, 100), 10, "tunai")
    kosong = unggah_ongkir(klien).json()["id"]
    klien.put(f"/api/pengeluaran/{kosong}", json=isian_ongkir(1, "2026-12-20"))
    baru = ongkir_lepas(klien, 2, "2026-12-15")
    lama = ongkir_lepas(klien, 3, "2026-12-10")
    lama_dua = ongkir_lepas(klien, 4, "2026-12-10")

    assert [o["id"] for o in klien.get("/api/ongkir").json()] == [
        lama, lama_dua, baru, kosong]


def test_hapus_membalas_butir_dan_membuang_foto(klien, pengaturan):
    nomor = unggah_ongkir(klien).json()["id"]

    jawab = klien.delete(f"/api/pengeluaran/{nomor}")

    assert (jawab.status_code, jawab.json()["id"], jawab.json()["nota_id"]) == (
        200, nomor, None)
    assert klien.get("/api/ongkir").json() == []
    assert berkas_foto(pengaturan) == []
    assert klien.delete(f"/api/pengeluaran/{nomor}").status_code == 404


def test_ongkir_milik_nota_tidak_tampil_sebagai_ongkir_lepas(klien):
    milik = ongkir(klien, nota_jadi(klien, 100), 10, "tunai")

    assert klien.get(f"/api/ongkir/{milik}").status_code == 404
    assert klien.get("/api/ongkir/999").status_code == 404


def test_reimburse_usulan_pasang_kunci_dan_batal(klien):
    nomor = ongkir_lepas(klien, 300_000)
    bayar = bayar_jadi(klien, 300_000)
    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()
    assert usul == {"pengeluaran_ids": [nomor], "ambigu": False}

    jawab = pasang(klien, bayar, usul["pengeluaran_ids"])

    assert (jawab.status_code, jawab.json()["total_terpasang"]) == (200, 300_000)
    assert ringkasan(klien)["total_belum"] == 0
    isi = satu(klien, nomor)
    assert (isi["status"], isi["penggantian"], isi["tanggal_reimburse"]) == (
        "sudah", [{"pembayaran_id": bayar, "nominal": 300_000, "tanggal": "2026-12-24"}],
        "2026-12-24")
    rinci = klien.get(f"/api/pembayaran/{bayar}").json()
    assert (rinci["nota"], rinci["ongkir"]) == ([], [isi])
    assert simpan_keluar(klien, nomor, isian_ongkir(1)).status_code == 409
    assert klien.delete(f"/api/pengeluaran/{nomor}").status_code == 409

    assert klien.post(f"/api/pembayaran/{bayar}/batal").status_code == 200

    assert satu(klien, nomor)["status"] == "belum"
    assert klien.get(f"/api/pembayaran/{bayar}").json()["ongkir"] == []


def test_belum_diperiksa_tidak_bisa_dipasang(klien):
    nomor = unggah_ongkir(klien).json()["id"]

    assert pasang(klien, bayar_jadi(klien, 41000), [nomor]).status_code == 409


def test_jejak_tanpa_nota(klien, pengaturan):
    nomor = unggah_ongkir(klien).json()["id"]
    simpan_keluar(klien, nomor, isian_ongkir(5))
    tunai = ongkir_lepas(klien, 7)
    klien.delete(f"/api/pengeluaran/{nomor}")

    with db.buka(pengaturan.berkas_db) as kon:
        jejak = [tuple(r) for r in kon.execute(
            "SELECT aksi, jenis, nomor, nota_id FROM jejak ORDER BY id")]

    assert jejak == [("unggah", "ongkir", nomor, None), ("ubah", "ongkir", nomor, None),
                     ("tambah", "ongkir", tunai, None), ("hapus", "ongkir", nomor, None)]


@pytest.mark.parametrize("ubahan", [
    "jenis = 'bayar', cara = 'transfer'", "jenis = 'bayar', urutan = 2"])
def test_basis_data_menolak_bayar_tanpa_nota(klien, pengaturan, ubahan):
    unggah_ongkir(klien)

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute(f"UPDATE pengeluaran SET {ubahan}")


def test_di_server_foto_tersimpan_di_r2_dan_hapus_hanya_admin(server, r2):
    admin, budi = masuk(server), masuk(server, "budi")
    nomor = unggah_ongkir(budi).json()["id"]
    uang = unggah_deposit(budi, pemasok_jadi(budi), "masuk")

    assert uang.status_code == 201
    assert r2.foto() == ["deposit/0001/bukti.jpg", "ongkir/0001/bukti.jpg"]
    assert budi.get(f"/api/foto/pengeluaran/{nomor}").status_code == 200
    assert budi.get("/api/foto/deposit/1").status_code == 200
    assert budi.delete(f"/api/pengeluaran/{nomor}").status_code == 403
    assert budi.delete("/api/deposit/1").status_code == 403
    assert admin.delete(f"/api/pengeluaran/{nomor}").status_code == 200
    assert admin.delete("/api/deposit/1").status_code == 200
    assert r2.foto() == []


def test_unggah_nota_tidak_membuat_ongkir_lepas(klien):
    unggah(klien)

    assert klien.get("/api/ongkir").json() == []
