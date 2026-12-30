"""Reimburse yang kurang: sisanya tetap tertagih, dan satu pengeluaran boleh dicicil."""

import sqlite3

import pytest
from bantu import (bayar_jadi, bayar_toko, isian, isian_keluar, keluar, nota_jadi,
                   nota_menurut_id, ongkir, ongkir_tunai, pasang, satu_keluar,
                   simpan_keluar, unggah_pengeluaran)
from bantu_deposit import ongkir_lepas, pemasok_jadi, potong, ringkasan

from app import db

TERKUNCI = 409


def total_belum(klien):
    return ringkasan(klien)["total_belum"]


def butir(klien, nota_id, jenis="bayar"):
    """(sudah_diganti, belum_diganti, layak) satu pengeluaran."""
    k = satu_keluar(klien, nota_id, jenis)
    return k["sudah_diganti"], k["belum_diganti"], k["layak"]


def cicil(klien, ids, nominal, tanggal="2026-12-24") -> int:
    """Satu transfer yang dipasang walaupun tidak pas. Mengembalikan id pembayaran."""
    bayar = bayar_jadi(klien, nominal, tanggal)
    jawab = pasang(klien, bayar, ids, True)
    assert jawab.status_code == 200, jawab.text
    return bayar


def baris_penggantian(pengaturan):
    with db.buka(pengaturan.berkas_db) as kon:
        return [tuple(r) for r in kon.execute(
            "SELECT pembayaran_id, pengeluaran_id, nominal FROM penggantian "
            "ORDER BY pembayaran_id, pengeluaran_id")]


def test_transfer_kurang_menurunkan_tagihan_tepat_sebesar_transfer(klien):
    nomor = nota_jadi(klien, 1000)

    cicil(klien, keluar(klien, nomor), 300)

    assert total_belum(klien) == 700
    assert butir(klien, nomor) == (300, 700, True)
    nota = nota_menurut_id(klien)[nomor]
    assert (nota["status"], nota["sudah_diganti"], nota["belum_diganti"]) == (
        "belum", 300, 700)
    assert nota["tanggal_reimburse"] is None


@pytest.mark.parametrize("urutan", [(0, 1, 2), (2, 1, 0), (1, 2, 0)])
def test_alokasi_menurut_urutan_pilihan(klien, urutan):
    """Server tidak mengurutkan ulang: yang dipilih lebih dulu ditutup lebih dulu."""
    semua = [nota_jadi(klien, 100, f"2026-12-0{hari}") for hari in (1, 2, 3)]
    pilihan = [keluar(klien, semua[i])[0] for i in urutan]

    cicil(klien, pilihan, 150)

    pertama, kedua, ketiga = (semua[i] for i in urutan)
    assert butir(klien, pertama) == (100, 0, False)
    assert butir(klien, kedua) == (50, 50, True)
    assert butir(klien, ketiga) == (0, 100, True)


def test_nota_baru_dipilih_lebih_dulu_daripada_yang_lama(klien):
    lama, baru = nota_jadi(klien, 100, "2026-12-01"), nota_jadi(klien, 100, "2026-12-09")

    cicil(klien, [*keluar(klien, baru), *keluar(klien, lama)], 120)

    assert butir(klien, baru) == (100, 0, False)
    assert butir(klien, lama) == (20, 80, True)


def test_yang_tidak_kebagian_tidak_dibuatkan_baris_dan_tetap_layak(klien, pengaturan):
    satu, dua = nota_jadi(klien, 100), nota_jadi(klien, 200)
    pilihan = keluar(klien, satu, dua)

    bayar = cicil(klien, pilihan, 100)

    assert baris_penggantian(pengaturan) == [(bayar, pilihan[0], 100)]
    assert butir(klien, dua) == (0, 200, True)
    isi = klien.get(f"/api/pembayaran/{bayar}").json()
    assert (isi["jumlah_pengeluaran"], isi["total_terpasang"], isi["selisih"]) == (1, 100, 0)
    assert [n["id"] for n in isi["nota"]] == [satu]


