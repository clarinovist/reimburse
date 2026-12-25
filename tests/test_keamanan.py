import pytest
from bantu import buat_gambar


def kirim(klien, **kepala):
    berkas = {"foto": ("a.jpg", buat_gambar(), "image/jpeg")}
    return klien.post("/api/nota", files=berkas, headers=kepala)


@pytest.mark.parametrize(
    "host",
    ["jahat.example", "127.0.0.1.jahat.example", "localhost.jahat.example",
     "jahat.example@localhost", "192.168.1.5:8090", ""],
)
def test_host_asing_ditolak(klien, host):
    jawab = klien.get("/api/ringkasan", headers={"host": host})

    assert jawab.status_code == 403
    assert jawab.json()["pesan"]


@pytest.mark.parametrize("host", ["localhost:8090", "127.0.0.1:8090", "localhost"])
def test_host_lokal_diterima(klien, host):
    assert klien.get("/api/ringkasan", headers={"host": host}).status_code == 200


@pytest.mark.parametrize(
    "asal",
    ["https://jahat.example", "null", "http://localhost:3000",
     "http://127.0.0.1:8090.jahat.example", "https://127.0.0.1:8090"],
)
def test_origin_asing_tidak_bisa_mengubah_data(klien, asal):
    jawab = kirim(klien, origin=asal)

    assert jawab.status_code == 403
    assert klien.get("/api/nota").json() == []


def test_origin_sendiri_diterima(klien):
    assert kirim(klien, origin="http://127.0.0.1:8090").status_code == 201


@pytest.mark.parametrize("metode", ["put", "delete", "post"])
def test_semua_metode_pengubah_diperiksa(klien, metode):
    alamat = "/api/pembayaran/1/batal" if metode == "post" else "/api/nota/1"

    jawab = getattr(klien, metode)(alamat, headers={"origin": "https://jahat.example"})

    assert jawab.status_code == 403
