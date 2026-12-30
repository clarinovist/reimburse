"""Frontend: jasa (mis. jasa pilah) sebagai talangan tanpa nota."""

import json

from bantu_halaman import PERLU_NODE, jalankan
from bantu_layar import butir, diganti, layar

from app.main import FOLDER_STATIS


def jasa(**ubah) -> dict:
    """Jasa seperti yang dikirim server."""
    return butir(**{"id": 8, "jenis": "jasa", "nama": "Jasa pilah", "nominal": 150000,
                    "penerima": "Bu Pilah", **ubah})


_ISI = """
isi('nominal-keluar', '150.000');
isi('tanggal-keluar', '2026-12-11');
"""


@PERLU_NODE
def test_unggah_jasa_punya_jalan_tunai():
    hasil = layar("""
await buka('#/unggah/jasa');
hasil.teks = teks();
await klik('Isi jasa tunai');
hasil.ke = location.hash;
""")

    assert "Unggah bukti jasa" in hasil["teks"]
    assert hasil["ke"] == "#/jasa/baru"


@PERLU_NODE
def test_jasa_tunai_baru_wajib_bernama_dan_disimpan_sekali():
    hasil = layar("""
await buka('#/jasa/baru');
""" + _ISI + """
const tombol = () => semua().find((s) => s.atribut.type === 'submit');
const bentuk = semua().find((s) => s.tag === 'form');
hasil.tanpaNama = [tombol().disabled, rapat(tombol())];
bentuk.picu('submit');
await tunggu();
hasil.belum = pengubah().length;
const kotak = dom.cari('nama-jasa');
hasil.contoh = [kotak.atribut.placeholder, kotak.atribut.list];
hasil.pilihan = dom.cari('daftar-jasa').semua().map((s) => s.value);
isi('nama-jasa', ' Jasa pilah ');
bentuk.picu('submit');
bentuk.picu('submit');
await tunggu();
hasil.kirim = pengubah();
hasil.ke = location.hash;
""", {"api/jasa": [jasa(), jasa(id=9), jasa(id=10, nama=""), jasa(id=11, nama="Sortir")],
      "POST api/jasa/tunai": (201, jasa(id=7)), "api/jasa/7": jasa(id=7)})

    assert hasil["tanpaNama"] == [True, "Isi nama jasa dulu"]
    assert hasil["belum"] == 0
    assert hasil["contoh"] == ["Jasa pilah", "daftar-jasa"]
    assert hasil["pilihan"] == ["Jasa pilah", "Sortir"]
    assert hasil["kirim"] == [["POST", "api/jasa/tunai", {
        "nominal": 150000, "tanggal": "2026-12-11", "penerima": "",
        "nama": "Jasa pilah", "catatan": ""}]]
    assert hasil["ke"] == "#/jasa/7"


@PERLU_NODE
def test_jasa_hasil_unggahan_diperiksa_dengan_nama():
    draf = jasa(nama="", cara="transfer", ada_foto=True, diperiksa=False, layak=False,
                status="perlu_dicek")
    hasil = layar("""
await buka('#/jasa/8');
hasil.teks = teks();
hasil.foto = semua().find((s) => s.tag === 'img').atribut.src;
isi('nama-jasa', 'Jasa pilah');
await kirimForm('nama-jasa');
hasil.kirim = pengubah();
""", {"api/jasa/8": draf, "PUT api/pengeluaran/8": jasa()})

    assert "Belum diperiksa" in hasil["teks"] and "ongkir" not in hasil["teks"].lower()
    assert hasil["foto"] == "api/foto/pengeluaran/8"
    assert hasil["kirim"] == [["PUT", "api/pengeluaran/8", {
        "nominal": 150000, "tanggal": "2026-12-11", "penerima": "Bu Pilah",
        "nama": "Jasa pilah", "catatan": ""}]]


@PERLU_NODE
def test_hapus_jasa_hanya_untuk_admin():
    naskah = """
await buka('#/jasa/8');
hasil.tombol = Boolean(cari('Hapus jasa'));
"""
    admin = layar(naskah + "await klik('Hapus jasa'); hasil.kirim = pengubah();",
                  {"api/jasa/8": jasa(), "DELETE api/pengeluaran/8": jasa()})
    biasa = layar(naskah, {"api/jasa/8": jasa()}, admin=False)

    assert (admin["tombol"], biasa["tombol"]) == (True, False)
    assert admin["kirim"] == [["DELETE", "api/pengeluaran/8", None]]


