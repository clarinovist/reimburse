"""Header keamanan di kedua mode, dan frontend yang tidak melanggar CSP."""

import re

import pytest
from bantu import unggah
from bantu_server import masuk, tamu

from app.main import FOLDER_STATIS


def periksa(jawab):
    csp = jawab.headers["content-security-policy"]
    aturan = dict((b.split()[0], b.split()[1:]) for b in csp.split(";") if b.strip())
    assert aturan["default-src"] == ["'self'"]
    assert aturan["img-src"] == ["'self'", "data:", "blob:"]
    assert "unsafe" not in csp
    assert jawab.headers["x-content-type-options"] == "nosniff"
    assert jawab.headers["referrer-policy"] == "no-referrer"
    assert jawab.headers["x-frame-options"] == "DENY"


@pytest.mark.parametrize("jalur", ["/", "/js/app.js", "/api/nota", "/api/sehat",
                                   "/api/tidak-ada", "/api/foto/nota/1"])
def test_header_mode_lokal(klien, jalur):
    unggah(klien)

    jawab = klien.get(jalur)

    periksa(jawab)
    api = jalur.startswith("/api/")
    assert jawab.headers["cache-control"] == ("no-store" if api else "no-cache")


@pytest.mark.parametrize("jalur", ["/", "/api/nota"])
@pytest.mark.parametrize("siapa", [tamu, masuk])
def test_header_mode_server_termasuk_penolakan(server, siapa, jalur):
    periksa(siapa(server).get(jalur))


def test_header_pada_penolakan_lokal_dan_galat_tak_terduga(aplikasi, klien, monkeypatch):
    from app import nota
    from fastapi.testclient import TestClient

    periksa(klien.get("/api/nota", headers={"host": "jahat.example"}))
    monkeypatch.setattr(nota, "daftar", lambda *_: 1 / 0)
    lunak = TestClient(aplikasi, base_url="http://127.0.0.1:8090",
                       raise_server_exceptions=False)
    jawab = lunak.get("/api/nota")

    assert jawab.status_code == 500
    periksa(jawab)
    assert jawab.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("jalur", ["/", "/js/app.js", "/style.css"])
def test_berkas_statis_selalu_ditanyakan_ulang(server, jalur):
    """Tanpa ini browser memakai skrip basi setelah rilis."""
    pertama = tamu(server).get(jalur)
    sidik = {"if-none-match": pertama.headers["etag"]}

    assert pertama.headers["cache-control"] == "no-cache"
    assert tamu(server).get(jalur, headers=sidik).status_code == 304


def test_data_tidak_disimpan_di_cache_dan_berhenti_saat_dicabut(server, shelly):
    klien = masuk(server, "budi")

    assert klien.get("/api/nota").headers["cache-control"] == "no-store"
    shelly.dicabut = {"budi"}
    jawab = klien.get("/api/nota")

    assert (jawab.status_code, jawab.headers["cache-control"]) == (403, "no-store")


# Yang dilarang CSP tanpa 'unsafe-inline': atribut style/on*, elemen style, dan skrip inline.
_INLINE = re.compile(
    r"""<style|<script(?![^>]*\bsrc=)|\sstyle\s*=|\son[a-z]+\s*=\s*["']|\.style\.|"""
    r"""\.cssText|setAttribute\(\s*['"]style|\bstyle:\s|innerHTML|\beval\(|new Function""")


def test_berkas_statis_tanpa_gaya_atau_skrip_inline():
    temuan = [
        f"{b.relative_to(FOLDER_STATIS)}:{n}: {baris.strip()}"
        for b in sorted(FOLDER_STATIS.rglob("*")) if b.suffix in {".html", ".js"}
        for n, baris in enumerate(b.read_text(encoding="utf-8").splitlines(), 1)
        if _INLINE.search(baris)]

    assert temuan == []
