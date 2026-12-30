"""Satu kelompok test per invarian bernomor di PLAN.md."""

import sqlite3
import threading

import httpx
import pytest
from bantu import (balasan_ai, bayar_jadi, berkas_foto, isian, keluar, nota_jadi,
                   nota_menurut_id, pasang, satu_keluar, unggah)
from fastapi.testclient import TestClient

from app import db, nota, pembayaran
from app.baca import DraftBukti, DraftNota
from app.galat import GalatAplikasi


def status_nota(klien):
    return {n: isi["status"] for n, isi in nota_menurut_id(klien).items()}


def pasangan(klien, nota_id):
    """Pembayaran yang mengganti satu-satunya pengeluaran nota ini."""
    return [g["pembayaran_id"] for g in satu_keluar(klien, nota_id)["penggantian"]]


# 1. Pengeluaran tidak pernah diganti melebihi nominalnya; pemasangan atomik.

def test_1_satu_pengeluaran_terpakai_menolak_seluruhnya(klien):
    satu, dua = nota_jadi(klien, 100), nota_jadi(klien, 200)
    pertama, kedua = bayar_jadi(klien, 100), bayar_jadi(klien, 300)
    terpakai = keluar(klien, satu)
    assert pasang(klien, pertama, terpakai).status_code == 200

    jawab = pasang(klien, kedua, [*keluar(klien, dua), *terpakai])

    assert jawab.status_code == 409
    assert (pasangan(klien, satu), pasangan(klien, dua)) == ([pertama], [])


def test_1_pengeluaran_yang_tidak_ada_menolak_seluruhnya(klien):
    satu = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, 100)

    assert pasang(klien, bayar, [*keluar(klien, satu), 999], True).status_code == 409
    assert status_nota(klien)[satu] == "belum"


def test_1_pengeluaran_ganda_dalam_satu_permintaan_ditolak(klien):
    satu = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, 200)

    assert pasang(klien, bayar, keluar(klien, satu) * 2).status_code == 422
    assert status_nota(klien)[satu] == "belum"


def test_1_pembayaran_yang_sudah_terpasang_harus_dibatalkan_dulu(klien):
    satu, dua = nota_jadi(klien, 100), nota_jadi(klien, 200)
    bayar = bayar_jadi(klien, 300)
    assert pasang(klien, bayar, keluar(klien, satu), True).status_code == 200

    assert pasang(klien, bayar, keluar(klien, dua), True).status_code == 409
    assert status_nota(klien)[dua] == "belum"


def test_1_dua_pemasangan_bersamaan_hanya_satu_yang_menang(klien, pengaturan):
    milik_bersama = nota_jadi(klien, 100)
    bayar = [bayar_jadi(klien, 100), bayar_jadi(klien, 100)]
    pilihan = keluar(klien, milik_bersama)
    mulai = threading.Barrier(2)
    hasil = []

    def coba(nomor):
        mulai.wait()
        try:
            pembayaran.pasang(pengaturan.berkas_db, nomor, pilihan, False)
            hasil.append(("ok", nomor))
        except GalatAplikasi as galat:
            hasil.append((str(galat.status), nomor))

    benang = [threading.Thread(target=coba, args=(n,)) for n in bayar]
    for satu in benang:
        satu.start()
    for satu in benang:
        satu.join(timeout=20)

    assert sorted(tanda for tanda, _ in hasil) == ["409", "ok"]
    menang = next(n for tanda, n in hasil if tanda == "ok")
    assert pasangan(klien, milik_bersama) == [menang]


# 2. Hanya pengeluaran diperiksa dari nota diperiksa, nominal > 0, yang bisa dipasang.

def test_2_nota_belum_diperiksa_tidak_menghasilkan_kandidat(klien):
    belum_dicek = unggah(klien).json()["id"]
    bayar = bayar_jadi(klien, 41000)

    assert keluar(klien, belum_dicek) == []
    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()
    assert usul == {"pengeluaran_ids": [], "ambigu": False}


