"""Mode lokal/server: kurang satu saja konfigurasi server, aplikasi menolak hidup."""

import pytest

from app.config import GalatKonfigurasi, muat_pengaturan

LENGKAP = {
    "REIMBURSE_MODE": "server",
    "REIMBURSE_ASAL": "https://suryakita.biz.id",
    "SHELLY_ME_URL": "http://127.0.0.1:8092/shelly/api/reimburse/me",
    "R2_ENDPOINT": "https://akun.r2.cloudflarestorage.com",
    "R2_BUCKET": "reimburse",
    "R2_ACCESS_KEY_ID": "id-sangat-rahasia",
    "R2_SECRET_ACCESS_KEY": "sandi-sangat-rahasia",
    "OPENROUTER_API_KEY": "kunci-sangat-rahasia",
}
WAJIB = [n for n in LENGKAP if n != "REIMBURSE_MODE"]
RAHASIA = ["id-sangat-rahasia", "sandi-sangat-rahasia", "kunci-sangat-rahasia"]


@pytest.mark.parametrize("env", [{}, {"REIMBURSE_MODE": "lokal"}])
def test_bawaan_mode_lokal(env):
    assert muat_pengaturan(env).server is None


def test_server_lengkap():
    server = muat_pengaturan(LENGKAP).server

    assert server.asal == "https://suryakita.biz.id"
    assert server.r2_bucket == "reimburse"
    assert server.r2_secret_access_key == "sandi-sangat-rahasia"


@pytest.mark.parametrize("nama", WAJIB)
@pytest.mark.parametrize("nilai", [None, "", "   "], ids=["tiada", "kosong", "spasi"])
def test_kurang_satu_menolak_hidup(nama, nilai):
    env = {k: v for k, v in LENGKAP.items() if k != nama}
    if nilai is not None:
        env[nama] = nilai

    with pytest.raises(GalatKonfigurasi) as galat:
        muat_pengaturan(env)

    assert nama in str(galat.value)
    assert not any(r in str(galat.value) for r in RAHASIA)


@pytest.mark.parametrize("mode", ["", "Server", "SERVER", "produksi", "server "])
def test_mode_tidak_dikenal_ditolak(mode):
    with pytest.raises(GalatKonfigurasi):
        muat_pengaturan({**LENGKAP, "REIMBURSE_MODE": mode})


@pytest.mark.parametrize(("nama", "nilai"), [
    ("REIMBURSE_ASAL", "suryakita.biz.id"),
    ("REIMBURSE_ASAL", "https://suryakita.biz.id/"),
    ("REIMBURSE_ASAL", "https://suryakita.biz.id/shelly"),
    ("REIMBURSE_ASAL", "http://suryakita.biz.id"),
    ("REIMBURSE_ASAL", "*"),
    ("SHELLY_ME_URL", "127.0.0.1:8092/me"),
    ("SHELLY_ME_URL", "http://jahat.example/me"),
    ("R2_ENDPOINT", "http://akun.r2.cloudflarestorage.com"),
    ("R2_ENDPOINT", "akun"),
])
def test_bentuk_alamat_salah_ditolak(nama, nilai):
    with pytest.raises(GalatKonfigurasi) as galat:
        muat_pengaturan({**LENGKAP, nama: nilai})

    assert nama in str(galat.value)


@pytest.mark.parametrize("asal", ["http://127.0.0.1:8094", "http://localhost:9000"])
def test_asal_loopback_boleh_http(asal):
    assert muat_pengaturan({**LENGKAP, "REIMBURSE_ASAL": asal}).server.asal == asal


def test_rahasia_tidak_muncul_di_repr():
    teks = repr(muat_pengaturan(LENGKAP))

    assert not any(r in teks for r in RAHASIA)
