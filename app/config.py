"""Pengaturan aplikasi dan kunci API."""

import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("reimburse")

AKAR = Path(__file__).resolve().parent.parent
MODEL_BAWAAN = "deepseek/deepseek-v4.1-flash-1214"
ALAMAT_IKAT = "127.0.0.1"
PORT = 8090
MODE_LOKAL = "lokal"
MODE_SERVER = "server"
_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
# Semuanya wajib ada di mode server; tidak ada nilai bawaan.
_WAJIB_SERVER = (
    "REIMBURSE_ASAL", "SHELLY_ME_URL", "R2_ENDPOINT", "R2_BUCKET",
    "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "OPENROUTER_API_KEY",
)
_POLA_ASAL = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?")


class GalatKonfigurasi(RuntimeError):
    """Pesannya hanya menyebut nama variabel, tidak pernah isinya."""


def _berkas_kunci_bawaan() -> Path:
    return Path.home() / ".config" / "openrouter" / "key"


@dataclass(frozen=True)
class PengaturanServer:
    asal: str
    shelly_me_url: str
    r2_endpoint: str
    r2_bucket: str
    r2_access_key_id: str = field(repr=False)
    r2_secret_access_key: str = field(repr=False)


@dataclass(frozen=True)
class Pengaturan:
    folder_data: Path
    berkas_kunci: Path = field(default_factory=_berkas_kunci_bawaan)
    kunci_env: str | None = field(default=None, repr=False)
    model: str = MODEL_BAWAAN
    # None berarti mode lokal.
    server: PengaturanServer | None = None

    @property
    def berkas_db(self) -> Path:
        return self.folder_data / "reimburse.sqlite3"

    @property
    def folder_foto(self) -> Path:
        return self.folder_data / "foto"


def _alamat_sah(alamat: str, boleh_http: frozenset[str]) -> bool:
    """https ke mana saja; http hanya ke host di `boleh_http`."""
    try:
        bagian = urlsplit(alamat)
        host = bagian.hostname
    except ValueError:
        return False
    if not host:
        return False
    return bagian.scheme == "https" or (bagian.scheme == "http" and host in boleh_http)


def _asal_sah(asal: str) -> bool:
    """Persis seperti header Origin: tanpa garis miring atau path."""
    return _POLA_ASAL.fullmatch(asal) is not None and _alamat_sah(asal, _LOOPBACK)


def _muat_server(env: Mapping[str, str]) -> PengaturanServer:
    nilai = {nama: (env.get(nama) or "").strip() for nama in _WAJIB_SERVER}
    kosong = [nama for nama, isi in nilai.items() if not isi]
    if kosong:
        raise GalatKonfigurasi(f"Mode server: isi dulu {', '.join(kosong)}.")
    salah = [nama for nama, sah in (
        ("REIMBURSE_ASAL", _asal_sah(nilai["REIMBURSE_ASAL"])),
        ("SHELLY_ME_URL", _alamat_sah(nilai["SHELLY_ME_URL"], _LOOPBACK)),
        ("R2_ENDPOINT", _alamat_sah(nilai["R2_ENDPOINT"], frozenset())),
    ) if not sah]
    if salah:
        raise GalatKonfigurasi(f"Mode server: bentuk {', '.join(salah)} tidak sah.")
    return PengaturanServer(
        asal=nilai["REIMBURSE_ASAL"], shelly_me_url=nilai["SHELLY_ME_URL"],
        r2_endpoint=nilai["R2_ENDPOINT"], r2_bucket=nilai["R2_BUCKET"],
        r2_access_key_id=nilai["R2_ACCESS_KEY_ID"],
        r2_secret_access_key=nilai["R2_SECRET_ACCESS_KEY"])


def muat_pengaturan(env: Mapping[str, str] = os.environ) -> Pengaturan:
    """Mode yang tidak dikenal ditolak; tidak pernah turun diam-diam ke mode lokal."""
    mode = env.get("REIMBURSE_MODE", MODE_LOKAL)
    if mode not in (MODE_LOKAL, MODE_SERVER):
        raise GalatKonfigurasi("REIMBURSE_MODE harus 'lokal' atau 'server'.")
    return Pengaturan(
        folder_data=Path(env.get("REIMBURSE_DATA") or AKAR / "data"),
        kunci_env=env.get("OPENROUTER_API_KEY"),
        model=env.get("REIMBURSE_MODEL") or MODEL_BAWAAN,
        server=_muat_server(env) if mode == MODE_SERVER else None,
    )


def baca_kunci(pengaturan: Pengaturan) -> str | None:
    """Kunci dari env, lalu dari berkas. Isinya tidak pernah dicatat."""
    if (pengaturan.kunci_env or "").strip():
        return pengaturan.kunci_env.strip()
    try:
        return pengaturan.berkas_kunci.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError) as galat:
        log.warning("Berkas kunci tidak bisa dibaca: %s", type(galat).__name__)
        return None
