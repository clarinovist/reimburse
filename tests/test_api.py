import pytest
from bantu import (bayar_jadi, berkas_foto, buat_gambar, isian, keluar, nota_jadi,
                   nota_menurut_id, pasang, unggah)


def test_unggah_nota_mengisi_draf_dari_ai(klien):
    jawab = unggah(klien)

    assert jawab.status_code == 201
    isi = jawab.json()
    assert isi["pesan"] is None
    assert (isi["toko"], isi["tanggal"], isi["total"]) == (
        "Toko Uji", "2026-12-20", 41000)
    assert [b["nama"] for b in isi["rincian"]] == ["Kopi", "Latte"]
    assert isi["peringatan"] == []
    assert isi["status"] == "perlu_dicek"
    assert isi["tanggal_reimburse"] is None


@pytest.mark.parametrize("jenis", ["nota", "pembayaran"])
def test_berkas_sama_persis_ditolak_dengan_id_yang_ada(klien, pengaturan, ai, jenis):
    isi = buat_gambar()
    pertama = unggah(klien, jenis, isi).json()["id"]
    panggilan = len(ai.permintaan)

    jawab = unggah(klien, jenis, isi)

    assert jawab.status_code == 409
    assert jawab.json()["id"] == pertama
    assert len(klien.get(f"/api/{jenis}").json()) == 1
    assert len(berkas_foto(pengaturan)) == 1
    assert len(ai.permintaan) == panggilan


def test_menyimpan_butuh_total_dan_tanggal_toko_boleh_kosong(klien):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}", json=isian(5000, toko=""))

    assert jawab.status_code == 200
    assert (jawab.json()["toko"], jawab.json()["status"]) == ("", "belum")


@pytest.mark.parametrize(
    "isi",
    [isian(tanggal=None), isian(tanggal=""), isian(total=None),
     {"total": 5000, "rincian": []}, {"tanggal": "2026-12-01", "rincian": []}],
)
def test_menyimpan_tanpa_tanggal_atau_total_ditolak(klien, isi):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}", json=isi)

    assert jawab.status_code == 422
    assert nota_menurut_id(klien)[nomor]["status"] == "perlu_dicek"


def test_draf_boleh_tanpa_tanggal_dan_server_tidak_mengarangnya(klien, ai):
    ai.nota = {"toko": None, "tanggal": None, "total": 25000, "rincian": []}

    isi = unggah(klien).json()

    assert (isi["toko"], isi["tanggal"], isi["total"]) == ("", None, 25000)
    assert nota_menurut_id(klien)[isi["id"]]["tanggal"] is None


def test_menyimpan_merapikan_teks(klien):
    nomor = unggah(klien).json()["id"]

    isi = klien.put(f"/api/nota/{nomor}", json=isian(toko="  Warung  ")).json()

    assert isi["toko"] == "Warung"


@pytest.mark.parametrize(
    "ubahan",
    [{"tanggal": "2026-13-01"}, {"tanggal": 0}, {"toko": "a" * 201},
     {"diperiksa": False}, {"pembayaran_id": 1}],
)
def test_isian_nota_tidak_sah_ditolak(klien, ubahan):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}", json={**isian(), **ubahan})

    assert jawab.status_code == 422


@pytest.mark.parametrize(
    "isi",
    [{}, {"nominal": 100}, {"tanggal": "2026-12-24"},
     {"nominal": 0, "tanggal": "2026-12-24"},
     {"nominal": 100, "tanggal": ""},
     {"nominal": 10_000_000_001, "tanggal": "2026-12-24"}],
)
def test_pembayaran_wajib_nominal_dan_tanggal(klien, isi):
    nomor = unggah(klien, "pembayaran").json()["id"]

    assert klien.put(f"/api/pembayaran/{nomor}", json=isi).status_code == 422


def test_pembayaran_tanpa_isian_tidak_bisa_dipasang(klien, ai):
    ai.bukti = {"nominal": None, "tanggal": None}
    satu = nota_jadi(klien, 100)
    bayar = unggah(klien, "pembayaran").json()["id"]

    assert pasang(klien, bayar, keluar(klien, satu), True).status_code == 409
    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()
    assert usul == {"pengeluaran_ids": [], "ambigu": False}


