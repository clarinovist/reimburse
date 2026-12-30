"""Migrasi user_version 0 -> 3: foto datar pindah ke folder per pembelian."""

import logging
import sqlite3

import httpx
import pytest
from bantu import AiPalsu, berkas_foto, buat_gambar
from fastapi.testclient import TestClient

from app import migrasi, penyimpanan
from app.main import buat_app

# Salinan persis SKEMA dari app/db.py pada commit 2edaf06 (versi pertama).
SKEMA_V0 = """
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
    pembayaran_id INTEGER REFERENCES pembayaran (id),
    dibuat TEXT NOT NULL,
    CHECK (diperiksa = 0 OR (total IS NOT NULL AND total > 0 AND tanggal IS NOT NULL)),
    CHECK (pembayaran_id IS NULL OR diperiksa = 1)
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
CREATE INDEX IF NOT EXISTS nota_pembayaran ON nota (pembayaran_id);
"""

DATAR = {"nota1": "a" * 32 + ".jpg", "nota2": "b" * 32 + ".jpg",
         "nota3": "c" * 32 + ".jpg", "bayar1": "d" * 32 + ".jpg",
         "bayar2": "e" * 32 + ".jpg"}
BARU = {"nota1": "pembelian/0001/nota.jpg", "nota2": "pembelian/0002/nota.jpg",
        "nota3": "pembelian/0003/nota.jpg", "bayar1": "reimburse/0001/bukti.jpg",
        "bayar2": "reimburse/0002/bukti.jpg"}
TABEL = ("nota", "barang", "pembayaran")


def isi_v0(kon):
    kon.executescript(SKEMA_V0)
    kon.executemany(
        "INSERT INTO pembayaran VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 100, "2026-12-24", "dari Kakak", DATAR["bayar1"], "s-b1", "2026-12-24T10:00:00"),
         (2, None, None, "", DATAR["bayar2"], "s-b2", "2026-12-24T11:00:00")])
    kon.executemany(
        "INSERT INTO nota VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(1, "Toko A", "2026-12-01", 100, DATAR["nota1"], "s-n1", 1, 1, "2026-12-01T10:00:00"),
         (2, "", "2026-12-02", 200, DATAR["nota2"], "s-n2", 1, None, "2026-12-02T10:00:00"),
         (3, "", None, None, DATAR["nota3"], "s-n3", 0, None, "2026-12-03T10:00:00")])
    kon.executemany(
        "INSERT INTO barang VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(1, 1, 0, "bs ktk", "682.8", "kg", 8000, 5462800),
         (2, 2, 0, "semen", None, None, None, None)])
    kon.commit()


def potret(pengaturan):
    """Isian tabel lama; foto dan cara mencatat pasangan memang berubah."""
    kon = sqlite3.connect(pengaturan.berkas_db)
    kon.row_factory = sqlite3.Row
    beda = {"foto", "pembayaran_id", "anggap_lunas", "pemasok_id", "potong_deposit"}
    try:
        return {t: [{k: r[k] for k in r.keys() if k not in beda}
                    for r in kon.execute(f"SELECT * FROM {t} ORDER BY id")]
                for t in TABEL}
    finally:
        kon.close()


def pasangan(pengaturan):
    """{nota_id: pembayaran_id}, dari tempat yang berlaku pada versi database."""
    kon = sqlite3.connect(pengaturan.berkas_db)
    try:
        if kon.execute("PRAGMA user_version").fetchone()[0] == 0:
            return dict(kon.execute(
                "SELECT id, pembayaran_id FROM nota WHERE pembayaran_id IS NOT NULL"))
        return dict(kon.execute(
            "SELECT k.nota_id, g.pembayaran_id FROM penggantian g "
            "JOIN pengeluaran k ON k.id = g.pengeluaran_id"))
    finally:
        kon.close()


def nilai(pengaturan, sql):
    kon = sqlite3.connect(pengaturan.berkas_db)
    try:
        return [r[0] for r in kon.execute(sql)]
    finally:
        kon.close()


def jalur_foto(pengaturan):
    return nilai(pengaturan, "SELECT foto FROM nota ORDER BY id") + nilai(
        pengaturan, "SELECT foto FROM pembayaran ORDER BY id")


@pytest.fixture
def lama(pengaturan):
    """Database versi 0 asli beserta foto datarnya; kembalikan byte tiap foto."""
    pengaturan.folder_foto.mkdir(parents=True)
    kon = sqlite3.connect(pengaturan.berkas_db)
    isi_v0(kon)
    kon.close()
    byte = {kunci: buat_gambar() for kunci in DATAR}
    for kunci, nama in DATAR.items():
        (pengaturan.folder_foto / nama).write_bytes(byte[kunci])
    return byte


def periksa_hasil(pengaturan, byte, sebelum):
    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert nilai(pengaturan, "SELECT nominal FROM penggantian") == [100]
    assert set(nilai(pengaturan, "SELECT nama FROM pengeluaran")) == {""}
    assert potret(pengaturan) == sebelum
    assert pasangan(pengaturan) == {1: 1}
    assert jalur_foto(pengaturan) == list(BARU.values())
    assert berkas_foto(pengaturan) == sorted(BARU.values())
    for kunci, relatif in BARU.items():
        assert (pengaturan.folder_foto / relatif).read_bytes() == byte[kunci]


def test_migrasi_memindahkan_foto_tanpa_mengubah_isian(pengaturan, lama):
    sebelum = potret(pengaturan)

    buat_app(pengaturan)

    periksa_hasil(pengaturan, lama, sebelum)


