"""Jejak: siapa mengunggah, mengubah, dan menandai; ditulis bersama perubahannya."""

import re
import sqlite3

import pytest
from bantu import (bayar_jadi, isian, isian_keluar, keluar, nota_jadi, ongkir_tunai,
                   pasang, simpan_keluar, unggah, unggah_pengeluaran,
                   unggah_surat_jalan)
from bantu_server import masuk
from fastapi.routing import iter_route_contexts

from app import db, jejak
from app.main import buat_app


def baris(pengaturan):
    with db.buka(pengaturan.berkas_db) as kon:
        return [dict(r) for r in kon.execute("SELECT * FROM jejak ORDER BY id")]


def ringkas(pengaturan):
    return [(r["akun"], r["aksi"], r["jenis"], r["nomor"], r["nota_id"],
             r["pembayaran_id"]) for r in baris(pengaturan)]


def test_setiap_perubahan_tercatat_dengan_pelakunya(server, atur_server):
    budi, admin = masuk(server, "budi"), masuk(server)
    nomor = unggah(budi).json()["id"]
    assert budi.put(f"/api/nota/{nomor}", json=isian(100)).status_code == 200
    assert budi.put(f"/api/nota/{nomor}/lunas",
                    json={"anggap_lunas": True}).status_code == 200
    assert unggah_surat_jalan(budi, nomor).status_code == 201
    bukti = unggah_pengeluaran(budi, nomor, "bayar").json()["pengeluaran_id"]
    assert simpan_keluar(budi, bukti, isian_keluar(100)).status_code == 200
    angkut = ongkir_tunai(budi, nomor, isian_keluar(5)).json()["pengeluaran_id"]
    bayar = bayar_jadi(budi, 105)
    assert pasang(budi, bayar, [bukti, angkut]).status_code == 200

    assert admin.post(f"/api/pembayaran/{bayar}/batal").status_code == 200
    assert admin.delete(f"/api/pengeluaran/{angkut}").status_code == 200
    assert admin.delete(f"/api/nota/{nomor}/surat-jalan").status_code == 200
    assert admin.delete(f"/api/pembayaran/{bayar}").status_code == 200
    assert admin.delete(f"/api/nota/{nomor}").status_code == 200

    n = nomor
    assert ringkas(atur_server) == [
        ("budi", "unggah", "nota", n, n, None),
        ("budi", "ubah", "nota", n, n, None),
        ("budi", "lunas", "nota", n, n, None),
        ("budi", "unggah", "surat_jalan", n, n, None),
        ("budi", "unggah", "bayar", bukti, n, None),
        ("budi", "ubah", "bayar", bukti, n, None),
        ("budi", "tambah", "ongkir", angkut, n, None),
        ("budi", "unggah", "pembayaran", bayar, None, bayar),
        ("budi", "ubah", "pembayaran", bayar, None, bayar),
        ("budi", "pasang", "bayar", bukti, n, bayar),
        ("budi", "pasang", "ongkir", angkut, n, bayar),
        ("admin", "batal", "bayar", bukti, n, bayar),
        ("admin", "batal", "ongkir", angkut, n, bayar),
        ("admin", "hapus", "ongkir", angkut, n, None),
        ("admin", "hapus", "surat_jalan", n, n, None),
        ("admin", "hapus", "pembayaran", bayar, None, bayar),
        ("admin", "hapus", "nota", n, n, None),
    ]
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", r["waktu"])
               for r in baris(atur_server))


