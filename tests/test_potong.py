"""Nota dipotong dari deposit supplier."""

import threading

import pytest
from bantu import (bayar_jadi, bayar_toko, daftar_keluar, isian, keluar, nota_jadi,
                   nota_menurut_id, ongkir, pasang, satu_keluar, unggah,
                   unggah_pengeluaran)
from bantu_deposit import (deposit_jadi, pemasok, pemasok_jadi, potong, ringkasan)

from app import db, potong as modul_potong
from app.galat import GalatAplikasi

JUTA = 1_000_000


def nota(klien, nomor) -> dict:
    return nota_menurut_id(klien)[nomor]


def saldo(klien, nomor) -> int:
    return pemasok(klien, nomor)["saldo"]


def ringkas(klien, nomor) -> tuple:
    isi = nota(klien, nomor)
    return isi["potong_deposit"], isi["sisa"], isi["lunas"], isi["status"]


@pytest.fixture
def supplier(klien):
    return pemasok_jadi(klien, saldo_awal=4 * JUTA)


def test_nota_biasa_tanpa_deposit(klien):
    isi = nota(klien, nota_jadi(klien, 100))

    assert (isi["potong_deposit"], isi["pemasok"]) == (0, None)


def test_saldo_kurang_lalu_sisanya_dibayar_sendiri(klien, supplier):
    nomor = nota_jadi(klien, 5 * JUTA)

    jawab = potong(klien, nomor, supplier)

    assert jawab.status_code == 200
    assert jawab.json() == nota(klien, nomor)
    assert ringkas(klien, nomor) == (4 * JUTA, JUTA, False, "belum")
    assert (daftar_keluar(klien, nomor), saldo(klien, supplier)) == ([], 0)
    assert ringkasan(klien)["total_belum"] == 0
    bayar_toko(klien, nomor, JUTA)
    assert ringkas(klien, nomor) == (4 * JUTA, 0, True, "belum")
    assert ringkasan(klien)["total_belum"] == JUTA


def test_ongkir_di_nota_deposit_tetap_talangan(klien, supplier):
    nomor = nota_jadi(klien, JUTA)
    potong(klien, nomor, supplier)

    angkut = ongkir(klien, nomor, 300_000, "tunai")

    assert ringkas(klien, nomor)[3] == "belum"
    assert ringkasan(klien)["total_belum"] == 300_000
    bayar = bayar_jadi(klien, 300_000)
    assert pasang(klien, bayar, [angkut]).status_code == 200
    assert ringkas(klien, nomor)[3] == "sudah"
    assert (nota(klien, nomor)["tanggal_reimburse"], saldo(klien, supplier)) == (
        "2026-12-24", 3 * JUTA)


def test_setelah_bukti_bayar_hanya_sisanya_yang_dipotong(klien, supplier):
    nomor = nota_jadi(klien, 3 * JUTA)
    bayar_toko(klien, nomor, JUTA)

    potong(klien, nomor, supplier)

    assert ringkas(klien, nomor)[:3] == (2 * JUTA, 0, True)
    assert saldo(klien, supplier) == 2 * JUTA


def test_potong_ulang_dan_ganti_supplier_melepas_yang_lama(klien, supplier):
    lain = pemasok_jadi(klien, "Lain", saldo_awal=JUTA)
    nomor = nota_jadi(klien, 5 * JUTA)
    potong(klien, nomor, supplier)

    assert potong(klien, nomor, supplier).status_code == 200
    assert (ringkas(klien, nomor)[0], saldo(klien, supplier)) == (4 * JUTA, 0)
    assert potong(klien, nomor, lain).status_code == 200
    assert (saldo(klien, supplier), saldo(klien, lain)) == (4 * JUTA, 0)
    assert nota(klien, nomor)["pemasok"] == {"id": lain, "nama": "Lain"}


