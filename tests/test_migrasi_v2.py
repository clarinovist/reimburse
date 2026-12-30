"""Migrasi dari user_version 1: ongkir tanpa nota, deposit supplier, lalu penggantian."""

import sqlite3
from contextlib import closing

import httpx
import pytest
from bantu import AiPalsu, nota_jadi
from bantu_deposit import ongkir_lepas, pemasok_jadi, potong
from fastapi.testclient import TestClient
from test_migrasi import isi_v0, nilai

from app import cadangan, db, migrasi
from app.main import buat_app

ALAMAT = "http://127.0.0.1:8090"

# Salinan persis skema app/db.py pada commit 8835c9c (versi 1).
SKEMA_V1 = """
CREATE TABLE IF NOT EXISTS pembayaran (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nominal INTEGER,
    tanggal TEXT,
    catatan TEXT NOT NULL DEFAULT '',
    foto TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    dibuat TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nota (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    toko TEXT NOT NULL DEFAULT '',
    tanggal TEXT,
    total INTEGER,
    foto TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    anggap_lunas INTEGER NOT NULL DEFAULT 0 CHECK (anggap_lunas IN (0, 1)),
    dibuat TEXT NOT NULL,
    CHECK (diperiksa = 0 OR (total IS NOT NULL AND total > 0 AND tanggal IS NOT NULL))
);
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
CREATE TABLE IF NOT EXISTS pengeluaran (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nota_id INTEGER NOT NULL REFERENCES nota (id) ON DELETE CASCADE,
    jenis TEXT NOT NULL CHECK (jenis IN ('bayar', 'ongkir')),
    urutan INTEGER NOT NULL,
    cara TEXT NOT NULL CHECK (cara IN ('transfer', 'tunai')),
    otomatis INTEGER NOT NULL DEFAULT 0 CHECK (otomatis IN (0, 1)),
    nominal INTEGER,
    tanggal TEXT,
    penerima TEXT NOT NULL DEFAULT '',
    foto TEXT,
    sha256 TEXT UNIQUE,
    diperiksa INTEGER NOT NULL DEFAULT 0 CHECK (diperiksa IN (0, 1)),
    pembayaran_id INTEGER REFERENCES pembayaran (id),
    dibuat TEXT NOT NULL,
    UNIQUE (nota_id, jenis, urutan),
    CHECK ((foto IS NULL) = (cara = 'tunai')),
    CHECK ((foto IS NULL) = (sha256 IS NULL)),
    CHECK (jenis = 'ongkir' OR cara = 'transfer' OR otomatis = 1),
    CHECK (otomatis = 0 OR (jenis = 'bayar' AND cara = 'tunai' AND urutan = 0)),
    CHECK (diperiksa = 0 OR (nominal IS NOT NULL AND nominal > 0 AND tanggal IS NOT NULL)),
    CHECK (pembayaran_id IS NULL OR (diperiksa = 1 AND nominal > 0))
);
CREATE UNIQUE INDEX IF NOT EXISTS pengeluaran_ongkir ON pengeluaran (nota_id)
    WHERE jenis = 'ongkir';
CREATE INDEX IF NOT EXISTS pengeluaran_pembayaran ON pengeluaran (pembayaran_id);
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

WAKTU = "2026-12-20T10:00:00"
TABEL = ("pembayaran", "nota", "barang", "surat_jalan", "pengeluaran", "jejak")
RINGKASAN_V1 = {"total_belum": 2550, "jumlah_belum": 3, "jumlah_perlu_dicek": 1}
# Sejak versi 3 pasangan tidak lagi berupa kolom di `pengeluaran`.
PASANGAN_LAMA = ("(SELECT pembayaran_id FROM penggantian g "
                 "WHERE g.pengeluaran_id = pengeluaran.id) AS pembayaran_id")


def isi_v1(kon):
    kon.executescript(SKEMA_V1)
    kon.executemany("INSERT INTO pembayaran VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (1, 670, "2026-12-24", "dari Kakak", "reimburse/0001/bukti.jpg", "s-b1", WAKTU),
        (2, None, None, "", "reimburse/0002/bukti.jpg", "s-b2", WAKTU)])
    kon.executemany("INSERT INTO nota VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "Toko A", "2026-12-01", 1000, "pembelian/0001/nota.jpg", "s-n1", 1, 0, WAKTU),
        (2, "Toko B", "2026-12-02", 2000, "pembelian/0002/nota.jpg", "s-n2", 1, 0, WAKTU),
        (3, "", None, None, "pembelian/0003/nota.jpg", "s-n3", 0, 0, WAKTU),
        (4, "Toko D", "2026-12-04", 500, "pembelian/0004/nota.jpg", "s-n4", 1, 1, WAKTU)])
    kon.execute("INSERT INTO barang VALUES (1, 1, 0, 'semen', '2', 'sak', 500, 1000)")
    kon.execute("INSERT INTO surat_jalan VALUES (1, 'pembelian/0001/surat-jalan.jpg', ?)",
                (WAKTU,))
    kon.executemany(
        "INSERT INTO pengeluaran (id, nota_id, jenis, urutan, cara, otomatis, nominal, "
        "tanggal, penerima, foto, sha256, diperiksa, pembayaran_id, dibuat) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (1, 1, "bayar", 1, "transfer", 0, 600, "2026-12-01", "Toko A",
             "pembelian/0001/bukti-bayar-1.jpg", "s-k1", 1, 1, WAKTU),
            (2, 1, "ongkir", 1, "transfer", 0, 50, "2026-12-01", "",
             "pembelian/0001/ongkir.jpg", "s-k2", 1, None, WAKTU),
            (3, 2, "bayar", 0, "tunai", 1, 2000, "2026-12-02", "", None, None, 1,
             None, WAKTU),
            (5, 2, "ongkir", 1, "tunai", 0, 70, "2026-12-02", "Pak Angkut", None, None,
             1, 1, WAKTU),
            (6, 3, "bayar", 1, "transfer", 0, None, None, "",
             "pembelian/0003/bukti-bayar-1.jpg", "s-k6", 0, None, WAKTU),
            (7, 4, "bayar", 0, "tunai", 1, 500, "2026-12-04", "", None, None, 1,
             None, WAKTU)])
    kon.executemany(
        "INSERT INTO jejak (waktu, akun, aksi, jenis, nomor, nota_id, pembayaran_id) "
        "VALUES (?, 'budi', ?, ?, ?, ?, ?)",
        [(WAKTU, "unggah", "nota", 1, 1, None), (WAKTU, "pasang", "bayar", 1, 1, 1)])
    for tabel, urutan in (("nota", 11), ("pengeluaran", 9)):
        kon.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = ?", (urutan, tabel))
    kon.execute("PRAGMA user_version = 1")
    kon.commit()


@pytest.fixture
def lama(pengaturan):
    pengaturan.folder_data.mkdir(parents=True)
    with closing(sqlite3.connect(pengaturan.berkas_db)) as kon:
        isi_v1(kon)
    return potret(pengaturan.berkas_db)


def potret(berkas):
    """Kolom versi 1 dari tiap tabel, urutan nomor, dan versinya."""
    with closing(sqlite3.connect(":memory:")) as contoh:
        contoh.executescript(SKEMA_V1)
        kolom = {t: ", ".join(r[1] for r in contoh.execute(f"PRAGMA table_info({t})"))
                 for t in TABEL}
    with closing(sqlite3.connect(berkas)) as kon:
        if "pembayaran_id" not in [r[1] for r in kon.execute(
                "PRAGMA table_info(pengeluaran)")]:
            kolom["pengeluaran"] = kolom["pengeluaran"].replace(
                "pembayaran_id", PASANGAN_LAMA)
        isi = {t: kon.execute(f"SELECT {kolom[t]} FROM {t} ORDER BY 1").fetchall()
               for t in TABEL}
        isi["urutan"] = kon.execute(
            "SELECT name, seq FROM sqlite_sequence ORDER BY name").fetchall()
    return isi


def skema(berkas):
    with closing(sqlite3.connect(berkas)) as kon:
        return (kon.execute("PRAGMA user_version").fetchone()[0],
                kon.execute("SELECT type, name, sql FROM sqlite_master "
                            "ORDER BY type, name").fetchall())


def salinan(pengaturan):
    return pengaturan.folder_data / "reimburse.sebelum-v3.sqlite3"


def buka_klien(pengaturan):
    return TestClient(buat_app(pengaturan), base_url=ALAMAT)


def test_isi_nomor_dan_angka_sama(pengaturan, lama):
    klien = buka_klien(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert potret(pengaturan.berkas_db) == lama
    assert nilai(pengaturan, "SELECT nominal FROM penggantian "
                             "ORDER BY pengeluaran_id") == [600, 70]
    assert nilai(pengaturan, "SELECT nama FROM pengeluaran") == [""] * 6
    assert klien.get("/api/ringkasan").json() == {
        **RINGKASAN_V1, "talangan_deposit": 0, "pegang_deposit": 0}
    assert nilai(pengaturan, "SELECT potong_deposit FROM nota") == [0] * 4
    assert nilai(pengaturan, "SELECT pemasok_id FROM nota") == [None] * 4
    assert nilai(pengaturan, "SELECT catatan FROM pengeluaran") == [""] * 6
    assert nilai(pengaturan, "PRAGMA foreign_key_check") == []
    assert klien.get("/api/pembayaran/1").json()["total_terpasang"] == 670


def test_salinan_berisi_versi_lama(pengaturan, lama):
    buat_app(pengaturan)

    assert potret(salinan(pengaturan)) == lama
    versi, isi = skema(salinan(pengaturan))
    assert versi == 1
    assert "pemasok" not in [nama for _, nama, _ in isi]
    assert list(pengaturan.folder_data.glob("*.sementara")) == []


def test_dijalankan_dua_kali_aman(pengaturan, lama):
    buat_app(pengaturan)
    sesudah, byte = skema(pengaturan.berkas_db), salinan(pengaturan).read_bytes()

    buat_app(pengaturan)

    assert skema(pengaturan.berkas_db) == sesudah
    assert potret(pengaturan.berkas_db) == lama
    assert salinan(pengaturan).read_bytes() == byte


def test_salinan_yang_ada_tidak_ditimpa(pengaturan, lama):
    salinan(pengaturan).write_bytes(b"salinan lama")

    buat_app(pengaturan)

    assert salinan(pengaturan).read_bytes() == b"salinan lama"
    assert nilai(pengaturan, "PRAGMA user_version") == [3]


def test_gagal_di_tengah_tidak_mengubah_apa_pun(pengaturan, lama, monkeypatch):
    sebelum = skema(pengaturan.berkas_db)

    def putus(_kon):
        raise OSError("listrik padam")

    monkeypatch.setattr(db, "buat_tabel", putus)
    with pytest.raises(OSError):
        buat_app(pengaturan)

    assert skema(pengaturan.berkas_db) == sebelum
    assert potret(pengaturan.berkas_db) == lama
    monkeypatch.undo()

    buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert potret(pengaturan.berkas_db) == lama


def test_gagal_menyalin_migrasi_tidak_dijalankan(pengaturan, lama, monkeypatch):
    sebelum = skema(pengaturan.berkas_db)

    def penuh(_sumber, tujuan):
        tujuan.write_bytes(b"setengah")
        raise sqlite3.OperationalError("disk penuh")

    monkeypatch.setattr(cadangan, "salin", penuh)
    with pytest.raises(sqlite3.OperationalError):
        buat_app(pengaturan)

    assert skema(pengaturan.berkas_db) == sebelum
    assert not salinan(pengaturan).exists()
    assert list(pengaturan.folder_data.glob("*.sementara")) == []


def test_database_baru_tanpa_salinan(pengaturan):
    buat_app(pengaturan)
    buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert not salinan(pengaturan).exists()


def test_versi_0_langsung_ke_3(pengaturan):
    pengaturan.folder_foto.mkdir(parents=True)
    with closing(sqlite3.connect(pengaturan.berkas_db)) as kon:
        isi_v0(kon)

    klien = buka_klien(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert salinan(pengaturan).exists()
    assert ongkir_lepas(klien, 5) == 3
    supplier = pemasok_jadi(klien, saldo_awal=50)
    # Nota 1 sudah direimburse sebagai dianggap lunas; nota 2 belum.
    assert potong(klien, 1, supplier).status_code == 409
    assert potong(klien, 2, supplier).json()["potong_deposit"] == 50


def test_bentuk_hasil_migrasi_sama_perilakunya_dengan_database_baru(
        pengaturan, lama):
    klien = TestClient(buat_app(pengaturan, httpx.MockTransport(AiPalsu())),
                       base_url=ALAMAT)

    assert ongkir_lepas(klien, 5) == 10
    nomor = nota_jadi(klien, 1000)
    assert nomor == 12
    supplier = pemasok_jadi(klien, saldo_awal=50)
    assert potong(klien, nomor, supplier).status_code == 200
    for ubahan in ("potong_deposit = 0", "pemasok_id = NULL",
                   "potong_deposit = -1", "pemasok_id = 99"):
        with pytest.raises(sqlite3.IntegrityError), \
                db.buka(pengaturan.berkas_db) as kon:
            kon.execute(f"UPDATE nota SET {ubahan} WHERE id = ?", (nomor,))


def bentuk(berkas):
    """Kolom, foreign key, dan indeks tiap tabel."""
    with closing(sqlite3.connect(berkas)) as kon:
        tabel = [r[0] for r in kon.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: [sorted(kon.execute(f"PRAGMA {p}({t})").fetchall(), key=repr)
                    for p in ("table_info", "foreign_key_list", "index_list")]
                for t in tabel}


def test_bentuk_tabel_sama_dengan_database_baru(pengaturan, lama, tmp_path):
    buat_app(pengaturan)
    baru = tmp_path / "baru.sqlite3"
    with db.transaksi(baru) as kon:
        db.buat_tabel(kon)

    assert bentuk(pengaturan.berkas_db) == bentuk(baru)


def test_foto_deposit_ikut_daftar_foto(pengaturan, lama):
    buat_app(pengaturan)
    with db.buka(pengaturan.berkas_db) as kon:
        kon.execute("INSERT INTO pemasok (nama, dibuat) VALUES ('A', ?)", (WAKTU,))
        kon.execute(
            "INSERT INTO uang_deposit (pemasok_id, arah, foto, sha256, dibuat) "
            "VALUES (1, 'masuk', 'deposit/0001/bukti.jpg', 's-d1', ?)", (WAKTU,))

        daftar = {r[0] for r in kon.execute(migrasi._SEMUA_FOTO)}

    assert "deposit/0001/bukti.jpg" in daftar
