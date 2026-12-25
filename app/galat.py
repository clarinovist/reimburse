"""Galat aplikasi dan pesan ramah untuk pengguna."""

import logging

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger("reimburse")

HEADER_KEAMANAN = {
    # `blob:` untuk gambar kecil saat mengunggah, `data:` untuk ikon halaman.
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class GalatAplikasi(Exception):
    def __init__(self, status: int, pesan: str, **tambahan: object):
        super().__init__(pesan)
        self.status = status
        self.pesan = pesan
        self.tambahan = tambahan


def beri_header(jawab: Response, jalur: str) -> Response:
    """Header keamanan. API tidak boleh disimpan di cache; berkas lain harus ditanyakan
    ulang, supaya penjaga selalu dilewati dan tidak ada skrip basi setelah rilis."""
    jawab.headers.update(HEADER_KEAMANAN)
    jawab.headers["Cache-Control"] = "no-store" if jalur.startswith("/api/") else "no-cache"
    return jawab


def tidak_ditemukan(apa: str) -> GalatAplikasi:
    return GalatAplikasi(404, f"{apa} tidak ditemukan.")


def jawab_galat(status: int, pesan: str, **tambahan: object) -> JSONResponse:
    return JSONResponse({"pesan": pesan, **tambahan}, status_code=status)


def _nama_isian(lokasi: tuple) -> str:
    bagian = [b for b in lokasi if b not in ("body", "path", "query")]
    if bagian[:1] == ["rincian"] and len(bagian) > 1:
        return f"rincian baris {bagian[1] + 1} {' '.join(map(str, bagian[2:]))}".strip()
    return " ".join(map(str, bagian)) or "permintaan"


def _galat_aplikasi(_permintaan: Request, galat: GalatAplikasi) -> JSONResponse:
    return jawab_galat(galat.status, galat.pesan, **galat.tambahan)


def _galat_isian(_permintaan: Request, galat: RequestValidationError) -> JSONResponse:
    nama = _nama_isian(tuple(galat.errors()[0]["loc"]))
    return jawab_galat(422, f"Isian tidak valid: {nama}. Periksa lagi.")


def _galat_http(_permintaan: Request, galat: HTTPException) -> JSONResponse:
    pesan = "Halaman tidak ditemukan." if galat.status_code == 404 else \
        "Permintaan tidak bisa diproses."
    return jawab_galat(galat.status_code, pesan)


def _galat_tak_terduga(permintaan: Request, galat: Exception) -> JSONResponse:
    log.error("Galat pada %s %s", permintaan.method, permintaan.url.path,
              exc_info=galat)
    jawab = jawab_galat(500, "Terjadi kesalahan di server. Coba lagi.")
    return beri_header(jawab, permintaan.scope["path"])


def pasang_penangan(app: FastAPI) -> None:
    app.add_exception_handler(GalatAplikasi, _galat_aplikasi)
    app.add_exception_handler(RequestValidationError, _galat_isian)
    app.add_exception_handler(HTTPException, _galat_http)
    app.add_exception_handler(Exception, _galat_tak_terduga)
