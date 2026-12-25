"""Uang dihitung dari pengeluaran: otomatis, bayar bertahap, lunas, dan angka yang sama."""

import sqlite3

import pytest
from bantu import (bayar_jadi, bayar_toko, berkas_foto, daftar_keluar, isian,
                   isian_keluar, keluar, nota_jadi, nota_menurut_id, ongkir,
                   pasang, satu_keluar, simpan_keluar, unggah, unggah_pengeluaran)

from app import db


def uang(klien, nomor):
    nota = nota_menurut_id(klien)[nomor]
    kunci = ("status", "dibayar", "sisa", "lunas", "belum_diganti", "sudah_diganti")
    return {k: nota[k] for k in kunci}


def total_belum(klien):
    return klien.get("/api/ringkasan").json()["total_belum"]


def usulan(klien, bayar):
    return klien.get(f"/api/pembayaran/{bayar}/usulan").json()


def lunas_kan(klien, nomor, nilai=True):
    return klien.put(f"/api/nota/{nomor}/lunas", json={"anggap_lunas": nilai})


def test_nota_tanpa_bukti_dianggap_lunas_lewat_pengeluaran_otomatis(klien):
    nomor = nota_jadi(klien, 1000, "2026-12-03")

    otomatis = satu_keluar(klien, nomor)

    assert {k: v for k, v in otomatis.items() if k != "id"} == {
        "nota_id": nomor, "jenis": "bayar", "urutan": 0, "cara": "tunai",
        "otomatis": True, "nominal": 1000, "tanggal": "2026-12-03", "penerima": "",
        "diperiksa": True, "ada_foto": False, "layak": True,
        "pembayaran_id": None, "tanggal_reimburse": None}
    assert uang(klien, nomor) == {
        "status": "belum", "dibayar": 1000, "sisa": 0, "lunas": True,
        "belum_diganti": 1000, "sudah_diganti": 0}


def test_draf_nota_belum_punya_pengeluaran(klien):
    nomor = unggah(klien).json()["id"]

    assert daftar_keluar(klien, nomor) == []
    assert uang(klien, nomor)["status"] == "perlu_dicek"
    assert total_belum(klien) == 0


def test_otomatis_disamakan_setiap_nota_diubah(klien):
    nomor = nota_jadi(klien, 1000)
    lama = satu_keluar(klien, nomor)

    klien.put(f"/api/nota/{nomor}", json=isian(1500, "2026-12-07"))

    baru = satu_keluar(klien, nomor)
    assert (baru["id"], baru["nominal"], baru["tanggal"]) == (
        lama["id"], 1500, "2026-12-07")


def test_bukti_pertama_menggantikan_otomatis_dan_dibuat_lagi_bila_dihapus(klien):
    nomor = nota_jadi(klien, 1000)

    unggah_pengeluaran(klien, nomor, "bayar")

    bukti = satu_keluar(klien, nomor)
    assert (bukti["otomatis"], bukti["urutan"], bukti["cara"]) == (False, 1, "transfer")
    assert uang(klien, nomor) == {
        "status": "perlu_dicek", "dibayar": 0, "sisa": 1000, "lunas": False,
        "belum_diganti": 0, "sudah_diganti": 0}
    assert klien.delete(f"/api/pengeluaran/{bukti['id']}").status_code == 200
    assert satu_keluar(klien, nomor)["otomatis"] is True
    assert uang(klien, nomor)["belum_diganti"] == 1000


def test_otomatis_yang_sudah_direimburse_menolak_bukti_baru(klien, pengaturan, ai):
    nomor = nota_jadi(klien, 1000)
    assert pasang(klien, bayar_jadi(klien, 1000), keluar(klien, nomor)).status_code == 200
    sebelum, foto = nota_menurut_id(klien), berkas_foto(pengaturan)
    panggilan = len(ai.permintaan)

    jawab = unggah_pengeluaran(klien, nomor, "bayar")

    assert jawab.status_code == 409
    assert "atalkan" in jawab.json()["pesan"]
    assert (nota_menurut_id(klien), berkas_foto(pengaturan)) == (sebelum, foto)
    assert len(ai.permintaan) == panggilan


def test_otomatis_tidak_bisa_diubah_atau_dihapus_langsung(klien):
    nomor = nota_jadi(klien, 1000)
    otomatis = satu_keluar(klien, nomor)

    ubah = simpan_keluar(klien, otomatis["id"], isian_keluar(5))
    hapus = klien.delete(f"/api/pengeluaran/{otomatis['id']}")

    assert (ubah.status_code, hapus.status_code) == (409, 409)
    assert satu_keluar(klien, nomor) == otomatis


# Contoh nyata dari PLAN: dibayar dua kali, diganti dua kali.

