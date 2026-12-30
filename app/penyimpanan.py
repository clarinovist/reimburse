"""Foto di folder lokal (atau R2, lihat r2.py): susunan nama, simpan, ambil, dan hapus.

Kedua pelaksana punya `simpan(nama, isi)`, `ambil(nama)`, dan `hapus(nama)`. `nama` adalah
path relatif yang dicatat di database, mis. `pembelian/0003/nota.jpg`.
"""

import logging
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from sqlite3 import Connection
from typing import Protocol

from app import db
from app.config import Pengaturan

log = logging.getLogger("reimburse")

# Nama berkas tetap per tempat, jadi menulis dan menghapus tidak boleh berselang-seling.
KUNCI = threading.Lock()


def jalur_pembelian(nomor: int, nama: str = "nota") -> str:
    """Path relatif terhadap data/foto. `nama` selalu dibuat server."""
    return f"pembelian/{nomor:04d}/{nama}.jpg"


def jalur_reimburse(nomor: int) -> str:
    return f"reimburse/{nomor:04d}/bukti.jpg"


def jalur_ongkir(nomor: int) -> str:
    """Ongkir tanpa nota; nomornya nomor pengeluaran."""
    return f"ongkir/{nomor:04d}/bukti.jpg"


def jalur_jasa(nomor: int) -> str:
    """Jasa; nomornya nomor pengeluaran."""
    return f"jasa/{nomor:04d}/bukti.jpg"


def jalur_deposit(nomor: int) -> str:
    return f"deposit/{nomor:04d}/bukti.jpg"


def jalur_aman(folder: Path, relatif: str) -> Path | None:
    """Path mutlak hanya bila benar-benar berada di dalam `folder`."""
    try:
        akar = folder.resolve()
        jalur = (akar / relatif).resolve()
    except (OSError, ValueError, RuntimeError):
        return None
    return jalur if jalur != akar and jalur.is_relative_to(akar) else None


def tulis(folder: Path, relatif: str, isi: bytes) -> None:
    """Tulis ke berkas sementara lalu ganti nama, supaya tidak ada berkas setengah jadi."""
    tujuan = folder / relatif
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    sementara = tujuan.with_name(f"{tujuan.name}.sementara")
    try:
        sementara.write_bytes(isi)
        sementara.replace(tujuan)
    finally:
        sementara.unlink(missing_ok=True)


def hapus(folder: Path, relatif: str) -> None:
    """Hapus satu berkas, lalu foldernya bila sudah kosong."""
    jalur = jalur_aman(folder, relatif)
    if jalur is None:
        log.error("Path foto di luar folder data diabaikan.")
        return
    try:
        jalur.unlink(missing_ok=True)
        induk = jalur.parent
        if induk != folder.resolve() and induk.is_dir() and not any(induk.iterdir()):
            induk.rmdir()
    except OSError as galat:
        log.error("Foto %s tidak bisa dihapus: %s", relatif, galat)


class GalatPenyimpanan(Exception):
    """Penyimpanan tidak menjawab atau menolak. Tanpa rahasia di pesannya."""


class PenyimpananFoto(Protocol):
    def simpan(self, nama: str, isi: bytes) -> None: ...

    def ambil(self, nama: str) -> bytes | None: ...

    def hapus(self, nama: str) -> None: ...


class PenyimpananFolder:
    def __init__(self, folder: Path):
        self.folder = folder

    def simpan(self, nama: str, isi: bytes) -> None:
        tulis(self.folder, nama, isi)

    def ambil(self, nama: str) -> bytes | None:
        jalur = jalur_aman(self.folder, nama)
        return jalur.read_bytes() if jalur is not None and jalur.is_file() else None

    def hapus(self, nama: str) -> None:
        hapus(self.folder, nama)


def hapus_dengan_berkas(pengaturan: Pengaturan, simpanan: PenyimpananFoto,
                        buang: Callable[[Connection], Sequence[str]]) -> None:
    """`buang` menghapus baris dan mengembalikan path fotonya; berkas dihapus setelah commit."""
    with KUNCI:
        with db.transaksi(pengaturan.berkas_db) as kon:
            daftar = buang(kon)
        for relatif in daftar:
            simpanan.hapus(relatif)