def test_dijalankan_dua_kali_hasilnya_sama(pengaturan, lama):
    sebelum = potret(pengaturan)

    buat_app(pengaturan)
    buat_app(pengaturan)

    periksa_hasil(pengaturan, lama, sebelum)


def test_data_hasil_migrasi_tampil_di_api(pengaturan, lama):
    klien = TestClient(buat_app(pengaturan), base_url="http://127.0.0.1:8090")

    nota = {n["id"]: n for n in klien.get("/api/nota").json()}

    assert [nota[i]["status"] for i in (1, 2, 3)] == ["sudah", "belum", "perlu_dicek"]
    assert [(k["otomatis"], k["nominal"], k["tanggal"], k["sudah_diganti"],
             [g["pembayaran_id"] for g in k["penggantian"]])
            for i in (1, 2, 3) for k in nota[i]["pengeluaran"]] == [
        (True, 100, "2026-12-01", 100, [1]), (True, 200, "2026-12-02", 0, [])]
    assert [nota[i]["anggap_lunas"] for i in (1, 2, 3)] == [False, False, False]
    assert nota[1]["tanggal_reimburse"] == "2026-12-24"
    assert klien.get("/api/pembayaran/1").json()["total_terpasang"] == 100
    assert klien.get("/api/foto/nota/1").content == lama["nota1"]
    assert klien.get("/api/foto/pembayaran/1").content == lama["bayar1"]
    assert klien.get("/api/ringkasan").json()["total_belum"] == 200


def test_terputus_sebelum_commit_lalu_diulang(pengaturan, lama, monkeypatch):
    sebelum = potret(pengaturan)
    asli = penyimpanan.tulis
    panggilan = []

    def putus(*argumen):
        panggilan.append(1)
        if len(panggilan) == 3:
            raise OSError("listrik padam")
        asli(*argumen)

    monkeypatch.setattr(penyimpanan, "tulis", putus)
    with pytest.raises(OSError):
        buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [0]
    assert potret(pengaturan) == sebelum
    assert pasangan(pengaturan) == {1: 1}
    assert nilai(pengaturan, "SELECT name FROM sqlite_master WHERE name IN "
                             "('nota_baru', 'pengeluaran', 'penggantian', 'surat_jalan')") == []
    assert jalur_foto(pengaturan) == list(DATAR.values())
    for kunci, nama in DATAR.items():
        assert (pengaturan.folder_foto / nama).read_bytes() == lama[kunci]
    monkeypatch.undo()

    buat_app(pengaturan)

    periksa_hasil(pengaturan, lama, sebelum)


def test_terputus_setelah_commit_foto_lama_dibersihkan_berikutnya(
        pengaturan, lama, monkeypatch):
    sebelum = potret(pengaturan)

    def putus(*_argumen):
        raise KeyboardInterrupt

    monkeypatch.setattr(migrasi, "bersihkan_foto_datar", putus)
    with pytest.raises(KeyboardInterrupt):
        buat_app(pengaturan)
    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    monkeypatch.undo()

    buat_app(pengaturan)

    periksa_hasil(pengaturan, lama, sebelum)


def test_foto_hilang_dicatat_dan_aplikasi_tetap_jalan(pengaturan, lama, caplog):
    sebelum = potret(pengaturan)
    (pengaturan.folder_foto / DATAR["nota2"]).unlink()

    with caplog.at_level(logging.WARNING):
        aplikasi = buat_app(pengaturan)

    assert DATAR["nota2"] in caplog.text
    assert nilai(pengaturan, "PRAGMA user_version") == [3]
    assert potret(pengaturan) == sebelum
    assert jalur_foto(pengaturan)[:3] == [BARU["nota1"], DATAR["nota2"], BARU["nota3"]]
    klien = TestClient(aplikasi, base_url="http://127.0.0.1:8090")
    assert klien.get("/api/foto/nota/2").status_code == 404
    assert klien.get("/api/foto/nota/1").status_code == 200


def test_berkas_datar_tanpa_salinan_tidak_dihapus(pengaturan, lama):
    asing = pengaturan.folder_foto / ("f" * 32 + ".jpg")
    asing.write_bytes(buat_gambar())

    buat_app(pengaturan)

    assert asing.is_file()


def test_kolom_lama_dihapus_dan_hubungan_tetap_utuh(pengaturan, lama):
    buat_app(pengaturan)

    assert "pembayaran_id" not in nilai(pengaturan, "SELECT name FROM pragma_table_info('nota')")
    assert nilai(pengaturan, "SELECT nota_id FROM barang ORDER BY id") == [1, 2]
    assert nilai(pengaturan, "PRAGMA foreign_key_check") == []


def test_nomor_pembelian_yang_pernah_dihapus_tidak_dipakai_ulang(pengaturan, lama):
    kon = sqlite3.connect(pengaturan.berkas_db)
    kon.execute("UPDATE sqlite_sequence SET seq = 7 WHERE name = 'nota'")
    kon.commit()
    kon.close()

    aplikasi = buat_app(pengaturan, httpx.MockTransport(AiPalsu()))
    klien = TestClient(aplikasi, base_url="http://127.0.0.1:8090")

    foto = {"foto": ("baru.jpg", buat_gambar(), "image/jpeg")}
    assert klien.post("/api/nota", files=foto).json()["id"] == 8


def test_database_baru_langsung_versi_3(pengaturan):
    buat_app(pengaturan)

    assert nilai(pengaturan, "PRAGMA user_version") == [3]
