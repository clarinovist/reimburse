"""Frontend: ongkir tanpa nota dan reimburse yang memuatnya."""

import json

from bantu_halaman import PERLU_NODE, jalankan
from bantu_layar import butir, diganti, layar, nota

from app.main import FOLDER_STATIS

_ISI = """
isi('nominal-keluar', '300.000');
isi('tanggal-keluar', '2026-12-11');
isi('penerima-keluar', 'Angkutan Contoh');
isi('catatan-ongkir', 'Kiriman karung');
"""


@PERLU_NODE
def test_ongkir_tunai_baru_disimpan_sekali():
    hasil = layar("""
await buka('#/ongkir/baru');
hasil.kosong = [cari('Isi nominal dulu').disabled, teks()];
""" + _ISI + """
const bentuk = semua().find((s) => s.tag === 'form');
bentuk.picu('submit');
bentuk.picu('submit');
await tunggu();
hasil.kirim = pengubah();
hasil.ke = location.hash;
""", {"POST api/ongkir/tunai": (201, butir(id=7)), "api/ongkir/7": butir(id=7)})

    assert hasil["kosong"][0] is True
    assert hasil["kirim"] == [["POST", "api/ongkir/tunai", {
        "nominal": 300000, "tanggal": "2026-12-11", "penerima": "Angkutan Contoh",
        "catatan": "Kiriman karung"}]]
    assert hasil["ke"] == "#/ongkir/7"


@PERLU_NODE
def test_jawaban_lambat_tidak_menarik_dari_halaman_lain():
    hasil = layar("""
let jawabSimpan;
jawaban['POST api/ongkir/tunai'] = new Promise((selesai) => { jawabSimpan = selesai; });
await buka('#/ongkir/baru');
""" + _ISI + """
await kirimForm('nominal-keluar');
hasil.terkunci = semua().find((s) => s.atribut.type === 'submit').disabled;
await buka('#/deposit');
isi('nama-pemasok', 'belum disimpan');
jawabSimpan([201, { id: 7 }]);
await tunggu();
hasil.ke = location.hash;
hasil.nama = dom.cari('nama-pemasok').value;
""")

    assert hasil["terkunci"] is True
    assert (hasil["ke"], hasil["nama"]) == ("#/deposit", "belum disimpan")


@PERLU_NODE
def test_hapus_ongkir_hanya_untuk_admin():
    naskah = """
await buka('#/ongkir/2');
hasil.tombol = Boolean(cari('Hapus ongkir'));
hasil.teks = teks();
"""
    admin = layar(naskah + "await klik('Hapus ongkir'); hasil.kirim = pengubah();",
                  {"api/ongkir/2": butir(), "DELETE api/pengeluaran/2": butir()})
    biasa = layar(naskah, {"api/ongkir/2": butir()}, admin=False)

    assert (admin["tombol"], biasa["tombol"]) == (True, False)
    assert admin["kirim"] == [["DELETE", "api/pengeluaran/2", None]]
    assert "Belum diganti kakak" in biasa["teks"]


@PERLU_NODE
def test_ongkir_yang_sudah_diganti_terkunci():
    sudah = butir(sudah_diganti=300000, penggantian=[diganti(3)],
                  tanggal_reimburse="2026-12-12", layak=False, status="sudah",
                  catatan="Kiriman karung")

    hasil = layar("""
await buka('#/ongkir/2');
hasil.teks = teks();
hasil.bukti = cari('Buka bukti reimburse').atribut.href;
hasil.isian = semua().filter((s) => s.tag === 'input').length;
hasil.hapus = Boolean(cari('Hapus ongkir'));
""", {"api/ongkir/2": sudah})

    assert "Sudah diganti" in hasil["teks"] and "Kiriman karung" in hasil["teks"]
    assert (hasil["bukti"], hasil["isian"], hasil["hapus"]) == ("#/bayar/3", 0, False)


