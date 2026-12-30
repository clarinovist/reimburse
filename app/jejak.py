"""Jejak siapa melakukan apa. Hanya ditambah, dan selalu di transaksi perubahannya.

Tanpa foreign key: jejak tetap ada walaupun catatannya sudah dihapus.
"""

import sqlite3
from collections.abc import Sequence

from app.waktu import sekarang


def catat(kon: sqlite3.Connection, akun: str, aksi: str, jenis: str, nomor: int, *,
          nota_id: int | None = None, pembayaran_id: int | None = None) -> None:
    kon.execute(
        "INSERT INTO jejak (waktu, akun, aksi, jenis, nomor, nota_id, pembayaran_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (sekarang(), akun, aksi, jenis, nomor, nota_id, pembayaran_id))


def catat_pasangan(kon: sqlite3.Connection, akun: str, aksi: str,
                   pembayaran_id: int) -> None:
    """Satu baris per pengeluaran yang kebagian, supaya tiap pembelian ikut tercatat.

    Panggil setelah memasang, atau sebelum membatalkan.
    """
    terpasang = kon.execute(
        "SELECT k.id, k.jenis, k.nota_id FROM penggantian g "
        "JOIN pengeluaran k ON k.id = g.pengeluaran_id "
        "WHERE g.pembayaran_id = ? ORDER BY k.id", (pembayaran_id,)).fetchall()
    for r in terpasang:
        catat(kon, akun, aksi, r["jenis"], r["id"], nota_id=r["nota_id"],
              pembayaran_id=pembayaran_id)


def _ringkas(r: sqlite3.Row) -> dict:
    return {"akun": r["akun"], "waktu": r["waktu"]}


def muat_nota(kon: sqlite3.Connection, nota_ids: Sequence[int]) -> dict[int, dict]:
    """Pengunggah tiap nota dan pengubah terakhirnya (None bila belum pernah)."""
    tanda = ",".join("?" * len(nota_ids))
    hasil = {nomor: {"diunggah": None, "diubah": None} for nomor in nota_ids}
    for r in kon.execute(
            f"SELECT * FROM jejak WHERE nota_id IN ({tanda}) ORDER BY id",
            tuple(nota_ids)):
        unggahan_nota = (r["aksi"], r["jenis"]) == ("unggah", "nota")
        kunci = "diunggah" if unggahan_nota else "diubah"
        hasil[r["nota_id"]] = {**hasil[r["nota_id"]], kunci: _ringkas(r)}
    return hasil
