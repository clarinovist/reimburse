"""Rincian per baris barang: simpan, muat, dan periksa hitungannya."""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

MAKS_BARIS = 100
MAKS_NAMA = 200
MAKS_SATUAN = 20


@dataclass(frozen=True)
class Baris:
    nama: str
    banyak: str | None
    satuan: str | None
    harga: int | None
    subtotal: int | None


def _selisih(nomor: int | None, hasil: int, tertulis: int) -> dict | None:
    if hasil == tertulis:
        return None
    return {"baris": nomor, "hasil": hasil, "tertulis": tertulis,
            "beda": abs(hasil - tertulis)}


def _periksa_baris(nomor: int, baris: Baris) -> dict | None:
    if baris.banyak is None or baris.harga is None or baris.subtotal is None:
        return None
    hasil = (Decimal(baris.banyak) * baris.harga).quantize(
        Decimal(1), rounding=ROUND_HALF_UP)
    return _selisih(nomor, int(hasil), baris.subtotal)


def periksa_hitungan(rincian: Sequence[Baris], total: int | None) -> list[dict]:
    """Peringatan saja; nilai kosong tidak diperiksa."""
    temuan = [_periksa_baris(n, b) for n, b in enumerate(rincian, start=1)]
    subtotal = [b.subtotal for b in rincian]
    if subtotal and total is not None and None not in subtotal:
        temuan.append(_selisih(None, sum(subtotal), total))
    return [t for t in temuan if t is not None]


def ganti(kon: sqlite3.Connection, nota_id: int, rincian: Sequence[Baris]) -> None:
    """Ganti seluruh rincian. Panggil di dalam transaksi."""
    kon.execute("DELETE FROM barang WHERE nota_id = ?", (nota_id,))
    kon.executemany(
        "INSERT INTO barang (nota_id, urutan, nama, banyak, satuan, harga, subtotal) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(nota_id, urutan, b.nama, b.banyak, b.satuan, b.harga, b.subtotal)
         for urutan, b in enumerate(rincian)],
    )


def muat(kon: sqlite3.Connection, nota_ids: Sequence[int]) -> dict[int, list[Baris]]:
    tanda = ",".join("?" * len(nota_ids))
    hasil: dict[int, list[Baris]] = {nomor: [] for nomor in nota_ids}
    for r in kon.execute(
            f"SELECT * FROM barang WHERE nota_id IN ({tanda}) ORDER BY nota_id, urutan",
            tuple(nota_ids)):
        hasil[r["nota_id"]].append(
            Baris(r["nama"], r["banyak"], r["satuan"], r["harga"], r["subtotal"]))
    return hasil