def test_lepas_potongan_membuat_otomatis_lagi(klien, pengaturan, supplier):
    nomor = nota_jadi(klien, JUTA)
    potong(klien, nomor, supplier)

    jawab = potong(klien, nomor, None)

    assert jawab.status_code == 200
    assert (jawab.json()["potong_deposit"], jawab.json()["pemasok"]) == (0, None)
    assert satu_keluar(klien, nomor)["otomatis"] is True
    assert (saldo(klien, supplier), ringkasan(klien)["total_belum"]) == (
        4 * JUTA, JUTA)
    with db.buka(pengaturan.berkas_db) as kon:
        jejak = [tuple(r) for r in kon.execute(
            "SELECT aksi, jenis, nomor, nota_id FROM jejak "
            "WHERE aksi LIKE '%potong%' ORDER BY id")]
    assert jejak == [("potong-deposit", "nota", nomor, nomor),
                     ("batal-potong", "nota", nomor, nomor)]


def test_lepas_pada_nota_yang_sudah_direimburse_tidak_mengubah_apa_pun(klien):
    nomor = nota_jadi(klien, 100)
    assert pasang(klien, bayar_jadi(klien, 100), keluar(klien, nomor)).status_code == 200
    sebelum = daftar_keluar(klien, nomor)

    assert potong(klien, nomor, None).status_code == 200

    assert daftar_keluar(klien, nomor) == sebelum


def belum_diperiksa(klien, _supplier):
    return unggah(klien).json()["id"], _supplier, "Periksa dulu notanya"


def tanpa_supplier(klien, _supplier):
    return nota_jadi(klien, 100), 99, "Supplier tidak ditemukan"


def otomatis_direimburse(klien, supplier):
    nomor = nota_jadi(klien, 100)
    assert pasang(klien, bayar_jadi(klien, 100), keluar(klien, nomor)).status_code == 200
    return nomor, supplier, "sudah direimburse"


def bukti_belum_dicek(klien, supplier):
    nomor = nota_jadi(klien, 100)
    unggah_pengeluaran(klien, nomor, "bayar")
    return nomor, supplier, "Periksa dulu bukti bayarnya."


def sudah_lunas(klien, supplier):
    nomor = nota_jadi(klien, 100)
    bayar_toko(klien, nomor, 100)
    return nomor, supplier, "sudah lunas"


def saldo_kosong(klien, _supplier):
    kosong = pemasok_jadi(klien, "Kosong")
    return nota_jadi(klien, 100), kosong, "Saldo deposit Kosong kosong."


@pytest.mark.parametrize("siapkan", [
    belum_diperiksa, tanpa_supplier, otomatis_direimburse, bukti_belum_dicek,
    sudah_lunas, saldo_kosong])
def test_penolakan_potong_tidak_mengubah_apa_pun(klien, supplier, siapkan):
    nomor, tujuan, pesan = siapkan(klien, supplier)
    sebelum = (nota(klien, nomor), klien.get("/api/pemasok").json())

    jawab = potong(klien, nomor, tujuan)

    assert jawab.status_code == (404 if siapkan is tanpa_supplier else 409)
    assert pesan in jawab.json()["pesan"]
    assert (nota(klien, nomor), klien.get("/api/pemasok").json()) == sebelum


def test_penolakan_saat_ganti_supplier_mempertahankan_potongan(klien, supplier):
    kosong = pemasok_jadi(klien, "Kosong")
    nomor = nota_jadi(klien, JUTA)
    potong(klien, nomor, supplier)

    assert potong(klien, nomor, kosong).status_code == 409
    assert (ringkas(klien, nomor)[0], saldo(klien, supplier)) == (JUTA, 3 * JUTA)


@pytest.mark.parametrize("isi", [{}, {"pemasok_id": "1"}, {"pemasok_id": 0},
                                 {"pemasok_id": 1, "nominal": 5}])
