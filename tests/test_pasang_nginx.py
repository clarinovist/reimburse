"""deploy/pasang-nginx.py: cadangkan, uji, dan pulihkan bila gagal. Tanpa nginx sungguhan."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

SKRIP = Path(__file__).resolve().parent.parent / "deploy" / "pasang-nginx.py"
ASLI = """server {
    location ^~ /shelly/ {
        client_max_body_size 16k;
    }

    location /_next/static/ {
    }
}
"""


@pytest.fixture(scope="module")
def modul():
    spek = importlib.util.spec_from_file_location("pasang_nginx", SKRIP)
    hasil = importlib.util.module_from_spec(spek)
    spek.loader.exec_module(hasil)
    return hasil


@pytest.fixture
def config(tmp_path):
    berkas = tmp_path / "situs.conf"
    berkas.write_text(ASLI)
    return berkas


class Perintah:
    def __init__(self, gagal=()):
        self.gagal, self.dipanggil = gagal, []

    def __call__(self, argumen, **_opsi):
        self.dipanggil = [*self.dipanggil, " ".join(argumen)]
        kode = 1 if " ".join(argumen) in self.gagal else 0
        return subprocess.CompletedProcess(argumen, kode, "", "pesan")


def test_menambah_blok_dan_memuat_ulang(modul, config):
    jalan = Perintah()

    cadangan = modul.pasang(config, jalan)

    teks = config.read_text()
    assert "# BEGIN SURYAKITA REIMBURSE" in teks and "# END SURYAKITA REIMBURSE" in teks
    for baris in ("location = /shelly/reimburse {", "location ^~ /shelly/reimburse/ {",
                  "client_max_body_size 16m;", "proxy_pass http://127.0.0.1:8094/;",
                  "proxy_read_timeout 120s;", "client_max_body_size 16k;"):
        assert baris in teks
    assert cadangan.read_text() == ASLI
    assert jalan.dipanggil == ["nginx -t", "systemctl reload nginx"]


@pytest.mark.parametrize("gagal", ["nginx -t", "systemctl reload nginx"])
def test_gagal_memulihkan_aslinya(modul, config, gagal):
    with pytest.raises(SystemExit):
        modul.pasang(config, Perintah((gagal,)))

    assert config.read_text() == ASLI


@pytest.mark.parametrize("isi", [
    "server {\n}\n", ASLI + ASLI, "    # BEGIN SURYAKITA REIMBURSE\n" + ASLI])
def test_bentuk_tak_dikenal_atau_sudah_terpasang_tidak_diubah(modul, config, isi):
    config.write_text(isi)
    jalan = Perintah()

    with pytest.raises(SystemExit):
        modul.pasang(config, jalan)

    assert config.read_text() == isi and jalan.dipanggil == []