@pytest.mark.parametrize("total", [0, -1, None, "100", 1.5, 10_000_000_001])
def test_2_total_tidak_sah_tidak_bisa_disimpan(klien, total):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}", json=isian(total))

    assert jawab.status_code == 422
    assert jawab.json()["pesan"]
    assert status_nota(klien)[nomor] == "perlu_dicek"


@pytest.mark.parametrize(
    "ubahan", ["diperiksa = 1, total = 0", "diperiksa = 1, tanggal = NULL"],
    ids=["total-nol", "tanpa-tanggal"],
)
def test_2_basis_data_menolak_keadaan_terlarang(klien, pengaturan, ubahan):
    nomor = unggah(klien).json()["id"]

    with pytest.raises(sqlite3.IntegrityError), db.buka(pengaturan.berkas_db) as kon:
        kon.execute(f"UPDATE nota SET {ubahan} WHERE id = ?", (nomor,))


# 3. Nota `sudah` dan pembayaran yang punya pasangan terkunci.

@pytest.fixture
def terpasang(klien):
    satu = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, 100)
    assert pasang(klien, bayar, keluar(klien, satu)).status_code == 200
    return satu, bayar


def test_3_nota_sudah_tidak_bisa_diubah_atau_dihapus(klien, terpasang):
    satu, _ = terpasang
    sebelum = nota_menurut_id(klien)[satu]

    assert klien.put(f"/api/nota/{satu}", json=isian(999)).status_code == 409
    assert klien.delete(f"/api/nota/{satu}").status_code == 409
    assert nota_menurut_id(klien)[satu] == sebelum


@pytest.mark.parametrize(
    "ubahan", [{"nominal": 500}, {"tanggal": "2026-12-01"}], ids=["nominal", "tanggal"]
)
def test_3_nominal_dan_tanggal_pembayaran_terkunci(klien, terpasang, ubahan):
    _, bayar = terpasang
    isi = {"nominal": 100, "tanggal": "2026-12-24", "catatan": "", **ubahan}

    assert klien.put(f"/api/pembayaran/{bayar}", json=isi).status_code == 409
    tetap = klien.get(f"/api/pembayaran/{bayar}").json()
    assert (tetap["nominal"], tetap["tanggal"]) == (100, "2026-12-24")


def test_3_catatan_tetap_bisa_diubah(klien, terpasang):
    _, bayar = terpasang
    isi = {"nominal": 100, "tanggal": "2026-12-24", "catatan": "dari Kakak"}

    assert klien.put(f"/api/pembayaran/{bayar}", json=isi).status_code == 200
    assert klien.get(f"/api/pembayaran/{bayar}").json()["catatan"] == "dari Kakak"


def test_3_pembayaran_berpasangan_tidak_bisa_dihapus(klien, terpasang):
    _, bayar = terpasang

    assert klien.delete(f"/api/pembayaran/{bayar}").status_code == 409
    assert klien.get(f"/api/pembayaran/{bayar}").status_code == 200


def test_3_setelah_dibatalkan_bisa_diubah_dan_dihapus(klien, terpasang):
    satu, bayar = terpasang

    assert klien.post(f"/api/pembayaran/{bayar}/batal").status_code == 200

    assert status_nota(klien)[satu] == "belum"
    assert klien.put(f"/api/nota/{satu}", json=isian(999)).status_code == 200
    assert klien.delete(f"/api/nota/{satu}").status_code == 200
    assert klien.delete(f"/api/pembayaran/{bayar}").status_code == 200


# 4. Jumlah berbeda boleh, tetapi harus disengaja; kelebihan tercatat sebagai selisih,
# kekurangan tetap tertagih.

@pytest.mark.parametrize(("nominal", "selisih", "dicatat", "sisa"),
                         [(150, 50, 50, 0), (80, -20, 0, 20)])
def test_4_selisih_harus_diterima_dengan_sengaja(klien, nominal, selisih, dicatat, sisa):
    satu = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, nominal)

    pilihan = keluar(klien, satu)

    tolak = pasang(klien, bayar, pilihan)

    assert tolak.status_code == 409
    assert tolak.json()["selisih"] == selisih
    assert status_nota(klien)[satu] == "belum"
    terima = pasang(klien, bayar, pilihan, True)
    assert terima.status_code == 200
    assert terima.json()["selisih"] == dicatat
    assert klien.get(f"/api/pembayaran/{bayar}").json()["selisih"] == dicatat
    assert klien.get("/api/pembayaran").json()[0]["selisih"] == dicatat
    assert klien.get("/api/ringkasan").json()["total_belum"] == sisa


