"""Supplier: data, saldo deposit, potongan nota, dan API-nya."""

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import (BaseModel, ConfigDict, Field, StrictInt, ValidationInfo,
                      field_validator)

from app import db, jejak
from app.akses import AKUN_LOKAL, pelaku
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import MAKS_RUPIAH, tanggal_sah
from app.uang import PEMASOK_BERUANG
from app.unggah import NomorJalur
from app.waktu import sekarang

router = APIRouter()

MAKS_NAMA_PEMASOK = 200
_PILIH = f"SELECT * FROM {PEMASOK_BERUANG}"
_KOLOM_UANG = "id, pemasok_id, arah, nominal, tanggal, diperiksa, dibuat"


class IsiPemasok(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    nama: str = Field(min_length=1, max_length=MAKS_NAMA_PEMASOK)
    saldo_awal: StrictInt = Field(0, ge=0, le=MAKS_RUPIAH)
    tanggal_saldo_awal: str | None = Field(None, validate_default=True)

    @field_validator("tanggal_saldo_awal")
    @classmethod
    def _tanggal(cls, nilai: str | None, info: ValidationInfo) -> str | None:
        if nilai is None and info.data.get("saldo_awal"):
            raise ValueError("saldo awal butuh tanggal")
        if nilai is not None and tanggal_sah(nilai) is None:
            raise ValueError("tanggal tidak valid")
        return nilai


def daftar(kon: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in kon.execute(f"{_PILIH} ORDER BY nama COLLATE NOCASE, id")]


def ambil(kon: sqlite3.Connection, nomor: int) -> dict:
    r = kon.execute(f"{_PILIH} WHERE id = ?", (nomor,)).fetchone()
    if r is None:
        raise tidak_ditemukan("Supplier")
    return dict(r)


def muat_uang(kon: sqlite3.Connection, syarat: str, nilai: tuple) -> list[dict]:
    """Uang deposit tanpa foto. `syarat` hanya potongan SQL tetap dari aplikasi."""
    return [{**dict(r), "diperiksa": bool(r["diperiksa"])} for r in kon.execute(
        f"SELECT {_KOLOM_UANG} FROM uang_deposit WHERE {syarat} "
        "ORDER BY tanggal IS NULL, tanggal, id", nilai)]


def rinci(kon: sqlite3.Connection, nomor: int) -> dict:
    nota = kon.execute(
        "SELECT id, toko, tanggal, total, potong_deposit FROM nota "
        "WHERE pemasok_id = ? ORDER BY tanggal, id", (nomor,))
    return {**ambil(kon, nomor), "uang": muat_uang(kon, "pemasok_id = ?", (nomor,)),
            "nota": [dict(r) for r in nota]}


def pastikan_saldo(kon: sqlite3.Connection, pemasok_id: int) -> None:
    """Panggil di akhir mutasi; galatnya membatalkan seluruh transaksi."""
    isi = ambil(kon, pemasok_id)
    if isi["saldo"] < 0:
        raise GalatAplikasi(
            409, f"Saldo deposit {isi['nama']} akan menjadi minus. "
                 "Lepas dulu potongan di notanya.")


def kebutuhan(kon: sqlite3.Connection, nota_id: int) -> int:
    """Bagian total nota yang belum ditutup bukti bayar; yang otomatis tidak dihitung."""
    return kon.execute(
        "SELECT n.total - COALESCE((SELECT SUM(k.nominal) FROM pengeluaran k "
        "WHERE k.nota_id = n.id AND k.jenis = 'bayar' AND k.otomatis = 0 "
        "AND k.diperiksa = 1), 0) FROM nota n WHERE n.id = ?", (nota_id,)).fetchone()[0]


def atur_potongan(kon: sqlite3.Connection, nota_id: int, pemasok_id: int | None,
                  potongan: int) -> None:
    """Potongan nol berarti nota tidak terikat ke supplier mana pun."""
    kon.execute("UPDATE nota SET potong_deposit = ?, pemasok_id = ? WHERE id = ?",
                (potongan, pemasok_id if potongan else None, nota_id))


def kecilkan_potongan(kon: sqlite3.Connection, nota_id: int) -> None:
    """Setelah total nota berubah. Potongan tidak pernah bertambah sendiri."""
    r = kon.execute("SELECT pemasok_id, potong_deposit FROM nota WHERE id = ?",
                    (nota_id,)).fetchone()
    if not r["potong_deposit"]:
        return
    potongan = min(r["potong_deposit"], max(kebutuhan(kon, nota_id), 0))
    atur_potongan(kon, nota_id, r["pemasok_id"], potongan)
    pastikan_saldo(kon, r["pemasok_id"])


def jumlah_titipan(kon: sqlite3.Connection) -> tuple[int, int]:
    """(talangan, pegang) semua supplier; keduanya tidak saling menutup."""
    r = kon.execute(
        "SELECT COALESCE(SUM(talangan), 0), COALESCE(SUM(pegang), 0) "
        f"FROM {PEMASOK_BERUANG}").fetchone()
    return r[0], r[1]


def _tolak_nama_kembar(kon: sqlite3.Connection, nama: str,
                       kecuali: int | None = None) -> None:
    if kon.execute("SELECT 1 FROM pemasok WHERE nama = ? AND id IS NOT ?",
                   (nama, kecuali)).fetchone():
        raise GalatAplikasi(409, "Nama supplier itu sudah ada.")


def tambah(berkas_db: Path, isi: IsiPemasok, akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        _tolak_nama_kembar(kon, isi.nama)
        baru = kon.execute(
            "INSERT INTO pemasok (nama, saldo_awal, tanggal_saldo_awal, dibuat) "
            "VALUES (?, ?, ?, ?)",
            (isi.nama, isi.saldo_awal, isi.tanggal_saldo_awal, sekarang())).lastrowid
        jejak.catat(kon, akun, "tambah", "pemasok", baru)
        return ambil(kon, baru)


def ubah(berkas_db: Path, nomor: int, isi: IsiPemasok, akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        ambil(kon, nomor)
        _tolak_nama_kembar(kon, isi.nama, nomor)
        kon.execute(
            "UPDATE pemasok SET nama = ?, saldo_awal = ?, tanggal_saldo_awal = ? "
            "WHERE id = ?",
            (isi.nama, isi.saldo_awal, isi.tanggal_saldo_awal, nomor))
        jejak.catat(kon, akun, "ubah", "pemasok", nomor)
        pastikan_saldo(kon, nomor)
        return ambil(kon, nomor)


@router.get("/api/pemasok")
def lihat_daftar(permintaan: Request) -> list[dict]:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return daftar(kon)


@router.get("/api/pemasok/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return rinci(kon, nomor)


@router.post("/api/pemasok", status_code=201)
def tambah_pemasok(permintaan: Request, isi: IsiPemasok) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return tambah(berkas_db, isi, pelaku(permintaan))


@router.put("/api/pemasok/{nomor}")
def ubah_pemasok(permintaan: Request, nomor: NomorJalur, isi: IsiPemasok) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return ubah(berkas_db, nomor, isi, pelaku(permintaan))
