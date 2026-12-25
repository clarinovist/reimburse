"""Cadangan database harian ke bucket, simpan 30 hari, dan bisa dipulihkan."""

import gzip
import sqlite3
import threading
from datetime import date, timedelta

import pytest
from bantu import nota_jadi
from bantu_server import masuk
from fastapi.testclient import TestClient

from app import cadangan
from app.main import buat_app

HARI = date(2026, 12, 25)
BUCKET = "reimburse-uji"


def kunci(hari):
    return f"cadangan/db/{hari.isoformat()}.sqlite3.gz"


def test_cadangan_bisa_dipulihkan(server, atur_server, r2, tmp_path):
    nota_jadi(masuk(server), 12345, toko="Toko Pulih")

    nama = cadangan.cadangkan(r2, BUCKET, atur_server.berkas_db, HARI)

    assert nama == "cadangan/db/2026-12-25.sqlite3.gz"
    pulih = tmp_path / "pulih" / "data"
    pulih.mkdir(parents=True)
    (pulih / "reimburse.sqlite3").write_bytes(gzip.decompress(r2.objek[nama]))
    kon = sqlite3.connect(pulih / "reimburse.sqlite3")
    assert kon.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    kon.close()
    lokal = type(atur_server)(folder_data=pulih, berkas_kunci=tmp_path / "x")
    klien = TestClient(buat_app(lokal), base_url="http://127.0.0.1:8090")
    nota = klien.get("/api/nota").json()
    assert [(n["toko"], n["total"]) for n in nota] == [("Toko Pulih", 12345)]
    assert list(atur_server.folder_data.glob("*cadangan*")) == []


def test_konsisten_saat_ada_transaksi_terbuka(server, atur_server, r2):
    from app import db

    nota_jadi(masuk(server), 100)
    with db.buka(atur_server.berkas_db) as kon:
        kon.execute("BEGIN IMMEDIATE")
        kon.execute("UPDATE nota SET total = 999")
        cadangan.cadangkan(r2, BUCKET, atur_server.berkas_db, HARI)
        kon.execute("ROLLBACK")

    isi = gzip.decompress(r2.objek[kunci(HARI)])
    salinan = atur_server.folder_data.parent / "salinan.sqlite3"
    salinan.write_bytes(isi)
    kon = sqlite3.connect(salinan)
    assert kon.execute("SELECT total FROM nota").fetchone()[0] == 100
    kon.close()


def test_simpan_30_hari_dan_hanya_menyentuh_pola_persis(server, atur_server, r2):
    lama = {kunci(HARI - timedelta(days=n)): b"x" for n in range(1, 41)}
    bukan_milik = [
        "cadangan/db/2020-01-01.sqlite3.gz.bak", "cadangan/db/2020-01-01.sqlite3",
        "cadangan/db/x2020-01-01.sqlite3.gz", "cadangan/db/2020-13-01.sqlite3.gz",
        "cadangan/db/arsip/2020-01-01.sqlite3.gz", "cadangan/2020-01-01.sqlite3.gz",
        "cadangan/db/2020-01-01.sqlite3.gz\n", "pembelian/0001/nota.jpg"]
    r2.objek = {**lama, **dict.fromkeys(bukan_milik, b"y")}

    cadangan.cadangkan(r2, BUCKET, atur_server.berkas_db, HARI)

    sisa = {kunci(HARI - timedelta(days=n)) for n in range(30)}
    assert set(r2.objek) == sisa | set(bukan_milik)


def test_daftar_berhalaman_dibaca_habis(server, atur_server, r2):
    tua = [kunci(HARI - timedelta(days=n)) for n in (100, 101, 102)]
    r2.objek = dict.fromkeys(tua, b"x")

    def per_satu(Bucket, Prefix, ContinuationToken=None):
        semua = sorted(k for k in r2.objek if k.startswith(Prefix))
        sisa = [k for k in semua if k > (ContinuationToken or "")]
        return {"Contents": [{"Key": k} for k in sisa[:1]],
                "IsTruncated": len(sisa) > 1,
                **({"NextContinuationToken": sisa[0]} if len(sisa) > 1 else {})}

    r2.list_objects_v2 = per_satu

    cadangan.cadangkan(r2, BUCKET, atur_server.berkas_db, HARI)

    assert list(r2.objek) == [kunci(HARI)]


@pytest.mark.parametrize("operasi", ["put_object", "list_objects_v2", "delete_object"])
def test_gagal_dicatat_tanpa_melempar(server, atur_server, r2, caplog, operasi):
    r2.objek = {kunci(HARI - timedelta(days=99)): b"x"}
    r2.gagal = {operasi}

    assert cadangan.coba(r2, BUCKET, atur_server.berkas_db, HARI) is False

    assert "Cadangan database gagal" in caplog.text


class Berhenti:
    """Pengganti threading.Event: hitung jeda, berhenti setelah sekian putaran."""

    def __init__(self, putaran):
        self.sisa, self.jeda = putaran, []

    def wait(self, detik):
        self.jeda = [*self.jeda, detik]
        self.sisa -= 1
        return self.sisa <= 0


def test_jadwal_mulai_harian_dan_ulang_sejam_setelah_gagal():
    hari = iter([HARI, HARI, HARI, HARI + timedelta(days=1)])
    hasil = iter([False, True, True])
    dijalankan = []

    def sekali(tanggal):
        dijalankan.append(tanggal)
        return next(hasil)

    berhenti = Berhenti(4)
    cadangan.jaga(berhenti, sekali, lambda: next(hari))

    assert dijalankan == [HARI, HARI, HARI + timedelta(days=1)]
    assert berhenti.jeda == [3600] * 4


def test_server_mencadangkan_saat_mulai_dan_berhenti_bersih(server, r2):
    sebelum = threading.active_count()
    with TestClient(server, base_url="https://suryakita.biz.id"):
        for _ in range(100):
            if any(k.startswith("cadangan/db/") for k in r2.objek):
                break
            threading.Event().wait(0.02)

    assert [k for k in r2.objek if k.startswith("cadangan/db/")] == [kunci(date.today())]
    assert not [t for t in threading.enumerate() if t.name == "cadangan"]
    assert threading.active_count() <= sebelum + 1


def test_mode_lokal_tidak_mencadangkan(aplikasi):
    with TestClient(aplikasi, base_url="http://127.0.0.1:8090"):
        assert not [t for t in threading.enumerate() if t.name == "cadangan"]
