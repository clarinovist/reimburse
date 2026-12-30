"""API ongkir tanpa nota. Ubah, hapus, dan fotonya lewat /api/pengeluaran."""

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request, UploadFile

from app import db, jejak, pengeluaran, penyimpanan
from app.akses import AKUN_LOKAL, pelaku
from app.baca import baca_bayar
from app.pengeluaran_api import IsiPengeluaran, isi_draf
from app.unggah import (NomorJalur, Sisipkan, baca_draf, terima_foto,
                        tolak_duplikat)
from app.waktu import sekarang

router = APIRouter()


def _sisipkan(akun: str) -> Sisipkan:
    def sisipkan(kon: sqlite3.Connection, sidik: str) -> tuple[int, str]:
        tolak_duplikat(kon, sidik)
        baru = kon.execute(
            "INSERT INTO pengeluaran (jenis, urutan, cara, foto, sha256, dibuat) "
            "VALUES ('ongkir', 1, 'transfer', '', ?, ?)",
            (sidik, sekarang())).lastrowid
        relatif = penyimpanan.jalur_ongkir(baru)
        kon.execute("UPDATE pengeluaran SET foto = ? WHERE id = ?", (relatif, baru))
        jejak.catat(kon, akun, "unggah", "ongkir", baru)
        return baru, relatif

    return sisipkan


def tambah_tunai(berkas_db: Path, isi: IsiPengeluaran, akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        baru = kon.execute(
            "INSERT INTO pengeluaran (jenis, urutan, cara, nominal, tanggal, penerima, "
            "catatan, diperiksa, dibuat) "
            "VALUES ('ongkir', 1, 'tunai', ?, ?, ?, ?, 1, ?)",
            (isi.nominal, isi.tanggal, isi.penerima, isi.catatan or "",
             sekarang())).lastrowid
        jejak.catat(kon, akun, "tambah", "ongkir", baru)
        return pengeluaran.ambil_lepas(kon, baru)


@router.get("/api/ongkir")
def lihat_daftar(permintaan: Request) -> list[dict]:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return pengeluaran.daftar_lepas(kon)


@router.get("/api/ongkir/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return pengeluaran.ambil_lepas(kon, nomor)


@router.post("/api/ongkir", status_code=201)
def unggah_ongkir(permintaan: Request, foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    baru, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto, _sisipkan(pelaku(permintaan)))
    draf, pesan = baca_draf(baca_bayar, jpeg, keadaan.pengaturan, keadaan.transport)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, baru, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**pengeluaran.ambil_lepas(kon, baru), "pesan": pesan}


@router.post("/api/ongkir/tunai", status_code=201)
def catat_tunai(permintaan: Request, isi: IsiPengeluaran) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return tambah_tunai(berkas_db, isi, pelaku(permintaan))