def test_4_tanpa_selisih_tidak_perlu_persetujuan(klien):
    satu = nota_jadi(klien, 100)
    bayar = bayar_jadi(klien, 100)

    assert pasang(klien, bayar, keluar(klien, satu)).json()["selisih"] == 0


# 5. AI gagal tidak pernah menghilangkan foto.

def lempar_timeout(_permintaan):
    raise httpx.ReadTimeout("habis waktu")


@pytest.mark.parametrize(
    "penangan",
    [lempar_timeout, lambda _: balasan_ai("{rusak"), lambda _: httpx.Response(503)],
    ids=["timeout", "json-rusak", "http503"],
)
@pytest.mark.parametrize("jenis", ["nota", "pembayaran"])
def test_5_ai_gagal_catatan_tetap_dibuat(klien, ai, jenis, penangan):
    ai.penangan = penangan

    jawab = unggah(klien, jenis)

    assert jawab.status_code == 201
    isi = jawab.json()
    assert "manual" in isi["pesan"]
    assert isi["tanggal"] is None
    assert isi["total" if jenis == "nota" else "nominal"] is None
    assert klien.get(f"/api/foto/{jenis}/{isi['id']}").status_code == 200


def test_5_tanpa_kunci_catatan_tetap_dibuat(klien, aplikasi, pengaturan, ai):
    aplikasi.state.pengaturan = type(pengaturan)(
        folder_data=pengaturan.folder_data, berkas_kunci=pengaturan.berkas_kunci
    )

    jawab = unggah(klien)

    assert jawab.status_code == 201
    assert jawab.json()["pesan"]
    assert ai.permintaan == []
    assert len(klien.get("/api/nota").json()) == 1


def test_5_galat_tak_terduga_tidak_membuang_foto(aplikasi, ai, pengaturan):
    def meledak(_permintaan):
        raise RuntimeError("tak terduga")

    ai.penangan = meledak
    klien = TestClient(aplikasi, base_url="http://127.0.0.1:8090",
                       raise_server_exceptions=False)

    jawab = unggah(klien)

    assert jawab.status_code == 500
    assert "tak terduga" not in jawab.text
    assert len(klien.get("/api/nota").json()) == 1
    assert len(berkas_foto(pengaturan)) == 1


# 6. AI hanya mengisi draf.

def test_6_ai_tidak_menandai_diperiksa_atau_memasang(klien, ai):
    bayar = bayar_jadi(klien, 41000)
    ai.nota = {**ai.nota, "diperiksa": True, "pembayaran_id": bayar}

    isi = unggah(klien).json()

    assert isi["diperiksa"] is False
    assert isi["pengeluaran"] == []
    assert isi["status"] == "perlu_dicek"


def test_6_bukti_transfer_tidak_memasang_nota_sendiri(klien):
    satu = nota_jadi(klien, 855500)

    isi = unggah(klien, "pembayaran").json()

    assert isi["jumlah_pengeluaran"] == 0
    assert status_nota(klien)[satu] == "belum"


def test_6_draf_ai_tidak_menimpa_isian_pengguna(klien, pengaturan):
    nomor = nota_jadi(klien, 500, toko="Milik pengguna")
    bayar = bayar_jadi(klien, 700, "2026-12-01")
    draf_nota = DraftNota(toko="AI", tanggal=None, total=1, rincian=())
    draf_bukti = DraftBukti(nominal=1, tanggal="2026-01-01")

    nota.isi_draf(pengaturan.berkas_db, nomor, draf_nota)
    pembayaran.isi_draf(pengaturan.berkas_db, bayar, draf_bukti)

    assert nota_menurut_id(klien)[nomor]["toko"] == "Milik pengguna"
    assert klien.get(f"/api/pembayaran/{bayar}").json()["nominal"] == 700
