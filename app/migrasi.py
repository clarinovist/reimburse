"""Siapkan database dan pindahkan data versi lama (PRAGMA user_version)."""

import hashlib
import logging
import sqlite3
from pathlib import Path

from app import cadangan, db, pengeluaran, penyimpanan
from app.config import Pengaturan

log = logging.getLogger("reimburse")

VERSI = 3
# Database berisi disalin ke sini sebelum bentuknya diubah. Tidak pernah ditimpa.
NAMA_SALINAN = "reimburse.sebelum-v3.sqlite3"
_SEMUA_FOTO = (
    "SELECT foto FROM nota UNION ALL SELECT foto FROM pembayaran "
    "UNION ALL SELECT foto FROM surat_jalan UNION ALL SELECT foto FROM uang_deposit "
    "UNION ALL SELECT foto FROM pengeluaran WHERE foto IS NOT NULL"
)
_KOLOM_NOTA = "id, toko, tanggal, total, foto, sha256, diperiksa, dibuat"
# `catatan` belum ada di versi 1.
_KOLOM_PENGELUARAN = (
    "id", "nota_id", "jenis", "urutan", "cara", "otomatis", "nominal", "tanggal",
    "penerima", "foto", "sha256", "diperiksa", "dibuat", "catatan",
)
_CATAT_PENGGANTIAN = (
    "INSERT INTO penggantian (pembayaran_id, pengeluaran_id, nominal) ")


def _pindahkan_satu(kon: sqlite3.Connection, folder: Path, tabel: str,
                    nomor: int, lama: str, baru: str) -> None:
    """Salin satu foto ke tempat barunya. Foto yang hilang: path lama dipertahankan."""
    sumber = penyimpanan.jalur_aman(folder, lama)
    if sumber is None or not sumber.is_file():
        log.warning("Foto lama %s (%s %s) tidak ditemukan.", lama, tabel, nomor)
        return
    penyimpanan.tulis(folder, baru, sumber.read_bytes())
    kon.execute(f"UPDATE {tabel} SET foto = ? WHERE id = ?", (baru, nomor))


def _kolom(kon: sqlite3.Connection, tabel: str) -> set[str]:
    """Kosong bila tabelnya belum ada."""
    return {r["name"] for r in kon.execute(f"PRAGMA table_info({tabel})")}


def _nota_versi_lama(kon: sqlite3.Connection) -> bool:
    """Database versi pertama mencatat pasangan langsung di `nota`."""
    return "pembayaran_id" in _kolom(kon, "nota")


def _bangun_ulang(kon: sqlite3.Connection, tabel: str, templat: str,
                  kolom: str) -> None:
    """Ganti bentuk tabel tanpa mengubah isi dan nomornya.

    Harus dipanggil dengan foreign key mati, supaya baris anak tidak ikut terhapus.
    """
    urutan = kon.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = ?", (tabel,)).fetchone()
    kon.execute(templat.format(nama=f"{tabel}_baru"))
    kon.execute(f"INSERT INTO {tabel}_baru ({kolom}) SELECT {kolom} FROM {tabel}")
    kon.execute(f"DROP TABLE {tabel}")
    kon.execute(f"ALTER TABLE {tabel}_baru RENAME TO {tabel}")
    if urutan:
        # Nomor yang pernah dipakai tidak boleh dipakai lagi (nama folder foto).
        kon.execute("DELETE FROM sqlite_sequence WHERE name = ?", (tabel,))
        kon.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
                    (tabel, urutan["seq"]))