@pytest.mark.parametrize("cicilan", [[400, 600], [100, 250, 650]])
def test_dicicil_beberapa_transfer_sampai_sudah(klien, cicilan):
    nomor = nota_jadi(klien, 1000)
    pilihan = keluar(klien, nomor)
    pembayaran = []

    for i, nominal in enumerate(cicilan):
        assert nota_menurut_id(klien)[nomor]["status"] == "belum"
        pembayaran.append(cicil(klien, pilihan, nominal, f"2026-12-2{i}"))

    nota = nota_menurut_id(klien)[nomor]
    assert (nota["status"], nota["sudah_diganti"], nota["belum_diganti"]) == (
        "sudah", 1000, 0)
    assert nota["tanggal_reimburse"] == f"2026-12-2{len(cicilan) - 1}"
    assert nota["pengeluaran"][0]["penggantian"] == [
        {"pembayaran_id": b, "nominal": n, "tanggal": f"2026-12-2{i}"}
        for i, (b, n) in enumerate(zip(pembayaran, cicilan, strict=True))]
    assert total_belum(klien) == 0
    assert keluar(klien, nomor) == []
    assert pasang(klien, bayar_jadi(klien, 1), pilihan, True).status_code == TERKUNCI


def test_tanggal_reimburse_dan_daftar_penggantian_urut_tanggal_transfer(klien):
    nomor = nota_jadi(klien, 1000)
    pilihan = keluar(klien, nomor)
    akhir = cicil(klien, pilihan, 600, "2026-12-20")
    awal = cicil(klien, pilihan, 400, "2026-12-12")

    k = satu_keluar(klien, nomor)

    assert k["tanggal_reimburse"] == "2026-12-20"
    assert [g["pembayaran_id"] for g in k["penggantian"]] == [awal, akhir]


def test_transfer_penutup_yang_lebih_hanya_mengisi_sisanya(klien):
    nomor = nota_jadi(klien, 100)
    pilihan = keluar(klien, nomor)
    cicil(klien, pilihan, 80)
    bayar = bayar_jadi(klien, 50)

    tolak = pasang(klien, bayar, pilihan)
    terima = pasang(klien, bayar, pilihan, True)

    assert (tolak.status_code, tolak.json()["selisih"]) == (TERKUNCI, 30)
    assert (terima.json()["total_terpasang"], terima.json()["selisih"]) == (20, 30)
    assert butir(klien, nomor) == (100, 0, False)


def test_kurang_tanpa_terima_selisih_ditolak_tanpa_mengubah_apa_pun(klien, pengaturan):
    nomor = nota_jadi(klien, 100)
    cicil(klien, keluar(klien, nomor), 40)
    bayar = bayar_jadi(klien, 10)
    sebelum = nota_menurut_id(klien), baris_penggantian(pengaturan)

    jawab = pasang(klien, bayar, keluar(klien, nomor))

    assert (jawab.status_code, jawab.json()["selisih"]) == (TERKUNCI, -50)
    assert (nota_menurut_id(klien), baris_penggantian(pengaturan)) == sebelum


def test_batal_transfer_pertama_tidak_mengganggu_cicilan_kedua(klien, pengaturan):
    nomor = nota_jadi(klien, 100)
    pilihan = keluar(klien, nomor)
    pertama = cicil(klien, pilihan, 30, "2026-12-20")
    kedua = cicil(klien, pilihan, 50, "2026-12-21")

    jawab = klien.post(f"/api/pembayaran/{pertama}/batal")

    assert (jawab.json()["jumlah_pengeluaran"], jawab.json()["total_terpasang"]) == (0, 0)
    assert baris_penggantian(pengaturan) == [(kedua, pilihan[0], 50)]
    assert butir(klien, nomor) == (50, 50, True)
    assert total_belum(klien) == 50


def test_usulan_memakai_sisa_bukan_nominal(klien):
    nomor = nota_jadi(klien, 1000)
    pilihan = keluar(klien, nomor)
    cicil(klien, pilihan, 300)
    bayar = bayar_jadi(klien, 700)

    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()

    assert usul == {"pengeluaran_ids": pilihan, "ambigu": False}
    assert pasang(klien, bayar, pilihan).status_code == 200


def test_nota_yang_baru_sebagian_diganti_terkunci(klien):
    nomor = nota_jadi(klien, 1000)
    bukti = bayar_toko(klien, nomor, 600)
    cicil(klien, [bukti], 100)
    sebelum = nota_menurut_id(klien)[nomor]

    jawab = [
        simpan_keluar(klien, bukti, isian_keluar(5)),
        klien.delete(f"/api/pengeluaran/{bukti}"),
        klien.put(f"/api/nota/{nomor}", json=isian(999)),
        klien.delete(f"/api/nota/{nomor}"),
    ]

    assert [j.status_code for j in jawab] == [TERKUNCI] * 4
    assert all("atalkan" in j.json()["pesan"] for j in jawab)
    assert nota_menurut_id(klien)[nomor] == sebelum


