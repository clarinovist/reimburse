"""Ajakan memasang di layar utama: hanya di beranda mode server, bisa ditutup."""

import pytest
from bantu_halaman import PERLU_NODE, SUDAH_MASUK, halaman

_ALAT = """
const cari = (s, syarat) => s.semua().find(syarat);
const ajakan = () => cari(dom.cari('layar'), (s) => s.atribut.class === 'ajakan');
const lihat = () => (ajakan() && !ajakan().hidden ? ajakan().teks() : '');
const ketuk = async (teks) => {
  cari(ajakan(), (s) => s.tag === 'button' && s.teks() === teks).picu('click');
  await tunggu();
};
let diminta = 0;
const tawarkan = () => picuJendela('beforeinstallprompt', { prompt: async () => { diminta += 1; } });
const gambarUlang = async () => { picuJendela('hashchange'); await tunggu(); };
await tunggu();
"""


def pasang(naskah, masuk=True, awal=""):
    return halaman(_ALAT + naskah, awal=(SUDAH_MASUK if masuk else "") + awal)


@PERLU_NODE
def test_tombol_pasang_memanggil_dialog_browser():
    catatan = pasang("""
hasil.awal = lihat();
tawarkan();
hasil.ditawarkan = lihat();
await ketuk('Pasang aplikasi');
hasil.sesudah = lihat();
hasil.diminta = diminta;
""")

    assert catatan["awal"] == ""
    assert "Pasang Reimburse di layar utama." in catatan["ditawarkan"]
    assert (catatan["diminta"], catatan["sesudah"]) == (1, "")


@PERLU_NODE
def test_tawaran_yang_datang_sebelum_beranda_digambar_tetap_tampil():
    catatan = pasang("tawarkan(); await gambarUlang(); hasil.teks = lihat();")

    assert "Pasang aplikasi" in catatan["teks"]


@PERLU_NODE
def test_ditutup_tidak_muncul_lagi():
    catatan = pasang("""
tawarkan();
await ketuk('Tutup');
hasil.sesudah = lihat();
await gambarUlang();
tawarkan();
hasil.lagi = lihat();
hasil.simpanan = [...perangkat.simpanan.keys()];
""")

    assert (catatan["sesudah"], catatan["lagi"]) == ("", "")
    assert catatan["simpanan"] == ["reimburse-pasang-ditutup"]


@PERLU_NODE
def test_penyimpanan_dimatikan_tidak_merusak_halaman():
    catatan = pasang("""
perangkat.simpananRusak = true;
tawarkan();
hasil.tampil = lihat();
await ketuk('Tutup');
hasil.sesudah = lihat();
""")

    assert "Pasang aplikasi" in catatan["tampil"]
    assert catatan["sesudah"] == ""


@PERLU_NODE
@pytest.mark.parametrize("agen", ["Mozilla/5.0 (iPhone; CPU iPhone OS 26_0)", "Mozilla/5.0 (iPad)"])
def test_iphone_diberi_petunjuk_tanpa_tombol_pasang(agen):
    catatan = pasang(f"perangkat.userAgent = '{agen}'; await gambarUlang(); hasil.teks = lihat();")

    assert "ketuk Bagikan → Tambah ke Layar Utama" in catatan["teks"]
    assert "Pasang aplikasi" not in catatan["teks"]


@PERLU_NODE
def test_tidak_muncul_bila_sudah_terpasang():
    catatan = pasang("""
perangkat.standalone = true;
perangkat.userAgent = 'iPhone';
await gambarUlang();
tawarkan();
hasil.teks = lihat();
""")

    assert catatan["teks"] == ""


@PERLU_NODE
def test_tidak_muncul_di_mode_lokal():
    catatan = pasang("tawarkan(); hasil.teks = lihat(); hasil.layar = rekam().layar;", awal=(
        "jawaban['api/saya'] = [200, { akun: 'lokal', admin: true, csrf: null, mode: 'lokal' }];"),
        masuk=False)

    assert "Belum direimburse" in catatan["layar"]
    assert catatan["teks"] == ""


@PERLU_NODE
def test_tidak_muncul_di_layar_masuk():
    catatan = pasang("tawarkan(); hasil.layar = rekam().layar;", masuk=False)

    assert "Masuk ke Reimburse" in catatan["layar"]
    assert "Pasang" not in catatan["layar"]
