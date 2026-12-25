"""Batas memori pengolahan foto: satu per satu, diperkecil sebelum disalin."""

import io
import threading

import pillow_heif
import pytest
from bantu import buat_gambar, unggah
from PIL import Image

from app import foto

# Orientasi 6: putar 90 derajat searah jarum jam.
_ORIENTASI = 0x0112


def ukuran(jpeg):
    with Image.open(io.BytesIO(jpeg)) as gambar:
        return gambar.size


def warna(jpeg, titik):
    with Image.open(io.BytesIO(jpeg)) as gambar:
        return gambar.getpixel(titik)


def dua_warna(format, lebar, tinggi, **opsi):
    """Kiri merah, kanan biru."""
    gambar = Image.new("RGB", (lebar, tinggi), (255, 0, 0))
    gambar.paste((0, 0, 255), (lebar // 2, 0, lebar, tinggi))
    keluaran = io.BytesIO()
    gambar.save(keluaran, format=format, **opsi)
    return keluaran.getvalue()


@pytest.mark.parametrize("format", ["JPEG", "PNG", "HEIF"])
@pytest.mark.parametrize(("asal", "harapan"), [
    ((800, 600), (800, 600)), ((4096, 2000), (4096, 2000)),
    ((5000, 2500), (4096, 2048)), ((8000, 3000), (4000, 1500)),
    ((3000, 8000), (1500, 4000))])
def test_sisi_terpanjang_maksimal_4096(format, asal, harapan):
    jpeg = foto.proses_foto(dua_warna(format, *asal))

    assert ukuran(jpeg) == harapan


def test_webp_dibatasi_lebih_ketat_karena_dekodernya_boros():
    assert ukuran(foto.proses_foto(dua_warna("WEBP", 4096, 3072))) == (4096, 3072)
    with pytest.raises(foto.FotoTidakValid, match="Resolusi"):
        foto.proses_foto(dua_warna("WEBP", 4608, 3456))


@pytest.mark.parametrize("format", ["JPEG", "PNG", "HEIF"])
def test_warna_tetap_benar_setelah_diperkecil(format):
    jpeg = foto.proses_foto(dua_warna(format, 8000, 2000))

    kiri, kanan = warna(jpeg, (100, 500)), warna(jpeg, (3900, 500))
    assert kiri[0] > 200 and kiri[2] < 60
    assert kanan[2] > 200 and kanan[0] < 60


def test_heif_besar_dengan_tinggi_tidak_habis_dibagi_pita():
    jpeg = foto.proses_foto(dua_warna("HEIF", 7300, 1302))

    assert ukuran(jpeg) == (3650, 651)
    assert warna(jpeg, (3600, 650))[2] > 200


def test_heif_transparan_ditaruh_di_latar_putih():
    keluaran = io.BytesIO()
    Image.new("RGBA", (64, 48), (0, 0, 0, 0)).save(keluaran, format="HEIF")

    jpeg = foto.proses_foto(keluaran.getvalue())

    assert min(warna(jpeg, (10, 10))) > 240


def test_png_setengah_transparan_dicampur_dengan_putih():
    keluaran = io.BytesIO()
    Image.new("RGBA", (64, 48), (255, 0, 0, 128)).save(keluaran, format="PNG")

    merah, hijau, biru = warna(foto.proses_foto(keluaran.getvalue()), (10, 10))

    assert merah > 240 and 110 < hijau < 145 and 110 < biru < 145


def test_png_palet_besar_transparan():
    gambar = Image.new("P", (8000, 100), 0)
    gambar.putpalette([0, 0, 0] * 256)
    keluaran = io.BytesIO()
    gambar.save(keluaran, format="PNG", transparency=0)

    jpeg = foto.proses_foto(keluaran.getvalue())

    assert ukuran(jpeg) == (4000, 50)
    assert min(warna(jpeg, (10, 10))) > 240


@pytest.mark.parametrize("sisi", [800, 8000])
def test_jpeg_diputar_sesuai_exif_setelah_diperkecil(sisi):
    exif = Image.Exif()
    exif[_ORIENTASI] = 6

    jpeg = foto.proses_foto(dua_warna("JPEG", sisi, sisi // 2, exif=exif))

    lebar, tinggi = ukuran(jpeg)
    assert tinggi == 2 * lebar
    assert warna(jpeg, (lebar // 2, 20))[0] > 200
    assert warna(jpeg, (lebar // 2, tinggi - 20))[2] > 200
    with Image.open(io.BytesIO(jpeg)) as hasil:
        assert dict(hasil.getexif()) == {}


def test_heif_diputar_tidak_diputar_dua_kali():
    exif = Image.Exif()
    exif[_ORIENTASI] = 6
    isi = dua_warna("HEIF", 800, 400, exif=exif)

    jpeg = foto.proses_foto(isi)

    with Image.open(io.BytesIO(isi)) as asli:
        assert ukuran(jpeg) == asli.size


def test_komentar_dan_metadata_dibuang():
    isi = dua_warna("JPEG", 64, 48, comment=b"lokasi rumah")

    assert b"lokasi rumah" not in foto.proses_foto(isi)


@pytest.mark.parametrize("format", ["JPEG", "PNG", "HEIF"])
def test_exif_gps_xmp_dan_profil_warna_tidak_ikut(format):
    """Ukuran kecil tanpa rotasi: jalur yang memakai gambar asli tanpa disalin."""
    exif = Image.Exif()
    exif[0x010F] = "PabrikKamera"
    exif[0x8825] = {1: "S", 2: (6.0, 10.0, 0.0)}
    isi = dua_warna(format, 64, 48, exif=exif.tobytes(), xmp=b"<x>rahasia-xmp</x>",
                    icc_profile=b"profil-rahasia" * 8)

    hasil = foto.proses_foto(isi)

    for jejak_asli in (b"PabrikKamera", b"rahasia-xmp", b"profil-rahasia", b"Exif"):
        assert jejak_asli not in hasil
    with Image.open(io.BytesIO(hasil)) as gambar:
        assert not gambar.getexif() and "icc_profile" not in gambar.info


def test_tanpa_alpha_tidak_lewat_rgba(monkeypatch):
    asli, dipakai = Image.Image.convert, []

    def catat(self, mode=None, *argumen, **opsi):
        dipakai.append(mode)
        return asli(self, mode, *argumen, **opsi)

    isi = buat_gambar()
    monkeypatch.setattr(Image.Image, "convert", catat)

    foto.proses_foto(isi)

    assert "RGBA" not in dipakai


def test_jpeg_besar_dibuka_dengan_draft(monkeypatch):
    from PIL import JpegImagePlugin

    asli, diminta = JpegImagePlugin.JpegImageFile.draft, []

    def catat(self, mode, size):
        diminta.append(size)
        return asli(self, mode, size)

    isi = dua_warna("JPEG", 8000, 6000)
    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "draft", catat)

    assert ukuran(foto.proses_foto(isi)) == (4000, 3000)
    assert diminta == [(3600, 2700)]


def test_dekoder_heif_satu_utas():
    assert pillow_heif.options.DECODE_THREADS == 1


def test_satu_foto_pada_satu_waktu(monkeypatch):
    asli = foto._putar
    masuk_, lanjut = threading.Event(), threading.Event()
    bersamaan = []

    def tahan(gambar):
        bersamaan.append(1)
        masuk_.set()
        lanjut.wait(timeout=10)
        return asli(gambar)

    monkeypatch.setattr(foto, "_putar", tahan)
    monkeypatch.setattr(foto, "BATAS_ANTRE", 0.1)
    isi = buat_gambar()
    pertama = threading.Thread(target=foto.proses_foto, args=(isi,))
    pertama.start()
    assert masuk_.wait(timeout=10)
    try:
        with pytest.raises(foto.FotoSibuk):
            foto.proses_foto(isi)
    finally:
        lanjut.set()
        pertama.join(timeout=10)

    assert bersamaan == [1]
    assert foto.proses_foto(isi)


def test_antrean_penuh_503_tanpa_catatan(klien, monkeypatch):
    monkeypatch.setattr(foto, "BATAS_ANTRE", 0.05)
    assert foto.GILIRAN.acquire(timeout=1)
    try:
        jawab = unggah(klien)
    finally:
        foto.GILIRAN.release()

    assert jawab.status_code == 503
    assert "coba lagi" in jawab.json()["pesan"].lower()
    assert klien.get("/api/nota").json() == []
    assert unggah(klien).status_code == 201


def test_giliran_dilepas_setelah_foto_rusak():
    for _ in range(3):
        with pytest.raises(foto.FotoTidakValid):
            foto.proses_foto(b"bukan foto")

    assert foto.proses_foto(buat_gambar())
