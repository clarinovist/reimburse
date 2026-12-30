"""Alur unggah foto yang dipakai bersama nota, pengeluaran, surat jalan, dan bukti reimburse."""

import hashlib
import logging
import sqlite3
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Request, Response, UploadFile
from fastapi import Path as ParameterJalur

from app import db, foto, jejak, penyimpanan
from app.akses import AKUN_LOKAL
from app.baca import GagalBaca
from app.config import Pengaturan
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import MAKS_ID
from app.penyimpanan import GalatPenyimpanan, PenyimpananFoto
from app.waktu import sekarang

log = logging.getLogger("reimburse")
router = APIRouter()

# Nama tabel hanya boleh berasal dari sini, tidak pernah dari permintaan mentah.
Tabel = Literal["nota", "pembayaran"]
NomorJalur = Annotated[int, ParameterJalur(ge=1, le=MAKS_ID)]
# (kon, sidik) -> (id catatan baru, path foto). Menolak dengan GalatAplikasi.
Sisipkan = Callable[[sqlite3.Connection, str], tuple[int, str]]
PESAN_AI_GAGAL = "Foto tersimpan, tetapi belum bisa dibaca otomatis. Isi manual."

# Surat jalan dikecualikan: satu surat jalan bisa untuk beberapa pembelian.
_PEMAKAI = (
    "SELECT 'nota' AS dipakai, id, NULL AS nama FROM nota WHERE sha256 = ?1 "
    "UNION ALL SELECT CASE WHEN jenis = 'jasa' THEN jenis "
    "WHEN nota_id IS NULL THEN 'ongkir_lepas' ELSE jenis END, "
    "COALESCE(nota_id, id), NULL FROM pengeluaran WHERE sha256 = ?1 "
    "UNION ALL SELECT 'pembayaran', id, NULL FROM pembayaran WHERE sha256 = ?1 "
    "UNION ALL SELECT 'deposit', s.id, s.nama FROM uang_deposit u "
    "JOIN pemasok s ON s.id = u.pemasok_id WHERE u.sha256 = ?1"
)
_SEBUTAN = {"nota": "nota", "bayar": "bukti bayar", "ongkir": "ongkir",
            "pembayaran": "bukti reimburse", "ongkir_lepas": "ongkir",
            "deposit": "bukti deposit", "jasa": "jasa"}


def _tempat(ada: sqlite3.Row) -> str:
    """Kelanjutan kalimat "Foto ini sudah dipakai sebagai ..."."""
    if ada["dipakai"] == "ongkir_lepas":
        return f"tanpa nota nomor {ada['id']}"
    if ada["dipakai"] == "jasa":
        return f"nomor {ada['id']}"
    if ada["dipakai"] == "deposit":
        return f"di supplier {ada['nama']}"
    induk = "Reimburse" if ada["dipakai"] == "pembayaran" else "Pembelian"
    return f"di {induk} {ada['id']}"


def tolak_duplikat(kon: sqlite3.Connection, sidik: str) -> None:
    ada = kon.execute(_PEMAKAI, (sidik,)).fetchone()
    if ada is None:
        return
    raise GalatAplikasi(
        409, f"Foto ini sudah dipakai sebagai {_SEBUTAN[ada['dipakai']]} "
             f"{_tempat(ada)}.", id=ada["id"], dipakai=ada["dipakai"])


def sisipkan_induk(tabel: Tabel, jalur: Callable[[int], str],
                   akun: str = AKUN_LOKAL) -> Sisipkan:
    """Catatan kosong di `nota` atau `pembayaran`; foldernya bernomor sama dengan id."""

    def sisipkan(kon: sqlite3.Connection, sidik: str) -> tuple[int, str]:
        tolak_duplikat(kon, sidik)
        nomor = kon.execute(
            f"INSERT INTO {tabel} (foto, sha256, dibuat) VALUES ('', ?, ?)",
            (sidik, sekarang())).lastrowid
        relatif = jalur(nomor)
        kon.execute(f"UPDATE {tabel} SET foto = ? WHERE id = ?", (relatif, nomor))
        jejak.catat(kon, akun, "unggah", tabel, nomor,
                    **{f"{tabel}_id": nomor})
        return nomor, relatif

    return sisipkan


def _baca_berkas(berkas: UploadFile) -> bytes:
    isi = berkas.file.read(foto.MAKS_BYTE + 1)
    if len(isi) > foto.MAKS_BYTE:
        raise GalatAplikasi(413, "Foto terlalu besar. Maksimal 15 MB.")
    return isi


