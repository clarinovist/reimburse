"""Surat jalan: satu foto per pembelian, tanpa AI, tidak mengubah uang."""

import sqlite3

from fastapi import APIRouter, Request, Response, UploadFile

from app import db, jejak, nota, pengeluaran, penyimpanan
from app.akses import pelaku
from app.galat import GalatAplikasi, tidak_ditemukan
from app.unggah import NomorJalur, Sisipkan, kirim_foto, terima_foto
from app.waktu import sekarang

router = APIRouter()
_ALAMAT = "/api/nota/{nomor}/surat-jalan"
_FOTO = "SELECT foto FROM surat_jalan WHERE nota_id = ?"


def _sisipkan(nota_id: int, akun: str) -> Sisipkan:
    """Tanpa cek duplikat: satu surat jalan bisa untuk beberapa pembelian."""

    def sisipkan(kon: sqlite3.Connection, _sidik: str) -> tuple[int, str]:
        pengeluaran.pastikan_nota(kon, nota_id)
        if kon.execute(_FOTO, (nota_id,)).fetchone():
            raise GalatAplikasi(
                409, "Surat jalan sudah ada. Hapus dulu untuk menggantinya.")
        relatif = penyimpanan.jalur_pembelian(nota_id, "surat-jalan")
        kon.execute(
            "INSERT INTO surat_jalan (nota_id, foto, dibuat) VALUES (?, ?, ?)",
            (nota_id, relatif, sekarang()))
        jejak.catat(kon, akun, "unggah", "surat_jalan", nota_id, nota_id=nota_id)
        return nota_id, relatif

    return sisipkan


@router.post(_ALAMAT, status_code=201)
def unggah_surat_jalan(permintaan: Request, nomor: NomorJalur,
                       foto: UploadFile) -> dict:
    pengaturan = permintaan.app.state.pengaturan
    terima_foto(pengaturan, permintaan.app.state.simpanan, foto,
                _sisipkan(nomor, pelaku(permintaan)))
    with db.buka(pengaturan.berkas_db) as kon:
        return {**nota.ambil(kon, nomor), "pesan": None}


@router.delete(_ALAMAT)
def hapus_surat_jalan(permintaan: Request, nomor: NomorJalur) -> dict:
    pengaturan, akun = permintaan.app.state.pengaturan, pelaku(permintaan)

    def buang(kon: sqlite3.Connection) -> list[str]:
        ada = kon.execute(_FOTO, (nomor,)).fetchone()
        if ada is None:
            raise tidak_ditemukan("Surat jalan")
        kon.execute("DELETE FROM surat_jalan WHERE nota_id = ?", (nomor,))
        jejak.catat(kon, akun, "hapus", "surat_jalan", nomor, nota_id=nomor)
        return [ada["foto"]]

    penyimpanan.hapus_dengan_berkas(pengaturan, permintaan.app.state.simpanan, buang)
    with db.buka(pengaturan.berkas_db) as kon:
        return nota.ambil(kon, nomor)


@router.get("/api/foto/surat-jalan/{nomor}")
def ambil_foto(permintaan: Request, nomor: NomorJalur) -> Response:
    pengaturan = permintaan.app.state.pengaturan
    with db.buka(pengaturan.berkas_db) as kon:
        ada = kon.execute(_FOTO, (nomor,)).fetchone()
    return kirim_foto(permintaan.app.state.simpanan, ada["foto"] if ada else None)