@PERLU_NODE
def test_jasa_yang_sudah_diganti_terkunci():
    sudah = jasa(penggantian=[diganti(3, 150000)], sudah_diganti=150000,
                 tanggal_reimburse="2026-12-12", layak=False, status="sudah")

    hasil = layar("""
await buka('#/jasa/8');
hasil.teks = teks();
hasil.bukti = cari('Buka bukti reimburse').atribut.href;
hasil.isian = semua().filter((s) => s.tag === 'input').length;
hasil.hapus = Boolean(cari('Hapus jasa'));
""", {"api/jasa/8": sudah})

    assert "Sudah diganti" in hasil["teks"] and "Jasa pilah" in hasil["teks"]
    assert (hasil["bukti"], hasil["isian"], hasil["hapus"]) == ("#/bayar/3", 0, False)


@PERLU_NODE
def test_jasa_yang_dicicil_terkunci_dan_menyebut_sisanya():
    cicil = jasa(penggantian=[diganti(3, 50000)], sudah_diganti=50000)

    hasil = layar("""
await buka('#/jasa/8');
hasil.teks = teks();
hasil.isian = semua().filter((s) => s.tag === 'input').length;
await buka('#/');
hasil.beranda = teks();
""", {"api/jasa/8": cicil, "api/jasa": [cicil]})

    assert "Diganti sebagian Rp50.000, sisa Rp100.000" in hasil["teks"]
    assert hasil["isian"] == 0
    assert "Sebagian" in hasil["beranda"] and "Rp100.000" in hasil["beranda"]


@PERLU_NODE
def test_beranda_memuat_jasa_berjudul_namanya():
    hasil = layar("""
const { konteks } = await import(APP);
hasil.teks = teks();
hasil.pilah = cari('Jasa pilah').atribut.href;
await klik('Perlu dicek (1)');
hasil.kosong = cari('tanpa nota').teks().replace(/\\s+/g, ' ').trim();
await buka('#/jasa/baru');
hasil.diBeranda = konteks.diBeranda();
""", {"api/jasa": [jasa(), jasa(id=9, nama="", layak=False, diperiksa=False,
                                 status="perlu_dicek")],
      "api/ongkir": [butir()]})

    assert "2 pembayaran" in hasil["teks"] and "Belum (2)" in hasil["teks"]
    assert hasil["pilah"] == "#/jasa/8"
    assert hasil["kosong"].startswith("Jasa ")
    assert hasil["diBeranda"] is False


_BUKTI = {"id": 4, "nominal": 150000, "tanggal": "2026-12-12", "catatan": "",
          "jumlah_pengeluaran": 0, "total_terpasang": 0, "selisih": None,
          "nota": [], "ongkir": []}


@PERLU_NODE
def test_reimburse_mencentang_jasa_dengan_namanya():
    terpasang = {**_BUKTI, "jumlah_pengeluaran": 1, "total_terpasang": 150000, "selisih": 0,
                 "ongkir": [jasa(penggantian=[diganti(4, 150000)], sudah_diganti=150000,
                                 status="sudah", layak=False)]}
    hasil = layar("""
await buka('#/bayar/4');
hasil.daftar = teks();
hasil.periksa = cari('Periksa dulu buktinya').atribut.href;
jawaban['api/pembayaran/4'] = [200, TERPASANG];
await klik('Tandai sudah direimburse');
hasil.kirim = pengubah();
await buka('#/');
await buka('#/bayar/4');
hasil.terpasang = teks();
hasil.tautan = cari('Jasa pilah, tanpa nota').atribut.href;
""".replace("TERPASANG", json.dumps(terpasang)), {
        "api/pembayaran/4": _BUKTI,
        "api/pembayaran/4/usulan": {"pengeluaran_ids": [8], "ambigu": False},
        "api/jasa": [jasa(), jasa(id=9, nama="", diperiksa=False, layak=False,
                                  status="perlu_dicek")],
        "PUT api/pembayaran/4": _BUKTI, "POST api/pembayaran/4/pasang": terpasang,
    })

    assert "Jasa pilah, tanpa nota" in hasil["daftar"]
    assert hasil["periksa"] == "#/jasa/9"
    assert hasil["kirim"][-1] == ["POST", "api/pembayaran/4/pasang",
                                  {"pengeluaran_ids": [8], "terima_selisih": False}]
    assert "Jasa pilah, tanpa nota" in hasil["terpasang"]
    assert hasil["tautan"] == "#/jasa/8"


@PERLU_NODE
def test_foto_ganda_menyebut_jasa_dan_membuka_halamannya():
    modul = json.dumps((FOLDER_STATIS / "js" / "unggah.js").as_uri())

    hasil = jalankan(f"""
const m = await import({modul});
const teks = m.statusButir({{ status: 'ganda', pemakai: {{ dipakai: 'jasa', id: 3 }} }});
console.log(JSON.stringify(teks));
""")

    assert hasil == "Sudah pernah diunggah, ada di catatan jasa"
