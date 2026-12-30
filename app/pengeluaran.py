"""Data pengeluaran (bukti bayar, ongkir, dan jasa) serta surat jalan."""

import sqlite3
from collections.abc import Sequence
from typing import Literal

from app.galat import GalatAplikasi, tidak_ditemukan
from app.uang import PENGELUARAN
from app.waktu import sekarang

Jenis = Literal["bayar", "ongkir"]
SEBUTAN = {"bayar": "Bukti bayar", "ongkir": "Ongkir", "jasa": "Jasa"}
_KOLOM = ("id", "nota_id", "jenis", "urutan", "cara", "nominal", "tanggal",
          "penerima", "pembayaran_id", "tanggal_reimburse")


def _ke_dict(r: sqlite3.Row) -> dict:
    return {**{k: r[k] for k in _KOLOM},
            "otomatis": bool(r["otomatis"]), "diperiksa": bool(r["diperiksa"]),
            "layak": bool(r["layak"]), "ada_foto": r["foto"] is not None}


def muat(kon: sqlite3.Connection, nota_ids: Sequence[int]) -> dict[int, list[dict]]:
    """Pengeluaran tiap nota: bukti bayar menurut urutan, lalu ongkir."""
    tanda = ",".join("?" * len(nota_ids))
    hasil: dict[int, list[dict]] = {nomor: [] for nomor in nota_ids}
    for r in kon.execute(
            f"SELECT * FROM {PENGELUARAN} WHERE nota_id IN ({tanda}) "
            "ORDER BY jenis, urutan", tuple(nota_ids)):
        hasil[r["nota_id"]] = [*hasil[r["nota_id"]], _ke_dict(r)]
    return hasil


def _status_lepas(r: sqlite3.Row) -> str:
    if not r["diperiksa"]:
        return "perlu_dicek"
    return "belum" if r["pembayaran_id"] is None else "sudah"


def _muat_lepas(kon: sqlite3.Connection, syarat: str, nilai: tuple = ()) -> list[dict]:
    """Ongkir tanpa nota dan jasa. `syarat` hanya potongan SQL tetap dari modul ini."""
    return [{**_ke_dict(r), "nama": r["nama"], "catatan": r["catatan"],
             "status": _status_lepas(r)}
            for r in kon.execute(
                f"SELECT * FROM {PENGELUARAN} WHERE nota_id IS NULL AND {syarat} "
                "ORDER BY tanggal IS NULL, tanggal, id", nilai)]


def daftar_lepas(kon: sqlite3.Connection, jenis: str) -> list[dict]:
    return _muat_lepas(kon, "jenis = ?", (jenis,))


def lepas_milik(kon: sqlite3.Connection, pembayaran_id: int) -> list[dict]:
    return _muat_lepas(kon, "pembayaran_id = ?", (pembayaran_id,))


def ambil_lepas(kon: sqlite3.Connection, nomor: int, jenis: str | None = None) -> dict:
    """`jenis` None: ongkir maupun jasa."""
    hasil = _muat_lepas(kon, "id = ?1 AND (?2 IS NULL OR jenis = ?2)", (nomor, jenis))
    if not hasil:
        raise tidak_ditemukan(SEBUTAN.get(jenis, "Pengeluaran"))
    return hasil[0]


def muat_surat_jalan(kon: sqlite3.Connection,
                     nota_ids: Sequence[int]) -> dict[int, dict]:
    tanda = ",".join("?" * len(nota_ids))
    return {r["nota_id"]: {"dibuat": r["dibuat"]} for r in kon.execute(
        f"SELECT nota_id, dibuat FROM surat_jalan WHERE nota_id IN ({tanda})",
        tuple(nota_ids))}


def pastikan_nota(kon: sqlite3.Connection, nota_id: int) -> None:
    if kon.execute("SELECT 1 FROM nota WHERE id = ?", (nota_id,)).fetchone() is None:
        raise tidak_ditemukan("Pembelian")


def cari_terbuka(kon: sqlite3.Connection, nomor: int) -> sqlite3.Row:
    """Pengeluaran yang masih boleh diubah atau dihapus lewat permintaan pengguna."""
    r = kon.execute("SELECT * FROM pengeluaran WHERE id = ?", (nomor,)).fetchone()
    if r is None:
        raise tidak_ditemukan("Pengeluaran")
    if r["pembayaran_id"] is not None:
        raise GalatAplikasi(
            409, "Pengeluaran ini sudah direimburse. Batalkan dulu pasangannya.")
    if r["otomatis"]:
        raise GalatAplikasi(
            409, "Ini dibuat otomatis dari nota. Ubah notanya, atau unggah bukti bayar.")
    return r


def selaraskan_otomatis(kon: sqlite3.Connection, nota_id: int) -> None:
    """Nota diperiksa tanpa bukti bayar dianggap dibayar penuh: satu pengeluaran.

    Nota yang dipotong deposit diperlakukan seperti sudah berbukti.
    Yang sudah direimburse tidak pernah disentuh; pemanggil menolaknya lebih dulu.
    """
    nota = kon.execute(
        "SELECT total, tanggal, diperiksa, potong_deposit FROM nota WHERE id = ?",
        (nota_id,)).fetchone()
    berbukti = kon.execute(
        "SELECT 1 FROM pengeluaran WHERE nota_id = ? AND jenis = 'bayar' "
        "AND otomatis = 0", (nota_id,)).fetchone()
    if berbukti or nota["potong_deposit"] or not nota["diperiksa"]:
        kon.execute(
            "DELETE FROM pengeluaran WHERE nota_id = ? AND otomatis = 1 "
            "AND pembayaran_id IS NULL", (nota_id,))
        return
    kon.execute(
        "INSERT INTO pengeluaran (nota_id, jenis, urutan, cara, otomatis, nominal, "
        "tanggal, diperiksa, dibuat) VALUES (?, 'bayar', 0, 'tunai', 1, ?, ?, 1, ?) "
        "ON CONFLICT (nota_id, jenis, urutan) DO UPDATE "
        "SET nominal = excluded.nominal, tanggal = excluded.tanggal "
        "WHERE pembayaran_id IS NULL",
        (nota_id, nota["total"], nota["tanggal"], sekarang()))


def ada_yang_direimburse(kon: sqlite3.Connection, nota_id: int) -> bool:
    return kon.execute(
        "SELECT 1 FROM pengeluaran WHERE nota_id = ? AND pembayaran_id IS NOT NULL",
        (nota_id,)).fetchone() is not None


def daftar_foto(kon: sqlite3.Connection, nota_id: int) -> list[str]:
    """Foto surat jalan dan semua pengeluaran satu nota."""
    return [r[0] for r in kon.execute(
        "SELECT foto FROM pengeluaran WHERE nota_id = ?1 AND foto IS NOT NULL "
        "UNION ALL SELECT foto FROM surat_jalan WHERE nota_id = ?1", (nota_id,))]