def test_semua_rute_pengubah_tercakup_skenario_di_atas(server):
    """Rute pengubah baru harus ikut dicatat dan ditambahkan ke skenario jejak."""
    pengubah = {(m, c.path) for c in iter_route_contexts(server.routes)
                for m in (c.methods or ()) if m not in ("GET", "HEAD", "OPTIONS")}

    assert pengubah == {
        ("POST", "/api/nota"), ("PUT", "/api/nota/{nomor}"),
        ("PUT", "/api/nota/{nomor}/lunas"), ("DELETE", "/api/nota/{nomor}"),
        ("POST", "/api/nota/{nomor}/surat-jalan"),
        ("DELETE", "/api/nota/{nomor}/surat-jalan"),
        ("POST", "/api/nota/{nomor}/pengeluaran"),
        ("POST", "/api/nota/{nomor}/ongkir-tunai"),
        ("PUT", "/api/pengeluaran/{nomor}"), ("DELETE", "/api/pengeluaran/{nomor}"),
        ("POST", "/api/pembayaran"), ("PUT", "/api/pembayaran/{nomor}"),
        ("DELETE", "/api/pembayaran/{nomor}"),
        ("POST", "/api/pembayaran/{nomor}/pasang"),
        ("POST", "/api/pembayaran/{nomor}/batal"),
        # Skenarionya di test_ongkir.py, test_deposit.py, dan test_potong.py.
        ("POST", "/api/ongkir"), ("POST", "/api/ongkir/tunai"),
        # Skenarionya di test_jasa.py.
        ("POST", "/api/jasa"), ("POST", "/api/jasa/tunai"),
        ("POST", "/api/pemasok"), ("PUT", "/api/pemasok/{nomor}"),
        ("POST", "/api/pemasok/{nomor}/deposit"),
        ("PUT", "/api/deposit/{nomor}"), ("DELETE", "/api/deposit/{nomor}"),
        ("PUT", "/api/nota/{nomor}/deposit"),
    }


def test_nota_menampilkan_pengunggah_dan_pengubah_terakhir(server):
    budi, admin = masuk(server, "budi"), masuk(server)
    nomor = unggah(budi).json()["id"]
    awal = budi.get("/api/nota").json()[0]["jejak"]

    admin.put(f"/api/nota/{nomor}", json=isian(100))

    akhir = budi.get("/api/nota").json()[0]["jejak"]
    assert (awal["diunggah"]["akun"], awal["diubah"]) == ("budi", None)
    assert akhir["diunggah"] == awal["diunggah"]
    assert akhir["diubah"]["akun"] == "admin" and akhir["diubah"]["waktu"]


def test_mode_lokal_mencatat_lokal(klien, pengaturan):
    nota_jadi(klien, 100)

    assert {r["akun"] for r in baris(pengaturan)} == {"lokal"}


def test_ditolak_tidak_meninggalkan_jejak(klien, pengaturan):
    nomor = nota_jadi(klien, 100)
    sebelum = baris(pengaturan)

    assert pasang(klien, 99, keluar(klien, nomor)).status_code == 404
    assert klien.delete("/api/nota/99").status_code == 404

    assert baris(pengaturan) == sebelum


def test_jejak_gagal_membatalkan_perubahan(aplikasi, klien, monkeypatch):
    """Ditulis di transaksi yang sama: perubahan tanpa jejak tidak boleh ada."""
    from fastapi.testclient import TestClient

    nomor = nota_jadi(klien, 100)

    def meledak(*_args, **_kwargs):
        raise sqlite3.OperationalError("penuh")

    monkeypatch.setattr(jejak, "catat", meledak)
    lunak = TestClient(aplikasi, base_url="http://127.0.0.1:8090",
                       raise_server_exceptions=False)

    assert lunak.put(f"/api/nota/{nomor}", json=isian(999)).status_code == 500
    assert klien.get("/api/nota").json()[0]["total"] == 100


@pytest.mark.parametrize("ulang", [1, 2])
def test_database_tanpa_tabel_jejak_mendapatkannya(klien, pengaturan, ulang):
    nomor = nota_jadi(klien, 100)
    bayar_jadi(klien, 100)
    with db.buka(pengaturan.berkas_db) as kon:
        kon.execute("DROP TABLE jejak")
        sebelum = {t: [tuple(r) for r in kon.execute(f"SELECT * FROM {t}")]
                   for t in ("nota", "barang", "pengeluaran", "pembayaran",
                             "penggantian")}

    for _ in range(ulang):
        buat_app(pengaturan)

    with db.buka(pengaturan.berkas_db) as kon:
        assert kon.execute("PRAGMA user_version").fetchone()[0] == 3
        assert sebelum == {t: [tuple(r) for r in kon.execute(f"SELECT * FROM {t}")]
                           for t in sebelum}
        assert kon.execute("SELECT COUNT(*) FROM jejak").fetchone()[0] == 0
    assert klien.get("/api/nota").json()[0]["id"] == nomor
