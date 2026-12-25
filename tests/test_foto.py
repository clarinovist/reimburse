import io

import pytest
from bantu import berkas_foto, buat_gambar, unggah
from PIL import Image

from app import foto

TAG_GPS = 0x8825
TAG_ORIENTASI = 0x0112
PUTAR_90 = 6


def buka(isi):
    return Image.open(io.BytesIO(isi))


def jpeg_bergps() -> bytes:
    exif = Image.Exif()
    exif[TAG_ORIENTASI] = PUTAR_90
    exif[TAG_GPS] = {1: "S", 2: (6.0, 12.0, 0.0), 3: "E", 4: (106.0, 49.0, 0.0)}
    return buat_gambar(ukuran=(80, 40), exif=exif.tobytes())


def test_exif_gps_hilang_dan_arah_foto_dibetulkan():
    asli = jpeg_bergps()
    assert buka(asli).getexif().get_ifd(TAG_GPS)

    hasil = buka(foto.proses_foto(asli))

    assert hasil.format == "JPEG"
    assert hasil.size == (40, 80)
    assert not hasil.getexif()
    assert "exif" not in hasil.info


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP", "HEIF"])
def test_format_yang_diterima_disimpan_sebagai_jpeg(format):
    hasil = buka(foto.proses_foto(buat_gambar(format)))

    assert hasil.format == "JPEG"
    assert hasil.size == (64, 48)


def test_png_transparan_mendapat_latar_putih():
    keluaran = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(keluaran, format="PNG")

    hasil = buka(foto.proses_foto(keluaran.getvalue()))

    assert min(hasil.getpixel((5, 5))) > 250


@pytest.mark.parametrize(
    "isi",
    [b"", b"bukan gambar", buat_gambar("GIF"), buat_gambar("BMP"),
     buat_gambar(ukuran=(400, 400))[:200]],
    ids=["kosong", "teks", "gif", "bmp", "terpotong"],
)
def test_bukan_gambar_yang_didukung_ditolak(isi):
    with pytest.raises(foto.FotoTidakValid):
        foto.proses_foto(isi)


def test_piksel_terlalu_banyak_ditolak(monkeypatch):
    monkeypatch.setattr(foto, "MAKS_PIKSEL", 1000)

    with pytest.raises(foto.FotoTidakValid):
        foto.proses_foto(buat_gambar(ukuran=(64, 48)))


def test_versi_untuk_ai_maksimal_1600_piksel():
    kecil = buka(foto.kecilkan(buat_gambar(ukuran=(3200, 800))))

    assert kecil.size == (1600, 400)


def test_nama_berkas_dibuat_server(klien, pengaturan):
    jawab = unggah(klien, nama="../../jahat.exe")

    assert jawab.status_code == 201
    assert berkas_foto(pengaturan) == ["pembelian/0001/nota.jpg"]


def test_unggahan_bukan_gambar_ditolak_tanpa_jejak(klien, pengaturan, ai):
    jawab = unggah(klien, isi=b"bukan gambar", nama="nota.jpg")

    assert jawab.status_code == 422
    assert jawab.json()["pesan"]
    assert klien.get("/api/nota").json() == []
    assert list(pengaturan.folder_foto.iterdir()) == []
    assert ai.permintaan == []


def test_berkas_lebih_dari_15_mb_ditolak(klien, pengaturan):
    jawab = unggah(klien, isi=b"\xff" * (foto.MAKS_BYTE + 1))

    assert jawab.status_code == 413
    assert "15 MB" in jawab.json()["pesan"]
    assert list(pengaturan.folder_foto.iterdir()) == []


def test_heic_bisa_diunggah_dan_disajikan_sebagai_jpeg(klien):
    nomor = unggah(klien, isi=buat_gambar("HEIF"), nama="IMG_1.HEIC").json()["id"]

    jawab = klien.get(f"/api/foto/nota/{nomor}")

    assert jawab.status_code == 200
    assert jawab.headers["content-type"] == "image/jpeg"
    assert buka(jawab.content).format == "JPEG"


@pytest.mark.parametrize(
    "alamat",
    ["/api/foto/nota/99", "/api/foto/pembayaran/99", "/api/foto/lain/1",
     "/api/foto/nota/999999999999999999999999"],
)
def test_foto_yang_tidak_ada(klien, alamat):
    assert klien.get(alamat).status_code in (404, 422)
