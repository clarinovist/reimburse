"""Frontend: halaman supplier, periksa bukti deposit, dan potong deposit di pembelian."""

import json

from bantu_halaman import PERLU_NODE
from bantu_layar import SUPPLIER, layar, nota, pemasok

_UANG = [
    {"id": 1, "pemasok_id": 1, "arah": "masuk", "nominal": 40000000, "tanggal": "2026-12-05",
     "diperiksa": True, "dibuat": "x"},
    {"id": 2, "pemasok_id": 1, "arah": "keluar", "nominal": 38000000, "tanggal": "2026-12-06",
     "diperiksa": True, "dibuat": "x"},
    {"id": 3, "pemasok_id": 1, "arah": "keluar", "nominal": None, "tanggal": None,
     "diperiksa": False, "dibuat": "x"},
]
_RINCI = {**pemasok(pegang=2000000, saldo=26000000, belum_diperiksa=1), "uang": _UANG,
          "nota": [{"id": 9, "toko": SUPPLIER, "tanggal": "2026-12-10", "total": 15000000,
                    "potong_deposit": 15000000}]}


@PERLU_NODE
def test_halaman_supplier_dan_riwayat():
    hasil = layar("""
await buka('#/pemasok/1');
hasil.teks = teks();
hasil.masuk = cari('Uang masuk dari kakak').atribut.href;
hasil.keluar = cari('Transfer ke supplier').atribut.href;
hasil.teruskan = cari('Teruskan ke supplier').atribut.href;
hasil.baris = semua().filter((s) => s.atribut.class?.includes('riwayat-uang')).map(rapat);
""", {"api/pemasok/1": _RINCI})

    assert "Rp26.000.000" in hasil["teks"] and "Uang kakak yang kamu pegang" in hasil["teks"]
    assert "Kamu talangi dulu" not in hasil["teks"]
    assert (hasil["masuk"], hasil["keluar"], hasil["teruskan"]) == (
        "#/unggah/deposit/1/masuk", "#/unggah/deposit/1/keluar", "#/unggah/deposit/1/keluar")
    # Terbaru dulu: yang belum diperiksa, potongan nota, keluar, masuk, lalu saldo awal.
    awalan = [b.split(" ")[0] for b in hasil["baris"]]
    assert awalan == ["Transfer", "Pembelian", "Transfer", "Uang", "Saldo"]
    assert "Belum diperiksa" in hasil["baris"][0]
    assert "- Rp15.000.000" in hasil["baris"][1]
    assert "+ Rp38.000.000" in hasil["baris"][2]
    assert "Kakak ke kamu" in hasil["baris"][3] and "+" not in hasil["baris"][3]


@PERLU_NODE
def test_tambah_supplier_butuh_tanggal_saldo_awal():
    hasil = layar("""
await buka('#/deposit');
hasil.daftar = teks();
isi('nama-pemasok', 'CV Karung Contoh');
isi('saldo-awal', '3.000.000');
hasil.tanpaTanggal = cari('Isi tanggal saldo awal').disabled;
isi('tanggal-saldo', '2026-12-01');
await kirimForm('nama-pemasok');
hasil.kirim = pengubah();
hasil.ke = location.hash;
""", {"POST api/pemasok": (201, pemasok()), "api/pemasok/1": _RINCI})

    assert "Belum ada supplier" in hasil["daftar"]
    assert hasil["tanpaTanggal"] is True
    assert hasil["kirim"] == [["POST", "api/pemasok", {
        "nama": "CV Karung Contoh", "saldo_awal": 3000000,
        "tanggal_saldo_awal": "2026-12-01"}]]
    assert hasil["ke"] == "#/pemasok/1"


@PERLU_NODE
def test_ubah_saldo_awal_dan_galatnya_tidak_menghapus_isian():
    hasil = layar("""
await buka('#/pemasok/1');
await klik('Ubah nama atau saldo awal');
isi('saldo-awal', '1.000');
await kirimForm('saldo-awal');
hasil.pesan = dom.cari('pesan').textContent;
hasil.isian = dom.cari('saldo-awal').value;
hasil.kirim = pengubah();
""", {"api/pemasok/1": _RINCI,
      "PUT api/pemasok/1": (409, {"pesan": "Saldo deposit akan menjadi minus."})})

    assert "minus" in hasil["pesan"] and hasil["isian"] == "1.000"
    assert hasil["kirim"][0][2]["saldo_awal"] == 1000


