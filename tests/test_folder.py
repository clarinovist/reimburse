"""Susunan folder foto per pembelian dan per reimburse."""

from pathlib import Path

import pytest
from bantu import (berkas_foto, buat_gambar, nota_jadi, unggah, unggah_pengeluaran,
                   unggah_surat_jalan)
from fastapi.testclient import TestClient

from app import db

JENIS = ["surat_jalan", "bayar", "ongkir"]


def lampirkan(klien, nomor, jenis):
    if jenis == "surat_jalan":
        return unggah_surat_jalan(klien, nomor)
    return unggah_pengeluaran(klien, nomor, jenis)


def satu_kolom(pengaturan, sql):
    with db.buka(pengaturan.berkas_db) as kon:
        return [r[0] for r in kon.execute(sql)]


def lengkap(klien) -> int:
    nomor = nota_jadi(klien, 100)
    for jenis in JENIS:
        assert lampirkan(klien, nomor, jenis).status_code == 201
    return nomor


def test_path_tepat_dan_tersimpan_relatif(klien, pengaturan):
    nomor = lengkap(klien)
    unggah_pengeluaran(klien, nomor, "bayar")
    unggah(klien, "pembayaran")

    assert berkas_foto(pengaturan) == [
        "pembelian/0001/bukti-bayar-1.jpg", "pembelian/0001/bukti-bayar-2.jpg",
        "pembelian/0001/nota.jpg", "pembelian/0001/ongkir.jpg",
        "pembelian/0001/surat-jalan.jpg", "reimburse/0001/bukti.jpg"]
    assert satu_kolom(pengaturan, "SELECT foto FROM nota") == [
        "pembelian/0001/nota.jpg"]
    assert sorted(satu_kolom(pengaturan, "SELECT foto FROM pengeluaran")) == [
        "pembelian/0001/bukti-bayar-1.jpg", "pembelian/0001/bukti-bayar-2.jpg",
        "pembelian/0001/ongkir.jpg"]
    assert satu_kolom(pengaturan, "SELECT foto FROM surat_jalan") == [
        "pembelian/0001/surat-jalan.jpg"]
    assert satu_kolom(pengaturan, "SELECT foto FROM pembayaran") == [
        "reimburse/0001/bukti.jpg"]


def test_nomor_folder_tidak_dipakai_ulang(klien, pengaturan):
    pertama = unggah(klien).json()["id"]
    klien.delete(f"/api/nota/{pertama}")

    unggah(klien)

    assert berkas_foto(pengaturan) == ["pembelian/0002/nota.jpg"]


@pytest.fixture
def lunak(aplikasi):
    return TestClient(aplikasi, base_url="http://127.0.0.1:8090",
                      raise_server_exceptions=False)


def gagal_menulis(monkeypatch):
    def meledak(*_args, **_kwargs):
        raise OSError("disk penuh")

    monkeypatch.setattr(Path, "write_bytes", meledak)


@pytest.mark.parametrize("jenis", ["nota", "pembayaran"])
def test_gagal_menulis_membatalkan_baris(lunak, pengaturan, monkeypatch, jenis):
    gagal_menulis(monkeypatch)

    jawab = unggah(lunak, jenis)

    assert jawab.status_code == 500
    assert "disimpan" in jawab.json()["pesan"]
    assert lunak.get(f"/api/{jenis}").json() == []
    assert berkas_foto(pengaturan) == []
    assert list(pengaturan.folder_foto.glob("*/*")) == []


@pytest.mark.parametrize("jenis", JENIS)
def test_gagal_menulis_lampiran_tidak_meninggalkan_baris(
        lunak, pengaturan, monkeypatch, jenis):
    nomor = nota_jadi(lunak, 100)
    gagal_menulis(monkeypatch)

    jawab = lampirkan(lunak, nomor, jenis)

    assert jawab.status_code == 500
    nota = lunak.get("/api/nota").json()[0]
    assert nota["surat_jalan"] is None
    assert [k["otomatis"] for k in nota["pengeluaran"]] == [True]
    assert berkas_foto(pengaturan) == ["pembelian/0001/nota.jpg"]


def test_hapus_pembelian_membersihkan_berkas_dan_folder(klien, pengaturan):
    dihapus, tetap = lengkap(klien), nota_jadi(klien, 100)

    assert klien.delete(f"/api/nota/{dihapus}").status_code == 200

    assert berkas_foto(pengaturan) == [f"pembelian/{tetap:04d}/nota.jpg"]
    assert not (pengaturan.folder_foto / "pembelian" / f"{dihapus:04d}").exists()


def test_hapus_lampiran_dan_reimburse_membersihkan_berkas(klien, pengaturan):
    nomor = nota_jadi(klien, 100)
    angkut = unggah_pengeluaran(klien, nomor, "ongkir").json()["pengeluaran_id"]
    bayar = unggah(klien, "pembayaran").json()["id"]

    klien.delete(f"/api/pengeluaran/{angkut}")
    klien.delete(f"/api/pembayaran/{bayar}")

    assert berkas_foto(pengaturan) == ["pembelian/0001/nota.jpg"]
    assert not (pengaturan.folder_foto / "reimburse" / "0001").exists()


def test_folder_berisi_berkas_lain_tidak_dihapus(klien, pengaturan):
    nomor = nota_jadi(klien, 100)
    catatan = pengaturan.folder_foto / "pembelian" / "0001" / "punyaku.txt"
    catatan.write_text("jangan hilang")

    klien.delete(f"/api/nota/{nomor}")

    assert berkas_foto(pengaturan) == ["pembelian/0001/punyaku.txt"]


def ubah_path(pengaturan, sql, jalur):
    with db.buka(pengaturan.berkas_db) as kon:
        kon.execute(sql, (jalur,))


@pytest.mark.parametrize("absolut", [False, True], ids=["naik", "absolut"])
@pytest.mark.parametrize(
    ("tabel", "alamat_foto", "alamat_hapus"),
    [("nota", "/api/foto/nota/1", "/api/nota/1"),
     # Id 1 adalah pengeluaran otomatis yang dihapus saat ongkir pertama kali ditambah.
     ("pengeluaran", "/api/foto/pengeluaran/2", "/api/pengeluaran/2"),
     ("surat_jalan", "/api/foto/surat-jalan/1", "/api/nota/1/surat-jalan"),
     ("pembayaran", "/api/foto/pembayaran/1", "/api/pembayaran/1")],
)
def test_path_dari_db_di_luar_folder_foto_ditolak(
        klien, pengaturan, tabel, alamat_foto, alamat_hapus, absolut):
    nomor = nota_jadi(klien, 100)
    assert unggah_pengeluaran(klien, nomor, "ongkir").json()["pengeluaran_id"] == 2
    unggah_surat_jalan(klien, nomor)
    unggah(klien, "pembayaran")
    rahasia = pengaturan.folder_data / "rahasia.jpg"
    rahasia.write_bytes(buat_gambar())
    jalur = str(rahasia) if absolut else "../rahasia.jpg"
    syarat = " WHERE foto IS NOT NULL" if tabel == "pengeluaran" else ""
    ubah_path(pengaturan, f"UPDATE {tabel} SET foto = ?{syarat}", jalur)

    assert klien.get(alamat_foto).status_code == 404
    assert klien.delete(alamat_hapus).status_code == 200
    assert rahasia.is_file()


def test_foto_tidak_disimpan_cache_basi(klien):
    nomor = unggah(klien).json()["id"]

    jawab = klien.get(f"/api/foto/nota/{nomor}")

    assert jawab.headers["cache-control"] == "no-store"
