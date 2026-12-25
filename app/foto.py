"""Validasi dan pengolahan gambar.

Hemat memori: satu foto pada satu waktu, foto besar diperkecil sebelum disalin, dan
HEIF diperkecil per pita langsung dari hasil dekodernya.
"""

import io
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()
# Tiap utas dekoder memakai memorinya sendiri.
pillow_heif.options.DECODE_THREADS = 1

log = logging.getLogger("reimburse")

MAKS_BYTE = 15 * 1024 * 1024
MAKS_PIKSEL = 60_000_000
# Dekoder WebP memakai jauh lebih banyak memori per piksel; kamera tidak menyimpan WebP.
MAKS_PIKSEL_FORMAT = {"WEBP": 13_000_000}
# Sisi terpanjang foto yang disimpan.
MAKS_SISI = 4096
# Foto boleh langsung diperkecil 2x, 3x, ... selama sisi terpanjangnya tetap sebesar ini.
SISI_CUKUP = 3600
TINGGI_PITA = 64
BATAS_ANTRE = 30.0
GILIRAN = threading.BoundedSemaphore(1)
_ORIENTASI = 0x0112
SISI_AI = 1600
MUTU_JPEG = 90
# Kotak letak kertas berskala 0..1000, ditambah pinggiran di tiap sisi.
SKALA_KOTAK = 1000
PINGGIRAN = 30
FORMAT_DITERIMA = ("JPEG", "PNG", "WEBP", "HEIF")
GALAT_GAMBAR = (OSError, ValueError, SyntaxError, EOFError, RuntimeError,
                Image.DecompressionBombError)


class FotoTidakValid(Exception):
    """Pesannya aman ditampilkan ke pengguna."""


class FotoSibuk(Exception):
    """Pesannya aman ditampilkan ke pengguna."""


@contextmanager
def _giliran(batas: float | None = None) -> Iterator[None]:
    """Satu pengolahan gambar pada satu waktu. `batas` None berarti menunggu terus."""
    if not GILIRAN.acquire(timeout=batas):
        raise FotoSibuk("Server sedang mengolah foto lain. Coba lagi sebentar.")
    try:
        yield
    finally:
        GILIRAN.release()


def _ke_rgb(gambar: Image.Image) -> Image.Image:
    """RGB, dengan bagian transparan di atas latar putih. Tanpa salinan bila tidak perlu."""
    if gambar.mode == "RGB" and not gambar.has_transparency_data:
        return gambar
    bersih = Image.new("RGB", gambar.size, (255, 255, 255))
    if gambar.has_transparency_data:
        rgba = gambar if gambar.mode == "RGBA" else gambar.convert("RGBA")
        bersih.paste(rgba, mask=rgba)
    else:
        bersih.paste(gambar)
    return bersih


def _ke_jpeg(gambar: Image.Image) -> bytes:
    keluaran = io.BytesIO()
    # Metadata tidak ikut: komentar satu-satunya yang disalin Pillow tanpa diminta.
    gambar.save(keluaran, format="JPEG", quality=MUTU_JPEG, comment=b"")
    return keluaran.getvalue()


