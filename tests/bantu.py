"""Pembantu test: gambar buatan, AI palsu, dan jalan pintas membuat data."""

import io
import itertools
import json

import httpx
from PIL import Image

_nomor = itertools.count(1)


def buat_gambar(format="JPEG", ukuran=(64, 48), warna=None, exif=None) -> bytes:
    """Gambar polos; tanpa `warna`, tiap panggilan menghasilkan isi berbeda."""
    if warna is None:
        n = next(_nomor)
        warna = ((n * 37) % 256, (n * 91) % 256, (n // 7) % 256)
    keluaran = io.BytesIO()
    tambahan = {"exif": exif} if exif is not None else {}
    Image.new("RGB", ukuran, warna).save(keluaran, format=format, **tambahan)
    return keluaran.getvalue()


def baris(nama="Semen", banyak=None, satuan=None, harga=None, subtotal=None) -> dict:
    return {"nama": nama, "banyak": banyak, "satuan": satuan,
            "harga": harga, "subtotal": subtotal}


def isian(total=1000, tanggal="2026-12-01", toko="Toko Uji", rincian=()) -> dict:
    """Body PUT /api/nota/{id}."""
    return {"toko": toko, "tanggal": tanggal, "total": total,
            "rincian": list(rincian)}


def balasan_ai(isi) -> httpx.Response:
    teks = isi if isinstance(isi, str) else json.dumps(isi)
    return httpx.Response(200, json={"choices": [{"message": {"content": teks}}]})


class AiPalsu:
    """Pengganti OpenRouter untuk httpx.MockTransport."""

    def __init__(self):
        self.permintaan = []
        self.nota = {
            "toko": "Toko Uji", "tanggal": "2026-12-20", "total": 41000,
            "rincian": [baris("Kopi", 1, "pcs", 23000, 23000),
                        baris("Latte", 1, None, 18000, 18000)],
        }
        self.bukti = {"tanggal": "2026-12-24", "nominal": 855500}
        self.bayar = {"tanggal": "2026-12-19", "nominal": 41000,
                      "penerima": "Toko Penerima"}
        # Bawaan: letak kertas tidak diketahui, jadi nota dibaca dari foto utuh.
        self.letak = dict.fromkeys(("kiri", "atas", "kanan", "bawah"))
        self.penangan = None

    def __call__(self, permintaan: httpx.Request) -> httpx.Response:
        self.permintaan = [*self.permintaan, permintaan]
        if self.penangan:
            return self.penangan(permintaan)
        nama = json.loads(permintaan.content)["response_format"]["json_schema"]["name"]
        balasan = {"nota": self.nota, "bukti_bayar": self.bayar, "letak": self.letak}
        return balasan_ai(balasan.get(nama, self.bukti))


def unggah(klien, jenis="nota", isi=None, nama="foto.jpg"):
    isi = buat_gambar() if isi is None else isi
    return klien.post(f"/api/{jenis}", files={"foto": (nama, isi, "image/jpeg")})


def nota_jadi(klien, total, tanggal="2026-12-10", toko="Toko Uji") -> int:
    """Unggah satu nota lalu simpan (diperiksa). Mengembalikan id."""
    nomor = unggah(klien).json()["id"]
    jawab = klien.put(f"/api/nota/{nomor}", json=isian(total, tanggal, toko))
    assert jawab.status_code == 200, jawab.text
    return nomor


def bayar_jadi(klien, nominal, tanggal="2026-12-24") -> int:
    nomor = unggah(klien, "pembayaran").json()["id"]
    isi = {"nominal": nominal, "tanggal": tanggal, "catatan": ""}
    jawab = klien.put(f"/api/pembayaran/{nomor}", json=isi)
    assert jawab.status_code == 200, jawab.text
    return nomor


def pasang(klien, bayar, pengeluaran_ids, terima_selisih=False):
    isi = {"pengeluaran_ids": pengeluaran_ids, "terima_selisih": terima_selisih}
    return klien.post(f"/api/pembayaran/{bayar}/pasang", json=isi)


def nota_menurut_id(klien) -> dict:
    return {n["id"]: n for n in klien.get("/api/nota").json()}


def daftar_keluar(klien, nota_id, jenis=None) -> list[dict]:
    semua = nota_menurut_id(klien)[nota_id]["pengeluaran"]
    return [k for k in semua if jenis in (None, k["jenis"])]


def satu_keluar(klien, nota_id, jenis="bayar") -> dict:
    hasil = daftar_keluar(klien, nota_id, jenis)
    assert len(hasil) == 1, hasil
    return hasil[0]


def keluar(klien, *nota_ids) -> list[int]:
    """Id pengeluaran yang layak dipasang milik nota-nota ini."""
    return [k["id"] for n in nota_ids for k in daftar_keluar(klien, n) if k["layak"]]


def unggah_pengeluaran(klien, nota_id, jenis, isi=None):
    isi = buat_gambar() if isi is None else isi
    return klien.post(f"/api/nota/{nota_id}/pengeluaran?jenis={jenis}",
                      files={"foto": ("foto.jpg", isi, "image/jpeg")})


def unggah_surat_jalan(klien, nota_id, isi=None):
    isi = buat_gambar() if isi is None else isi
    return klien.post(f"/api/nota/{nota_id}/surat-jalan",
                      files={"foto": ("foto.jpg", isi, "image/jpeg")})


def isian_keluar(nominal=1000, tanggal="2026-12-11", penerima="") -> dict:
    """Body PUT /api/pengeluaran/{id} dan POST ongkir-tunai."""
    return {"nominal": nominal, "tanggal": tanggal, "penerima": penerima}


def simpan_keluar(klien, pengeluaran_id, isi):
    return klien.put(f"/api/pengeluaran/{pengeluaran_id}", json=isi)


def ongkir_tunai(klien, nota_id, isi):
    return klien.post(f"/api/nota/{nota_id}/ongkir-tunai", json=isi)


def bayar_toko(klien, nota_id, nominal, tanggal="2026-12-11") -> int:
    """Bukti bayar yang sudah diperiksa. Mengembalikan id pengeluaran."""
    jawab = unggah_pengeluaran(klien, nota_id, "bayar")
    assert jawab.status_code == 201, jawab.text
    nomor = jawab.json()["pengeluaran_id"]
    jawab = simpan_keluar(klien, nomor, isian_keluar(nominal, tanggal))
    assert jawab.status_code == 200, jawab.text
    return nomor


def ongkir(klien, nota_id, nominal, cara="transfer") -> int:
    """Ongkir yang sudah diperiksa; tunai tanpa foto."""
    if cara == "tunai":
        jawab = ongkir_tunai(klien, nota_id, isian_keluar(nominal))
        assert jawab.status_code == 201, jawab.text
        return jawab.json()["pengeluaran_id"]
    jawab = unggah_pengeluaran(klien, nota_id, "ongkir")
    assert jawab.status_code == 201, jawab.text
    nomor = jawab.json()["pengeluaran_id"]
    assert simpan_keluar(klien, nomor, isian_keluar(nominal)).status_code == 200
    return nomor


def berkas_foto(pengaturan) -> list[str]:
    """Semua berkas di data/foto, relatif, terurut."""
    akar = pengaturan.folder_foto
    return sorted(p.relative_to(akar).as_posix()
                  for p in akar.rglob("*") if p.is_file())
