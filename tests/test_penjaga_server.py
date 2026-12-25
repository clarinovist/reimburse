"""Penjaga mode server: tanpa izin Shelly tidak ada yang bisa dibuka atau diubah."""

import asyncio
import re
from urllib.parse import unquote

import httpx
import pytest
from bantu import berkas_foto, buat_gambar, unggah
from bantu_server import AKUN, ASAL, URL_SAYA, masuk, tamu
from fastapi.routing import iter_route_contexts

from app import penjaga_server
from app.main import FOLDER_STATIS

STATIS = ["/", *sorted(f"/{b.relative_to(FOLDER_STATIS).as_posix()}"
                       for b in FOLDER_STATIS.rglob("*")
                       if b.is_file() and not b.name.startswith("."))]
API = ["/api/saya", "/api/nota", "/api/ringkasan", "/api/pembayaran",
       "/api/foto/nota/1", "/api/foto/pengeluaran/1", "/api/foto/surat-jalan/1",
       "/api/foto/pembayaran/1", "/api/sehat/", "/api/tidak-ada"]
SESI_ADMIN = AKUN["admin"]["sesi"]


def cookie(nilai=SESI_ADMIN):
    return {"cookie": f"shelly_reimburse={nilai}"}


def kirim(klien, **kepala):
    berkas = {"foto": ("a.jpg", buat_gambar(), "image/jpeg")}
    return klien.post("/api/nota", files=berkas, headers=kepala)


def tanpa_data(server):
    assert masuk(server).get("/api/nota").json() == []
    assert server.state.simpanan.klien.foto() == []


@pytest.fixture
def satu_foto(server):
    assert unggah(masuk(server)).status_code == 201


@pytest.mark.parametrize("jalur", STATIS)
def test_halaman_dan_berkas_statis_terbuka_tanpa_login(server, shelly, jalur):
    """Layar masuk harus bisa tampil; isinya tidak memuat data apa pun."""
    assert tamu(server).get(jalur).status_code == 200
    assert tamu(server).head(jalur).status_code == 200
    assert shelly.permintaan == []


def test_daftar_terbuka_hanya_berkas_nyata_dan_tanpa_api():
    terbuka = penjaga_server.alamat_statis(FOLDER_STATIS)

    assert terbuka == frozenset(STATIS)
    assert "/index.html" in terbuka and "/js/app.js" in terbuka
    assert not any(jalur.startswith("/api") for jalur in terbuka)


def test_berkas_tersembunyi_tidak_dibuka(tmp_path):
    for nama in ("a.js", ".DS_Store", ".rahasia/b.js"):
        berkas = tmp_path / nama
        berkas.parent.mkdir(exist_ok=True)
        berkas.write_text("x")

    assert penjaga_server.alamat_statis(tmp_path) == {"/", "/a.js"}


@pytest.mark.parametrize("metode", ["post", "put", "patch", "delete", "options"])
@pytest.mark.parametrize("jalur", ["/", "/index.html", "/js/app.js"])
def test_statis_hanya_get_dan_head(server, metode, jalur):
    assert getattr(tamu(server), metode)(jalur).status_code == 401


@pytest.mark.parametrize("jalur", [
    "/tidak-ada", "/js", "/js/", "/js/tidak-ada.js", "/index.html/", "/JS/app.js",
    "/.DS_Store", "/static/index.html"])
def test_alamat_statis_tak_dikenal_wajib_sesi(server, shelly, jalur):
    assert tamu(server).get(jalur).status_code == 401
    assert shelly.permintaan == []


def panggil_get(aplikasi, raw_path, metode="GET"):
    """Panggilan ASGI mentah: klien HTTP merapikan "." dan ".." sebelum mengirim."""
    terkirim = []

    async def terima():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def kirim_balik(pesan):
        terkirim.append(pesan)

    lingkup = {
        "type": "http", "http_version": "1.1", "method": metode, "scheme": "https",
        "path": unquote(raw_path), "raw_path": raw_path.encode(), "query_string": b"",
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8094),
        "headers": []}
    asyncio.run(aplikasi(lingkup, terima, kirim_balik))
    badan = b"".join(p.get("body", b"") for p in terkirim[1:])
    return terkirim[0]["status"], badan


@pytest.mark.parametrize("metode", ["GET", "HEAD"])
@pytest.mark.parametrize("jalur", [
    "//api/nota", "/./api/nota", "/js/../api/nota", "/%2e/api/nota",
    "/js/%2e%2e/api/nota", "/js%2f..%2fapi/nota", "/%2fapi/nota", "/index.html/../api/nota",
    "//index.html", "/js//app.js", "/./index.html", "/js/../index.html",
    "/index.html%00", "/index.html%0a", "/%2e%2e/app/main.py", "/../main.py"])
def test_bentuk_jalur_aneh_tidak_membocorkan_apa_pun(server, shelly, satu_foto, jalur, metode):
    sebelum = len(shelly.permintaan)

    status, badan = panggil_get(server, jalur, metode)

    assert status == 401
    assert re.fullmatch(rb'(\{"pesan":"[^"]*"\})?', badan)
    assert len(shelly.permintaan) == sebelum


