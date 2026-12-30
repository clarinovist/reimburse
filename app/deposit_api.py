"""API uang deposit: unggah bukti, simpan hasil periksa, hapus, dan foto.

'masuk' = kakak mentransfer ke pengguna; 'keluar' = pengguna meneruskannya ke supplier.
"""

import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app import db, jejak, pemasok, penyimpanan
from app.akses import AKUN_LOKAL, pelaku
from app.baca import DraftBayar, DraftBukti, baca_bayar, baca_bukti
from app.galat import tidak_ditemukan
from app.nilai import MAKS_RUPIAH, tanggal_sah
from app.unggah import (NomorJalur, Sisipkan, baca_draf, kirim_foto, terima_foto,
                        tolak_duplikat)
from app.waktu import sekarang

router = APIRouter()

Arah = Literal["masuk", "keluar"]
_PEMBACA = {"masuk": baca_bukti, "keluar": baca_bayar}


class IsiDeposit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    nominal: StrictInt = Field(gt=0, le=MAKS_RUPIAH)
    tanggal: str

    @field_validator("tanggal")
    @classmethod
    def _tanggal(cls, nilai: str) -> str:
        if tanggal_sah(nilai) is None:
            raise ValueError("tanggal tidak valid")
        return nilai


def ambil(kon: sqlite3.Connection, nomor: int) -> dict:
    hasil = pemasok.muat_uang(kon, "id = ?", (nomor,))
    if not hasil:
        raise tidak_ditemukan("Uang deposit")
    return hasil[0]


def sisipkan_deposit(pemasok_id: int, arah: Arah, akun: str = AKUN_LOKAL) -> Sisipkan:
    def sisipkan(kon: sqlite3.Connection, sidik: str) -> tuple[int, str]:
        pemasok.ambil(kon, pemasok_id)
        tolak_duplikat(kon, sidik)
        baru = kon.execute(
            "INSERT INTO uang_deposit (pemasok_id, arah, foto, sha256, dibuat) "
            "VALUES (?, ?, '', ?, ?)",
            (pemasok_id, arah, sidik, sekarang())).lastrowid
        relatif = penyimpanan.jalur_deposit(baru)
        kon.execute("UPDATE uang_deposit SET foto = ? WHERE id = ?", (relatif, baru))
        jejak.catat(kon, akun, "unggah", "deposit", baru)
        return baru, relatif

    return sisipkan


def isi_draf(berkas_db: Path, nomor: int, draf: DraftBukti | DraftBayar) -> None:
    """Isian AI hanya masuk selama belum diperiksa pengguna."""
    with db.transaksi(berkas_db) as kon:
        kon.execute(
            "UPDATE uang_deposit SET nominal = ?, tanggal = ? "
            "WHERE id = ? AND diperiksa = 0",
            (draf.nominal, draf.tanggal, nomor))


def simpan(berkas_db: Path, nomor: int, isi: IsiDeposit,
           akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        lama = ambil(kon, nomor)
        kon.execute(
            "UPDATE uang_deposit SET nominal = ?, tanggal = ?, diperiksa = 1 "
            "WHERE id = ?", (isi.nominal, isi.tanggal, nomor))
        jejak.catat(kon, akun, "ubah", "deposit", nomor)
        pemasok.pastikan_saldo(kon, lama["pemasok_id"])
        return ambil(kon, nomor)


@router.post("/api/pemasok/{nomor}/deposit", status_code=201)
def unggah_deposit(permintaan: Request, nomor: NomorJalur, arah: Arah,
                   foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    baru, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto,
        sisipkan_deposit(nomor, arah, pelaku(permintaan)))
    draf, pesan = baca_draf(_PEMBACA[arah], jpeg, keadaan.pengaturan, keadaan.transport)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, baru, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**ambil(kon, baru), "pesan": pesan}


@router.get("/api/deposit/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return ambil(kon, nomor)


@router.put("/api/deposit/{nomor}")
def simpan_deposit(permintaan: Request, nomor: NomorJalur, isi: IsiDeposit) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return simpan(berkas_db, nomor, isi, pelaku(permintaan))


@router.delete("/api/deposit/{nomor}")
def hapus_deposit(permintaan: Request, nomor: NomorJalur) -> dict:
    keadaan, akun = permintaan.app.state, pelaku(permintaan)

    def buang(kon: sqlite3.Connection) -> list[str]:
        lama = ambil(kon, nomor)
        r = kon.execute(
            "SELECT foto FROM uang_deposit WHERE id = ?", (nomor,)).fetchone()
        kon.execute("DELETE FROM uang_deposit WHERE id = ?", (nomor,))
        jejak.catat(kon, akun, "hapus", "deposit", nomor)
        pemasok.pastikan_saldo(kon, lama["pemasok_id"])
        return [r["foto"]]

    penyimpanan.hapus_dengan_berkas(keadaan.pengaturan, keadaan.simpanan, buang)
    return {"id": nomor}


@router.get("/api/foto/deposit/{nomor}")
def ambil_foto(permintaan: Request, nomor: NomorJalur) -> Response:
    pengaturan = permintaan.app.state.pengaturan
    with db.buka(pengaturan.berkas_db) as kon:
        ada = kon.execute(
            "SELECT foto FROM uang_deposit WHERE id = ?", (nomor,)).fetchone()
    return kirim_foto(permintaan.app.state.simpanan, ada["foto"] if ada else None)
