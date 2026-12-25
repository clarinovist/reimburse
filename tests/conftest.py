from datetime import date

import httpx
import pytest
from bantu import AiPalsu
from bantu_server import R2Palsu, ShellyPalsu, pengaturan_server
from botocore.httpsession import URLLib3Session
from fastapi.testclient import TestClient

from app import peringatan
from app.config import Pengaturan
from app.main import buat_app

ALAMAT = "http://127.0.0.1:8090"
HARI_UJI = date(2026, 12, 25)


@pytest.fixture(autouse=True)
def tanggal_tetap(monkeypatch):
    """Peringatan tanggal nota tidak boleh bergantung pada kapan test dijalankan."""
    monkeypatch.setattr(peringatan, "hari_ini", lambda: HARI_UJI)


@pytest.fixture(autouse=True)
def tanpa_jaringan(monkeypatch):
    """Jaring pengaman: test tidak boleh pernah menyentuh jaringan."""

    def tolak(*_args, **_kwargs):
        raise AssertionError("test mencoba memakai jaringan")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", tolak)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", tolak)
    monkeypatch.setattr(URLLib3Session, "send", tolak)


@pytest.fixture
def pengaturan(tmp_path):
    return Pengaturan(
        folder_data=tmp_path / "data",
        berkas_kunci=tmp_path / "kunci",
        kunci_env="kunci-uji",
    )


@pytest.fixture
def ai():
    return AiPalsu()


@pytest.fixture
def aplikasi(pengaturan, ai):
    return buat_app(pengaturan, httpx.MockTransport(ai))


@pytest.fixture
def klien(aplikasi):
    with TestClient(aplikasi, base_url=ALAMAT) as klien:
        yield klien


@pytest.fixture
def shelly():
    return ShellyPalsu()


@pytest.fixture
def r2():
    return R2Palsu()


@pytest.fixture
def atur_server(tmp_path):
    return pengaturan_server(tmp_path)


@pytest.fixture
def server(atur_server, ai, shelly, r2):
    """Aplikasi mode server dengan AI, Shelly, dan R2 palsu."""
    return buat_app(atur_server, httpx.MockTransport(ai),
                    transport_shelly=httpx.MockTransport(shelly), klien_r2=r2)