def test_contoh_bayar_bertahap_sampai_sudah_lewat_dua_reimburse(klien):
    nomor = nota_jadi(klien, 37_236_245)
    pertama = bayar_toko(klien, nomor, 32_000_000)
    assert uang(klien, nomor) == {
        "status": "belum", "dibayar": 32_000_000, "sisa": 5_236_245, "lunas": False,
        "belum_diganti": 32_000_000, "sudah_diganti": 0}
    ganti_satu = bayar_jadi(klien, 32_000_000, "2026-12-15")
    assert usulan(klien, ganti_satu) == {"pengeluaran_ids": [pertama], "ambigu": False}
    assert pasang(klien, ganti_satu, [pertama]).status_code == 200
    assert uang(klien, nomor) == {
        "status": "belum", "dibayar": 32_000_000, "sisa": 5_236_245, "lunas": False,
        "belum_diganti": 0, "sudah_diganti": 32_000_000}
    assert nota_menurut_id(klien)[nomor]["tanggal_reimburse"] is None
    assert total_belum(klien) == 0

    kedua = bayar_toko(klien, nomor, 5_236_245, "2026-12-18")

    assert total_belum(klien) == 5_236_245
    ganti_dua = bayar_jadi(klien, 5_236_245, "2026-12-22")
    assert usulan(klien, ganti_dua) == {"pengeluaran_ids": [kedua], "ambigu": False}
    assert pasang(klien, ganti_dua, [kedua]).status_code == 200
    assert uang(klien, nomor) == {
        "status": "sudah", "dibayar": 37_236_245, "sisa": 0, "lunas": True,
        "belum_diganti": 0, "sudah_diganti": 37_236_245}
    nota = nota_menurut_id(klien)[nomor]
    assert nota["tanggal_reimburse"] == "2026-12-22"
    assert [k["tanggal_reimburse"] for k in nota["pengeluaran"]] == [
        "2026-12-15", "2026-12-22"]
    assert nota["total"] == 37_236_245


def test_satu_reimburse_untuk_pengeluaran_dari_beberapa_nota(klien):
    satu, dua = nota_jadi(klien, 1000, "2026-12-01"), nota_jadi(klien, 2000, "2026-12-02")
    bayar_toko(klien, dua, 1500)
    bayar = bayar_jadi(klien, 2500)

    jawab = pasang(klien, bayar, keluar(klien, satu, dua))

    assert jawab.status_code == 200
    assert (jawab.json()["jumlah_pengeluaran"], jawab.json()["total_terpasang"],
            jawab.json()["selisih"]) == (2, 2500, 0)
    assert uang(klien, satu)["status"] == "sudah"
    assert uang(klien, dua)["status"] == "belum"  # masih kurang 500 ke toko
    rinci = klien.get(f"/api/pembayaran/{bayar}").json()
    assert [n["id"] for n in rinci["nota"]] == [satu, dua]


def test_ongkir_diganti_terpisah_dari_nota(klien):
    nomor = nota_jadi(klien, 1000)
    angkut = ongkir(klien, nomor, 150, "tunai")

    pasang(klien, bayar_jadi(klien, 150), [angkut])

    assert uang(klien, nomor) == {
        "status": "belum", "dibayar": 1000, "sisa": 0, "lunas": True,
        "belum_diganti": 1000, "sudah_diganti": 150}
    pasang(klien, bayar_jadi(klien, 1000), keluar(klien, nomor))
    assert uang(klien, nomor)["status"] == "sudah"


def test_bukti_berikutnya_memakai_urutan_terbesar_tambah_satu(klien):
    nomor = nota_jadi(klien, 1000)
    pertama = bayar_toko(klien, nomor, 100)
    bayar_toko(klien, nomor, 200)
    klien.delete(f"/api/pengeluaran/{pertama}")

    bayar_toko(klien, nomor, 300)

    assert [k["urutan"] for k in daftar_keluar(klien, nomor)] == [2, 3]
    assert uang(klien, nomor)["dibayar"] == 500


def test_anggap_lunas_bisa_dipasang_dan_dibatalkan(klien):
    nomor = nota_jadi(klien, 1000)
    bayar_toko(klien, nomor, 999)
    pasang(klien, bayar_jadi(klien, 999), keluar(klien, nomor))
    assert uang(klien, nomor)["status"] == "belum"

    jawab = lunas_kan(klien, nomor)

    assert jawab.status_code == 200
    assert (jawab.json()["status"], jawab.json()["anggap_lunas"]) == ("sudah", True)
    assert uang(klien, nomor)["sisa"] == 1
    assert len(daftar_keluar(klien, nomor)) == 1
    assert lunas_kan(klien, nomor, False).json()["status"] == "belum"


