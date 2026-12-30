"""Bukti bayar, ongkir, surat jalan, dan kunci setelah direimburse."""

import io
import threading
import time

import httpx
import pytest
from bantu import (balasan_ai, bayar_jadi, bayar_toko, berkas_foto, buat_gambar,
                   daftar_keluar, isian, isian_keluar, keluar, nota_jadi,
                   nota_menurut_id, ongkir, ongkir_tunai, pasang, satu_keluar,
                   simpan_keluar, unggah_pengeluaran, unggah_surat_jalan)
from fastapi import UploadFile

from app import db, pembayaran, pengeluaran_api, unggah
from app.baca import DraftBayar
from app.galat import GalatAplikasi
from app.penyimpanan import PenyimpananFolder

JENIS = ["bayar", "ongkir"]


@pytest.fixture
def nomor(klien):
    return nota_jadi(klien, 41000)


@pytest.mark.parametrize("jenis", JENIS)
def test_unggah_mengisi_draf_dengan_penerima(klien, nomor, jenis):
    jawab = unggah_pengeluaran(klien, nomor, jenis)

    assert jawab.status_code == 201
    assert jawab.json()["pesan"] is None
    baru = satu_keluar(klien, nomor, jenis)
    assert baru["id"] == jawab.json()["pengeluaran_id"]
    assert (baru["nominal"], baru["tanggal"], baru["penerima"]) == (
        41000, "2026-12-19", "Toko Penerima")
    assert (baru["diperiksa"], baru["ada_foto"], baru["cara"]) == (False, True, "transfer")
    assert klien.get(f"/api/foto/pengeluaran/{baru['id']}").status_code == 200


def lempar_timeout(_permintaan):
    raise httpx.ReadTimeout("habis waktu")


@pytest.mark.parametrize(
    "penangan",
    [lempar_timeout, lambda _: balasan_ai("{rusak"), lambda _: httpx.Response(503)],
    ids=["timeout", "json-rusak", "http503"],
)
@pytest.mark.parametrize("jenis", JENIS)
def test_ai_gagal_foto_tetap_ada(klien, ai, nomor, jenis, penangan):
    ai.penangan = penangan

    jawab = unggah_pengeluaran(klien, nomor, jenis)

    assert jawab.status_code == 201
    assert "manual" in jawab.json()["pesan"]
    baru = satu_keluar(klien, nomor, jenis)
    assert (baru["nominal"], baru["tanggal"], baru["penerima"]) == (None, None, "")
    assert klien.get(f"/api/foto/pengeluaran/{baru['id']}").status_code == 200


@pytest.mark.parametrize("jenis", JENIS)
def test_draf_ai_tidak_menimpa_isian_pengguna(klien, pengaturan, nomor, jenis):
    baru = unggah_pengeluaran(klien, nomor, jenis).json()["pengeluaran_id"]
    simpan_keluar(klien, baru, isian_keluar(777))

    pengeluaran_api.isi_draf(pengaturan.berkas_db, baru,
                             DraftBayar(1, "2026-01-01", "AI"))

    assert satu_keluar(klien, nomor, jenis)["nominal"] == 777


def test_surat_jalan_tanpa_ai(klien, ai, nomor):
    sebelum = len(ai.permintaan)

    jawab = unggah_surat_jalan(klien, nomor)

    assert jawab.status_code == 201
    assert len(ai.permintaan) == sebelum
    assert jawab.json()["surat_jalan"]["dibuat"]
    assert klien.get(f"/api/foto/surat-jalan/{nomor}").status_code == 200


def test_surat_jalan_satu_per_nota_lalu_bisa_dihapus(klien, pengaturan, nomor):
    unggah_surat_jalan(klien, nomor)
    isi = klien.get(f"/api/foto/surat-jalan/{nomor}").content

    lagi = unggah_surat_jalan(klien, nomor)

    assert lagi.status_code == 409
    assert klien.get(f"/api/foto/surat-jalan/{nomor}").content == isi
    hapus = klien.delete(f"/api/nota/{nomor}/surat-jalan")
    assert (hapus.status_code, hapus.json()["surat_jalan"]) == (200, None)
    assert klien.delete(f"/api/nota/{nomor}/surat-jalan").status_code == 404
    assert klien.get(f"/api/foto/surat-jalan/{nomor}").status_code == 404
    assert unggah_surat_jalan(klien, nomor).status_code == 201


@pytest.mark.parametrize("pertama", ["transfer", "tunai"])
def test_ongkir_satu_per_nota(klien, ai, nomor, pertama):
    ongkir(klien, nomor, 150, pertama)
    panggilan = len(ai.permintaan)

    foto = unggah_pengeluaran(klien, nomor, "ongkir")
    tunai = ongkir_tunai(klien, nomor, isian_keluar(5))

    assert (foto.status_code, tunai.status_code) == (409, 409)
    assert len(ai.permintaan) == panggilan
    assert satu_keluar(klien, nomor, "ongkir")["nominal"] == 150


