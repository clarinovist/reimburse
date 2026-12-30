"""Supplier dan uang deposit: saldo berjalan, talangan, dan saldo tidak pernah minus."""

import pytest
from bantu import (bayar_jadi, berkas_foto, buat_gambar, nota_jadi, nota_menurut_id,
                   pasang, unggah, unggah_pengeluaran)
from bantu_deposit import (deposit_jadi, isian_pemasok, ongkir_lepas, pemasok,
                           pemasok_jadi, potong, ringkasan, simpan_deposit,
                           unggah_deposit, unggah_ongkir)

from app import db

JUTA = 1_000_000


def uang(klien, nomor) -> tuple:
    isi = pemasok(klien, nomor)
    return isi["saldo"], isi["pegang"], isi["talangan"]


def belum(klien) -> int:
    return ringkasan(klien)["total_belum"]


def test_contoh_angka_dari_awal_sampai_reimburse(klien):
    nomor = pemasok_jadi(klien, saldo_awal=3 * JUTA)

    deposit_jadi(klien, nomor, "masuk", 40 * JUTA)
    assert (uang(klien, nomor), belum(klien)) == ((3 * JUTA, 40 * JUTA, 0), 0)
    deposit_jadi(klien, nomor, "keluar", 40 * JUTA)
    assert (uang(klien, nomor), belum(klien)) == ((43 * JUTA, 0, 0), 0)

    nota = nota_jadi(klien, 15 * JUTA)
    assert potong(klien, nota, nomor).status_code == 200
    assert (uang(klien, nomor), belum(klien)) == ((28 * JUTA, 0, 0), 0)
    isi = nota_menurut_id(klien)[nota]
    assert (isi["status"], isi["potong_deposit"], isi["sisa"], isi["lunas"]) == (
        "sudah", 15 * JUTA, 0, True)
    assert isi["pemasok"] == {"id": nomor, "nama": "PP Contoh"}
    assert (isi["pengeluaran"], isi["tanggal_reimburse"]) == ([], None)

    angkut = ongkir_lepas(klien, 300_000)
    assert belum(klien) == 300_000
    bayar = bayar_jadi(klien, 300_000)
    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()
    assert usul == {"pengeluaran_ids": [angkut], "ambigu": False}
    assert pasang(klien, bayar, [angkut]).status_code == 200
    assert (belum(klien), uang(klien, nomor)[0]) == (0, 28 * JUTA)


def test_keluar_lebih_dulu_menjadi_talangan_lalu_hilang(klien):
    nomor = pemasok_jadi(klien)

    deposit_jadi(klien, nomor, "keluar", 40 * JUTA)

    assert uang(klien, nomor) == (40 * JUTA, 0, 40 * JUTA)
    assert ringkasan(klien) == {
        "total_belum": 40 * JUTA, "jumlah_belum": 0, "jumlah_perlu_dicek": 0,
        "talangan_deposit": 40 * JUTA, "pegang_deposit": 0}
    deposit_jadi(klien, nomor, "masuk", 40 * JUTA)
    assert (uang(klien, nomor), belum(klien)) == ((40 * JUTA, 0, 0), 0)


@pytest.mark.parametrize(("keluar", "pegang", "talangan"), [
    ([20], 20, 0), ([20, 20], 0, 0), ([35], 5, 0), ([45], 0, 5)],
    ids=["separuh", "dua-kali", "kurang", "lebih"])
def test_saldo_berjalan_tanpa_pasangan_satu_satu(klien, keluar, pegang, talangan):
    nomor = pemasok_jadi(klien)
    deposit_jadi(klien, nomor, "masuk", 40 * JUTA)

    for nominal in keluar:
        deposit_jadi(klien, nomor, "keluar", nominal * JUTA)

    assert uang(klien, nomor) == (sum(keluar) * JUTA, pegang * JUTA, talangan * JUTA)
    assert belum(klien) == talangan * JUTA


def test_antar_supplier_tidak_saling_menutup(klien):
    satu, dua = pemasok_jadi(klien, "A"), pemasok_jadi(klien, "B")
    deposit_jadi(klien, satu, "masuk", 10)
    deposit_jadi(klien, dua, "keluar", 7)

    isi = ringkasan(klien)

    assert (isi["pegang_deposit"], isi["talangan_deposit"], isi["total_belum"]) == (
        10, 7, 7)


def test_hitungan_tidak_berlipat_dengan_banyak_uang_dan_nota(klien):
    nomor = pemasok_jadi(klien, saldo_awal=100)
    for _ in range(2):
        deposit_jadi(klien, nomor, "masuk", 50)
        deposit_jadi(klien, nomor, "keluar", 30)
        assert potong(klien, nota_jadi(klien, 20), nomor).status_code == 200

    assert uang(klien, nomor) == (120, 40, 0)


