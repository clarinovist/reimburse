"""API bukti bayar dan ongkir: unggah, ongkir tunai, simpan hasil periksa, hapus, foto.

Simpan, hapus, dan foto juga dipakai jasa.
"""

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app import db, jejak, nota, pengeluaran, penyimpanan
from app.akses import AKUN_LOKAL, pelaku
from app.baca import MAKS_PENERIMA, DraftBayar, baca_bayar
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import MAKS_CATATAN, MAKS_RUPIAH, tanggal_sah
from app.pengeluaran import Jenis
from app.unggah import (NomorJalur, Sisipkan, baca_draf, kirim_foto, terima_foto,
                        tolak_duplikat)
from app.waktu import sekarang

router = APIRouter()

MAKS_NAMA_JASA = 100


class IsiPengeluaran(BaseModel):
    """Menyimpan butuh nominal dan tanggal; penerima boleh kosong.

    `catatan` dan `nama` yang tidak dikirim berarti isian lama dipertahankan.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    nominal: StrictInt = Field(gt=0, le=MAKS_RUPIAH)
    tanggal: str
    penerima: str = Field("", max_length=MAKS_PENERIMA)
    catatan: str | None = Field(None, max_length=MAKS_CATATAN)
    nama: str | None = Field(None, max_length=MAKS_NAMA_JASA)

    @field_validator("tanggal")
    @classmethod
    def _tanggal(cls, nilai: str) -> str:
        if tanggal_sah(nilai) is None:
            raise ValueError("tanggal tidak valid")
        return nilai


def nama_tersimpan(jenis: str, nama: str | None, lama: str = "") -> str:
    """Hanya jasa yang bernama, dan jasa wajib bernama."""
    if jenis != "jasa":
        return lama
    hasil = lama if nama is None else nama
    if not hasil:
        raise GalatAplikasi(422, "Isi nama jasa dulu.")
    return hasil


def _tolak_ongkir_terisi(kon: sqlite3.Connection, nota_id: int) -> None:
    if kon.execute("SELECT 1 FROM pengeluaran WHERE nota_id = ? AND jenis = 'ongkir'",
                   (nota_id,)).fetchone():
        raise GalatAplikasi(409, "Ongkir sudah ada. Hapus dulu untuk menggantinya.")


def _urutan_bayar(kon: sqlite3.Connection, nota_id: int) -> int:
    """Urutan bukti berikutnya. Yang otomatis akan diganti, jadi harus belum diganti."""
    if kon.execute(
            "SELECT 1 FROM pengeluaran WHERE nota_id = ? AND otomatis = 1 "
            "AND pembayaran_id IS NOT NULL", (nota_id,)).fetchone():
        raise GalatAplikasi(
            409, "Pembelian ini sudah direimburse sebagai dianggap lunas. "
                 "Batalkan dulu pasangannya.")
    return 1 + kon.execute(
        "SELECT COALESCE(MAX(urutan), 0) FROM pengeluaran "
        "WHERE nota_id = ? AND jenis = 'bayar'", (nota_id,)).fetchone()[0]


def _tempat(kon: sqlite3.Connection, nota_id: int, jenis: Jenis) -> tuple[int, str]:
    """(urutan, nama berkas) untuk pengeluaran baru."""
    if jenis == "ongkir":
        _tolak_ongkir_terisi(kon, nota_id)
        return 1, "ongkir"
    urutan = _urutan_bayar(kon, nota_id)
    return urutan, f"bukti-bayar-{urutan}"


def sisipkan_pengeluaran(nota_id: int, jenis: Jenis,
                         akun: str = AKUN_LOKAL) -> Sisipkan:
    """Bukti transfer baru; bukti bayar pertama menghapus pengeluaran otomatis."""

    def sisipkan(kon: sqlite3.Connection, sidik: str) -> tuple[int, str]:
        pengeluaran.pastikan_nota(kon, nota_id)
        tolak_duplikat(kon, sidik)
        urutan, nama = _tempat(kon, nota_id, jenis)
        relatif = penyimpanan.jalur_pembelian(nota_id, nama)
        baru = kon.execute(
            "INSERT INTO pengeluaran (nota_id, jenis, urutan, cara, foto, sha256, "
            "dibuat) VALUES (?, ?, ?, 'transfer', ?, ?, ?)",
            (nota_id, jenis, urutan, relatif, sidik, sekarang())).lastrowid
        pengeluaran.selaraskan_otomatis(kon, nota_id)
        jejak.catat(kon, akun, "unggah", jenis, baru, nota_id=nota_id)
        return baru, relatif

    return sisipkan


def isi_draf(berkas_db: Path, nomor: int, draf: DraftBayar) -> None:
    """Isian AI hanya masuk selama belum diperiksa pengguna."""
    with db.transaksi(berkas_db) as kon:
        kon.execute(
            "UPDATE pengeluaran SET nominal = ?, tanggal = ?, penerima = ? "
            "WHERE id = ? AND diperiksa = 0",
            (draf.nominal, draf.tanggal, draf.penerima, nomor))


def tambah_tunai(berkas_db: Path, nota_id: int, isi: IsiPengeluaran,
                 akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        pengeluaran.pastikan_nota(kon, nota_id)
        _tolak_ongkir_terisi(kon, nota_id)
        baru = kon.execute(
            "INSERT INTO pengeluaran (nota_id, jenis, urutan, cara, nominal, tanggal, "
            "penerima, catatan, diperiksa, dibuat) "
            "VALUES (?, 'ongkir', 1, 'tunai', ?, ?, ?, ?, 1, ?)",
            (nota_id, isi.nominal, isi.tanggal, isi.penerima, isi.catatan or "",
             sekarang())).lastrowid
        jejak.catat(kon, akun, "tambah", "ongkir", baru, nota_id=nota_id)
        return {**nota.ambil(kon, nota_id), "pengeluaran_id": baru}


def _induk(kon: sqlite3.Connection, nota_id: int | None, nomor: int) -> dict:
    """Balasan sesudah mengubah: notanya, atau butirnya bila tanpa nota."""
    if nota_id is None:
        return pengeluaran.ambil_lepas(kon, nomor)
    return nota.ambil(kon, nota_id)


def simpan(berkas_db: Path, nomor: int, isi: IsiPengeluaran,
           akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        ada = pengeluaran.cari_terbuka(kon, nomor)
        nama = nama_tersimpan(ada["jenis"], isi.nama, ada["nama"])
        kon.execute(
            "UPDATE pengeluaran SET nominal = ?, tanggal = ?, penerima = ?, "
            "catatan = COALESCE(?, catatan), nama = ?, diperiksa = 1 WHERE id = ?",
            (isi.nominal, isi.tanggal, isi.penerima, isi.catatan, nama, nomor))
        jejak.catat(kon, akun, "ubah", ada["jenis"], nomor, nota_id=ada["nota_id"])
        return _induk(kon, ada["nota_id"], nomor)


@router.post("/api/nota/{nomor}/pengeluaran", status_code=201)
def unggah_pengeluaran(permintaan: Request, nomor: NomorJalur, jenis: Jenis,
                       foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    baru, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto,
        sisipkan_pengeluaran(nomor, jenis, pelaku(permintaan)))
    draf, pesan = baca_draf(baca_bayar, jpeg, keadaan.pengaturan, keadaan.transport)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, baru, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**nota.ambil(kon, nomor), "pengeluaran_id": baru, "pesan": pesan}


@router.post("/api/nota/{nomor}/ongkir-tunai", status_code=201)
def catat_ongkir_tunai(permintaan: Request, nomor: NomorJalur,
                       isi: IsiPengeluaran) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return tambah_tunai(berkas_db, nomor, isi, pelaku(permintaan))


@router.put("/api/pengeluaran/{nomor}")
def simpan_pengeluaran(permintaan: Request, nomor: NomorJalur,
                       isi: IsiPengeluaran) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return simpan(berkas_db, nomor, isi, pelaku(permintaan))


@router.delete("/api/pengeluaran/{nomor}")
def hapus_pengeluaran(permintaan: Request, nomor: NomorJalur) -> dict:
    """Balasan: notanya, atau butir yang baru dihapus bila tanpa nota."""
    pengaturan, akun = permintaan.app.state.pengaturan, pelaku(permintaan)
    terhapus = []

    def buang(kon: sqlite3.Connection) -> list[str]:
        ada = pengeluaran.cari_terbuka(kon, nomor)
        nota_id = ada["nota_id"]
        lepas = None if nota_id else pengeluaran.ambil_lepas(kon, nomor)
        terhapus.append((nota_id, lepas))
        kon.execute("DELETE FROM pengeluaran WHERE id = ?", (nomor,))
        if nota_id:
            pengeluaran.selaraskan_otomatis(kon, nota_id)
        jejak.catat(kon, akun, "hapus", ada["jenis"], nomor, nota_id=nota_id)
        return [ada["foto"]] if ada["foto"] else []

    penyimpanan.hapus_dengan_berkas(pengaturan, permintaan.app.state.simpanan, buang)
    nota_id, lepas = terhapus[0]
    if lepas:
        return lepas
    with db.buka(pengaturan.berkas_db) as kon:
        return nota.ambil(kon, nota_id)


@router.get("/api/foto/pengeluaran/{nomor}")
def ambil_foto(permintaan: Request, nomor: NomorJalur) -> Response:
    pengaturan = permintaan.app.state.pengaturan
    with db.buka(pengaturan.berkas_db) as kon:
        ada = kon.execute(
            "SELECT foto FROM pengeluaran WHERE id = ?", (nomor,)).fetchone()
    if ada is None:
        raise tidak_ditemukan("Foto")
    return kirim_foto(permintaan.app.state.simpanan, ada["foto"])