def test_setiap_rute_api_wajib_sesi(server):
    """Termasuk rute yang ditambahkan nanti."""
    rute = [(metode, re.sub(r"\{[^}]+\}", "1", c.path))
            for c in iter_route_contexts(server.routes)
            if (c.path or "").startswith("/api/") for metode in c.methods or ()]

    assert len(rute) > 10
    for metode, jalur in rute:
        if (metode, jalur) != ("GET", "/api/sehat"):
            assert tamu(server).request(metode, jalur).status_code == 401, (metode, jalur)


def test_cookie_dashboard_saja_tidak_diterima(server, shelly):
    klien = tamu(server, cookie=f"shelly_session={SESI_ADMIN}", origin=ASAL,
                 **{"x-csrf-token": AKUN["admin"]["csrf"]})

    assert klien.get("/api/nota").status_code == 401
    assert kirim(klien).status_code == 401
    assert shelly.permintaan == []


@pytest.mark.parametrize("jalur", API)
def test_api_dan_foto_tanpa_cookie_401(server, satu_foto, jalur):
    jawab = tamu(server).get(jalur)

    assert jawab.status_code == 401
    assert jawab.headers["content-type"] == "application/json"
    assert jawab.json()["pesan"]


def test_sehat_terbuka_tanpa_login(server, shelly):
    jawab = tamu(server).get("/api/sehat")

    assert (jawab.status_code, jawab.json()) == (200, {"ok": True})
    assert shelly.permintaan == []


@pytest.mark.parametrize("metode", ["head", "post", "put", "delete", "options"])
def test_sehat_hanya_get_yang_terbuka(server, metode):
    assert getattr(tamu(server), metode)("/api/sehat").status_code == 401


def test_host_palsu_tidak_melewati_penjaga(server):
    """Jalur yang diperiksa harus sama dengan yang dipakai perute."""
    jawab = tamu(server, host="jahat.example/api/sehat?").get("/api/nota")

    assert jawab.status_code == 401


@pytest.mark.parametrize("nilai", [
    "", "pendek", "a" * 300, "ada spasi" + "a" * 40, "titik;koma" + "a" * 40,
    "a" * 40 + "/"])
def test_cookie_berbentuk_aneh_ditolak_tanpa_bertanya(server, shelly, nilai):
    jawab = tamu(server, **cookie(nilai)).get("/api/nota")

    assert jawab.status_code == 401
    assert shelly.permintaan == []


def test_hanya_cookie_sesi_yang_diteruskan(server, shelly):
    klien = tamu(server, cookie=(f"lain=rahasia; shelly_session=rahasia-dashboard-123; "
                                 f"shelly_reimburse={SESI_ADMIN}; x=1"),
                 authorization="Bearer rahasia", **{"x-csrf-token": "rahasia"},
                 origin=ASAL, referer="https://rahasia.example")

    assert klien.get("/api/nota").status_code == 200

    (tanya,) = shelly.permintaan
    assert (tanya.method, str(tanya.url)) == ("GET", URL_SAYA)
    assert tanya.headers["cookie"] == f"shelly_reimburse={SESI_ADMIN}"
    assert set(tanya.headers) <= {"host", "cookie"}


def test_tanpa_cache_pencabutan_langsung_berlaku(server, shelly):
    klien = masuk(server, "budi")
    assert klien.get("/api/nota").status_code == 200

    shelly.dicabut = {"budi"}

    assert klien.get("/api/nota").status_code == 403


@pytest.mark.parametrize(("status", "harapan"), [(401, 401), (403, 403)])
def test_jawaban_tolak_shelly_diteruskan(server, shelly, status, harapan):
    shelly.penangan = lambda _: httpx.Response(status, json={"detail": "x"})

    jawab = masuk(server).get("/api/nota")
    assert jawab.status_code == harapan
    # Hanya pencabutan akses yang ditandai, supaya halaman tidak salah mengartikan 403 lain.
    assert jawab.json().get("tanpa_akses", False) is (harapan == 403)
    assert kirim(masuk(server)).status_code == harapan
    assert masuk(server).get("/").status_code == 200


def lempar(galat):
    def penangan(_permintaan):
        raise galat
    return penangan


def balas(status=200, **opsi):
    return lambda _: httpx.Response(status, **opsi)


BENAR = {"username": "admin", "role": "admin", "csrf": "token-csrf"}
RUSAK = {
    "mati": lempar(httpx.ConnectError("tolak")),
    "timeout": lempar(httpx.ReadTimeout("lama")),
    "galat-lain": lempar(RuntimeError("aneh")),
    "404": balas(404),
    "500": balas(500),
    "502": balas(502),
    "302": balas(302, headers={"location": "http://jahat.example"}),
    "201": balas(201, json=BENAR),
    "bukan-json": balas(text="<html>"),
    "daftar": balas(json=[BENAR]),
    "kosong": balas(json={}),
    "tanpa-csrf": balas(json={"username": "admin", "role": "admin"}),
    "csrf-angka": balas(json={**BENAR, "csrf": 5}),
    "csrf-kosong": balas(json={**BENAR, "csrf": ""}),
    "csrf-bukan-ascii": balas(json={**BENAR, "csrf": "é" * 10}),
    "nama-kosong": balas(json={**BENAR, "username": ""}),
    "nama-null": balas(json={**BENAR, "username": None}),
    "peran-tiada": balas(json={"username": "admin", "csrf": "x"}),
    "terlalu-besar": balas(json={**BENAR, "isi": "a" * 100_000}),
}