@PERLU_NODE
def test_periksa_bukti_deposit_lalu_kembali_ke_supplier():
    hasil = layar("""
await buka('#/uang/3');
hasil.teks = teks();
hasil.kembali = cari('Kembali ke supplier').atribut.href;
isi('nominal-uang', '2.000.000');
isi('tanggal-uang', '2026-12-07');
await kirimForm('nominal-uang');
hasil.kirim = pengubah();
hasil.ke = location.hash;
""", {"api/deposit/3": _UANG[2], "api/pemasok/1": _RINCI, "PUT api/deposit/3": _UANG[2]})

    assert "Transfer ke supplier" in hasil["teks"] and "Hapus bukti" in hasil["teks"]
    assert hasil["kembali"] == "#/pemasok/1"
    assert hasil["kirim"] == [["PUT", "api/deposit/3",
                               {"nominal": 2000000, "tanggal": "2026-12-07"}]]
    assert hasil["ke"] == "#/pemasok/1"


@PERLU_NODE
def test_hapus_bukti_deposit_hanya_untuk_admin():
    hasil = layar("await buka('#/uang/3'); hasil.teks = teks();",
                  {"api/deposit/3": _UANG[2], "api/pemasok/1": _RINCI}, admin=False)

    assert "Hapus" not in hasil["teks"]


_LAIN = pemasok(id=2, nama="PP Lain", saldo=9000000)
_KOSONG = pemasok(id=3, nama="PP Kosong", saldo=0)
_POTONG = nota(potong_deposit=4000000, sisa=1000000, pemasok={"id": 1, "nama": SUPPLIER})
_LUNAS = nota(potong_deposit=5000000, sisa=0, lunas=True, status="sudah",
              pemasok={"id": 1, "nama": SUPPLIER})


@PERLU_NODE
def test_potong_memilih_supplier_nama_sama_paling_atas_lalu_lepas():
    hasil = layar("""
await buka('#/nota/1');
await klik('Potong dari deposit');
hasil.pilihan = semua().filter((s) => s.tag === 'button' && rapat(s).includes('saldo Rp'))
  .map(rapat);
hasil.belum = pengubah().length;
jawaban['api/nota'] = [200, [LUNAS]];
await klik(hasil.pilihan[0]);
hasil.lunas = teks();
jawaban['api/nota'] = [200, [AWAL]];
await klik('Lepas');
hasil.kirim = pengubah();
""".replace("LUNAS", json.dumps(_LUNAS)).replace("AWAL", json.dumps(nota())), {
        "api/nota": [nota(toko="cv  karung contoh")],
        "api/pemasok": [_LAIN, _KOSONG, pemasok(saldo=5000000)],
        "PUT api/nota/1/deposit": _LUNAS,
    })

    assert [p.split(",")[0] for p in hasil["pilihan"]] == [SUPPLIER, "PP Lain"]
    assert hasil["belum"] == 0
    assert [k[2] for k in hasil["kirim"]] == [{"pemasok_id": 1}, {"pemasok_id": None}]
    for potongan in ("Dipotong dari deposit", "Dibayar dari deposit", "Rp5.000.000"):
        assert potongan in hasil["lunas"]
    assert "Sudah diganti kakak" not in hasil["lunas"]
    assert "Unggah bukti bayar" not in hasil["lunas"]


@PERLU_NODE
def test_saldo_kurang_bisa_potong_lagi():
    hasil = layar("""
await buka('#/nota/1');
hasil.teks = teks();
await klik('Potong lagi');
hasil.kirim = pengubah();
""", {"api/nota": [_POTONG], "api/pemasok": [pemasok(saldo=500000)],
      "PUT api/nota/1/deposit": _POTONG})

    assert "Kurang bayar ke toko Rp1.000.000" in hasil["teks"]
    assert "Sudah diganti kakak" not in hasil["teks"]
    assert hasil["teks"].index("Dipotong dari deposit") < hasil["teks"].index("Kurang bayar ke toko")
    assert "Unggah bukti bayar" in hasil["teks"]
    assert hasil["kirim"] == [["PUT", "api/nota/1/deposit", {"pemasok_id": 1}]]


@PERLU_NODE
def test_tidak_ada_tombol_potong_bila_sudah_ditutup_bukti_bayar():
    bukti = {"id": 4, "jenis": "bayar", "urutan": 1, "cara": "transfer", "nominal": 5000000,
             "tanggal": "2026-12-10", "penerima": "", "sudah_diganti": 0, "penggantian": [],
             "belum_diganti": 5000000, "tanggal_reimburse": None, "otomatis": False, "diperiksa": True,
             "layak": True, "ada_foto": True}
    lunas = nota(pengeluaran=[bukti], dibayar=5000000, sisa=0, lunas=True, belum_diganti=5000000)

    hasil = layar("await buka('#/nota/1'); hasil.teks = teks();",
                  {"api/nota": [lunas], "api/pemasok": [pemasok()]})

    assert "Potong" not in hasil["teks"]
