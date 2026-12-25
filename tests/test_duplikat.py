"""Foto yang sama tidak boleh dipakai dua kali, kecuali surat jalan."""

import itertools

import pytest
from bantu import (berkas_foto, buat_gambar, nota_jadi, unggah, unggah_pengeluaran,
                   unggah_surat_jalan)

TEMPAT = ["nota", "bayar", "ongkir", "pembayaran"]
SEBUTAN = {"nota": "nota", "bayar": "bukti bayar", "ongkir": "ongkir",
           "pembayaran": "bukti reimburse"}


def pakai(klien, tempat, isi, nomor):
    """`nomor` = pembelian tujuan untuk lampiran."""
    if tempat in ("nota", "pembayaran"):
        return unggah(klien, tempat, isi)
    return unggah_pengeluaran(klien, nomor, tempat, isi)


@pytest.mark.parametrize(("pertama", "kedua"), list(itertools.product(TEMPAT, TEMPAT)))
def test_foto_sama_ditolak_dan_disebut_lokasinya(
        klien, ai, pengaturan, pertama, kedua):
    induk, lain = nota_jadi(klien, 100), nota_jadi(klien, 200)
    isi = buat_gambar()
    awal = pakai(klien, pertama, isi, induk)
    assert awal.status_code == 201
    nomor = awal.json()["id"]
    sebelum, panggilan = berkas_foto(pengaturan), len(ai.permintaan)

    jawab = pakai(klien, kedua, isi, lain)

    assert jawab.status_code == 409
    assert (jawab.json()["dipakai"], jawab.json()["id"]) == (pertama, nomor)
    pesan = jawab.json()["pesan"]
    assert SEBUTAN[pertama] in pesan
    assert (f"Reimburse {nomor}" if pertama == "pembayaran"
            else f"Pembelian {nomor}") in pesan
    assert berkas_foto(pengaturan) == sebelum
    assert len(ai.permintaan) == panggilan


@pytest.mark.parametrize("tempat", TEMPAT)
def test_surat_jalan_dikecualikan_dua_arah(klien, tempat):
    induk, lain = nota_jadi(klien, 100), nota_jadi(klien, 200)
    dulu, kemudian = buat_gambar(), buat_gambar()

    assert unggah_surat_jalan(klien, induk, dulu).status_code == 201
    assert pakai(klien, tempat, dulu, lain).status_code == 201
    assert pakai(klien, tempat, kemudian, induk).status_code == 201
    assert unggah_surat_jalan(klien, lain, kemudian).status_code == 201


def test_satu_surat_jalan_untuk_beberapa_pembelian(klien):
    induk, lain = nota_jadi(klien, 100), nota_jadi(klien, 200)
    isi = buat_gambar()

    assert unggah_surat_jalan(klien, induk, isi).status_code == 201
    assert unggah_surat_jalan(klien, lain, isi).status_code == 201


def test_setelah_dihapus_foto_boleh_dipakai_lagi(klien):
    induk, lain = nota_jadi(klien, 100), nota_jadi(klien, 200)
    isi = buat_gambar()
    baru = unggah_pengeluaran(klien, induk, "bayar", isi).json()["pengeluaran_id"]

    klien.delete(f"/api/pengeluaran/{baru}")

    assert unggah_pengeluaran(klien, lain, "bayar", isi).status_code == 201
