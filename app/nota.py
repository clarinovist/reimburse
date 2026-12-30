"""Nota: daftar, simpan hasil periksa, hapus."""

import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, UploadFile
from pydantic import (BaseModel, ConfigDict, Field, StrictBool, StrictInt,
                      field_validator)

from app import db, jejak, pemasok, pengeluaran, penyimpanan, rincian
from app.akses import AKUN_LOKAL, pelaku
from app.baca import MAKS_TOKO, DraftNota, baca_nota, potong_ke_kertas
from app.galat import GalatAplikasi, tidak_ditemukan
from app.nilai import MAKS_RUPIAH, banyak_sah, tanggal_sah
from app.peringatan import periksa_tanggal
from app.uang import NOTA_BERUANG, PENGELUARAN
from app.unggah import (NomorJalur, baca_draf, sisipkan_induk,
                        terima_foto)

router = APIRouter()

Status = Literal["perlu_dicek", "belum", "sudah"]
_PILIH = (f"SELECT n.*, s.nama AS nama_pemasok FROM {NOTA_BERUANG} n "
          "LEFT JOIN pemasok s ON s.id = n.pemasok_id")
_URUT = "ORDER BY n.tanggal IS NULL, n.tanggal, n.id"


class IsiBaris(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    nama: str = Field(min_length=1, max_length=rincian.MAKS_NAMA)
    banyak: str | None = None
    satuan: str | None = Field(None, max_length=rincian.MAKS_SATUAN)
    harga: StrictInt | None = Field(None, ge=0, le=MAKS_RUPIAH)
    subtotal: StrictInt | None = Field(None, ge=0, le=MAKS_RUPIAH)

    @field_validator("banyak")
    @classmethod
    def _banyak(cls, nilai: str | None) -> str | None:
        if not nilai:
            return None
        hasil = banyak_sah(nilai)
        if hasil is None:
            raise ValueError("banyak tidak valid")
        return hasil

    def jadi_baris(self) -> rincian.Baris:
        return rincian.Baris(self.nama, self.banyak, self.satuan or None,
                             self.harga, self.subtotal)


class IsiNota(BaseModel):
    """Menyimpan butuh total dan tanggal; toko boleh kosong."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    toko: str = Field("", max_length=MAKS_TOKO)
    tanggal: str
    total: StrictInt = Field(gt=0, le=MAKS_RUPIAH)
    rincian: list[IsiBaris] = Field(max_length=rincian.MAKS_BARIS)

    @field_validator("tanggal")
    @classmethod
    def _tanggal(cls, nilai: str) -> str:
        if tanggal_sah(nilai) is None:
            raise ValueError("tanggal tidak valid")
        return nilai


class IsiLunas(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    anggap_lunas: StrictBool


def _peringatan(r: sqlite3.Row, baris: list[rincian.Baris]) -> list[dict]:
    lebih = []
    if r["sisa"] is not None and r["sisa"] < 0:
        lebih = [{"jenis": "lebih", "beda": -r["sisa"],
                  "pesan": "Transfer lebih dari total nota"}]
    return [*rincian.periksa_hitungan(baris, r["total"]),
            *periksa_tanggal(r["tanggal"]), *lebih]


def _ke_dict(r: sqlite3.Row, baris: list[rincian.Baris], keluar: list[dict],
             surat_jalan: dict | None, riwayat: dict) -> dict:
    kolom = ("id", "toko", "tanggal", "total", "status", "dibuat", "dibayar", "sisa",
             "belum_diganti", "sudah_diganti", "potong_deposit")
    supplier = None if r["pemasok_id"] is None else {
        "id": r["pemasok_id"], "nama": r["nama_pemasok"]}
    return {
        **{k: r[k] for k in kolom},
        "diperiksa": bool(r["diperiksa"]),
        "anggap_lunas": bool(r["anggap_lunas"]),
        "lunas": bool(r["lunas"]),
        "pemasok": supplier,
        "tanggal_reimburse": r["tanggal_terakhir"] if r["status"] == "sudah" else None,
        "pengeluaran": keluar,
        "surat_jalan": surat_jalan,
        "jejak": riwayat,
        "rincian": [asdict(b) for b in baris],
        "peringatan": _peringatan(r, baris),
    }


def _susun(kon: sqlite3.Connection, syarat: str, nilai: tuple = ()) -> list[dict]:
    """`syarat` hanya potongan SQL tetap dari modul ini; nilai lewat parameter."""
    semua = kon.execute(f"{_PILIH} WHERE {syarat} {_URUT}", nilai).fetchall()
    nomor = [r["id"] for r in semua]
    baris, keluar = rincian.muat(kon, nomor), pengeluaran.muat(kon, nomor)
    surat = pengeluaran.muat_surat_jalan(kon, nomor)
    riwayat = jejak.muat_nota(kon, nomor)
    return [_ke_dict(r, baris[r["id"]], keluar[r["id"]], surat.get(r["id"]),
                     riwayat[r["id"]])
            for r in semua]


def daftar(kon: sqlite3.Connection, status: Status | None = None) -> list[dict]:
    return _susun(kon, "?1 IS NULL OR n.status = ?1", (status,))


def milik_pembayaran(kon: sqlite3.Connection, pembayaran_id: int) -> list[dict]:
    return _susun(
        kon, "n.id IN (SELECT k.nota_id FROM penggantian g "
             "JOIN pengeluaran k ON k.id = g.pengeluaran_id WHERE g.pembayaran_id = ?)",
        (pembayaran_id,))


def ambil(kon: sqlite3.Connection, nomor: int) -> dict:
    hasil = _susun(kon, "n.id = ?", (nomor,))
    if not hasil:
        raise tidak_ditemukan("Nota")
    return hasil[0]


def _tolak_bila_terkunci(kon: sqlite3.Connection, nomor: int) -> None:
    ambil(kon, nomor)
    if pengeluaran.ada_yang_direimburse(kon, nomor):
        raise GalatAplikasi(
            409, "Sebagian pembelian ini sudah direimburse. "
                 "Batalkan dulu pasangannya.")


def isi_draf(berkas_db: Path, nomor: int, draf: DraftNota) -> None:
    """Isian AI hanya masuk selama nota belum diperiksa pengguna."""
    with db.transaksi(berkas_db) as kon:
        ubah = kon.execute(
            "UPDATE nota SET toko = ?, tanggal = ?, total = ? "
            "WHERE id = ? AND diperiksa = 0",
            (draf.toko, draf.tanggal, draf.total, nomor),
        )
        if ubah.rowcount:
            rincian.ganti(kon, nomor, draf.rincian)


def simpan(berkas_db: Path, nomor: int, isi: IsiNota,
           akun: str = AKUN_LOKAL) -> dict:
    with db.transaksi(berkas_db) as kon:
        _tolak_bila_terkunci(kon, nomor)
        total_lama = kon.execute(
            "SELECT total FROM nota WHERE id = ?", (nomor,)).fetchone()["total"]
        kon.execute(
            "UPDATE nota SET toko = ?, tanggal = ?, total = ?, diperiksa = 1 "
            "WHERE id = ?",
            (isi.toko, isi.tanggal, isi.total, nomor),
        )
        if isi.total != total_lama:
            pemasok.kecilkan_potongan(kon, nomor)
        rincian.ganti(kon, nomor, [b.jadi_baris() for b in isi.rincian])
        pengeluaran.selaraskan_otomatis(kon, nomor)
        jejak.catat(kon, akun, "ubah", "nota", nomor, nota_id=nomor)
        return ambil(kon, nomor)


def atur_lunas(berkas_db: Path, nomor: int, anggap_lunas: bool,
               akun: str = AKUN_LOKAL) -> dict:
    """Untuk selisih kecil; tidak menambah pengeluaran, jadi tidak pernah terkunci."""
    with db.transaksi(berkas_db) as kon:
        ambil(kon, nomor)
        kon.execute("UPDATE nota SET anggap_lunas = ? WHERE id = ?",
                    (int(anggap_lunas), nomor))
        aksi = "lunas" if anggap_lunas else "batal-lunas"
        jejak.catat(kon, akun, aksi, "nota", nomor, nota_id=nomor)
        return ambil(kon, nomor)


def ringkasan(kon: sqlite3.Connection) -> dict:
    """Talangan deposit ikut ditagih; uang titipan yang masih dipegang tidak."""
    total = kon.execute(
        f"SELECT COALESCE(SUM(belum_diganti), 0) FROM {PENGELUARAN}").fetchone()[0]
    talangan, pegang = pemasok.jumlah_titipan(kon)
    jumlah = dict(kon.execute(
        f"SELECT status, COUNT(*) FROM {NOTA_BERUANG} GROUP BY status").fetchall())
    return {"total_belum": total + talangan, "jumlah_belum": jumlah.get("belum", 0),
            "jumlah_perlu_dicek": jumlah.get("perlu_dicek", 0),
            "talangan_deposit": talangan, "pegang_deposit": pegang}


@router.get("/api/ringkasan")
def lihat_ringkasan(permintaan: Request) -> dict:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return ringkasan(kon)


@router.get("/api/nota")
def lihat_daftar(permintaan: Request, status: Status | None = None) -> list[dict]:
    with db.buka(permintaan.app.state.pengaturan.berkas_db) as kon:
        return daftar(kon, status)


@router.post("/api/nota", status_code=201)
def unggah_nota(permintaan: Request, foto: UploadFile) -> dict:
    keadaan = permintaan.app.state
    nomor, jpeg = terima_foto(
        keadaan.pengaturan, keadaan.simpanan, foto,
        sisipkan_induk("nota", penyimpanan.jalur_pembelian, pelaku(permintaan)))
    draf, pesan = baca_draf(baca_nota, jpeg, keadaan.pengaturan, keadaan.transport,
                            siapkan=potong_ke_kertas)
    if draf:
        isi_draf(keadaan.pengaturan.berkas_db, nomor, draf)
    with db.buka(keadaan.pengaturan.berkas_db) as kon:
        return {**ambil(kon, nomor), "pesan": pesan}


@router.put("/api/nota/{nomor}")
def simpan_nota(permintaan: Request, nomor: NomorJalur, isi: IsiNota) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return simpan(berkas_db, nomor, isi, pelaku(permintaan))


@router.put("/api/nota/{nomor}/lunas")
def anggap_lunas(permintaan: Request, nomor: NomorJalur, isi: IsiLunas) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return atur_lunas(berkas_db, nomor, isi.anggap_lunas, pelaku(permintaan))


@router.delete("/api/nota/{nomor}")
def hapus_nota(permintaan: Request, nomor: NomorJalur) -> dict:
    keadaan, akun = permintaan.app.state, pelaku(permintaan)

    def buang(kon: sqlite3.Connection) -> list[str]:
        _tolak_bila_terkunci(kon, nomor)
        r = kon.execute("SELECT foto FROM nota WHERE id = ?", (nomor,)).fetchone()
        daftar = [r["foto"], *pengeluaran.daftar_foto(kon, nomor)]
        kon.execute("DELETE FROM nota WHERE id = ?", (nomor,))
        jejak.catat(kon, akun, "hapus", "nota", nomor, nota_id=nomor)
        return daftar

    penyimpanan.hapus_dengan_berkas(keadaan.pengaturan, keadaan.simpanan, buang)
    return {"id": nomor}