def _muat_heif(isi: bytes) -> Image.Image:
    """Salin hasil dekoder HEIF per pita sambil diperkecil, tanpa salinan penuh kedua.

    Rotasi HEIF sudah diterapkan dekodernya, jadi hasilnya tidak perlu diputar lagi.
    """
    berkas = pillow_heif.open_heif(io.BytesIO(isi), convert_hdr_to_8bit=True)
    data, mode, langkah = berkas.data, berkas.mode, berkas.stride
    lebar, tinggi = berkas.size
    faktor = max(1, max(lebar, tinggi) // SISI_CUKUP)
    # Kelipatan faktor, supaya sambungan antar pita sama dengan diperkecil sekaligus.
    pita = TINGGI_PITA * faktor
    hasil = Image.new(mode, (-(-lebar // faktor), -(-tinggi // faktor)))
    for atas in range(0, tinggi, pita):
        baris = min(pita, tinggi - atas)
        potongan = Image.frombytes(
            mode, (lebar, baris), data[atas * langkah:(atas + baris) * langkah],
            "raw", mode, langkah)
        hasil.paste(potongan.reduce(faktor), (0, atas // faktor))
    return hasil


def _muat(gambar: Image.Image, isi: bytes) -> Image.Image:
    """Piksel foto, sedekat mungkin ke ukuran akhir sejak didekode."""
    if gambar.format == "HEIF":
        return _muat_heif(isi)
    terpanjang = max(gambar.size)
    if terpanjang > SISI_CUKUP:
        # Hanya berpengaruh pada JPEG: dekode langsung pada 1/2, 1/4, atau 1/8.
        gambar.draft(gambar.mode, tuple(s * SISI_CUKUP // terpanjang for s in gambar.size))
    gambar.load()
    return gambar


def _perkecil(gambar: Image.Image) -> Image.Image:
    """Sisi terpanjang maksimal MAKS_SISI."""
    if gambar.mode in ("1", "P"):
        # Palet tidak bisa dirata-rata.
        gambar = gambar.convert("RGBA" if gambar.has_transparency_data else "RGB")
    faktor = max(gambar.size) // SISI_CUKUP
    if faktor > 1:
        gambar = gambar.reduce(faktor)
    if max(gambar.size) > MAKS_SISI:
        gambar = ImageOps.contain(gambar, (MAKS_SISI, MAKS_SISI))
    return gambar


def _putar(gambar: Image.Image) -> Image.Image:
    """Menurut EXIF. `exif_transpose` selalu menyalin, jadi hanya dipanggil bila perlu."""
    if gambar.getexif().get(_ORIENTASI, 1) == 1:
        return gambar
    return ImageOps.exif_transpose(gambar)


def _olah(isi: bytes) -> bytes:
    with Image.open(io.BytesIO(isi), formats=FORMAT_DITERIMA) as gambar:
        maks = MAKS_PIKSEL_FORMAT.get(gambar.format, MAKS_PIKSEL)
        if gambar.width * gambar.height > maks:
            raise FotoTidakValid("Resolusi foto terlalu besar.")
        kecil = _perkecil(_muat(gambar, isi))
        return _ke_jpeg(_ke_rgb(_putar(kecil)))


def proses_foto(isi: bytes) -> bytes:
    """Buka isi berkas, putar sesuai EXIF, dan kembalikan JPEG tanpa EXIF."""
    try:
        with _giliran(BATAS_ANTRE):
            return _olah(isi)
    except GALAT_GAMBAR as galat:
        log.info("Foto ditolak: %s", type(galat).__name__)
        raise FotoTidakValid(
            "Berkas bukan foto yang bisa dibaca. Pakai JPEG, PNG, WebP, atau HEIC."
        ) from None


def kecilkan(jpeg: bytes) -> bytes:
    """Versi maksimal SISI_AI piksel untuk dikirim ke AI."""
    with _giliran():
        with Image.open(io.BytesIO(jpeg)) as gambar:
            salinan = gambar.copy()
        salinan.thumbnail((SISI_AI, SISI_AI))
        return _ke_jpeg(salinan)


def potong(jpeg: bytes, kotak: tuple[int, int, int, int]) -> bytes:
    """Potong `kotak` (kiri, atas, kanan, bawah) beserta pinggirannya."""
    kiri, atas, kanan, bawah = kotak
    with _giliran(), Image.open(io.BytesIO(jpeg)) as gambar:
        x0 = max(0, kiri - PINGGIRAN) * gambar.width // SKALA_KOTAK
        y0 = max(0, atas - PINGGIRAN) * gambar.height // SKALA_KOTAK
        x1 = min(SKALA_KOTAK, kanan + PINGGIRAN) * gambar.width // SKALA_KOTAK
        y1 = min(SKALA_KOTAK, bawah + PINGGIRAN) * gambar.height // SKALA_KOTAK
        if x1 <= x0 or y1 <= y0:
            return jpeg
        return _ke_jpeg(gambar.crop((x0, y0, x1, y1)))
