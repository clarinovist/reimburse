"""Foto di R2: parameter S3 yang benar, dan unggahan gagal tidak meninggalkan apa pun."""

import io
import time

import boto3
import pytest
from bantu import buat_gambar, nota_jadi, unggah, unggah_pengeluaran, unggah_surat_jalan
from bantu_server import masuk
from botocore.exceptions import ConnectTimeoutError, ReadTimeoutError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app import db, r2
from app.penyimpanan import GalatPenyimpanan

NAMA = "pembelian/0001/nota.jpg"


@pytest.fixture
def nyata(atur_server):
    """Klien boto3 sungguhan yang dicegat Stubber: tidak ada panggilan jaringan."""
    klien = r2.buat_klien(atur_server.server)
    with Stubber(klien) as stub:
        yield r2.PenyimpananR2(klien, "reimburse-uji"), stub
        stub.assert_no_pending_responses()


def test_konfigurasi_klien(atur_server):
    meta = r2.buat_klien(atur_server.server).meta
    config = meta.config

    assert meta.endpoint_url == atur_server.server.r2_endpoint
    assert meta.region_name == "auto"
    assert config.request_checksum_calculation == "when_required"
    assert config.response_checksum_validation == "when_required"
    assert config.retries["total_max_attempts"] == 2
    assert config.connect_timeout <= 5 and config.read_timeout <= 15


def test_simpan_ambil_hapus(nyata):
    simpanan, stub = nyata
    stub.add_response("put_object", {}, {
        "Bucket": "reimburse-uji", "Key": NAMA, "Body": b"isi",
        "ContentType": "image/jpeg"})
    stub.add_response("get_object", {"Body": StreamingBody(io.BytesIO(b"isi"), 3)},
                      {"Bucket": "reimburse-uji", "Key": NAMA})
    stub.add_response("delete_object", {}, {"Bucket": "reimburse-uji", "Key": NAMA})

    simpanan.simpan(NAMA, b"isi")
    assert simpanan.ambil(NAMA) == b"isi"
    simpanan.hapus(NAMA)


def test_objek_tidak_ada_dan_galat_lain(nyata):
    simpanan, stub = nyata
    stub.add_client_error("get_object", service_error_code="NoSuchKey",
                          http_status_code=404)
    stub.add_client_error("get_object", service_error_code="AccessDenied",
                          http_status_code=403)
    stub.add_client_error("put_object", service_error_code="InternalError",
                          http_status_code=500)

    assert simpanan.ambil(NAMA) is None
    with pytest.raises(GalatPenyimpanan):
        simpanan.ambil(NAMA)
    with pytest.raises(GalatPenyimpanan):
        simpanan.simpan(NAMA, b"isi")


def test_hapus_gagal_hanya_dicatat(nyata, caplog):
    simpanan, stub = nyata
    stub.add_client_error("delete_object", service_error_code="InternalError",
                          http_status_code=500)

    simpanan.hapus(NAMA)

    assert NAMA in caplog.text


@pytest.mark.parametrize("nama", [
    "cadangan/db/2026-12-25.sqlite3.gz", "pembelian/../cadangan/db/x.jpg",
    "../rahasia.jpg", "/pembelian/0001/nota.jpg", "pembelian/0001/nota.jpg\n",
    "pembelian/1/nota.jpg", "lain/0001/nota.jpg", ""])
def test_nama_di_luar_folder_foto_tidak_pernah_dikirim(nyata, nama):
    """Bucket yang sama memuat cadangan database; path dari database tidak dipercaya."""
    simpanan, _stub = nyata

    assert simpanan.ambil(nama) is None
    simpanan.hapus(nama)
    with pytest.raises(GalatPenyimpanan):
        simpanan.simpan(nama, b"x")


def test_foto_disajikan_lewat_aplikasi(server, r2):
    admin = masuk(server)
    nomor = unggah(admin).json()["id"]

    jawab = admin.get(f"/api/foto/nota/{nomor}")

    assert jawab.content == r2.objek["pembelian/0001/nota.jpg"]
    assert jawab.headers["content-type"] == "image/jpeg"
    assert "location" not in jawab.headers


def test_r2_tidak_bisa_dibaca_503(server, r2):
    admin = masuk(server)
    unggah(admin)
    r2.gagal = {"get_object"}

    jawab = admin.get("/api/foto/nota/1")

    assert jawab.status_code == 503
    assert "coba lagi" in jawab.json()["pesan"].lower()


def baris(atur_server):
    with db.buka(atur_server.berkas_db) as kon:
        return {t: kon.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("nota", "pembayaran", "surat_jalan", "pengeluaran", "jejak")}


def lampiran(klien, nomor, jenis):
    if jenis == "surat_jalan":
        return unggah_surat_jalan(klien, nomor)
    return unggah_pengeluaran(klien, nomor, jenis)


