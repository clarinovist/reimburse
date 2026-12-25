"""Penjaga mode server: izin ditanyakan ke Shelly untuk setiap permintaan.

Berjalan sebelum body dibaca. Apa pun yang tidak jelas berarti ditolak.
"""

import hmac
import logging
import re
from collections.abc import Awaitable, Callable

import anyio
import httpx
from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.akses import PERAN_ADMIN, PERAN_KHUSUS, Identitas
from app.config import PengaturanServer
from app.galat import jawab_galat

log = logging.getLogger("reimburse")

COOKIE_SHELLY = "shelly_session"
HALAMAN_SHELLY = "/shelly/"
ALAMAT_SEHAT = "/api/sehat"
BATAS_WAKTU_SHELLY = 3.0
_MAKS_JAWABAN = 4096
_MAKS_NAMA = 100
_MAKS_CSRF = 256
_METODE_AMAN = frozenset({"GET", "HEAD", "OPTIONS"})
_POLA_SESI = re.compile(r"[A-Za-z0-9_-]{16,256}")

_PESAN = {
    401: "Belum masuk. Masuk lewat Shelly dulu.",
    403: "Akun ini tidak punya akses ke Reimburse.",
    503: "Akun belum bisa diperiksa ke Shelly. Coba lagi sebentar.",
}
_HALAMAN_TOLAK = (
    '<!doctype html><html lang="id"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<title>Reimburse</title></head><body><h1>Reimburse</h1><p>{pesan}</p>"
    '<p><a href="/shelly/">Kembali ke Shelly</a></p></body></html>'
)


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
    return Identitas(nama, peran == PERAN_ADMIN, csrf, peran == PERAN_KHUSUS)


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


def _jawab_tolak(permintaan: Request, status: int) -> Response:
    """API menjawab JSON; halaman tanpa sesi dialihkan, selain itu diberi pesan."""
    jalur = permintaan.scope["path"]
    if jalur.startswith("/api/") or permintaan.method not in ("GET", "HEAD"):
        return jawab_galat(status, _PESAN[status])
    if status == 401:
        return RedirectResponse(HALAMAN_SHELLY, status_code=303)
    return HTMLResponse(_HALAMAN_TOLAK.format(pesan=_PESAN[status]), status_code=status)


def _tolak_asal_atau_token(permintaan: Request, identitas: Identitas,
                           asal: str) -> Response | None:
    if permintaan.headers.get("origin") != asal:
        return jawab_galat(403, "Permintaan dari situs lain ditolak.")
    token = permintaan.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(token.encode(), identitas.csrf.encode()):
        return jawab_galat(403, "Sesi berubah. Muat ulang halaman lalu coba lagi.")
    return None


def buat_penjaga(server: PengaturanServer, transport: httpx.AsyncBaseTransport
                 ) -> Callable[[Request, Callable], Awaitable[Response]]:
    async def jaga(permintaan: Request, lanjut: Callable) -> Response:
        # `scope["path"]`, bukan `url.path`: yang terakhir bisa dikelabui header Host.
        if permintaan.method == "GET" and permintaan.scope["path"] == ALAMAT_SEHAT:
            return await lanjut(permintaan)
        sesi = permintaan.cookies.get(COOKIE_SHELLY, "")
        if not _POLA_SESI.fullmatch(sesi):
            return _jawab_tolak(permintaan, 401)
        try:
            identitas = await tanya_shelly(server.shelly_me_url, sesi, transport)
        except Ditolak as tolakan:
            return _jawab_tolak(permintaan, tolakan.status)
        if permintaan.method not in _METODE_AMAN:
            tolakan = _tolak_asal_atau_token(permintaan, identitas, server.asal)
            if tolakan:
                return tolakan
        permintaan.state.identitas = identitas
        return await lanjut(permintaan)

    return jaga
