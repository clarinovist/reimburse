"""Siapa yang sedang memakai aplikasi, dan apa yang hanya boleh dilakukan admin."""

from dataclasses import dataclass

from fastapi import APIRouter, Request

from app.galat import GalatAplikasi

AKUN_LOKAL = "lokal"
PERAN_ADMIN = "admin"
# Akun yang di Shelly tidak punya halaman lain, jadi keluarnya dari sini.
PERAN_KHUSUS = "reimburse"
# Selain semua DELETE: (metode, pola rute) yang hanya boleh dijalankan admin.
RUTE_ADMIN = frozenset({("POST", "/api/pembayaran/{nomor}/batal")})

router = APIRouter()


@dataclass(frozen=True)
class Identitas:
    akun: str
    admin: bool
    # None di mode lokal: tidak ada token yang perlu dikirim.
    csrf: str | None
    khusus: bool = False


LOKAL = Identitas(AKUN_LOKAL, True, None)


def pelaku(permintaan: Request) -> str:
    """Nama akun yang dicatat di jejak."""
    return permintaan.state.identitas.akun


def jaga_hak(permintaan: Request) -> None:
    """Satu-satunya tempat hak admin ditegakkan; dipasang untuk semua rute.

    Keputusan diambil dari rute yang benar-benar terpilih, bukan dari teks alamatnya.
    """
    pola = getattr(permintaan.scope.get("route"), "path", None)
    if permintaan.method != "DELETE" and (permintaan.method, pola) not in RUTE_ADMIN:
        return
    identitas = getattr(permintaan.state, "identitas", None)
    if identitas is None or not identitas.admin:
        raise GalatAplikasi(403, "Hanya admin yang bisa menghapus atau membatalkan.")


@router.get("/api/sehat")
def sehat() -> dict:
    return {"ok": True}


@router.get("/api/saya")
def saya(permintaan: Request) -> dict:
    identitas = permintaan.state.identitas
    mode = "server" if permintaan.app.state.pengaturan.server else "lokal"
    return {"akun": identitas.akun, "admin": identitas.admin,
            "csrf": identitas.csrf, "mode": mode, "khusus": identitas.khusus}
