"""Penjaga mode server: izin ditanyakan ke Shelly untuk setiap permintaan data.

Berjalan sebelum body dibaca. Yang terbuka tanpa masuk hanya berkas statis (supaya layar
masuk bisa tampil) dan /api/sehat. Apa pun yang tidak jelas berarti ditolak.
"""

import hmac
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

import anyio
import httpx
from fastapi import Request
from fastapi.responses import Response

from app.akses import PERAN_ADMIN, Identitas
from app.config import PengaturanServer
from app.galat import jawab_galat

log = logging.getLogger("reimburse")

# Cookie pintu Reimburse sendiri; cookie dashboard Shelly tidak diterima.
COOKIE_SHELLY = "shelly_reimburse"
ALAMAT_SEHAT = "/api/sehat"
BATAS_WAKTU_SHELLY = 3.0
_MAKS_JAWABAN = 4096
_MAKS_NAMA = 100
_MAKS_CSRF = 256
_METODE_AMAN = frozenset({"GET", "HEAD", "OPTIONS"})
_POLA_SESI = re.compile(r"[A-Za-z0-9_-]{16,256}")

_PESAN = {
    401: "Belum masuk. Masuk dulu.",
    403: "Akun ini tidak punya akses ke Reimburse.",
    503: "Akun belum bisa diperiksa ke Shelly. Coba lagi sebentar.",
}


class Ditolak(Exception):
    def __init__(self, status: int):
        super().__init__(status)
        self.status = status


def _urai(jawab: httpx.Response) -> Identitas:
    if jawab.status_code in (401, 403):
        raise Ditolak(jawab.status_code)
    if jawab.status_code != 200 or len(jawab.content) > _MAKS_JAWABAN:
        raise ValueError(f"HTTP {jawab.status_code}")
    isi = jawab.json()
    nama, peran, csrf = isi["username"], isi["role"], isi["csrf"]
    if not all(isinstance(x, str) and x for x in (nama, peran, csrf)):
        raise ValueError("isian kosong atau bukan teks")
    if len(nama) > _MAKS_NAMA or len(csrf) > _MAKS_CSRF or not csrf.isascii():
        raise ValueError("isian tidak wajar")
    return Identitas(nama, peran == PERAN_ADMIN, csrf)


async def tanya_shelly(url: str, sesi: str,
                       transport: httpx.AsyncBaseTransport) -> Identitas:
    """Hanya cookie sesi yang dikirim. Tanpa cache, redirect, atau proxy."""
    permintaan = httpx.Request(
        "GET", url, headers={"Cookie": f"{COOKIE_SHELLY}={sesi}"},
        extensions={"timeout": httpx.Timeout(BATAS_WAKTU_SHELLY).as_dict()})
    try:
        with anyio.fail_after(BATAS_WAKTU_SHELLY):
            jawab = await transport.handle_async_request(permintaan)
            try:
                await jawab.aread()
            finally:
                await jawab.aclose()
        return _urai(jawab)
    except Ditolak:
        raise
    except Exception as galat:  # gagal-tertutup: apa pun galatnya, akses ditolak
        # Hanya nama galatnya; pesannya bisa memuat cookie atau token.
        log.error("Shelly tidak bisa dipakai: %s", type(galat).__name__)
        raise Ditolak(503) from None


def alamat_statis(folder: Path) -> frozenset[str]:
    """Alamat yang boleh dibuka tanpa masuk: "/" dan berkas yang benar-benar ada."""
    berkas = (b.relative_to(folder) for b in folder.rglob("*") if b.is_file())
    return frozenset({"/"} | {
        f"/{b.as_posix()}" for b in berkas
        if not any(bagian.startswith(".") for bagian in b.parts)})


def _terbuka(permintaan: Request, statis: frozenset[str]) -> bool:
    # `scope["path"]`, bukan `url.path`: yang terakhir bisa dikelabui header Host.
    jalur = permintaan.scope["path"]
    if permintaan.method == "GET" and jalur == ALAMAT_SEHAT:
        return True
    return permintaan.method in ("GET", "HEAD") and jalur in statis


def _jawab_tolak(status: int) -> Response:
    # 403 dari Shelly berarti aksesnya dicabut; ditandai supaya beda dari 403 lain.
    tanda = {"tanpa_akses": True} if status == 403 else {}
    return jawab_galat(status, _PESAN[status], **tanda)


def _tolak_asal_atau_token(permintaan: Request, identitas: Identitas,
                           asal: str) -> Response | None:
    if permintaan.headers.get("origin") != asal:
        return jawab_galat(403, "Permintaan dari situs lain ditolak.")
    token = permintaan.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(token.encode(), identitas.csrf.encode()):
        return jawab_galat(403, "Sesi berubah. Muat ulang halaman lalu coba lagi.")
    return None


def buat_penjaga(server: PengaturanServer, transport: httpx.AsyncBaseTransport,
                 statis: frozenset[str]
                 ) -> Callable[[Request, Callable], Awaitable[Response]]:
    async def jaga(permintaan: Request, lanjut: Callable) -> Response:
        if _terbuka(permintaan, statis):
            return await lanjut(permintaan)
        sesi = permintaan.cookies.get(COOKIE_SHELLY, "")
        if not _POLA_SESI.fullmatch(sesi):
            return _jawab_tolak(401)
        try:
            identitas = await tanya_shelly(server.shelly_me_url, sesi, transport)
        except Ditolak as tolakan:
            return _jawab_tolak(tolakan.status)
        if permintaan.method not in _METODE_AMAN:
            tolakan = _tolak_asal_atau_token(permintaan, identitas, server.asal)
            if tolakan:
                return tolakan
        permintaan.state.identitas = identitas
        return await lanjut(permintaan)

    return jaga