def test_belum_diperiksa_tidak_dihitung(klien, pengaturan):
    nomor = pemasok_jadi(klien)

    masuk = unggah_deposit(klien, nomor, "masuk")
    keluar = unggah_deposit(klien, nomor, "keluar")

    assert (masuk.status_code, keluar.status_code) == (201, 201)
    assert (masuk.json()["nominal"], masuk.json()["tanggal"]) == (855500, "2026-12-24")
    assert (keluar.json()["nominal"], keluar.json()["tanggal"]) == (41000, "2026-12-19")
    assert set(masuk.json()) == {"id", "pemasok_id", "arah", "nominal", "tanggal",
                                 "diperiksa", "dibuat", "pesan"}
    assert uang(klien, nomor) == (0, 0, 0)
    assert pemasok(klien, nomor)["belum_diperiksa"] == 2
    assert berkas_foto(pengaturan) == [
        "deposit/0001/bukti.jpg", "deposit/0002/bukti.jpg"]


def test_simpan_ambil_foto_dan_hapus(klien, pengaturan):
    nomor = pemasok_jadi(klien)
    baru = unggah_deposit(klien, nomor, "keluar").json()["id"]

    jawab = simpan_deposit(klien, baru, 500, "2026-12-06")

    assert jawab.status_code == 200
    assert klien.get(f"/api/deposit/{baru}").json() == jawab.json()
    assert (jawab.json()["nominal"], jawab.json()["diperiksa"]) == (500, True)
    foto = klien.get(f"/api/foto/deposit/{baru}")
    assert (foto.status_code, foto.headers["content-type"]) == (200, "image/jpeg")
    assert klien.delete(f"/api/deposit/{baru}").json() == {"id": baru}
    assert berkas_foto(pengaturan) == []
    for alamat in (f"/api/deposit/{baru}", f"/api/foto/deposit/{baru}"):
        assert klien.get(alamat).status_code == 404


def test_draf_ai_hanya_selama_belum_diperiksa(klien, pengaturan):
    from app import deposit_api
    from app.baca import DraftBukti

    nomor = deposit_jadi(klien, pemasok_jadi(klien), "masuk", 9)

    deposit_api.isi_draf(pengaturan.berkas_db, nomor, DraftBukti(1, "2026-01-01"))

    assert klien.get(f"/api/deposit/{nomor}").json()["nominal"] == 9


@pytest.mark.parametrize("panggil", [
    lambda k: unggah_deposit(k, 99, "masuk"),
    lambda k: k.get("/api/pemasok/99"),
    lambda k: k.put("/api/pemasok/99", json=isian_pemasok()),
    lambda k: k.get("/api/deposit/99"),
    lambda k: simpan_deposit(k, 99, 1),
    lambda k: k.delete("/api/deposit/99"),
    lambda k: k.get("/api/foto/deposit/99"),
], ids=["unggah", "lihat", "ubah", "uang", "simpan", "hapus", "foto"])
def test_yang_tidak_ada_404(klien, ai, pengaturan, panggil):
    assert panggil(klien).status_code == 404
    assert (ai.permintaan, berkas_foto(pengaturan)) == ([], [])


def test_arah_dan_isian_uang_tidak_sah(klien, pengaturan):
    nomor = pemasok_jadi(klien)
    assert unggah_deposit(klien, nomor, "lain").status_code == 422
    baru = unggah_deposit(klien, nomor, "masuk").json()["id"]

    for nominal, tanggal in ((0, "2026-12-01"), (1.5, "2026-12-01"), (1, "kemarin")):
        assert simpan_deposit(klien, baru, nominal, tanggal).status_code == 422


def test_daftar_supplier_dan_rincian(klien):
    dua = pemasok_jadi(klien, "Zaitun")
    satu = pemasok_jadi(klien, "abadi", saldo_awal=100)
    keluar = deposit_jadi(klien, satu, "keluar", 50, "2026-12-09")
    masuk = deposit_jadi(klien, satu, "masuk", 60, "2026-12-08")
    nota = nota_jadi(klien, 20, "2026-12-10", "Toko A")
    potong(klien, nota, satu)

    daftar = klien.get("/api/pemasok").json()

    assert [p["id"] for p in daftar] == [satu, dua]
    assert set(daftar[0]) == {
        "id", "nama", "saldo_awal", "tanggal_saldo_awal", "dibuat", "saldo",
        "pegang", "talangan", "belum_diperiksa"}
    rinci = pemasok(klien, satu)
    assert {k: rinci[k] for k in daftar[0]} == daftar[0]
    assert [u["id"] for u in rinci["uang"]] == [masuk, keluar]
    assert set(rinci["uang"][0]) == {"id", "pemasok_id", "arah", "nominal", "tanggal",
                                     "diperiksa", "dibuat"}
    assert rinci["nota"] == [{"id": nota, "toko": "Toko A", "tanggal": "2026-12-10",
                              "total": 20, "potong_deposit": 20}]


def test_nama_kembar_ditolak_tanpa_beda_huruf(klien):
    pemasok_jadi(klien, "PP Contoh")
    lain = pemasok_jadi(klien, "Lain")

    baru = klien.post("/api/pemasok", json=isian_pemasok(" pp contoh "))
    ubah = klien.put(f"/api/pemasok/{lain}", json=isian_pemasok("PP CONTOH"))

    assert (baru.status_code, ubah.status_code) == (409, 409)
    sendiri = klien.put(f"/api/pemasok/{lain}", json=isian_pemasok("lain", 5))
    assert (sendiri.status_code, sendiri.json()["saldo"]) == (200, 5)