def test_ongkir_tunai_tanpa_foto_lalu_bisa_diubah(klien, ai, pengaturan, nomor):
    sebelum, foto = len(ai.permintaan), berkas_foto(pengaturan)

    baru = ongkir(klien, nomor, 150, "tunai")
    jawab = simpan_keluar(klien, baru, isian_keluar(175, penerima="Pak Angkut"))

    assert jawab.status_code == 200
    isi = satu_keluar(klien, nomor, "ongkir")
    assert (isi["cara"], isi["nominal"], isi["penerima"]) == ("tunai", 175, "Pak Angkut")
    assert (isi["diperiksa"], isi["ada_foto"]) == (True, False)
    assert (len(ai.permintaan), berkas_foto(pengaturan)) == (sebelum, foto)
    assert klien.get(f"/api/foto/pengeluaran/{baru}").status_code == 404


@pytest.mark.parametrize(
    "isi",
    [isian_keluar(0), isian_keluar(None), isian_keluar(1.5), isian_keluar(10_000_000_001),
     isian_keluar(tanggal=""), isian_keluar(tanggal="2026-02-30"),
     isian_keluar(tanggal=None), isian_keluar(penerima="a" * 201),
     {**isian_keluar(), "diperiksa": False}, {**isian_keluar(), "pembayaran_id": 1}],
)
@pytest.mark.parametrize("cara_kirim", ["put", "tunai"])
def test_isian_pengeluaran_tidak_sah_ditolak(klien, nomor, cara_kirim, isi):
    if cara_kirim == "put":
        baru = unggah_pengeluaran(klien, nomor, "bayar").json()["pengeluaran_id"]
        jawab = simpan_keluar(klien, baru, isi)
    else:
        jawab = ongkir_tunai(klien, nomor, isi)

    assert jawab.status_code == 422
    assert jawab.json()["pesan"]


def test_penerima_boleh_kosong_dan_dirapikan(klien, nomor):
    jawab = ongkir_tunai(klien, nomor, {"nominal": 5, "tanggal": "2026-12-11"})

    baru = jawab.json()["pengeluaran_id"]
    assert satu_keluar(klien, nomor, "ongkir")["penerima"] == ""
    simpan_keluar(klien, baru, isian_keluar(5, penerima="  Budi  "))
    assert satu_keluar(klien, nomor, "ongkir")["penerima"] == "Budi"


@pytest.mark.parametrize("jenis", ["", "surat_jalan", "lain"])
def test_jenis_pengeluaran_tidak_sah(klien, nomor, jenis):
    assert unggah_pengeluaran(klien, nomor, jenis).status_code == 422


@pytest.mark.parametrize(
    "panggil",
    [lambda k: unggah_pengeluaran(k, 99, "bayar"),
     lambda k: unggah_surat_jalan(k, 99),
     lambda k: ongkir_tunai(k, 99, isian_keluar()),
     lambda k: k.delete("/api/nota/99/surat-jalan"),
     lambda k: simpan_keluar(k, 99, isian_keluar()),
     lambda k: k.delete("/api/pengeluaran/99"),
     lambda k: k.get("/api/foto/pengeluaran/99")],
    ids=["unggah", "surat-jalan", "tunai", "hapus-surat", "ubah", "hapus", "foto"],
)
def test_yang_tidak_ada_404(klien, ai, pengaturan, panggil):
    jawab = panggil(klien)

    assert jawab.status_code == 404
    assert jawab.json()["pesan"]
    assert ai.permintaan == []
    assert berkas_foto(pengaturan) == []


def test_hapus_pembelian_menghapus_pengeluaran_dan_surat_jalan(klien, pengaturan, nomor):
    bayar_toko(klien, nomor, 10)
    unggah_surat_jalan(klien, nomor)

    assert klien.delete(f"/api/nota/{nomor}").status_code == 200

    with db.buka(pengaturan.berkas_db) as kon:
        for tabel in ("pengeluaran", "surat_jalan"):
            assert kon.execute(f"SELECT COUNT(*) FROM {tabel}").fetchone()[0] == 0
    assert berkas_foto(pengaturan) == []


# Invarian 3: yang sudah direimburse terkunci.

@pytest.fixture
def diganti(klien, nomor):
    """Satu bukti bayar sudah direimburse; nota belum lunas."""
    bukti = bayar_toko(klien, nomor, 40000)
    bayar = bayar_jadi(klien, 40000)
    assert pasang(klien, bayar, [bukti]).status_code == 200
    return nomor, bukti, bayar


