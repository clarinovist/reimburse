"""Hak: hanya admin yang menghapus dan membatalkan; server yang menegakkan."""

import re

import pytest
from bantu import bayar_jadi, keluar, nota_jadi, pasang, unggah_surat_jalan
from bantu_server import AKUN, masuk
from fastapi.routing import iter_route_contexts

BATAL = "/api/pembayaran/{nomor}/batal"


def rute(aplikasi, metode):
    return [c.path for c in iter_route_contexts(aplikasi.routes)
            if metode in (c.methods or ())]


def isi_jalur(jalur):
    return re.sub(r"\{[^}]+\}", "1", jalur)


def siapkan(klien):
    nomor = nota_jadi(klien, 100)
    assert unggah_surat_jalan(klien, nomor).status_code == 201
    bayar = bayar_jadi(klien, 100)
    assert pasang(klien, bayar, keluar(klien, nomor)).status_code == 200
    return nomor, bayar


def potret(klien):
    return klien.get("/api/nota").json(), klien.get("/api/pembayaran").json()


def test_setiap_rute_delete_dan_batal_menolak_bukan_admin(server, r2):
    admin, budi = masuk(server), masuk(server, "budi")
    siapkan(admin)
    sebelum, foto = potret(admin), r2.foto()
    terlindungi = [("DELETE", j) for j in rute(server, "DELETE")] + [("POST", BATAL)]

    assert {j for _, j in terlindungi} >= {
        "/api/nota/{nomor}", "/api/pembayaran/{nomor}", "/api/pengeluaran/{nomor}",
        "/api/nota/{nomor}/surat-jalan", BATAL}
    assert BATAL in rute(server, "POST")
    for metode, jalur in terlindungi:
        jawab = budi.request(metode, isi_jalur(jalur))
        assert jawab.status_code == 403, (metode, jalur)
        assert "admin" in jawab.json()["pesan"]
    assert potret(admin) == sebelum
    assert r2.foto() == foto


def test_batal_dengan_alamat_aneh_tetap_butuh_admin(server):
    admin, budi = masuk(server), masuk(server, "budi")
    _, bayar = siapkan(admin)

    for jalur in (f"/api/pembayaran/{bayar}/batal%0A", f"/api/pembayaran/{bayar}/batal/",
                  f"/api/pembayaran/{bayar}/%62atal"):
        budi.post(jalur)

    assert admin.get(f"/api/pembayaran/{bayar}").json()["jumlah_pengeluaran"] == 1


def test_admin_bisa_membatalkan_dan_menghapus(server, r2):
    admin = masuk(server)
    nomor, bayar = siapkan(admin)

    assert admin.post(f"/api/pembayaran/{bayar}/batal").status_code == 200
    assert admin.delete(f"/api/nota/{nomor}/surat-jalan").status_code == 200
    assert admin.delete(f"/api/nota/{nomor}").status_code == 200
    assert admin.delete(f"/api/pembayaran/{bayar}").status_code == 200
    assert r2.foto() == []


def test_bukan_admin_bisa_mengisi_dan_menandai(server):
    budi = masuk(server, "budi")

    siapkan(budi)

    assert budi.get("/api/ringkasan").json()["total_belum"] == 0


@pytest.mark.parametrize(("nama", "admin"), [("admin", True), ("budi", False)])
def test_saya_di_server(server, nama, admin):
    assert masuk(server, nama).get("/api/saya").json() == {
        "akun": nama, "admin": admin, "csrf": AKUN[nama]["csrf"], "mode": "server",
        "khusus": not admin}


def test_saya_di_lokal(klien):
    assert klien.get("/api/saya").json() == {
        "akun": "lokal", "admin": True, "csrf": None, "mode": "lokal", "khusus": False}