@pytest.mark.parametrize("jenis", ["nota", "pembayaran", "surat_jalan", "bayar", "ongkir"])
def test_unggah_gagal_tanpa_baris_dan_tanpa_objek(server, atur_server, r2, jenis):
    admin = masuk(server)
    nomor = nota_jadi(admin, 100)
    sebelum, objek = baris(atur_server), r2.foto()
    r2.gagal = {"put_object"}

    jawab = (unggah(admin, jenis) if jenis in ("nota", "pembayaran")
             else lampiran(admin, nomor, jenis))

    assert jawab.status_code == 503
    assert "coba lagi" in jawab.json()["pesan"].lower()
    assert baris(atur_server) == sebelum
    assert r2.foto() == objek
    assert len(r2.dihapus) == 1


@pytest.mark.parametrize("galat", [
    ConnectTimeoutError(endpoint_url="https://akun.r2.cloudflarestorage.com"),
    ReadTimeoutError(endpoint_url="https://akun.r2.cloudflarestorage.com")])
def test_r2_menerima_lalu_waktu_habis_objek_dibersihkan(server, r2, monkeypatch, galat):
    admin = masuk(server)
    asli = r2.put_object

    def diterima_tapi_putus(**opsi):
        asli(**opsi)
        raise galat

    monkeypatch.setattr(r2, "put_object", diterima_tapi_putus)

    assert unggah(admin).status_code == 503
    assert r2.foto() == []
    assert admin.get("/api/nota").json() == []


def test_commit_gagal_setelah_objek_diterima_objek_dihapus(server, r2, monkeypatch):
    from app import jejak

    admin = masuk(server, raise_server_exceptions=False)
    panggilan = []
    asli = jejak.catat

    def gagal_kedua(*argumen, **opsi):
        panggilan.append(1)
        if len(panggilan) == 2:
            raise RuntimeError("putus")
        asli(*argumen, **opsi)

    monkeypatch.setattr(jejak, "catat", gagal_kedua)

    assert unggah(admin).status_code == 500
    assert r2.foto() == []
    assert admin.get("/api/nota").json() == []


def test_duplikat_ditolak_sebelum_mengunggah(server, r2):
    admin = masuk(server)
    isi = buat_gambar()
    unggah(admin, isi=isi)
    r2.gagal = {"put_object", "delete_object"}

    assert unggah(admin, isi=isi).status_code == 409
    assert r2.foto() == ["pembelian/0001/nota.jpg"]


def test_keadaan_berubah_saat_mengunggah_objek_dihapus(server, atur_server, r2, monkeypatch):
    """Antara pemeriksaan awal dan commit, pembelian dihapus: objek tidak boleh tertinggal."""
    admin = masuk(server)
    nomor = nota_jadi(admin, 100)
    asli = r2.put_object

    def lalu_dihapus(**opsi):
        asli(**opsi)
        with db.transaksi(atur_server.berkas_db) as kon:
            kon.execute("DELETE FROM nota WHERE id = ?", (nomor,))

    monkeypatch.setattr(r2, "put_object", lalu_dihapus)

    assert unggah_pengeluaran(admin, nomor, "bayar").status_code == 404
    assert r2.foto() == ["pembelian/0001/nota.jpg"]


def test_kunci_tulis_sqlite_tidak_dipegang_selama_mengunggah(
        server, atur_server, r2, monkeypatch):
    admin = masuk(server)
    asli, lama = r2.put_object, []

    def periksa_kunci(**opsi):
        mulai = time.monotonic()
        with db.transaksi(atur_server.berkas_db):
            lama.append(time.monotonic() - mulai)
        asli(**opsi)

    monkeypatch.setattr(db, "BATAS_TUNGGU_KUNCI", 0.2)
    monkeypatch.setattr(r2, "put_object", periksa_kunci)

    assert unggah(admin).status_code == 201
    assert lama and lama[0] < 0.2


def test_hapus_objek_gagal_tidak_membatalkan_penghapusan(server, r2, caplog):
    admin = masuk(server)
    nomor = unggah(admin).json()["id"]
    r2.gagal = {"delete_object"}

    assert admin.delete(f"/api/nota/{nomor}").status_code == 200

    assert admin.get("/api/nota").json() == []
    assert "pembelian/0001/nota.jpg" in caplog.text


def test_mode_server_tidak_membuat_folder_foto(server, atur_server, r2):
    unggah(masuk(server))

    assert not atur_server.folder_foto.exists()
    assert r2.foto() == ["pembelian/0001/nota.jpg"]


def test_galat_r2_tidak_membocorkan_rahasia(server, r2, caplog):
    r2.gagal = {"put_object"}

    jawab = unggah(masuk(server))

    for rahasia in ("id-rahasia-uji", "sandi-rahasia-uji", "kunci-uji"):
        assert rahasia not in jawab.text + caplog.text