def _bangun_ulang_nota(kon: sqlite3.Connection) -> list[tuple[int, int]]:
    """Buang kolom `pembayaran_id` (terikat CHECK, jadi tabel harus dibangun ulang).

    Mengembalikan pasangan lama (pembayaran_id, nota_id).
    """
    pasangan = [(r["pembayaran_id"], r["id"]) for r in kon.execute(
        "SELECT id, pembayaran_id FROM nota WHERE pembayaran_id IS NOT NULL")]
    _bangun_ulang(kon, "nota", db.TABEL_NOTA, _KOLOM_NOTA)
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
        _CATAT_PENGGANTIAN + "SELECT ?, id, nominal FROM pengeluaran "
        "WHERE nota_id = ? AND otomatis = 1", pasangan)
    if folder is None:
        return
    for tabel, jalur_baru in (("nota", penyimpanan.jalur_pembelian),
                              ("pembayaran", penyimpanan.jalur_reimburse)):
        for r in kon.execute(f"SELECT id, foto FROM {tabel} ORDER BY id").fetchall():
            _pindahkan_satu(kon, folder, tabel, r["id"], r["foto"], jalur_baru(r["id"]))


def _ke_versi_2(kon: sqlite3.Connection) -> None:
    """Kolom deposit di `nota`. Jalur dari versi 0 sudah memilikinya."""
    ada = _kolom(kon, "nota")
    for nama, definisi in db.KOLOM_DEPOSIT.items():
        if nama not in ada:
            kon.execute(f"ALTER TABLE nota ADD COLUMN {nama} {definisi}")


def _bangun_ulang_pengeluaran(kon: sqlite3.Connection) -> list[tuple[int, int, int]]:
    """Ganti `pengeluaran` versi 1 atau 2 ke bentuk sekarang.

    Mengembalikan pasangan lama (pembayaran_id, pengeluaran_id, nominal penuh), dibaca
    sebelum kolomnya hilang. Jalur dari versi 0 tidak punya apa pun untuk dipindah.
    """
    ada = _kolom(kon, "pengeluaran")
    if "pembayaran_id" not in ada:
        return []
    pasangan = [tuple(r) for r in kon.execute(
        "SELECT pembayaran_id, id, nominal FROM pengeluaran "
        "WHERE pembayaran_id IS NOT NULL")]
    kolom = ", ".join(k for k in _KOLOM_PENGELUARAN if k in ada)
    _bangun_ulang(kon, "pengeluaran", db.TABEL_PENGELUARAN, kolom)
    return pasangan


def _ke_versi_3(kon: sqlite3.Connection) -> None:
    """Pasangan pindah dari kolom `pengeluaran` ke tabel `penggantian`.

    Pengeluaran juga boleh tanpa nota, dan punya `nama` untuk jasa.
    """
    pasangan = _bangun_ulang_pengeluaran(kon)
    db.buat_tabel(kon)
    kon.executemany(_CATAT_PENGGANTIAN + "VALUES (?, ?, ?)", pasangan)


def _salin_sebelum_migrasi(kon: sqlite3.Connection, pengaturan: Pengaturan) -> None:
    """Salin database yang sudah berisi. Gagal menyalin berarti migrasi tidak jalan.

    Dipanggil sebelum menulis apa pun, selagi kunci tulis dipegang `kon`.
    """
    tujuan = pengaturan.folder_data / NAMA_SALINAN
    if tujuan.exists() or not _kolom(kon, "nota"):
        return
    sementara = tujuan.with_name(f"{tujuan.name}.sementara")
    sementara.unlink(missing_ok=True)
    try:
        cadangan.salin(pengaturan.berkas_db, sementara)
        sementara.replace(tujuan)
    finally:
        sementara.unlink(missing_ok=True)


def _naikkan(kon: sqlite3.Connection, versi: int, folder: Path | None) -> None:
    if versi < 1:
        _ke_versi_1(kon, folder)
    _ke_versi_2(kon)
    _ke_versi_3(kon)
    if kon.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Migrasi dibatalkan: hubungan antar data rusak.")
    kon.execute(f"PRAGMA user_version = {VERSI:d}")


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
        versi = kon.execute("PRAGMA user_version").fetchone()[0]
        if versi < VERSI:
            _salin_sebelum_migrasi(kon, pengaturan)
            _naikkan(kon, versi, folder)
        else:
            db.buat_tabel(kon)
    if folder is not None:
        with db.buka(pengaturan.berkas_db) as kon:
            bersihkan_foto_datar(kon, folder)
