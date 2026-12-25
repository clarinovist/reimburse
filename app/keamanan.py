"""Penjaga akses lokal (Host harus localhost, Origin pengubah data harus sendiri)
dan header keamanan untuk kedua mode."""

import re

from fastapi import Request, Response

from app.akses import LOKAL
from app.galat import beri_header, jawab_galat

_POLA_HOST = re.compile(r"(localhost|127\.0\.0\.1)(:[0-9]{1,5})?")
_METODE_AMAN = frozenset({"GET", "HEAD", "OPTIONS"})


def host_lokal(host: str) -> bool:
    return _POLA_HOST.fullmatch(host.lower()) is not None


def asal_sah(asal: str | None, host: str) -> bool:
    """Tanpa Origin (bukan browser) boleh; dengan Origin harus halaman ini sendiri."""
    return asal is None or asal == f"http://{host}"


async def jaga_lokal(permintaan: Request, lanjut):
    host = permintaan.headers.get("host", "")
    if not host_lokal(host):
        return jawab_galat(403, "Aplikasi ini hanya bisa dibuka dari komputer ini.")
    if permintaan.method not in _METODE_AMAN and not asal_sah(
            permintaan.headers.get("origin"), host):
        return jawab_galat(403, "Permintaan dari situs lain ditolak.")
    permintaan.state.identitas = LOKAL
    return await lanjut(permintaan)


async def pasang_header(permintaan: Request, lanjut):
    return beri_header(await lanjut(permintaan), permintaan.scope["path"])
