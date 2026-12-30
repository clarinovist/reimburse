"""Migrasi user_version 2 -> 3: pasangan pindah ke tabel `penggantian`."""

import sqlite3
from contextlib import closing

import httpx
import pytest
from bantu import AiPalsu, bayar_jadi, keluar, pasang
from bantu_deposit import ringkasan
from fastapi.testclient import TestClient
from test_migrasi import nilai

from app import db
from app.main import buat_app

ALAMAT = "http://127.0.0.1:8090"

# Skema app/db.py pada commit 59ed968 (versi 2).
SKEMA_V2 = """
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
    pemasok_id INTEGER REFERENCES pemasok (id),
    potong_deposit INTEGER NOT NULL DEFAULT 0 CHECK (potong_deposit >= 0 AND (potong_deposit > 0) = (pemasok_id IS NOT NULL)),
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
    nota_id INTEGER REFERENCES nota (id) ON DELETE CASCADE,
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
    catatan TEXT NOT NULL DEFAULT '',
    UNIQUE (nota_id, jenis, urutan),
    CHECK (nota_id IS NOT NULL OR jenis = 'ongkir'),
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
# (pembayaran_id, pengeluaran_id, nominal): selalu nominal penuh pengeluarannya.
PENGGANTIAN = [(1, 1, 600), (1, 6, 500), (2, 2, 50), (3, 4, 300), (3, 5, 70)]


def isi_v2(kon):
    kon.executescript(SKEMA_V2)
    kon.executemany("INSERT INTO pembayaran VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (1, 900, "2026-12-20", "kurang 200", "reimburse/0001/bukti.jpg", "s-b1", WAKTU),
        (2, 100, "2026-12-22", "lebih 50", "reimburse/0002/bukti.jpg", "s-b2", WAKTU),
        (3, 370, "2026-12-24", "pas", "reimburse/0003/bukti.jpg", "s-b3", WAKTU),
        (4, None, None, "", "reimburse/0004/bukti.jpg", "s-b4", WAKTU)])
    kon.executemany(
        "INSERT INTO nota (id, tanggal, total, foto, sha256, diperiksa, dibuat) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)", [
            (i, "2026-12-01", total, f"pembelian/000{i}/nota.jpg", f"s-n{i}", cek, WAKTU)
            for i, total, cek in ((1, 1000, 1), (2, 200, 1), (3, 500, 1), (4, None, 0))])
    kon.executemany(
        "INSERT INTO pengeluaran (id, nota_id, jenis, urutan, cara, otomatis, nominal, "
        "tanggal, foto, sha256, diperiksa, pembayaran_id, catatan, dibuat) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (1, 1, "bayar", 1, "transfer", 0, 600, "2026-12-01", "a.jpg", "s-k1", 1, 1,
             "", WAKTU),
            (2, 1, "ongkir", 1, "transfer", 0, 50, "2026-12-01", "b.jpg", "s-k2", 1, 2,
             "karung", WAKTU),
            (3, 2, "bayar", 0, "tunai", 1, 200, "2026-12-01", None, None, 1, None,
             "", WAKTU),
            (4, None, "ongkir", 1, "tunai", 0, 300, "2026-12-02", None, None, 1, 3,
             "lepas diganti", WAKTU),
            (5, 2, "ongkir", 1, "tunai", 0, 70, "2026-12-02", None, None, 1, 3,
             "", WAKTU),
            (6, 3, "bayar", 0, "tunai", 1, 500, "2026-12-01", None, None, 1, 1,
             "", WAKTU),
            (7, 4, "bayar", 1, "transfer", 0, None, None, "c.jpg", "s-k7", 0, None,
             "", WAKTU),
            (8, None, "ongkir", 1, "tunai", 0, 90, "2026-12-03", None, None, 1, None,
             "lepas belum", WAKTU),
            (9, None, "ongkir", 1, "transfer", 0, None, None, "d.jpg", "s-k9", 0, None,
             "", WAKTU)])
    kon.execute("INSERT INTO jejak (waktu, akun, aksi, jenis, nomor, nota_id, "
                "pembayaran_id) VALUES (?, 'budi', 'pasang', 'bayar', 1, 1, 1)", (WAKTU,))
    kon.execute("UPDATE sqlite_sequence SET seq = 20 WHERE name = 'pengeluaran'")
    kon.execute("PRAGMA user_version = 2")
    kon.commit()


@pytest.fixture
def lama(pengaturan):
    pengaturan.folder_data.mkdir(parents=True)
    with closing(sqlite3.connect(pengaturan.berkas_db)) as kon:
        isi_v2(kon)


def buka_klien(pengaturan):
    return TestClient(buat_app(pengaturan, httpx.MockTransport(AiPalsu())),
                      base_url=ALAMAT)


def isi_tabel(berkas, tabel, kolom="*"):
    with closing(sqlite3.connect(berkas)) as kon:
        return kon.execute(f"SELECT {kolom} FROM {tabel} ORDER BY 1, 2").fetchall()


def salinan(pengaturan, versi=3):
    return pengaturan.folder_data / f"reimburse.sebelum-v{versi}.sqlite3"


KOLOM_TETAP = ("id, nota_id, jenis, urutan, cara, otomatis, nominal, tanggal, penerima, "
               "foto, sha256, diperiksa, dibuat, catatan")


def test_tiap_pasangan_lama_menjadi_penggantian_penuh(pengaturan, lama):
    sebelum = isi_tabel(pengaturan.berkas_db, "pengeluaran", KOLOM_TETAP)

    buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert isi_tabel(pengaturan.berkas_db, "penggantian") == PENGGANTIAN
    assert isi_tabel(pengaturan.berkas_db, "pengeluaran", KOLOM_TETAP) == sebelum
    assert nilai(pengaturan, "SELECT nama FROM pengeluaran") == [""] * 9
    assert nilai(pengaturan, "SELECT name FROM pragma_table_info('pengeluaran') "
                             "WHERE name = 'pembayaran_id'") == []
    assert nilai(pengaturan, "SELECT pembayaran_id FROM jejak") == [1]
    assert nilai(pengaturan, "SELECT seq FROM sqlite_sequence "
                             "WHERE name = 'pengeluaran'") == [20]
    assert nilai(pengaturan, "PRAGMA foreign_key_check") == []


def test_angka_sesudah_migrasi_sama_dengan_sebelumnya(pengaturan, lama):
    klien = buka_klien(pengaturan)

    angka = ringkasan(klien)
    assert (angka["total_belum"], angka["jumlah_belum"], angka["jumlah_perlu_dicek"]) == (
        290, 2, 1)
    assert [(n["status"], n["sudah_diganti"], n["belum_diganti"], n["tanggal_reimburse"])
            for n in sorted(klien.get("/api/nota").json(), key=lambda n: n["id"])] == [
        ("belum", 650, 0, None), ("belum", 70, 200, None),
        ("sudah", 500, 0, "2026-12-20"), ("perlu_dicek", 0, 0, None)]
    assert {o["id"]: (o["status"], o["tanggal_reimburse"])
            for o in klien.get("/api/ongkir").json()} == {
        4: ("sudah", "2026-12-24"), 8: ("belum", None), 9: ("perlu_dicek", None)}
    assert {b["id"]: (b["jumlah_pengeluaran"], b["total_terpasang"], b["selisih"])
            for b in klien.get("/api/pembayaran").json()} == {
        1: (2, 1100, -200), 2: (1, 50, 50), 3: (2, 370, 0), 4: (0, 0, None)}


def test_pasangan_hasil_migrasi_bisa_dibatalkan_dan_dipasang_lagi(pengaturan, lama):
    klien = buka_klien(pengaturan)

    assert klien.post("/api/pembayaran/1/batal").status_code == 200

    assert ringkasan(klien)["total_belum"] == 290 + 1100
    assert pasang(klien, 1, [1], True).json()["total_terpasang"] == 600
    assert pasang(klien, bayar_jadi(klien, 500), keluar(klien, 3)).status_code == 200


def test_salinan_sebelum_v3_berisi_bentuk_lama_dan_v2_tidak_disentuh(pengaturan, lama):
    salinan(pengaturan, 2).write_bytes(b"salinan v2")

    buat_app(pengaturan)
    byte = salinan(pengaturan).read_bytes()
    buat_app(pengaturan)

    assert salinan(pengaturan, 2).read_bytes() == b"salinan v2"
    assert salinan(pengaturan).read_bytes() == byte
    with closing(sqlite3.connect(salinan(pengaturan))) as kon:
        assert kon.execute("PRAGMA user_version").fetchone()[0] == 2
        assert kon.execute("SELECT COUNT(pembayaran_id) FROM pengeluaran").fetchone() == (5,)
    assert isi_tabel(pengaturan.berkas_db, "penggantian") == PENGGANTIAN


def test_gagal_di_tengah_tidak_mengubah_apa_pun(pengaturan, lama, monkeypatch):
    sebelum = isi_tabel(pengaturan.berkas_db, "pengeluaran")

    def putus(_kon):
        raise OSError("listrik padam")

    monkeypatch.setattr(db, "buat_tabel", putus)
    with pytest.raises(OSError):
        buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [2]
    assert isi_tabel(pengaturan.berkas_db, "pengeluaran") == sebelum
    monkeypatch.undo()
    buat_app(pengaturan)
    assert isi_tabel(pengaturan.berkas_db, "penggantian") == PENGGANTIAN


def skema_pengeluaran(berkas):
    with closing(sqlite3.connect(berkas)) as kon:
        sql = kon.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'pengeluaran'").fetchone()[0]
        indeks = kon.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' "
            "AND tbl_name IN ('pengeluaran', 'penggantian') ORDER BY name").fetchall()
    return sql.replace('"', "").replace("IF NOT EXISTS ", ""), indeks


def test_bentuk_hasil_migrasi_sama_dengan_database_baru(pengaturan, lama, tmp_path):
    buat_app(pengaturan)
    baru = tmp_path / "baru.sqlite3"
    with db.transaksi(baru) as kon:
        db.buat_tabel(kon)

    assert skema_pengeluaran(pengaturan.berkas_db) == skema_pengeluaran(baru)


def sisipkan_jasa(pengaturan, **ubah):
    isi = {"nota_id": None, "jenis": "jasa", "urutan": 1, "cara": "tunai",
           "nominal": 10, "tanggal": "2026-12-01", "diperiksa": 1, "nama": "Jasa pilah",
           "dibuat": WAKTU, **ubah}
    tanda = ", ".join("?" * len(isi))
    with db.transaksi(pengaturan.berkas_db) as kon:
        kon.execute(f"INSERT INTO pengeluaran ({', '.join(isi)}) VALUES ({tanda})",
                    tuple(isi.values()))


def test_skema_menerima_jasa_tanpa_nota(pengaturan, lama):
    buat_app(pengaturan)

    sisipkan_jasa(pengaturan)

    assert nilai(pengaturan, "SELECT nama FROM pengeluaran WHERE jenis = 'jasa'") == [
        "Jasa pilah"]


@pytest.mark.parametrize("ubah", [{"nota_id": 1}, {"nama": ""}, {"jenis": "lain"}],
                         ids=["dengan-nota", "tanpa-nama", "jenis-asing"])
def test_skema_menolak_jasa_yang_salah(pengaturan, lama, ubah):
    buat_app(pengaturan)

    with pytest.raises(sqlite3.IntegrityError):
        sisipkan_jasa(pengaturan, **ubah)
