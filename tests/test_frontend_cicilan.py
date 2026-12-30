"""Frontend: transfer yang kurang dan pengeluaran yang dicicil."""

import json

from bantu_halaman import PERLU_NODE, jalankan
from bantu_layar import butir, diganti, layar, nota

from app.cocok import Kandidat, alokasikan
from app.main import FOLDER_STATIS

_ALAT_BAYAR = """
const baris = () => semua().filter((s) => s.atribut.class === 'centang');
const kotakDi = (nama) => baris().find((s) => rapat(s).includes(nama))
  .semua().find((s) => s.tag === 'input');
const centang = async (nama, ya = true) => {
  const kotak = kotakDi(nama);
  kotak.checked = ya;
  kotak.picu('change');
  await tunggu();
};
// Kejadian tidak menggelembung di DOM palsu, jadi semua induknya dipicu sendiri.
const ketik = (id, nilai) => {
  const kotak = dom.cari(id);
  kotak.value = nilai;
  semua().filter((s) => s.semua().includes(kotak)).forEach((s) => s.picu('input'));
};
const tombol = () => rapat(semua().find((s) => s.atribut.class === 'tombol utama'
  && s.tag === 'button'));
const lihat = () => ({ baris: baris().map(rapat), tombol: tombol(), teks: teks() });
"""


def keluar(**ubah) -> dict:
    """Bukti bayar satu nota."""
    return butir(**{"nota_id": 1, "jenis": "bayar", "cara": "transfer", "penerima": "",
                    "ada_foto": True, "id": 10, "nominal": 1000000,
                    "tanggal": "2026-12-01", **ubah})


# Sudah dicicil 300.000, jadi sisanya 700.000.
_DICICIL = keluar(sudah_diganti=300000, penggantian=[diganti(3, 300000)])
_ONGKIR = butir(id=20, nominal=500000, tanggal="2026-12-05")
_LUNAS = butir(id=30, penerima="Sudah Beres", sudah_diganti=300000, layak=False,
               status="sudah", penggantian=[diganti(3)])


def bukti(**ubah) -> dict:
    return {"id": 4, "nominal": 800000, "tanggal": "2026-12-12", "catatan": "",
            "jumlah_pengeluaran": 0, "total_terpasang": 0, "selisih": None,
            "nota": [], "ongkir": [], **ubah}


def layar_bayar(naskah, pilihan=(), ambigu=False, lain=None):
    return layar(_ALAT_BAYAR + "await buka('#/bayar/4');\n" + naskah, {
        "api/pembayaran/4": bukti(), "PUT api/pembayaran/4": bukti(),
        "api/pembayaran/4/usulan": {"pengeluaran_ids": list(pilihan), "ambigu": ambigu},
        "api/nota": [nota(pengeluaran=[_DICICIL])], "api/ongkir": [_ONGKIR, _LUNAS],
        **(lain or {})})


@PERLU_NODE
def test_daftar_berisi_yang_belum_tertutup_dengan_sisanya():
    hasil = layar_bayar("hasil.awal = lihat();")["awal"]

    nota_dulu, ongkir = hasil["baris"]
    assert "Rp700.000" in nota_dulu and "sisa dari Rp1.000.000" in nota_dulu
    assert "Rp500.000" in ongkir and "sisa dari" not in ongkir
    assert "Sudah Beres" not in hasil["teks"]


@PERLU_NODE
def test_pratinjau_mengikuti_urutan_centang_dan_dikirim_apa_adanya():
    hasil = layar_bayar("""
await centang('Angkutan Contoh');
await centang('bayar ke-1');
hasil.baru = lihat();
await centang('Angkutan Contoh', false);
await centang('Angkutan Contoh');
hasil.lama = lihat();
await klik('Tandai, sisanya tetap ditagih');
hasil.kirim = pengubah();
""", lain={"POST api/pembayaran/4/pasang": bukti(jumlah_pengeluaran=2)})

    nota_dulu, ongkir = hasil["baru"]["baris"]
    assert "bayar ke-1" in nota_dulu and "Diganti Rp300.000, sisa Rp400.000" in nota_dulu
    assert "sisa Rp" not in ongkir and "Belum kebagian" not in ongkir
    assert hasil["baru"]["tombol"] == "Tandai, sisanya tetap ditagih"
    for potongan in ("Rp1.200.000", "Transfer kurang Rp400.000, sisanya tetap ditagih",
                     "Yang dicentang lebih dulu ditutup lebih dulu."):
        assert potongan in hasil["baru"]["teks"], potongan
    nota_dulu, ongkir = hasil["lama"]["baris"]
    assert "bayar ke-1" in nota_dulu and "sisa Rp400" not in nota_dulu
    assert "Diganti Rp100.000, sisa Rp400.000" in ongkir
    assert hasil["kirim"][-1] == ["POST", "api/pembayaran/4/pasang",
                                  {"pengeluaran_ids": [10, 20], "terima_selisih": True}]


