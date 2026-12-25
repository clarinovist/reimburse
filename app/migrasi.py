"""Siapkan database dan pindahkan data versi lama (PRAGMA user_version)."""

import hashlib
import logging
import sqlite3
from pathlib import Path

from app import db, pengeluaran, penyimpanan
from app.config import Pengaturan

log = logging.getLogger("reimburse")

VERSI = 1
_SEMUA_FOTO = (
    "SELECT foto FROM nota UNION ALL SELECT foto FROM pembayaran "
    "UNION ALL SELECT foto FROM surat_jalan "
    "UNION ALL SELECT foto FROM pengeluaran WHERE foto IS NOT NULL"
)
_KOLOM_NOTA = "id, toko, tanggal, total, foto, sha256, diperiksa, dibuat"


def _pindahkan_satu(kon: sqlite3.Connection, folder: Path, tabel: str,
                    nomor: int, lama: str, baru: str) -> None:
    """Salin satu foto ke tempat barunya. Foto yang hilang: path lama dipertahankan."""
    sumber = penyimpanan.jalur_aman(folder, lama)
    if sumber is None or not sumber.is_file():
        log.warning("Foto lama %s (%s %s) tidak ditemukan.", lama, tabel, nomor)
        return
    penyimpanan.tulis(folder, baru, sumber.read_bytes())
    kon.execute(f"UPDATE {tabel} SET foto = ? WHERE id = ?", (baru, nomor))


def _nota_versi_lama(kon: sqlite3.Connection) -> bool:
    """Database versi pertama mencatat pasangan langsung di `nota`."""
    return any(r["name"] == "pembayaran_id"
               for r in kon.execute("PRAGMA table_info(nota)"))


def _bangun_ulang_nota(kon: sqlite3.Connection) -> list[tuple[int, int]]:
    """Buang kolom `pembayaran_id` (terikat CHECK, jadi tabel harus dibangun ulang).

    Mengembalikan pasangan lama (pembayaran_id, nota_id). Harus dipanggil dengan
    foreign key mati, supaya `barang` tidak ikut terhapus.
    """
    pasangan = [(r["pembayaran_id"], r["id"]) for r in kon.execute(
        "SELECT id, pembayaran_id FROM nota WHERE pembayaran_id IS NOT NULL")]
    urutan = kon.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = 'nota'").fetchone()
    kon.execute(db.TABEL_NOTA.format(nama="nota_baru"))
    kon.execute(
        f"INSERT INTO nota_baru ({_KOLOM_NOTA}) SELECT {_KOLOM_NOTA} FROM nota")
    kon.execute("DROP TABLE nota")
    kon.execute("ALTER TABLE nota_baru RENAME TO nota")
    if urutan:
        # Nomor yang pernah dipakai tidak boleh dipakai lagi (nama folder foto).
        kon.execute("DELETE FROM sqlite_sequence WHERE name = 'nota'")
        kon.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('nota', ?)",
                    (urutan["seq"],))
    return pasangan


def _ke_versi_1(kon: sqlite3.Connection, folder: Path | None) -> None:
    """Pasangan pindah ke pengeluaran otomatis; foto datar pindah ke folder.

    `folder` None (foto di R2): hanya database yang dimigrasi.
    """
    pasangan = _bangun_ulang_nota(kon) if _nota_versi_lama(kon) else []
    db.buat_tabel(kon)
    for r in kon.execute("SELECT id FROM nota WHERE diperiksa = 1").fetchall():
        pengeluaran.selaraskan_otomatis(kon, r["id"])
    kon.executemany(
        "UPDATE pengeluaran SET pembayaran_id = ? WHERE nota_id = ? AND otomatis = 1",
        pasangan)
    if folder is None:
        return
    for tabel, jalur_baru in (("nota", penyimpanan.jalur_pembelian),
                              ("pembayaran", penyimpanan.jalur_reimburse)):
        for r in kon.execute(f"SELECT id, foto FROM {tabel} ORDER BY id").fetchall():
            _pindahkan_satu(kon, folder, tabel, r["id"], r["foto"], jalur_baru(r["id"]))


def _sidik(berkas: Path) -> str:
    return hashlib.sha256(berkas.read_bytes()).hexdigest()


def bersihkan_foto_datar(kon: sqlite3.Connection, folder: Path) -> None:
    """Hapus foto datar lama yang salinan persisnya sudah tercatat di folder baru.

    Dipanggil setiap mulai, jadi penghapusan yang terputus dilanjutkan.
    """
    datar = [p for p in folder.glob("*.jpg") if p.is_file()]
    if not datar:
        return
    tercatat = {r[0] for r in kon.execute(_SEMUA_FOTO)}
    baru = (penyimpanan.jalur_aman(folder, r) for r in tercatat if "/" in r)
    salinan = {_sidik(j) for j in baru if j is not None and j.is_file()}
    for berkas in datar:
        if berkas.name not in tercatat and _sidik(berkas) in salinan:
            berkas.unlink()


def siapkan(pengaturan: Pengaturan) -> None:
    """Buat tabel dan migrasi dalam satu transaksi; aman diulang bila terputus."""
    folder = None if pengaturan.server else pengaturan.folder_foto
    (folder or pengaturan.folder_data).mkdir(parents=True, exist_ok=True)
    with db.transaksi(pengaturan.berkas_db, kunci_asing=False) as kon:
        if kon.execute("PRAGMA user_version").fetchone()[0] < VERSI:
            _ke_versi_1(kon, folder)
            if kon.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Migrasi dibatalkan: hubungan antar data rusak.")
            kon.execute(f"PRAGMA user_version = {VERSI:d}")
        else:
            db.buat_tabel(kon)
    if folder is not None:
        with db.buka(pengaturan.berkas_db) as kon:
            bersihkan_foto_datar(kon, folder)