def _rencanakan(pengaturan: Pengaturan, sidik: str, sisipkan: Sisipkan) -> str:
    """Jalankan `sisipkan` lalu batalkan: nama dan penolakannya diketahui lebih dulu."""
    with db.percobaan(pengaturan.berkas_db) as kon:
        return sisipkan(kon, sidik)[1]


def _simpan_lalu_catat(pengaturan: Pengaturan, simpanan: PenyimpananFoto, nama: str,
                       jpeg: bytes, sidik: str, sisipkan: Sisipkan) -> int:
    """Foto disimpan tanpa memegang kunci database, baru barisnya di-commit."""
    try:
        simpanan.simpan(nama, jpeg)
        with db.transaksi(pengaturan.berkas_db) as kon:
            nomor, tetap = sisipkan(kon, sidik)
            if tetap != nama:
                raise GalatAplikasi(409, "Data berubah saat mengunggah. Coba lagi.")
    except BaseException:
        simpanan.hapus(nama)
        raise
    return nomor


def _catat(pengaturan: Pengaturan, simpanan: PenyimpananFoto, jpeg: bytes,
           sidik: str, sisipkan: Sisipkan) -> int:
    """Gagal menyimpan foto atau baris: tidak ada baris, dan fotonya dihapus.

    `penyimpanan.KUNCI` menjaga nama yang direncanakan tidak direbut unggahan lain.
    """
    with penyimpanan.KUNCI:
        nama = _rencanakan(pengaturan, sidik, sisipkan)
        try:
            return _simpan_lalu_catat(pengaturan, simpanan, nama, jpeg, sidik, sisipkan)
        except GalatPenyimpanan as galat:
            log.error("Foto tidak bisa disimpan: %s", galat)
            raise GalatAplikasi(503, "Foto belum bisa disimpan. Coba lagi.") from None
        except OSError as galat:
            log.error("Foto tidak bisa disimpan: %s", galat)
            raise GalatAplikasi(
                500, "Foto tidak bisa disimpan. Periksa ruang penyimpanan "
                     "lalu coba lagi.") from None


def terima_foto(pengaturan: Pengaturan, simpanan: PenyimpananFoto, berkas: UploadFile,
                sisipkan: Sisipkan) -> tuple[int, bytes]:
    """Validasi, simpan foto, dan buat catatannya. Mengembalikan (id, jpeg)."""
    isi = _baca_berkas(berkas)
    try:
        jpeg = foto.proses_foto(isi)
    except foto.FotoTidakValid as galat:
        raise GalatAplikasi(422, str(galat)) from None
    except foto.FotoSibuk as galat:
        raise GalatAplikasi(503, str(galat)) from None
    sidik = hashlib.sha256(isi).hexdigest()
    return _catat(pengaturan, simpanan, jpeg, sidik, sisipkan), jpeg


def baca_draf(pembaca, jpeg: bytes, pengaturan: Pengaturan, transport, siapkan=None):
    """Mengembalikan (draf, None) atau (None, pesan) bila AI gagal.

    `siapkan` menerima foto resolusi penuh (mis. memotong ke lembar notanya).
    """
    try:
        gambar = siapkan(jpeg, pengaturan, transport) if siapkan else jpeg
        return pembaca(foto.kecilkan(gambar), pengaturan, transport), None
    except GagalBaca as galat:
        log.warning("Baca foto gagal: %s", galat)
        return None, PESAN_AI_GAGAL


def kirim_foto(simpanan: PenyimpananFoto, relatif: str | None) -> Response:
    """Foto selalu lewat aplikasi, tidak pernah lewat tautan ke penyimpanan."""
    try:
        isi = simpanan.ambil(relatif) if relatif else None
    except GalatPenyimpanan as galat:
        log.error("Foto tidak bisa diambil: %s", galat)
        raise GalatAplikasi(503, "Foto belum bisa diambil. Coba lagi.") from None
    if isi is None:
        raise tidak_ditemukan("Foto")
    return Response(isi, media_type="image/jpeg")


@router.get("/api/foto/{jenis}/{nomor}")
def ambil_foto(permintaan: Request, jenis: Tabel, nomor: NomorJalur) -> Response:
    keadaan = permintaan.app.state
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        ada = kon.execute(f"SELECT foto FROM {jenis} WHERE id = ?", (nomor,)).fetchone()
    return kirim_foto(keadaan.simpanan, ada["foto"] if ada else None)