@PERLU_NODE
def test_yang_tidak_kebagian_disebut_dan_hitungan_ikut_nominal_yang_diketik():
    hasil = layar_bayar("""
await centang('Angkutan Contoh');
await centang('bayar ke-1');
ketik('nominal', '500.000');
hasil.pas = lihat();
ketik('nominal', '2.000.000');
hasil.lebih = lihat();
""")

    assert "Belum kebagian" in hasil["pas"]["baris"][0]
    assert hasil["lebih"]["tombol"] == "Tetap tandai, catat selisih"
    assert "Transfer lebih Rp800.000" in hasil["lebih"]["teks"]
    for potongan in ("Belum kebagian", "sisa Rp", "dicentang lebih dulu"):
        assert potongan not in " ".join(hasil["lebih"]["baris"]), potongan
    assert "dicentang lebih dulu" not in hasil["lebih"]["teks"]


@PERLU_NODE
def test_usulan_ambigu_tidak_mencentang_apa_pun():
    hasil = layar_bayar("""
hasil.dicentang = [kotakDi('bayar ke-1').checked, kotakDi('Angkutan Contoh').checked];
hasil.teks = teks();
""", pilihan=[10], ambigu=True)

    assert hasil["dicentang"] == [False, False]
    assert ("Ada lebih dari satu kombinasi yang pas. Centang sendiri yang diganti."
            in hasil["teks"])


@PERLU_NODE
def test_tanpa_kombinasi_menyebut_sisa_tetap_ditagih():
    hasil = layar_bayar("hasil.teks = teks();")

    assert ("Tidak ada kombinasi yang pas otomatis. Centang sendiri yang diganti; kalau "
            "uangnya kurang, sisanya tetap ditagih.") in hasil["teks"]


def _sesudah_pasang(jumlah, ongkir):
    return bukti(jumlah_pengeluaran=jumlah, total_terpasang=800000, selisih=0, ongkir=ongkir)


@PERLU_NODE
def test_layar_selesai_menyebut_yang_baru_sebagian():
    sebagian = butir(id=20, nominal=500000, sudah_diganti=100000,
                     penggantian=[diganti(4, 100000)])
    penuh = butir(id=21, sudah_diganti=300000, layak=False, status="sudah",
                  penggantian=[diganti(4)])
    terpasang = _sesudah_pasang(2, [sebagian, penuh])

    hasil = layar_bayar("""
ketik('nominal', '500.000');
await centang('Angkutan Contoh');
jawaban['api/pembayaran/4'] = [200, TERPASANG];
await klik('Tandai sudah direimburse');
hasil.selesai = teks();
""".replace("TERPASANG", json.dumps(terpasang)),
        lain={"POST api/pembayaran/4/pasang": terpasang})["selesai"]

    assert "2 pembayaran sudah diganti kakak" in hasil
    assert "1 di antaranya baru sebagian, sisanya tetap ditagih." in hasil
    assert "Clear" not in hasil


@PERLU_NODE
def test_layar_selesai_tidak_clear_bila_ada_yang_belum_kebagian():
    penuh = butir(id=20, nominal=500000, sudah_diganti=500000, layak=False,
                  status="sudah", penggantian=[diganti(4, 500000)])
    terpasang = _sesudah_pasang(1, [penuh])

    hasil = layar_bayar("""
ketik('nominal', '500.000');
await centang('Angkutan Contoh');
await centang('bayar ke-1');
jawaban['api/pembayaran/4'] = [200, TERPASANG];
await klik('Tandai, sisanya tetap ditagih');
hasil.selesai = teks();
""".replace("TERPASANG", json.dumps(terpasang)),
        lain={"POST api/pembayaran/4/pasang": terpasang})["selesai"]

    assert "1 pembayaran sudah diganti kakak" in hasil
    assert "Transfer kurang Rp700.000, sisanya tetap ditagih." in hasil
    assert "Clear" not in hasil and "baru sebagian" not in hasil