def test_otomatis_yang_baru_sebagian_menolak_bukti_dan_potong_deposit(klien):
    nomor = nota_jadi(klien, 1000)
    supplier = pemasok_jadi(klien, saldo_awal=500)
    cicil(klien, keluar(klien, nomor), 100)
    sebelum = nota_menurut_id(klien)[nomor]

    bukti = unggah_pengeluaran(klien, nomor, "bayar")
    deposit = potong(klien, nomor, supplier)
    lunas = klien.put(f"/api/nota/{nomor}/lunas", json={"anggap_lunas": True})

    assert (bukti.status_code, deposit.status_code) == (TERKUNCI, TERKUNCI)
    assert lunas.status_code == 200
    assert lunas.json()["pengeluaran"] == sebelum["pengeluaran"]


@pytest.mark.parametrize("cara", ["tunai", "transfer"])
def test_ongkir_nota_yang_baru_sebagian_terkunci(klien, cara):
    nomor = nota_jadi(klien, 1000)
    angkut = ongkir(klien, nomor, 100, cara)
    cicil(klien, [angkut], 40)

    ubah = simpan_keluar(klien, angkut, isian_keluar(5))
    hapus = klien.delete(f"/api/pengeluaran/{angkut}")
    ganti = ongkir_tunai(klien, nomor, isian_keluar(5))

    assert (ubah.status_code, hapus.status_code, ganti.status_code) == (TERKUNCI,) * 3
    assert butir(klien, nomor, "ongkir") == (40, 60, True)


def test_ongkir_tanpa_nota_dicicil_terkunci_sampai_semua_dibatalkan(klien):
    nomor = ongkir_lepas(klien, 300)
    bayar = cicil(klien, [nomor], 100)

    isi = klien.get(f"/api/ongkir/{nomor}").json()

    assert (isi["status"], isi["sudah_diganti"], isi["belum_diganti"]) == ("belum", 100, 200)
    assert klien.get(f"/api/pembayaran/{bayar}").json()["ongkir"] == [isi]
    assert simpan_keluar(klien, nomor, isian_keluar(5)).status_code == TERKUNCI
    assert klien.delete(f"/api/pengeluaran/{nomor}").status_code == TERKUNCI
    cicil(klien, [nomor], 200)
    assert klien.get(f"/api/ongkir/{nomor}").json()["status"] == "sudah"
    klien.post(f"/api/pembayaran/{bayar}/batal")
    assert klien.get(f"/api/ongkir/{nomor}").json()["status"] == "belum"
    assert simpan_keluar(klien, nomor, isian_keluar(5)).status_code == TERKUNCI


def test_jejak_mencatat_tiap_pengeluaran_yang_kebagian(klien, pengaturan):
    satu, dua = nota_jadi(klien, 100), nota_jadi(klien, 200)
    pilihan = keluar(klien, satu, dua)
    bayar = cicil(klien, pilihan, 50)
    klien.post(f"/api/pembayaran/{bayar}/batal")

    with db.buka(pengaturan.berkas_db) as kon:
        jejak = [tuple(r) for r in kon.execute(
            "SELECT aksi, nomor, pembayaran_id FROM jejak "
            "WHERE aksi IN ('pasang', 'batal') ORDER BY id")]

    assert jejak == [("pasang", pilihan[0], bayar), ("batal", pilihan[0], bayar)]


@pytest.mark.parametrize("nilai_baris", [(1, 99, 5), (99, 1, 5), (1, 1, 0), (1, 1, -5)],
                         ids=["tanpa-pengeluaran", "tanpa-transfer", "nol", "minus"])
def test_basis_data_menolak_penggantian_yang_salah(klien, pengaturan, nilai_baris):
    nota_jadi(klien, 100)
    bayar_jadi(klien, 100)

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute("INSERT INTO penggantian (pembayaran_id, pengeluaran_id, nominal) "
                    "VALUES (?, ?, ?)", nilai_baris)


@pytest.mark.parametrize("perintah", [
    "DELETE FROM pengeluaran", "DELETE FROM nota", "DELETE FROM pembayaran",
    "INSERT INTO penggantian SELECT * FROM penggantian"])
def test_basis_data_menjaga_yang_sudah_diganti(klien, pengaturan, perintah):
    nomor = nota_jadi(klien, 100)
    cicil(klien, keluar(klien, nomor), 50)

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute(perintah)
