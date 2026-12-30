"""API jasa (mis. jasa pilah). Ubah, hapus, dan fotonya lewat /api/pengeluaran."""

from fastapi import APIRouter, Request, UploadFile

from app import lepas
from app.akses import pelaku
from app.pengeluaran_api import IsiPengeluaran
from app.unggah import NomorJalur

router = APIRouter()


@router.get("/api/jasa")
def lihat_daftar(permintaan: Request) -> list[dict]:
    return lepas.daftar(permintaan, "jasa")


@router.get("/api/jasa/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    return lepas.ambil(permintaan, "jasa", nomor)


@router.post("/api/jasa", status_code=201)
def unggah_jasa(permintaan: Request, foto: UploadFile) -> dict:
    return lepas.unggah_bukti(permintaan, "jasa", foto)


@router.post("/api/jasa/tunai", status_code=201)
def catat_tunai(permintaan: Request, isi: IsiPengeluaran) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return lepas.tambah_tunai(berkas_db, "jasa", isi, pelaku(permintaan))