@pytest.mark.parametrize("penangan", RUSAK.values(), ids=RUSAK.keys())
def test_shelly_bermasalah_berarti_503(server, shelly, penangan, caplog):
    shelly.penangan = penangan

    assert masuk(server).get("/api/nota").status_code == 503
    assert kirim(masuk(server)).status_code == 503
    assert masuk(server).get("/").status_code == 200
    assert SESI_ADMIN not in caplog.text
    shelly.penangan = None
    tanpa_data(server)


def test_shelly_lambat_dipotong(atur_server, monkeypatch):
    """Batas waktu berlaku untuk seluruh panggilan, bukan per operasi jaringan."""
    from app.main import buat_app
    from bantu_server import R2Palsu

    async def lambat(_permintaan):
        await asyncio.sleep(5)
        return httpx.Response(200, json=BENAR)

    monkeypatch.setattr(penjaga_server, "BATAS_WAKTU_SHELLY", 0.05)
    aplikasi = buat_app(atur_server, transport_shelly=httpx.MockTransport(lambat),
                        klien_r2=R2Palsu())

    assert masuk(aplikasi).get("/api/nota").status_code == 503


@pytest.mark.parametrize("csrf", [None, "", "salah", AKUN["budi"]["csrf"],
                                  AKUN["admin"]["csrf"] + "x"])
def test_csrf_salah_atau_kosong_ditolak(server, csrf):
    klien = tamu(server, origin=ASAL, **cookie())

    jawab = kirim(klien, **({} if csrf is None else {"x-csrf-token": csrf}))

    assert jawab.status_code == 403
    assert "tanpa_akses" not in jawab.json()
    tanpa_data(server)


@pytest.mark.parametrize("asal", [
    None, "", "null", "https://jahat.example", "http://suryakita.biz.id",
    "https://suryakita.biz.id.jahat.example", "https://suryakita.biz.id/",
    "http://testserver", "http://127.0.0.1:8090"])
def test_origin_salah_atau_kosong_ditolak(server, asal):
    klien = tamu(server, **cookie(), **{"x-csrf-token": AKUN["admin"]["csrf"]})

    jawab = kirim(klien, **({} if asal is None else {"origin": asal}))

    assert jawab.status_code == 403
    tanpa_data(server)


@pytest.mark.parametrize("metode", ["post", "put", "delete", "patch"])
def test_semua_metode_pengubah_wajib_csrf(server, metode):
    klien = tamu(server, origin=ASAL, **cookie())

    assert getattr(klien, metode)("/api/nota/1").status_code == 403


def test_origin_dan_csrf_benar_diterima(server, r2):
    assert kirim(masuk(server)).status_code == 201
    assert r2.foto() == ["pembelian/0001/nota.jpg"]


def test_host_tidak_dibatasi_di_server(server):
    assert masuk(server).get("/api/nota", headers={"host": "apa.saja"}).status_code == 200


def panggil(aplikasi, kepala):
    """Panggilan ASGI mentah; mencatat apakah body sempat dibaca."""
    dibaca, terkirim = [], []

    async def terima():
        dibaca.append(1)
        return {"type": "http.request", "body": b"x" * 1000, "more_body": False}

    async def kirim_balik(pesan):
        terkirim.append(pesan)

    lingkup = {
        "type": "http", "http_version": "1.1", "method": "POST", "scheme": "https",
        "path": "/api/nota", "raw_path": b"/api/nota", "query_string": b"",
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8094),
        "headers": [(k.encode(), v.encode()) for k, v in {
            "content-type": "multipart/form-data; boundary=x", **kepala}.items()]}
    asyncio.run(aplikasi(lingkup, terima, kirim_balik))
    return terkirim[0]["status"], len(dibaca)


@pytest.mark.parametrize(("kepala", "status"), [
    ({}, 401),
    ({**cookie(), "origin": ASAL, "x-csrf-token": "salah"}, 403),
    ({**cookie(), "x-csrf-token": AKUN["admin"]["csrf"]}, 403),
])
def test_ditolak_sebelum_body_dibaca(server, kepala, status):
    assert panggil(server, kepala) == (status, 0)


def test_mode_lokal_tidak_bertanya_ke_shelly(klien, pengaturan):
    assert unggah(klien).status_code == 201
    assert klien.get("/api/sehat").json() == {"ok": True}
    assert berkas_foto(pengaturan) == ["pembelian/0001/nota.jpg"]
