"""Peringatan tanggal nota. Tidak pernah menghalangi simpan.

Sama dengan `periksaTanggal` di static/js/hitung.js (diuji bersama).
"""

from datetime import date

BATAS_HARI = 90
PESAN_TANGGAL = "Cek lagi tanggal dan tahunnya"


def hari_ini() -> date:
    return date.today()


def periksa_tanggal(tanggal: str | None, hari: date | None = None) -> list[dict]:
    """Di masa depan atau lebih dari BATAS_HARI lalu: tahunnya sering salah baca."""
    if not tanggal:
        return []
    selisih = ((hari or hari_ini()) - date.fromisoformat(tanggal)).days
    if 0 <= selisih <= BATAS_HARI:
        return []
    return [{"jenis": "tanggal", "tanggal": tanggal, "pesan": PESAN_TANGGAL}]
