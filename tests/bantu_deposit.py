"""Pembantu test ongkir tanpa nota dan deposit supplier."""

from bantu import buat_gambar


def isian_ongkir(nominal=1000, tanggal="2026-12-11", penerima="", catatan=None) -> dict:
    """Body POST /api/ongkir/tunai dan PUT /api/pengeluaran/{id}."""
    isi = {"nominal": nominal, "tanggal": tanggal, "penerima": penerima}
    return isi if catatan is None else {**isi, "catatan": catatan}


def unggah_ongkir(klien, isi=None):
    isi = buat_gambar() if isi is None else isi
    return klien.post("/api/ongkir", files={"foto": ("foto.jpg", isi, "image/jpeg")})


def ongkir_lepas(klien, nominal, tanggal="2026-12-11", catatan="") -> int:
    """Ongkir tunai tanpa nota. Mengembalikan id pengeluaran."""
    jawab = klien.post("/api/ongkir/tunai",
                       json=isian_ongkir(nominal, tanggal, catatan=catatan))
    assert jawab.status_code == 201, jawab.text
    return jawab.json()["id"]


def isian_pemasok(nama="PP Contoh", saldo_awal=0, tanggal=None) -> dict:
    """Body POST /api/pemasok dan PUT /api/pemasok/{id}."""
    if saldo_awal and tanggal is None:
        tanggal = "2026-12-01"
    return {"nama": nama, "saldo_awal": saldo_awal, "tanggal_saldo_awal": tanggal}


def pemasok_jadi(klien, nama="PP Contoh", saldo_awal=0) -> int:
    jawab = klien.post("/api/pemasok", json=isian_pemasok(nama, saldo_awal))
    assert jawab.status_code == 201, jawab.text
    return jawab.json()["id"]


def pemasok(klien, nomor) -> dict:
    return klien.get(f"/api/pemasok/{nomor}").json()


def unggah_deposit(klien, pemasok_id, arah, isi=None):
    isi = buat_gambar() if isi is None else isi
    return klien.post(f"/api/pemasok/{pemasok_id}/deposit?arah={arah}",
                      files={"foto": ("foto.jpg", isi, "image/jpeg")})


def simpan_deposit(klien, nomor, nominal, tanggal="2026-12-05"):
    return klien.put(f"/api/deposit/{nomor}",
                     json={"nominal": nominal, "tanggal": tanggal})


def deposit_jadi(klien, pemasok_id, arah, nominal, tanggal="2026-12-05") -> int:
    """Uang deposit yang sudah diperiksa."""
    jawab = unggah_deposit(klien, pemasok_id, arah)
    assert jawab.status_code == 201, jawab.text
    nomor = jawab.json()["id"]
    assert simpan_deposit(klien, nomor, nominal, tanggal).status_code == 200
    return nomor


def potong(klien, nota_id, pemasok_id):
    return klien.put(f"/api/nota/{nota_id}/deposit", json={"pemasok_id": pemasok_id})


def ringkasan(klien) -> dict:
    return klien.get("/api/ringkasan").json()
