"""Kepala aplikasi dan pemasangan di layar utama HP."""

import io
import json

import pytest
from bantu_server import tamu
from PIL import Image

from app.main import FOLDER_STATIS

UKURAN_IKON = {"ikon-180.png": 180, "ikon-192.png": 192, "ikon-512.png": 512,
               "ikon-maskable-512.png": 512}


def baca(nama):
    return (FOLDER_STATIS / nama).read_text(encoding="utf-8")


def test_manifest_relatif_dan_berikon():
    manifest = json.loads(baca("manifest.webmanifest"))

    assert (manifest["name"], manifest["short_name"]) == ("Reimburse — Shelly", "Reimburse")
    assert (manifest["start_url"], manifest["scope"]) == ("./", "./")
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] == "#102e30"
    assert {(i["src"], i["sizes"], i["purpose"]) for i in manifest["icons"]} == {
        ("ikon-192.png", "192x192", "any"), ("ikon-512.png", "512x512", "any"),
        ("ikon-maskable-512.png", "512x512", "maskable")}


@pytest.mark.parametrize(("nama", "sisi"), UKURAN_IKON.items())
def test_ikon_ada_dengan_ukurannya(nama, sisi):
    with Image.open(FOLDER_STATIS / nama) as ikon:
        assert (ikon.format, ikon.size) == ("PNG", (sisi, sisi))


def test_halaman_memuat_kepala_aplikasi_dan_meta_hp():
    halaman = baca("index.html")

    for potongan in ('rel="manifest" href="manifest.webmanifest"', "viewport-fit=cover",
                     'name="theme-color" content="#102e30"', 'name="apple-mobile-web-app-capable"',
                     'name="apple-mobile-web-app-title" content="Reimburse"',
                     'rel="apple-touch-icon" href="ikon-180.png"', "Reimburse <small>SHELLY</small>",
                     'id="keluar"'):
        assert potongan in halaman, potongan


def test_manifest_dan_semua_ikonnya_bisa_diambil_tanpa_login(server, shelly):
    jawab = tamu(server).get("/manifest.webmanifest")

    assert jawab.status_code == 200
    assert jawab.headers["content-type"].startswith("application/manifest+json")
    manifest = jawab.json()
    assert "id" not in manifest
    for ikon in manifest["icons"]:
        gambar = tamu(server).get(f"/{ikon['src']}")
        assert (gambar.status_code, gambar.headers["content-type"]) == (200, ikon["type"])
        lebar, tinggi = Image.open(io.BytesIO(gambar.content)).size
        assert f"{lebar}x{tinggi}" == ikon["sizes"]
    assert shelly.permintaan == []


def test_tanpa_service_worker():
    assert not [b.name for b in FOLDER_STATIS.rglob("*.js")
                if "serviceWorker" in b.read_text(encoding="utf-8")]
