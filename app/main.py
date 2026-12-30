"""Perakitan aplikasi. Jalankan: python -m app.main"""

import logging
import mimetypes
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from app import (akses, cadangan, deposit_api, jasa, migrasi, nota, ongkir, pemasok,
                 pembayaran, pengeluaran_api, potong, r2, surat_jalan, unggah)
from app.config import ALAMAT_IKAT, PORT, Pengaturan, muat_pengaturan
from app.galat import pasang_penangan
from app.keamanan import jaga_lokal, pasang_header
from app.penjaga_server import alamat_statis, buat_penjaga
from app.penyimpanan import PenyimpananFolder

FOLDER_STATIS = Path(__file__).resolve().parent / "static"
# Python di image belum tentu mengenal akhiran ini.
mimetypes.add_type("application/manifest+json", ".webmanifest")


@asynccontextmanager
async def _siklus_server(app: FastAPI) -> AsyncIterator[None]:
    pengaturan, simpanan = app.state.pengaturan, app.state.simpanan
    hentikan = cadangan.mulai(simpanan.klien, simpanan.bucket, pengaturan.berkas_db)
    try:
        yield
    finally:
        hentikan()


def _pasang_mode(app: FastAPI, pengaturan: Pengaturan,
                 transport_shelly: httpx.AsyncBaseTransport | None,
                 klien_r2: Any) -> None:
    """Penjaga akses dan penyimpanan foto menurut mode."""
    server = pengaturan.server
    if server is None:
        app.state.simpanan = PenyimpananFolder(pengaturan.folder_foto)
        app.middleware("http")(jaga_lokal)
        return
    app.state.simpanan = r2.PenyimpananR2(klien_r2 or r2.buat_klien(server),
                                          server.r2_bucket)
    # Tanpa sambungan yang disimpan: Shelly di loopback, dan tidak ada yang basi.
    transport = transport_shelly or httpx.AsyncHTTPTransport(
        limits=httpx.Limits(max_keepalive_connections=0), trust_env=False)
    app.middleware("http")(
        buat_penjaga(server, transport, alamat_statis(FOLDER_STATIS)))
    app.router.lifespan_context = _siklus_server


def buat_app(pengaturan: Pengaturan | None = None,
             transport: httpx.BaseTransport | None = None, *,
             transport_shelly: httpx.AsyncBaseTransport | None = None,
             klien_r2: Any = None) -> FastAPI:
    """`transport`, `transport_shelly`, dan `klien_r2` hanya untuk test."""
    pengaturan = pengaturan or muat_pengaturan()
    migrasi.siapkan(pengaturan)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None,
                  dependencies=[Depends(akses.jaga_hak)])
    app.state.pengaturan = pengaturan
    app.state.transport = transport
    pasang_penangan(app)
    _pasang_mode(app, pengaturan, transport_shelly, klien_r2)
    # Ditambahkan terakhir supaya paling luar: penolakan pun mendapat header.
    app.middleware("http")(pasang_header)
    # `unggah` terakhir: rute fotonya paling umum.
    for modul in (akses, nota, pengeluaran_api, ongkir, jasa, surat_jalan, pembayaran,
                  pemasok, potong, deposit_api, unggah):
        app.include_router(modul.router)
    app.mount("/", StaticFiles(directory=FOLDER_STATIS, html=True), name="statis")
    return app


def utama() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    pengaturan = muat_pengaturan()
    di_server = pengaturan.server is not None
    uvicorn.run(buat_app(pengaturan), host=ALAMAT_IKAT,
                port=int(os.environ.get("REIMBURSE_PORT") or PORT),
                access_log=not di_server, ws="none")


if __name__ == "__main__":
    utama()