def test_isian_potong_tidak_sah(klien, supplier, isi):
    nomor = nota_jadi(klien, 100)

    assert klien.put(f"/api/nota/{nomor}/deposit", json=isi).status_code == 422


def test_nota_tidak_ada_404(klien, supplier):
    assert potong(klien, 99, supplier).status_code == 404
    assert potong(klien, 99, None).status_code == 404


@pytest.mark.parametrize(("total", "potongan"), [
    (5 * JUTA, 3 * JUTA), (2 * JUTA, JUTA), (JUTA, 0), (JUTA // 2, 0)],
    ids=["naik", "turun", "tertutup-bukti", "di-bawah-bukti"])
def test_total_berubah_hanya_boleh_mengecilkan_potongan(
        klien, supplier, total, potongan):
    nomor = nota_jadi(klien, 4 * JUTA)
    bayar_toko(klien, nomor, JUTA)
    potong(klien, nomor, supplier)

    assert klien.put(f"/api/nota/{nomor}", json=isian(total)).status_code == 200

    assert ringkas(klien, nomor)[0] == potongan
    assert saldo(klien, supplier) == 4 * JUTA - potongan
    assert (nota(klien, nomor)["pemasok"] is None) == (potongan == 0)


def test_draf_bukti_bayar_tidak_ikut_mengecilkan_potongan(klien, supplier):
    nomor = nota_jadi(klien, 2 * JUTA)
    potong(klien, nomor, supplier)
    unggah_pengeluaran(klien, nomor, "bayar")

    klien.put(f"/api/nota/{nomor}", json=isian(JUTA))

    assert ringkas(klien, nomor)[0] == JUTA


def test_simpan_tanpa_mengubah_total_tidak_mengubah_potongan(klien, supplier):
    nomor = nota_jadi(klien, JUTA)
    potong(klien, nomor, supplier)
    bayar_toko(klien, nomor, JUTA)

    klien.put(f"/api/nota/{nomor}", json=isian(JUTA, toko="Ganti"))

    assert ringkas(klien, nomor)[0] == JUTA


def test_hapus_nota_mengembalikan_saldo(klien, supplier):
    nomor = nota_jadi(klien, JUTA)
    potong(klien, nomor, supplier)

    assert klien.delete(f"/api/nota/{nomor}").status_code == 200
    assert saldo(klien, supplier) == 4 * JUTA


@pytest.mark.parametrize(("awal", "hasil"), [
    (8, ["409", "ok"]), (10, ["ok", "ok"])])
def test_dua_potong_bersamaan_tidak_membuat_minus(klien, pengaturan, awal, hasil):
    nomor = pemasok_jadi(klien, saldo_awal=awal)
    pilihan = [nota_jadi(klien, 8), nota_jadi(klien, 8)]
    mulai = threading.Barrier(2)
    tanda = []

    def coba(nota_id):
        mulai.wait()
        try:
            modul_potong.atur(pengaturan.berkas_db, nota_id, nomor)
            tanda.append("ok")
        except GalatAplikasi as galat:
            tanda.append(str(galat.status))

    benang = [threading.Thread(target=coba, args=(n,)) for n in pilihan]
    for satu in benang:
        satu.start()
    for satu in benang:
        satu.join(timeout=20)

    assert sorted(tanda) == hasil
    assert saldo(klien, nomor) == 0
    assert sum(nota(klien, n)["potong_deposit"] for n in pilihan) == awal


def test_potongan_dan_potong_dari_nota_yang_direimburse_sebagian(klien, supplier):
    nomor = nota_jadi(klien, 2 * JUTA)
    bukti = bayar_toko(klien, nomor, JUTA)
    deposit_jadi(klien, supplier, "masuk", 1)
    assert pasang(klien, bayar_jadi(klien, JUTA), [bukti]).status_code == 200

    assert potong(klien, nomor, supplier).status_code == 200
    assert ringkas(klien, nomor) == (JUTA, 0, True, "sudah")