def test_tanggal_reimburse_adalah_tanggal_transfer(klien):
    satu, dua = nota_jadi(klien, 100), nota_jadi(klien, 200)
    bayar = bayar_jadi(klien, 100, "2026-11-05")
    pasang(klien, bayar, keluar(klien, satu))

    semua = nota_menurut_id(klien)

    assert semua[satu]["tanggal_reimburse"] == "2026-11-05"
    assert semua[satu]["status"] == "sudah"
    assert semua[dua]["tanggal_reimburse"] is None
    detail = klien.get(f"/api/pembayaran/{bayar}").json()
    assert [n["tanggal_reimburse"] for n in detail["nota"]] == ["2026-11-05"]
    klien.post(f"/api/pembayaran/{bayar}/batal")
    assert nota_menurut_id(klien)[satu]["tanggal_reimburse"] is None


def test_daftar_disaring_menurut_status(klien):
    dicek = unggah(klien).json()["id"]
    belum = nota_jadi(klien, 100)
    sudah = nota_jadi(klien, 200)
    pasang(klien, bayar_jadi(klien, 200), keluar(klien, sudah))

    for status, nomor in [("perlu_dicek", dicek), ("belum", belum), ("sudah", sudah)]:
        daftar = klien.get(f"/api/nota?status={status}").json()
        assert [n["id"] for n in daftar] == [nomor]
        assert isinstance(daftar[0]["rincian"], list)
    assert klien.get("/api/nota?status=ngawur").status_code == 422


def test_daftar_diurutkan_tertua_dulu(klien):
    baru = nota_jadi(klien, 1, "2026-12-11")
    lama = nota_jadi(klien, 2, "2026-12-09")

    assert [n["id"] for n in klien.get("/api/nota").json()] == [lama, baru]


def test_ringkasan(klien):
    unggah(klien)
    nota_jadi(klien, 100)
    nota_jadi(klien, 250)
    lunas = nota_jadi(klien, 999)
    pasang(klien, bayar_jadi(klien, 999), keluar(klien, lunas))

    assert klien.get("/api/ringkasan").json() == {
        "total_belum": 350, "jumlah_belum": 2, "jumlah_perlu_dicek": 1,
        "talangan_deposit": 0, "pegang_deposit": 0}


def test_ringkasan_kosong(klien):
    assert klien.get("/api/ringkasan").json() == {
        "total_belum": 0, "jumlah_belum": 0, "jumlah_perlu_dicek": 0,
        "talangan_deposit": 0, "pegang_deposit": 0}


def test_usulan_hanya_dari_nota_belum(klien):
    sudah = nota_jadi(klien, 300, "2026-12-01")
    pasang(klien, bayar_jadi(klien, 300), keluar(klien, sudah))
    unggah(klien)
    satu = nota_jadi(klien, 100, "2026-12-02")
    dua = nota_jadi(klien, 200, "2026-12-03")
    nota_jadi(klien, 300, "2026-12-30")
    bayar = bayar_jadi(klien, 300)

    usul = klien.get(f"/api/pembayaran/{bayar}/usulan").json()

    assert usul == {"pengeluaran_ids": keluar(klien, satu, dua), "ambigu": False}


ISI_BAYAR = {"nominal": 1, "tanggal": "2026-12-01"}
ISI_PASANG = {"pengeluaran_ids": [1], "terima_selisih": False}


@pytest.mark.parametrize(
    ("metode", "alamat", "isi"),
    [("put", "/api/nota/99", isian()), ("delete", "/api/nota/99", None),
     ("get", "/api/pembayaran/99", None), ("put", "/api/pembayaran/99", ISI_BAYAR),
     ("delete", "/api/pembayaran/99", None),
     ("get", "/api/pembayaran/99/usulan", None),
     ("post", "/api/pembayaran/99/pasang", ISI_PASANG),
     ("post", "/api/pembayaran/99/batal", None)],
)
def test_catatan_yang_tidak_ada_404(klien, metode, alamat, isi):
    opsi = {} if isi is None else {"json": isi}

    jawab = getattr(klien, metode)(alamat, **opsi)

    assert jawab.status_code == 404
    assert jawab.json()["pesan"]


def test_hapus_ikut_menghapus_foto_dan_boleh_diunggah_lagi(klien, pengaturan):
    isi = buat_gambar()
    nomor = unggah(klien, isi=isi).json()["id"]

    assert klien.delete(f"/api/nota/{nomor}").status_code == 200

    assert berkas_foto(pengaturan) == []
    assert unggah(klien, isi=isi).status_code == 201


def test_halaman_utama_dan_aset_disajikan_tanpa_sumber_luar(klien):
    halaman = klien.get("/")

    assert halaman.status_code == 200
    assert "Reimburse" in halaman.text
    assert "http://" not in halaman.text
    assert "https://" not in halaman.text
    assert klien.get("/style.css").status_code == 200
    assert klien.get("/js/app.js").status_code == 200
    assert klien.get("/docs").status_code == 404