@pytest.mark.parametrize("isi", [{}, {"anggap_lunas": "ya"}, {"anggap_lunas": 1}])
def test_anggap_lunas_isian_tidak_sah(klien, isi):
    nomor = nota_jadi(klien, 1000)

    assert klien.put(f"/api/nota/{nomor}/lunas", json=isi).status_code == 422


def test_anggap_lunas_nota_tidak_ada(klien):
    assert lunas_kan(klien, 99).status_code == 404


def test_transfer_lebih_dari_total_nota_diperingatkan(klien):
    nomor = nota_jadi(klien, 1000)

    bayar_toko(klien, nomor, 1200)

    nota = nota_menurut_id(klien)[nomor]
    assert (nota["total"], nota["sisa"], nota["lunas"], nota["belum_diganti"]) == (
        1000, -200, True, 1200)
    assert nota["peringatan"] == [
        {"jenis": "lebih", "beda": 200, "pesan": "Transfer lebih dari total nota"}]


@pytest.mark.parametrize("jenis", ["bayar", "ongkir"])
def test_pengeluaran_belum_diperiksa_tidak_dihitung_dan_tidak_bisa_dipasang(
        klien, jenis):
    siap, belum = nota_jadi(klien, 100), nota_jadi(klien, 200)
    baru = unggah_pengeluaran(klien, belum, jenis).json()["pengeluaran_id"]
    lain = sum(k["nominal"] for k in daftar_keluar(klien, belum) if k["layak"])
    bayar = bayar_jadi(klien, 100)

    assert total_belum(klien) == 100 + lain
    assert uang(klien, belum)["status"] == "perlu_dicek"
    assert baru not in keluar(klien, belum)
    sebelum = nota_menurut_id(klien)
    for terima in (False, True):
        jawab = pasang(klien, bayar, [*keluar(klien, siap), baru], terima)
        assert jawab.status_code == 409
    assert nota_menurut_id(klien) == sebelum
    assert klien.get(f"/api/pembayaran/{bayar}").json()["jumlah_pengeluaran"] == 0


def test_pengeluaran_dari_nota_belum_diperiksa_tidak_layak(klien):
    nomor = unggah(klien).json()["id"]
    angkut = ongkir(klien, nomor, 150, "tunai")

    assert keluar(klien, nomor) == []
    assert total_belum(klien) == 0
    assert pasang(klien, bayar_jadi(klien, 150), [angkut]).status_code == 409


def test_ringkasan_daftar_usulan_dan_pembayaran_satu_angka(klien):
    satu, dua = nota_jadi(klien, 2000, "2026-12-01"), nota_jadi(klien, 1000, "2026-12-02")
    bayar_toko(klien, satu, 2500)
    bayar_toko(klien, dua, 500)
    ongkir(klien, dua, 250, "tunai")
    semua = nota_menurut_id(klien)
    assert (semua[satu]["belum_diganti"], semua[dua]["belum_diganti"]) == (2500, 750)
    assert total_belum(klien) == 3250
    bayar = bayar_jadi(klien, 3250)

    usul = usulan(klien, bayar)
    jawab = pasang(klien, bayar, usul["pengeluaran_ids"])

    assert usul == {"pengeluaran_ids": keluar_urut(semua, satu, dua), "ambigu": False}
    assert (jawab.json()["total_terpasang"], jawab.json()["selisih"]) == (3250, 0)
    daftar = klien.get("/api/pembayaran").json()[0]
    assert (daftar["total_terpasang"], daftar["selisih"]) == (3250, 0)
    rinci = klien.get(f"/api/pembayaran/{bayar}").json()
    assert [n["sudah_diganti"] for n in rinci["nota"]] == [2500, 750]
    assert total_belum(klien) == 0


def keluar_urut(semua, *nota_ids):
    """Urutan usulan: tanggal pengeluaran lalu id."""
    pilihan = [k for n in nota_ids for k in semua[n]["pengeluaran"]]
    return [k["id"] for k in sorted(pilihan, key=lambda k: (k["tanggal"], k["id"]))]


@pytest.mark.parametrize(
    ("ubahan", "sasaran"),
    [("pembayaran_id = 1", "belum-diperiksa"), ("foto = 'x.jpg'", "otomatis"),
     ("jenis = 'ongkir', urutan = 1", "otomatis")],
)
def test_basis_data_menolak_keadaan_terlarang(klien, pengaturan, ubahan, sasaran):
    nomor = nota_jadi(klien, 100)
    otomatis = satu_keluar(klien, nomor)["id"]
    belum = unggah_pengeluaran(klien, nomor, "ongkir").json()["pengeluaran_id"]
    bayar_jadi(klien, 100)
    target = belum if sasaran == "belum-diperiksa" else otomatis

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute(f"UPDATE pengeluaran SET {ubahan} WHERE id = ?", (target,))
