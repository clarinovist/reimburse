"""Potong nota dari deposit supplier, atau lepaskan potongannya."""

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app import db, jejak, nota, pemasok, pengeluaran
from app.akses import AKUN_LOKAL, pelaku
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import Nomor
from app.unggah import NomorJalur

router = APIRouter()


class IsiPotong(BaseModel):
    """`pemasok_id` wajib dikirim; null = lepaskan potongan."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pemasok_id: Nomor | None


def _tolak_belum_diperiksa(kon: sqlite3.Connection, nota_id: int) -> None:
    r = kon.execute("SELECT diperiksa FROM nota WHERE id = ?", (nota_id,)).fetchone()
    if r is None:
        raise tidak_ditemukan("Nota")
    if not r["diperiksa"]:
        raise GalatAplikasi(409, "Periksa dulu notanya.")


def _tolak_bukti(kon: sqlite3.Connection, nota_id: int) -> None:
    if kon.execute(
            "SELECT 1 FROM pengeluaran WHERE nota_id = ? AND otomatis = 1 "
            "AND pembayaran_id IS NOT NULL", (nota_id,)).fetchone():
        raise GalatAplikasi(
            409, "Pembelian ini sudah direimburse sebagai dianggap lunas. "
                 "Batalkan dulu pasangannya.")
    if kon.execute(
            "SELECT 1 FROM pengeluaran WHERE nota_id = ? AND jenis = 'bayar' "
            "AND diperiksa = 0", (nota_id,)).fetchone():
        raise GalatAplikasi(409, "Periksa dulu bukti bayarnya.")


def _potong(kon: sqlite3.Connection, nota_id: int, pemasok_id: int) -> None:
    """Potongan lama dilepas dulu; penolakan sesudahnya membatalkan pelepasan itu."""
    nama = pemasok.ambil(kon, pemasok_id)["nama"]
    _tolak_bukti(kon, nota_id)
    pemasok.atur_potongan(kon, nota_id, None, 0)
    perlu = pemasok.kebutuhan(kon, nota_id)
    if perlu <= 0:
        raise GalatAplikasi(409, "Pembelian ini sudah lunas.")
    saldo = pemasok.ambil(kon, pemasok_id)["saldo"]
    if saldo <= 0:
        raise GalatAplikasi(409, f"Saldo deposit {nama} kosong.")
    pemasok.atur_potongan(kon, nota_id, pemasok_id, min(perlu, saldo))
    pemasok.pastikan_saldo(kon, pemasok_id)


def atur(berkas_db: Path, nota_id: int, pemasok_id: int | None,
         akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        _tolak_belum_diperiksa(kon, nota_id)
        if pemasok_id is None:
            pemasok.atur_potongan(kon, nota_id, None, 0)
        else:
            _potong(kon, nota_id, pemasok_id)
        pengeluaran.selaraskan_otomatis(kon, nota_id)
        aksi = "batal-potong" if pemasok_id is None else "potong-deposit"
        jejak.catat(kon, akun, aksi, "nota", nota_id, nota_id=nota_id)
        return nota.ambil(kon, nota_id)


@router.put("/api/nota/{nomor}/deposit")
def atur_deposit(permintaan: Request, nomor: NomorJalur, isi: IsiPotong) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return atur(berkas_db, nomor, isi.pemasok_id, pelaku(permintaan))
