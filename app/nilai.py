"""Pemeriksaan nilai dari luar (pengguna maupun AI). Tidak sah = None."""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import Field, StrictInt

MAKS_RUPIAH = 10_000_000_000
MAKS_ID = 2**62
MAKS_CATATAN = 500
TAHUN_MIN = 2000
TAHUN_MAKS = 2100

_POLA_TANGGAL = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_POLA_BANYAK = re.compile(r"[0-9]{1,9}(\.[0-9]{1,6})?")

# Nomor catatan pada body permintaan.
Nomor = Annotated[StrictInt, Field(ge=1, le=MAKS_ID)]


def tanggal_sah(nilai: object) -> str | None:
    """Tanggal `YYYY-MM-DD` yang ada di kalender."""
    if not isinstance(nilai, str) or not _POLA_TANGGAL.fullmatch(nilai):
        return None
    try:
        tahun = date.fromisoformat(nilai).year
    except ValueError:
        return None
    return nilai if TAHUN_MIN <= tahun <= TAHUN_MAKS else None


def rupiah_sah(nilai: object, minimum: int = 1) -> int | None:
    """Rupiah bulat. Float, teks, dan bool ditolak."""
    if type(nilai) is not int or not minimum <= nilai <= MAKS_RUPIAH:
        return None
    return nilai


def banyak_sah(nilai: object) -> str | None:
    """Jumlah atau berat positif sebagai teks desimal ('682.8'); tanpa float."""
    if type(nilai) is int or isinstance(nilai, Decimal):
        if not 0 < nilai <= MAKS_RUPIAH:
            return None
        nilai = format(Decimal(nilai).normalize(), "f")
    if not isinstance(nilai, str) or not _POLA_BANYAK.fullmatch(nilai):
        return None
    angka = Decimal(nilai)
    return format(angka.normalize(), "f") if angka > 0 else None
