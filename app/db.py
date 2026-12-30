"""Koneksi SQLite, transaksi, dan skema."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

BATAS_TUNGGU_KUNCI = 10

# Ditambahkan di versi 2. Migrasi memakai definisi yang sama untuk ALTER TABLE.
KOLOM_DEPOSIT = {
    "pemasok_id": "INTEGER REFERENCES pemasok (id)",
    "potong_deposit": "INTEGER NOT NULL DEFAULT 0 CHECK (potong_deposit >= 0 "
                      "AND (potong_deposit > 0) = (pemasok_id IS NOT NULL))",
}

# `{nama}` dipakai migrasi saat membangun ulang tabel.
TABEL_NOTA = """
CREATE TABLE IF NOT EXISTS {nama} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    toko TEXT NOT NULL DEFAULT '',
    tanggal TEXT,
    total INTEGER,
    foto TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    anggap_lunas INTEGER NOT NULL DEFAULT 0 CHECK (anggap_lunas IN (0, 1)),
    dibuat TEXT NOT NULL,
""" + "".join(f"    {k} {v},\n" for k, v in KOLOM_DEPOSIT.items()) + """\
    CHECK (diperiksa = 0 OR (total IS NOT NULL AND total > 0 AND tanggal IS NOT NULL))
)
"""

# nota_id kosong hanya untuk ongkir dan jasa yang berdiri sendiri.
TABEL_PENGELUARAN = """
CREATE TABLE IF NOT EXISTS {nama} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nota_id INTEGER REFERENCES nota (id) ON DELETE CASCADE,
    jenis TEXT NOT NULL CHECK (jenis IN ('bayar', 'ongkir', 'jasa')),
    urutan INTEGER NOT NULL,
    cara TEXT NOT NULL CHECK (cara IN ('transfer', 'tunai')),
    otomatis INTEGER NOT NULL DEFAULT 0 CHECK (otomatis IN (0, 1)),
    nominal INTEGER,
    tanggal TEXT,
    penerima TEXT NOT NULL DEFAULT '',
    foto TEXT,
    sha256 TEXT UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    dibuat TEXT NOT NULL,
    catatan TEXT NOT NULL DEFAULT '',
    nama TEXT NOT NULL DEFAULT '',
    UNIQUE (nota_id, jenis, urutan),
    CHECK (nota_id IS NOT NULL OR jenis IN ('ongkir', 'jasa')),
    CHECK (jenis <> 'jasa' OR nota_id IS NULL),
    CHECK ((foto IS NULL) = (cara = 'tunai')),
    CHECK ((foto IS NULL) = (sha256 IS NULL)),
    CHECK (jenis IN ('ongkir', 'jasa') OR cara = 'transfer' OR otomatis = 1),
    CHECK (otomatis = 0 OR (jenis = 'bayar' AND cara = 'tunai' AND urutan = 0)),
    CHECK (diperiksa = 0 OR (nominal IS NOT NULL AND nominal > 0 AND tanggal IS NOT NULL)),
    CHECK (jenis <> 'jasa' OR diperiksa = 0 OR nama <> '')
)
"""

# `penggantian` adalah satu-satunya catatan pasangan: berapa dari satu transfer untuk satu
# pengeluaran. Tanpa ON DELETE CASCADE, jadi yang sudah diganti tidak bisa terhapus.
SKEMA = """
CREATE TABLE IF NOT EXISTS pembayaran (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nominal INTEGER,
    tanggal TEXT,
    catatan TEXT NOT NULL DEFAULT '',
    foto TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    dibuat TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pemasok (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (nama <> ''),
    saldo_awal INTEGER NOT NULL DEFAULT 0 CHECK (saldo_awal >= 0),
    tanggal_saldo_awal TEXT,
    dibuat TEXT NOT NULL,
    CHECK (saldo_awal = 0 OR tanggal_saldo_awal IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS uang_deposit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pemasok_id INTEGER NOT NULL REFERENCES pemasok (id),
    arah TEXT NOT NULL CHECK (arah IN ('masuk', 'keluar')),
    nominal INTEGER,
    tanggal TEXT,
    foto TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    dibuat TEXT NOT NULL,
    CHECK (diperiksa = 0 OR (nominal IS NOT NULL AND nominal > 0 AND tanggal IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS uang_deposit_pemasok ON uang_deposit (pemasok_id, arah);
""" + TABEL_NOTA.format(nama="nota") + """;
CREATE TABLE IF NOT EXISTS barang (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nota_id INTEGER NOT NULL REFERENCES nota (id) ON DELETE CASCADE,
    urutan INTEGER NOT NULL,
    nama TEXT NOT NULL,
    banyak TEXT,
    satuan TEXT,
    harga INTEGER,
    subtotal INTEGER
);
CREATE INDEX IF NOT EXISTS barang_nota ON barang (nota_id, urutan);
CREATE TABLE IF NOT EXISTS surat_jalan (
    nota_id INTEGER NOT NULL UNIQUE REFERENCES nota (id) ON DELETE CASCADE,
    foto TEXT NOT NULL,
    dibuat TEXT NOT NULL
);
""" + TABEL_PENGELUARAN.format(nama="pengeluaran") + """;
CREATE UNIQUE INDEX IF NOT EXISTS pengeluaran_ongkir ON pengeluaran (nota_id)
    WHERE jenis = 'ongkir';
CREATE TABLE IF NOT EXISTS penggantian (
    pembayaran_id INTEGER NOT NULL REFERENCES pembayaran (id),
    pengeluaran_id INTEGER NOT NULL REFERENCES pengeluaran (id),
    nominal INTEGER NOT NULL CHECK (nominal > 0),
    PRIMARY KEY (pembayaran_id, pengeluaran_id)
);
CREATE INDEX IF NOT EXISTS penggantian_pengeluaran ON penggantian (pengeluaran_id);
CREATE TABLE IF NOT EXISTS jejak (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    akun TEXT NOT NULL,
    aksi TEXT NOT NULL,
    jenis TEXT NOT NULL,
    nomor INTEGER NOT NULL,
    nota_id INTEGER,
    pembayaran_id INTEGER
);
CREATE INDEX IF NOT EXISTS jejak_nota ON jejak (nota_id, id);
"""


@contextmanager
def buka(berkas: Path, kunci_asing: bool = True) -> Iterator[sqlite3.Connection]:
    """Koneksi autocommit. Foreign key hanya dimatikan untuk migrasi."""
    kon = sqlite3.connect(berkas, timeout=BATAS_TUNGGU_KUNCI, isolation_level=None)
    try:
        kon.row_factory = sqlite3.Row
        kon.execute(f"PRAGMA foreign_keys = {'ON' if kunci_asing else 'OFF'}")
        yield kon
    finally:
        kon.close()


@contextmanager
def transaksi(berkas: Path, kunci_asing: bool = True) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE: kunci tulis diambil sebelum membaca keadaan."""
    with buka(berkas, kunci_asing) as kon:
        kon.execute("BEGIN IMMEDIATE")
        try:
            yield kon
        except BaseException:
            kon.execute("ROLLBACK")
            raise
        kon.execute("COMMIT")


@contextmanager
def percobaan(berkas: Path) -> Iterator[sqlite3.Connection]:
    """Seperti `transaksi`, tetapi selalu dibatalkan."""
    with buka(berkas) as kon:
        kon.execute("BEGIN IMMEDIATE")
        try:
            yield kon
        finally:
            kon.execute("ROLLBACK")


def buat_tabel(kon: sqlite3.Connection) -> None:
    """Jalankan SKEMA tanpa `executescript`, agar tetap di dalam transaksi pemanggil."""
    for perintah in SKEMA.split(";"):
        if perintah.strip():
            kon.execute(perintah)