_BUKTI = {"id": 4, "nominal": 300000, "tanggal": "2026-12-12", "catatan": "",
          "jumlah_pengeluaran": 0, "total_terpasang": 0, "selisih": None,
          "nota": [], "ongkir": []}


@PERLU_NODE
def test_reimburse_mencentang_ongkir_tanpa_nota():
    terpasang = {**_BUKTI, "jumlah_pengeluaran": 1, "total_terpasang": 300000, "selisih": 0,
                 "ongkir": [butir(sudah_diganti=300000, penggantian=[diganti(4)],
                                  status="sudah", layak=False)]}
    hasil = layar("""
await buka('#/bayar/4');
hasil.daftar = teks();
hasil.periksa = cari('Periksa dulu buktinya').atribut.href;
jawaban['api/pembayaran/4'] = [200, TERPASANG];
await klik('Tandai sudah direimburse');
hasil.kirim = pengubah();
hasil.selesai = teks();
await buka('#/');
await buka('#/bayar/4');
hasil.terpasang = teks();
hasil.tautan = cari('Ongkir, tanpa nota').atribut.href;
""".replace("TERPASANG", json.dumps(terpasang)), {
        "api/pembayaran/4": _BUKTI,
        "api/pembayaran/4/usulan": {"pengeluaran_ids": [2], "ambigu": False},
        "api/ongkir": [butir(), butir(id=5, diperiksa=False, layak=False, status="perlu_dicek")],
        "PUT api/pembayaran/4": _BUKTI, "POST api/pembayaran/4/pasang": terpasang,
    })

    assert "Ongkir, tanpa nota" in hasil["daftar"] and "Angkutan Contoh" in hasil["daftar"]
    assert hasil["periksa"] == "#/ongkir/5"
    assert hasil["kirim"][-1] == ["POST", "api/pembayaran/4/pasang",
                                  {"pengeluaran_ids": [2], "terima_selisih": False}]
    assert "Clear" in hasil["selesai"]
    assert "1 pembayaran sudah diganti" in hasil["terpasang"]
    assert "Ongkir, tanpa nota" in hasil["terpasang"]
    assert hasil["tautan"] == "#/ongkir/2"


@PERLU_NODE
def test_foto_ganda_menyebut_tempatnya():
    modul = json.dumps((FOLDER_STATIS / "js" / "unggah.js").as_uri())

    hasil = jalankan(f"""
const m = await import({modul});
const ganda = (dipakai) => m.statusButir({{ status: 'ganda', pemakai: {{ dipakai, id: 3 }} }});
console.log(JSON.stringify(['ongkir_lepas', 'deposit', 'nota', 'pembayaran'].map(ganda)));
""")

    assert hasil == ["Sudah pernah diunggah, ada di ongkir tanpa nota",
                     "Sudah pernah diunggah, ada di deposit supplier",
                     "Sudah pernah diunggah, ada di Pembelian 3",
                     "Sudah pernah diunggah, ada di Reimburse 3"]


@PERLU_NODE
def test_unggah_ongkir_dan_deposit_punya_tujuannya():
    hasil = layar("""
await buka('#/unggah/ongkir');
hasil.ongkir = teks();
await klik('Isi ongkir tunai');
hasil.tunai = location.hash;
await buka('#/unggah/deposit/1/masuk');
hasil.masuk = teks();
await buka('#/unggah/deposit/1/keluar');
hasil.keluar = teks();
""", {"api/pemasok/1": {"id": 1, "nama": "CV Karung Contoh", "uang": [], "nota": []},
      "api/nota": [nota()]})

    assert "Unggah bukti ongkir" in hasil["ongkir"]
    assert hasil["tunai"] == "#/ongkir/baru"
    assert "Kakak ke kamu" in hasil["masuk"] and "CV Karung Contoh" in hasil["masuk"]
    assert "Kamu ke supplier" in hasil["keluar"]
