"""Frontend: beranda dengan supplier dan ongkir tanpa nota, dan lembar Kamu bayar / Kakak bayar."""

from bantu_halaman import PERLU_NODE
from bantu_layar import SUPPLIER, butir, layar, nota, pemasok

_RINGKASAN = {"total_belum": 2300000, "jumlah_belum": 0, "jumlah_perlu_dicek": 0,
              "talangan_deposit": 2000000, "pegang_deposit": 40000000}


@PERLU_NODE
def test_kartu_angka_supplier_dan_ongkir_di_tab():
    hasil = layar("""
hasil.teks = teks();
hasil.teruskan = cari('Teruskan ke supplier').atribut.href;
hasil.saldo = cari('Ketuk untuk lihat riwayatnya').atribut.href;
hasil.ongkir = cari('tanpa nota').atribut.href;
""", {
        "api/ringkasan": _RINGKASAN,
        "api/pemasok": [pemasok(pegang=40000000, saldo=3000000)],
        "api/ongkir": [butir(), butir(id=3, diperiksa=False, layak=False,
                                      status="perlu_dicek", nominal=None)],
    })

    for potongan in ("Rp2.300.000", "1 pembayaran", "talangan deposit", "Belum (1)",
                     "Perlu dicek (1)", "Uang kakak yang kamu pegang", "Rp40.000.000",
                     "Saldo deposit", "Rp3.000.000", "Angkutan Contoh", "Kamu bayar",
                     "Kakak bayar"):
        assert potongan in hasil["teks"], potongan
    assert hasil["teruskan"] == "#/unggah/deposit/1/keluar"
    assert (hasil["saldo"], hasil["ongkir"]) == ("#/pemasok/1", "#/ongkir/2")


@PERLU_NODE
def test_tanpa_supplier_tidak_ada_panel_deposit():
    hasil = layar("hasil.teks = teks();")

    assert "Saldo deposit" not in hasil["teks"]
    assert "kamu pegang" not in hasil["teks"]


@PERLU_NODE
def test_nota_lunas_lewat_deposit_berlabel_dan_tanpa_tanggal_kosong():
    lunas = nota(potong_deposit=5000000, sisa=0, lunas=True, status="sudah",
                 pemasok={"id": 1, "nama": SUPPLIER})
    hasil = layar("""
await klik('Sudah (1)');
hasil.teks = teks();
""", {"api/nota": [lunas]})

    assert "Dibayar dari deposit" in hasil["teks"]
    assert "Dari deposit" in hasil["teks"]
    assert "Tanpa tanggal" not in hasil["teks"]


@PERLU_NODE
def test_dibayar_termasuk_potongan_deposit():
    kurang = nota(potong_deposit=4000000, sisa=1000000, pemasok={"id": 1, "nama": SUPPLIER})

    hasil = layar("hasil.teks = teks();", {"api/nota": [kurang]})

    assert "Dibayar 4.000.000, kurang 1.000.000" in hasil["teks"]


_LEMBAR = """
const lembar = (judul) => {
  const dialog = semua().find((s) => s.tag === 'dialog' && rapat(s).startsWith(judul));
  const pembuka = semua().filter((s) => s.tag === 'button' && rapat(s) === judul);
  const pilihan = dialog.semua().filter((s) => s.tag === 'a').map((s) => [rapat(s), s.atribut.href]);
  return { dialog, pembuka, pilihan };
};
"""


@PERLU_NODE
def test_uang_dari_kamu_dan_dari_kakak_dicatat_lewat_lembar_terpisah():
    hasil = layar(_LEMBAR + """
hasil.kamu = lembar('Kamu bayar').pilihan;
hasil.kakak = lembar('Kakak bayar').pilihan;
hasil.teks = teks();
""", {"api/pemasok": [pemasok()]})

    assert hasil["kamu"] == [["Bayar supplier (unggah nota)", "#/unggah/nota"],
                             ["Ongkir", "#/unggah/ongkir"], ["Jasa", "#/unggah/jasa"],
                             [f"Deposit ke {SUPPLIER}", "#/unggah/deposit/1/keluar"],
                             ["Supplier baru", "#/deposit"]]
    assert hasil["kakak"] == [["Reimburse talanganmu", "#/unggah/reimburse"],
                              [f"Titipan deposit untuk {SUPPLIER}", "#/unggah/deposit/1/masuk"]]
    assert "Catat uang" not in hasil["teks"]


@PERLU_NODE
def test_tanpa_supplier_pilihan_deposit_menuju_daftar_supplier():
    hasil = layar(_LEMBAR + """
hasil.kamu = lembar('Kamu bayar').pilihan;
hasil.kakak = lembar('Kakak bayar').pilihan;
""")

    assert hasil["kamu"] == [["Bayar supplier (unggah nota)", "#/unggah/nota"],
                             ["Ongkir", "#/unggah/ongkir"], ["Jasa", "#/unggah/jasa"],
                             ["Deposit ke supplier", "#/deposit"]]
    assert hasil["kakak"] == [["Reimburse talanganmu", "#/unggah/reimburse"],
                              ["Titipan deposit untuk supplier", "#/deposit"]]


@PERLU_NODE
def test_lembar_ditutup_lewat_latar_dan_fokus_kembali():
    hasil = layar(_LEMBAR + """
const { dialog, pembuka } = lembar('Kakak bayar');
const lain = lembar('Kamu bayar').dialog;
await klik(pembuka[1]);
hasil.buka = [dialog.open, Boolean(lain.open)];
dialog.picu('click', { target: dialog.anak[0] });
hasil.ketukIsi = dialog.open;
dialog.picu('click');
hasil.tutup = dialog.open;
hasil.fokus = dom.fokus() === pembuka[1];
await klik(pembuka[0]);
await klik(dialog.semua().find((s) => rapat(s) === 'Tutup'));
hasil.tombolTutup = dialog.open;
await klik(pembuka[0]);
await klik('Reimburse talanganmu');
hasil.sesudah = [dialog.open, location.hash];
""")

    assert hasil["buka"] == [True, False] and hasil["ketukIsi"] is True
    assert (hasil["tutup"], hasil["fokus"], hasil["tombolTutup"]) == (False, True, False)
    assert hasil["sesudah"] == [False, "#/unggah/reimburse"]
