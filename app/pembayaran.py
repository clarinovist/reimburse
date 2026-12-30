"""Bukti reimburse, usulan pengeluaran, dan pemasangan atomik."""

import sqlite3
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from app import cocok, db, jejak, nota, pengeluaran, penyimpanan
from app.akses import AKUN_LOKAL, pelaku
from app.baca import DraftBukti, baca_bukti
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import MAKS_CATATAN, MAKS_RUPIAH, Nomor, tanggal_sah
from app.uang import PENGELUARAN
from app.unggah import (NomorJalur, baca_draf, sisipkan_induk,
                        terima_foto)

router = APIRouter()

MAKS_PILIHAN = 1000

_PILIH = (
    "SELECT p.id, p.nominal, p.tanggal, p.catatan, p.dibuat, "
    "COUNT(g.pengeluaran_id) AS jumlah_pengeluaran, "
    "COALESCE(SUM(g.nominal), 0) AS total_terpasang "
    "FROM pembayaran p LEFT JOIN penggantian g ON g.pembayaran_id = p.id"
)
_URUT = "GROUP BY p.id ORDER BY p.tanggal IS NULL DESC, p.tanggal DESC, p.id DESC"


class IsiPembayaran(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    nominal: StrictInt = Field(gt=0, le=MAKS_RUPIAH)
    tanggal: str
    catatan: str = Field("", max_length=MAKS_CATATAN)

    @field_validator("tanggal")
    @classmethod
    def _tanggal(cls, nilai: str) -> str:
        if tanggal_sah(nilai) is None:
            raise ValueError("tanggal tidak valid")
        return nilai


class IsiPasang(BaseModel):
    """Urutan `pengeluaran_ids` berarti: uang transfer mengisi dari yang pertama.

    Itu urutan admin mencentang. Server tidak mengurutkan ulang menurut tanggal.
    Bila uangnya kurang, yang terakhir mendapat sisanya atau tidak kebagian.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    pengeluaran_ids: list[Nomor] = Field(min_length=1, max_length=MAKS_PILIHAN)
    terima_selisih: StrictBool = False

    @field_validator("pengeluaran_ids")
    @classmethod
    def _unik(cls, nilai: list[int]) -> list[int]:
        if len(set(nilai)) != len(nilai):
            raise ValueError("ada pilihan ganda")
        return nilai


def _ke_dict(r: sqlite3.Row) -> dict:
    terpasang = r["jumlah_pengeluaran"] > 0 and r["nominal"] is not None
    selisih = r["nominal"] - r["total_terpasang"] if terpasang else None
    return {**dict(r), "selisih": selisih}


def daftar(kon: sqlite3.Connection) -> list[dict]:
    return [_ke_dict(r) for r in kon.execute(f"{_PILIH} {_URUT}")]


def ambil(kon: sqlite3.Connection, nomor: int) -> dict:
    r = kon.execute(f"{_PILIH} WHERE p.id = ? GROUP BY p.id", (nomor,)).fetchone()
    if r is None:
        raise tidak_ditemukan("Bukti reimburse")
    return _ke_dict(r)


def isi_draf(berkas_db: Path, nomor: int, draf: DraftBukti) -> None:
    """Isian AI hanya masuk selama belum ada isian lain."""
    with db.transaksi(berkas_db) as kon:
        kon.execute(
            "UPDATE pembayaran SET nominal = ?, tanggal = ? "
            "WHERE id = ? AND nominal IS NULL AND tanggal IS NULL",
            (draf.nominal, draf.tanggal, nomor),
        )


def simpan(berkas_db: Path, nomor: int, isi: IsiPembayaran,
           akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        lama = ambil(kon, nomor)
        berubah = (lama["nominal"], lama["tanggal"]) != (isi.nominal, isi.tanggal)
        if lama["jumlah_pengeluaran"] and berubah:
            raise GalatAplikasi(
                409, "Nominal dan tanggal terkunci. Batalkan dulu pasangannya.")
        kon.execute(
            "UPDATE pembayaran SET nominal = ?, tanggal = ?, catatan = ? WHERE id = ?",
            (isi.nominal, isi.tanggal, isi.catatan, nomor),
        )
        jejak.catat(kon, akun, "ubah", "pembayaran", nomor, pembayaran_id=nomor)
        return ambil(kon, nomor)


def usulan(berkas_db: Path, nomor: int) -> cocok.Usulan:
    with db.buka(berkas_db) as kon:
        bayar = ambil(kon, nomor)
        if bayar["jumlah_pengeluaran"] or bayar["nominal"] is None or bayar["tanggal"] is None:
            return cocok.TANPA_USUL
        layak = kon.execute(
            f"SELECT id, tanggal, belum_diganti FROM {PENGELUARAN} WHERE layak").fetchall()
    kandidat = [_kandidat(r) for r in layak]
    return cocok.usulkan(kandidat, bayar["nominal"], bayar["tanggal"])


def _kandidat(r: sqlite3.Row) -> cocok.Kandidat:
    """Yang ditagih hanya sisanya, bukan nominal penuhnya."""
    return cocok.Kandidat(r["id"], r["tanggal"], r["belum_diganti"])


def _pilihan_layak(kon: sqlite3.Connection, ids: list[int]) -> list[cocok.Kandidat]:
    """Pilihan menurut urutan `ids`; menolak bila satu saja tidak layak dipasang."""
    tanda = ",".join("?" * len(ids))
    layak = {r["id"]: _kandidat(r) for r in kon.execute(
        f"SELECT id, tanggal, belum_diganti FROM {PENGELUARAN} "
        f"WHERE id IN ({tanda}) AND layak", tuple(ids))}
    if len(layak) != len(ids):
        raise GalatAplikasi(
            409, "Ada yang sudah direimburse, belum diperiksa, atau sudah dihapus. "
                 "Muat ulang daftar.")
    return [layak[nomor] for nomor in ids]


def _periksa_siap(bayar: dict) -> None:
    if bayar["jumlah_pengeluaran"]:
        raise GalatAplikasi(
            409, "Transfer ini sudah dipasangkan. Batalkan dulu untuk mengubahnya.")
    if bayar["nominal"] is None or bayar["tanggal"] is None:
        raise GalatAplikasi(409, "Lengkapi nominal dan tanggal transfer dulu.")


def pasang(berkas_db: Path, nomor: int, pengeluaran_ids: list[int],
           terima_selisih: bool, akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        bayar = ambil(kon, nomor)
        _periksa_siap(bayar)
        pilihan = _pilihan_layak(kon, pengeluaran_ids)
        selisih = bayar["nominal"] - sum(k.nominal for k in pilihan)
        if selisih and not terima_selisih:
            raise GalatAplikasi(
                409, "Jumlah yang dipilih tidak sama dengan nominal transfer.",
                selisih=selisih)
        kon.executemany(
            "INSERT INTO penggantian (pembayaran_id, pengeluaran_id, nominal) "
            "VALUES (?, ?, ?)",
            [(nomor, pengeluaran_id, bagian) for pengeluaran_id, bagian
             in cocok.alokasikan(pilihan, bayar["nominal"])])
        jejak.catat_pasangan(kon, akun, "pasang", nomor)
        return ambil(kon, nomor)


def batal(berkas_db: Path, nomor: int, akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        ambil(kon, nomor)
        jejak.catat_pasangan(kon, akun, "batal", nomor)
        kon.execute("DELETE FROM penggantian WHERE pembayaran_id = ?", (nomor,))
        return ambil(kon, nomor)


def _berkas_db(permintaan: Request) -> Path:
    return permintaan.app.state.pengaturan.berkas_db


@router.get("/api/pembayaran")
def lihat_daftar(permintaan: Request) -> list[dict]:
    with db.buka(_berkas_db(permintaan)) as kon:
        return daftar(kon)


@router.get("/api/pembayaran/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    with db.buka(_berkas_db(permintaan)) as kon:
        return {**ambil(kon, nomor), "nota": nota.milik_pembayaran(kon, nomor),
                "ongkir": pengeluaran.lepas_milik(kon, nomor)}


@router.post("/api/pembayaran", status_code=201)
def unggah_bukti(permintaan: Request, foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    nomor, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto,
        sisipkan_induk("pembayaran", penyimpanan.jalur_reimburse, pelaku(permintaan)))
    draf, pesan = baca_draf(baca_bukti, jpeg, keadaan.pengaturan, keadaan.transport)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, nomor, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**ambil(kon, nomor), "pesan": pesan}


@router.put("/api/pembayaran/{nomor}")
def simpan_bukti(permintaan: Request, nomor: NomorJalur, isi: IsiPembayaran) -> dict:
    return simpan(_berkas_db(permintaan), nomor, isi, pelaku(permintaan))


@router.delete("/api/pembayaran/{nomor}")
def hapus_bukti(permintaan: Request, nomor: NomorJalur) -> dict:
    keadaan, akun = permintaan.app.state, pelaku(permintaan)

    def buang(kon: sqlite3.Connection) -> list[str]:
        if ambil(kon, nomor)["jumlah_pengeluaran"]:
            raise GalatAplikasi(
                409, "Transfer ini sudah punya pasangan. Batalkan dulu.")
        r = kon.execute(
            "SELECT foto FROM pembayaran WHERE id = ?", (nomor,)).fetchone()
        kon.execute("DELETE FROM pembayaran WHERE id = ?", (nomor,))
        jejak.catat(kon, akun, "hapus", "pembayaran", nomor, pembayaran_id=nomor)
        return [r["foto"]]

    penyimpanan.hapus_dengan_berkas(keadaan.pengaturan, keadaan.simpanan, buang)
    return {"id": nomor}


@router.get("/api/pembayaran/{nomor}/usulan")
def lihat_usulan(permintaan: Request, nomor: NomorJalur) -> dict:
    return asdict(usulan(_berkas_db(permintaan), nomor))


@router.post("/api/pembayaran/{nomor}/pasang")
def pasang_pilihan(permintaan: Request, nomor: NomorJalur, isi: IsiPasang) -> dict:
    return pasang(_berkas_db(permintaan), nomor, isi.pengeluaran_ids,
                  isi.terima_selisih, pelaku(permintaan))


@router.post("/api/pembayaran/{nomor}/batal")
def batal_pasangan(permintaan: Request, nomor: NomorJalur) -> dict:
    return batal(_berkas_db(permintaan), nomor, pelaku(permintaan))
