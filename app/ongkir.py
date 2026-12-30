"""API ongkir tanpa nota. Ubah, hapus, dan fotonya lewat /api/pengeluaran."""

from fastapi import APIRouter, Request, UploadFile

from app import lepas
from app.akses import pelaku
from app.pengeluaran_api import IsiPengeluaran
from app.unggah import NomorJalur

router = APIRouter()


@router.get("/api/ongkir")
def lihat_daftar(permintaan: Request) -> list[dict]:
    return lepas.daftar(permintaan, "ongkir")


@router.get("/api/ongkir/{nomor}")
def lihat_satu(permintaan: Request, nomor: NomorJalur) -> dict:
    return lepas.ambil(permintaan, "ongkir", nomor)


@router.post("/api/ongkir", status_code=201)
def unggah_ongkir(permintaan: Request, foto: UploadFile) -> dict:
    return lepas.unggah_bukti(permintaan, "ongkir", foto)


@router.post("/api/ongkir/tunai", status_code=201)
def catat_tunai(permintaan: Request, isi: IsiPengeluaran) -> dict:
    berkas_db = permintaan.app.state.pengaturan.berkas_db
    return lepas.tambah_tunai(berkas_db, "ongkir", isi, pelaku(permintaan))