@pytest.mark.parametrize("isi", [
    isian_pemasok(""), isian_pemasok("   "), isian_pemasok("a" * 201),
    isian_pemasok(saldo_awal=-1, tanggal="2026-12-01"),
    isian_pemasok(saldo_awal=10_000_000_001),
    isian_pemasok(tanggal="2026-02-30"),
    {"nama": "A", "saldo_awal": 5, "tanggal_saldo_awal": None},
    {"nama": "A", "saldo_awal": 5},
    {"nama": "A", "saldo": 1},
])
def test_isian_supplier_tidak_sah(klien, isi):
    assert klien.post("/api/pemasok", json=isi).status_code == 422
    assert klien.get("/api/pemasok").json() == []


def potret(klien, pengaturan, nomor):
    return (pemasok(klien, nomor), ringkasan(klien), berkas_foto(pengaturan))


@pytest.mark.parametrize("cara", ["kecilkan-keluar", "hapus-keluar", "saldo-awal"])
def test_saldo_tidak_boleh_minus(klien, pengaturan, cara):
    nomor = pemasok_jadi(klien, saldo_awal=10)
    keluar = deposit_jadi(klien, nomor, "keluar", 20)
    assert potong(klien, nota_jadi(klien, 25), nomor).status_code == 200
    sebelum = potret(klien, pengaturan, nomor)

    if cara == "kecilkan-keluar":
        jawab = simpan_deposit(klien, keluar, 14)
    elif cara == "hapus-keluar":
        jawab = klien.delete(f"/api/deposit/{keluar}")
    else:
        jawab = klien.put(f"/api/pemasok/{nomor}", json=isian_pemasok(saldo_awal=4))

    assert jawab.status_code == 409
    assert "Saldo deposit PP Contoh" in jawab.json()["pesan"]
    assert potret(klien, pengaturan, nomor) == sebelum
    assert simpan_deposit(klien, keluar, 15).status_code == 200
    assert uang(klien, nomor)[0] == 0


def test_hapus_uang_masuk_selalu_boleh(klien):
    nomor = pemasok_jadi(klien)
    masuk = deposit_jadi(klien, nomor, "masuk", 20)
    deposit_jadi(klien, nomor, "keluar", 20)
    potong(klien, nota_jadi(klien, 20), nomor)

    assert klien.delete(f"/api/deposit/{masuk}").status_code == 200
    assert uang(klien, nomor) == (0, 0, 20)


TEMPAT = ["nota", "bayar", "ongkir", "pembayaran", "ongkir_lepas", "deposit"]


def pakai(klien, tempat, isi, nota, supplier):
    if tempat in ("nota", "pembayaran"):
        return unggah(klien, tempat, isi)
    if tempat == "ongkir_lepas":
        return unggah_ongkir(klien, isi)
    if tempat == "deposit":
        return unggah_deposit(klien, supplier, "keluar", isi)
    return unggah_pengeluaran(klien, nota, tempat, isi)


@pytest.mark.parametrize(("pertama", "kedua"), [
    (a, b) for a in TEMPAT for b in TEMPAT
    if {"ongkir_lepas", "deposit"} & {a, b}])
def test_foto_sama_ditolak_lintas_tempat(klien, pengaturan, pertama, kedua):
    pemasok_jadi(klien, "Lain")
    supplier = pemasok_jadi(klien)
    induk, lain = nota_jadi(klien, 100), nota_jadi(klien, 200)
    isi = buat_gambar()
    awal = pakai(klien, pertama, isi, induk, supplier)
    assert awal.status_code == 201
    nomor = supplier if pertama == "deposit" else awal.json()["id"]
    sebelum = berkas_foto(pengaturan)

    jawab = pakai(klien, kedua, isi, lain, supplier)

    assert jawab.status_code == 409
    assert (jawab.json()["dipakai"], jawab.json()["id"]) == (pertama, nomor)
    pesan = jawab.json()["pesan"]
    assert "None" not in pesan
    if pertama == "ongkir_lepas":
        assert f"ongkir tanpa nota nomor {nomor}" in pesan
    if pertama == "deposit":
        assert "bukti deposit di supplier PP Contoh" in pesan
    assert berkas_foto(pengaturan) == sebelum


def test_jejak_supplier_dan_uang(klien, pengaturan):
    nomor = pemasok_jadi(klien)
    klien.put(f"/api/pemasok/{nomor}", json=isian_pemasok(saldo_awal=1))
    baru = deposit_jadi(klien, nomor, "masuk", 5)
    klien.delete(f"/api/deposit/{baru}")

    with db.buka(pengaturan.berkas_db) as kon:
        jejak = [tuple(r) for r in kon.execute(
            "SELECT aksi, jenis, nomor, nota_id FROM jejak ORDER BY id")]

    assert jejak == [
        ("tambah", "pemasok", nomor, None), ("ubah", "pemasok", nomor, None),
        ("unggah", "deposit", baru, None), ("ubah", "deposit", baru, None),
        ("hapus", "deposit", baru, None)]
