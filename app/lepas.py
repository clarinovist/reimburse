"""Talangan yang berdiri sendiri (ongkir tanpa nota dan jasa): unggah bukti dan catat tunai."""

import sqlite3
from pathlib import Path

from fastapi import Request, UploadFile

from app import db, jejak, pengeluaran, penyimpanan
from app.akses import AKUN_LOKAL, pelaku
from app.baca import baca_bayar
from app.pengeluaran_api import IsiPengeluaran, isi_draf, nama_tersimpan
from app.unggah import Sisipkan, baca_draf, terima_foto, tolak_duplikat
from app.waktu import sekarang

# Folder foto tiap jenis; nomornya nomor pengeluaran.
_JALUR = {"ongkir": penyimpanan.jalur_ongkir, "jasa": penyimpanan.jalur_jasa}


def _sisipkan(jenis: str, akun: str) -> Sisipkan:
    def sisipkan(kon: sqlite3.Connection, sidik: str) -> tuple[int, str]:
        tolak_duplikat(kon, sidik)
        baru = kon.execute(
            "INSERT INTO pengeluaran (jenis, urutan, cara, foto, sha256, dibuat) "
            "VALUES (?, 1, 'transfer', '', ?, ?)",
            (jenis, sidik, sekarang())).lastrowid
        relatif = _JALUR[jenis](baru)
        kon.execute("UPDATE pengeluaran SET foto = ? WHERE id = ?", (relatif, baru))
        jejak.catat(kon, akun, "unggah", jenis, baru)
        return baru, relatif

    return sisipkan


def tambah_tunai(berkas_db: Path, jenis: str, isi: IsiPengeluaran,
                 akun: str = AKUN_LOKAL) -> dict:
    nama = nama_tersimpan(jenis, isi.nama)
    with db.transaksi(berkas_db) as kon:
        baru = kon.execute(
            "INSERT INTO pengeluaran (jenis, urutan, cara, nominal, tanggal, penerima, "
            "catatan, nama, diperiksa, dibuat) "
            "VALUES (?, 1, 'tunai', ?, ?, ?, ?, ?, 1, ?)",
            (jenis, isi.nominal, isi.tanggal, isi.penerima, isi.catatan or "", nama,
             sekarang())).lastrowid
        jejak.catat(kon, akun, "tambah", jenis, baru)
        return pengeluaran.ambil_lepas(kon, baru)


def unggah_bukti(permintaan: Request, jenis: str, foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    baru, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto,
        _sisipkan(jenis, pelaku(permintaan)))
    draf, pesan = baca_draf(baca_bayar, jpeg, keadaan.pengaturan, keadaan.transport)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, baru, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**pengeluaran.ambil_lepas(kon, baru), "pesan": pesan}


def daftar(permintaan: Request, jenis: str) -> list[dict]:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return pengeluaran.daftar_lepas(kon, jenis)


def ambil(permintaan: Request, jenis: str, nomor: int) -> dict:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return pengeluaran.ambil_lepas(kon, nomor, jenis)