def test_pengeluaran_dan_isian_nota_terkunci(klien, diganti):
    nomor, bukti, _ = diganti
    sebelum = nota_menurut_id(klien)[nomor]

    jawab = [
        simpan_keluar(klien, bukti, isian_keluar(5)),
        klien.delete(f"/api/pengeluaran/{bukti}"),
        klien.put(f"/api/nota/{nomor}", json=isian(999)),
        klien.delete(f"/api/nota/{nomor}"),
    ]

    assert [j.status_code for j in jawab] == [409] * 4
    assert all("atalkan" in j.json()["pesan"] for j in jawab)
    assert nota_menurut_id(klien)[nomor] == sebelum


def test_yang_tetap_boleh_setelah_ada_yang_direimburse(klien, diganti):
    nomor, _, _ = diganti

    kedua = bayar_toko(klien, nomor, 1000)
    angkut = ongkir(klien, nomor, 500, "transfer")
    surat = unggah_surat_jalan(klien, nomor)
    lunas = klien.put(f"/api/nota/{nomor}/lunas", json={"anggap_lunas": True})

    assert (surat.status_code, lunas.status_code) == (201, 200)
    assert keluar(klien, nomor) == [kedua, angkut]
    assert klien.delete(f"/api/pengeluaran/{kedua}").status_code == 200
    assert klien.delete(f"/api/nota/{nomor}/surat-jalan").status_code == 200


def test_setelah_batal_semuanya_bisa_diubah(klien, diganti):
    nomor, bukti, bayar = diganti
    klien.post(f"/api/pembayaran/{bayar}/batal")

    assert simpan_keluar(klien, bukti, isian_keluar(5)).status_code == 200
    assert klien.put(f"/api/nota/{nomor}", json=isian(999)).status_code == 200
    assert klien.delete(f"/api/pengeluaran/{bukti}").status_code == 200
    assert klien.delete(f"/api/nota/{nomor}").status_code == 200


# Balapan antara menambah bukti bayar dan memasangkan.

def unggah_langsung(pengaturan, nota_id):
    berkas = UploadFile(file=io.BytesIO(buat_gambar()), filename="bukti.jpg")
    return unggah.terima_foto(
        pengaturan, PenyimpananFolder(pengaturan.folder_foto), berkas,
        pengeluaran_api.sisipkan_pengeluaran(nota_id, "bayar"))


def test_tambah_bukti_menunggu_pemasangan_lalu_ditolak(klien, pengaturan, nomor):
    """Pemeriksaan harus berada di dalam transaksi yang sama dengan tulisannya."""
    bayar = bayar_jadi(klien, 41000)
    hasil = []

    def coba():
        try:
            unggah_langsung(pengaturan, nomor)
            hasil.append("tersimpan")
        except GalatAplikasi as galat:
            hasil.append(str(galat.status))

    benang = threading.Thread(target=coba)
    with db.transaksi(pengaturan.berkas_db) as kon:
        kon.execute("INSERT INTO penggantian (pembayaran_id, pengeluaran_id, nominal) "
                    "SELECT ?, id, 1 FROM pengeluaran WHERE nota_id = ?", (bayar, nomor))
        benang.start()
        time.sleep(0.3)
    benang.join(timeout=20)

    assert hasil == ["409"]
    assert [k["otomatis"] for k in daftar_keluar(klien, nomor)] == [True]
    assert berkas_foto(pengaturan).count("pembelian/0001/bukti-bayar-1.jpg") == 0


@pytest.mark.parametrize("putaran", range(8))
def test_balapan_tambah_bukti_dan_pasang(klien, pengaturan, putaran):
    nomor = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, 100)
    otomatis = keluar(klien, nomor)
    mulai = threading.Barrier(2)
    hasil = {}

    def jalankan(nama, aksi):
        mulai.wait()
        try:
            aksi()
            hasil[nama] = "ok"
        except GalatAplikasi as galat:
            hasil[nama] = galat.status

    benang = [
        threading.Thread(target=jalankan, args=(
            "unggah", lambda: unggah_langsung(pengaturan, nomor))),
        threading.Thread(target=jalankan, args=(
            "pasang", lambda: pembayaran.pasang(
                pengaturan.berkas_db, bayar, otomatis, False))),
    ]
    for satu in benang:
        satu.start()
    for satu in benang:
        satu.join(timeout=20)

    semua = daftar_keluar(klien, nomor)
    if hasil["pasang"] == "ok":
        assert hasil["unggah"] == 409
        assert [(k["otomatis"], [g["pembayaran_id"] for g in k["penggantian"]])
                for k in semua] == [(True, [bayar])]
    else:
        assert (hasil["unggah"], hasil["pasang"]) == ("ok", 409)
        assert [(k["otomatis"], k["penggantian"]) for k in semua] == [(False, [])]