@PERLU_NODE
def test_halaman_terpasang_menampilkan_bagian_transfer_ini():
    dicicil = keluar(sudah_diganti=700000,
                     penggantian=[diganti(3, 300000), diganti(4, 400000)])
    penuh = butir(id=20, sudah_diganti=300000, layak=False, status="sudah",
                  penggantian=[diganti(4)])
    terpasang = bukti(jumlah_pengeluaran=2, total_terpasang=700000, selisih=100000,
                      nota=[nota(pengeluaran=[dicicil])], ongkir=[penuh])

    hasil = layar(_ALAT_BAYAR + """
await buka('#/bayar/4');
hasil.baris = baris().map(rapat);
""", {"api/pembayaran/4": terpasang})["baris"]

    nota_dulu, ongkir = hasil
    assert "Rp400.000" in nota_dulu and "dari Rp1.000.000" in nota_dulu
    assert "Rp300.000" in ongkir and "dari Rp" not in ongkir


@PERLU_NODE
def test_rincian_nota_membedakan_sebagian_dan_penuh():
    penuh = keluar(id=11, urutan=2, nominal=200000, sudah_diganti=200000, layak=False,
                   penggantian=[diganti(3, 200000)], tanggal_reimburse="2026-12-12")
    isi = nota(pengeluaran=[_DICICIL, penuh], sudah_diganti=500000, belum_diganti=700000)

    hasil = layar("""
await buka('#/nota/1');
hasil.teks = teks();
hasil.ubah = semua().filter((s) => (s.atribut['aria-label'] ?? '').startsWith('Ubah Bayar')).length;
""", {"api/nota": [isi], "api/pembayaran": [bukti(id=3)]})

    assert "Diganti sebagian Rp300.000, sisa Rp700.000" in hasil["teks"]
    assert "Sudah diganti 12 Des" in hasil["teks"]
    assert "Buka bukti reimburse" in hasil["teks"]
    assert hasil["ubah"] == 0 and "Ubah isian nota" not in hasil["teks"]


@PERLU_NODE
def test_pengeluaran_otomatis_yang_sebagian_tidak_menerima_bukti():
    otomatis = keluar(urutan=0, cara="tunai", otomatis=True, ada_foto=False,
                      sudah_diganti=300000, penggantian=[diganti(3, 300000)])
    isi = nota(pengeluaran=[otomatis], lunas=True, sudah_diganti=300000,
               belum_diganti=700000)

    hasil = layar("await buka('#/nota/1'); hasil.teks = teks();",
                  {"api/nota": [isi], "api/pembayaran": [bukti(id=3)],
                   "api/pemasok": []})["teks"]

    assert "Tanpa bukti bayar. Diganti sebagian Rp300.000, sisa Rp700.000" in hasil
    assert "Unggah bukti bayar" not in hasil


@PERLU_NODE
def test_ongkir_dicicil_terkunci_dan_membuka_tiap_bukti():
    dicicil = butir(sudah_diganti=200000,
                    penggantian=[diganti(3, 50000, "2026-12-12"),
                                 diganti(5, 150000, "2026-12-13")])

    hasil = layar("""
await buka('#/ongkir/2');
hasil.teks = teks();
hasil.bukti = semua().filter((s) => s.tag === 'a' && rapat(s).startsWith('Buka bukti'))
  .map((s) => [rapat(s), s.atribut.href]);
hasil.isian = semua().filter((s) => s.tag === 'input').length;
""", {"api/ongkir/2": dicicil})

    assert "Diganti sebagian Rp200.000, sisa Rp100.000" in hasil["teks"]
    assert hasil["bukti"] == [["Buka bukti 12 Des, Rp50.000", "#/bayar/3"],
                              ["Buka bukti 13 Des, Rp150.000", "#/bayar/5"]]
    assert hasil["isian"] == 0


@PERLU_NODE
def test_beranda_menampilkan_sisa_dan_sebagian():
    dicicil = butir(sudah_diganti=200000, penggantian=[diganti(3, 200000)])

    hasil = layar("""
hasil.baris = semua().filter((s) => s.tag === 'tr').map(rapat);
""", {"api/ongkir": [dicicil]})["baris"]

    assert "Sebagian" in hasil[1] and "reimburse sebagian" in hasil[1]
    assert hasil[1].endswith("Rp100.000")


def test_alokasi_di_halaman_sama_dengan_server():
    kasus = [([[1, 300], [2, 100], [3, 200]], uang)
             for uang in (0, 10, 300, 350, 600, 900)]
    modul = json.dumps((FOLDER_STATIS / "js" / "hitung.js").as_uri())

    hasil = jalankan(f"""
const m = await import({modul});
const kasus = {json.dumps(kasus)};
console.log(JSON.stringify(kasus.map(([pilihan, uang]) => Object.fromEntries(
  m.alokasikan(pilihan.map(([id, sisa]) => ({{ id, belum_diganti: sisa }})), uang)))));
""")

    assert hasil == [
        {str(i): n for i, n in alokasikan(
            [Kandidat(i, "2026-12-01", sisa) for i, sisa in pilihan], uang)}
        for pilihan, uang in kasus]
