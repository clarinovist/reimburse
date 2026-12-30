"""Data contoh dan pembukaan layar untuk test frontend deposit dan ongkir."""

import json

from bantu_halaman import halaman

SUPPLIER = "CV Karung Contoh"

# Cara test memakai layar: cari dan ketuk tombol, isi kotak, kirim formulir.
_ALAT = """
const semua = () => dom.cari('layar').semua();
const rapat = (simpul) => simpul.teks().replace(/\\s+/g, ' ').trim();
const teks = () => rapat(dom.cari('layar'));
const cari = (isi) => {
  const calon = semua().filter((s) => ['a', 'button'].includes(s.tag));
  return calon.find((s) => rapat(s) === isi) ?? calon.find((s) => rapat(s).includes(isi)) ?? null;
};
const klik = async (isi) => {
  const simpul = typeof isi === 'string' ? cari(isi) : isi;
  if (!simpul) throw new Error(`tidak ada tombol: ${isi}\\n${teks()}`);
  if (simpul.disabled) throw new Error(`tombol terkunci: ${isi}`);
  const kejadian = simpul.picu('click');
  const ke = simpul.atribut.href;
  if (ke?.startsWith('#') && !kejadian.defaultPrevented) location.hash = ke;
  await tunggu();
};
const buka = async (ke) => {
  location.hash = ke;
  await tunggu();
};
// Kejadian tidak menggelembung di DOM palsu, jadi formulirnya dipicu sendiri.
const isi = (id, nilai) => {
  const kotak = dom.cari(id);
  kotak.value = nilai;
  kotak.picu('input');
  semua().filter((s) => s.tag === 'form' && s.semua().includes(kotak)).forEach((f) => f.picu('input'));
};
const kirimForm = async (id) => {
  semua().find((s) => s.tag === 'form' && s.semua().includes(dom.cari(id))).picu('submit');
  await tunggu();
};
const pengubah = () => permintaan.filter(([metode]) => metode !== 'GET');
"""


def butir(**ubah) -> dict:
    """Ongkir tanpa nota seperti yang dikirim server."""
    isi = {"id": 2, "nota_id": None, "jenis": "ongkir", "urutan": 1, "cara": "tunai",
           "nominal": 300000, "tanggal": "2026-12-11", "penerima": "Angkutan Contoh",
           "sudah_diganti": 0, "penggantian": [], "tanggal_reimburse": None,
           "otomatis": False, "diperiksa": True, "layak": True, "ada_foto": False,
           "catatan": "", "status": "belum", **ubah}
    sisa = isi["nominal"] - isi["sudah_diganti"] if isi["layak"] else 0
    return {"belum_diganti": sisa, **isi}


def diganti(pembayaran_id=3, nominal=300000, tanggal="2026-12-12") -> dict:
    """Satu baris `penggantian` milik pengeluaran."""
    return {"pembayaran_id": pembayaran_id, "nominal": nominal, "tanggal": tanggal}


def nota(**ubah) -> dict:
    return {"id": 1, "toko": SUPPLIER, "tanggal": "2026-12-10", "total": 5000000,
            "status": "belum", "dibuat": "2026-12-10", "dibayar": 0, "sisa": 5000000,
            "belum_diganti": 0, "sudah_diganti": 0, "potong_deposit": 0, "diperiksa": True,
            "anggap_lunas": False, "lunas": False, "pemasok": None, "tanggal_reimburse": None,
            "pengeluaran": [], "surat_jalan": None, "jejak": {}, "rincian": [],
            "peringatan": [], **ubah}


def pemasok(**ubah) -> dict:
    return {"id": 1, "nama": SUPPLIER, "saldo_awal": 3000000,
            "tanggal_saldo_awal": "2026-12-01", "dibuat": "2026-12-01", "saldo": 4000000,
            "pegang": 0, "talangan": 0, "belum_diperiksa": 0, **ubah}


def layar(naskah: str, jawaban: dict | None = None, admin: bool = True) -> dict:
    """Masuk lalu jalankan `naskah`. `jawaban`: {"[METODE ]jalur": isi} atau (status, isi)."""
    isi = {"api/saya": {"akun": "budi", "admin": admin, "csrf": "t", "mode": "server"},
           **(jawaban or {})}
    pasangan = {k: list(v) if isinstance(v, tuple) else [200, v] for k, v in isi.items()}
    return halaman(_ALAT + "await tunggu();\n" + naskah,
                   awal=f"Object.assign(jawaban, {json.dumps(pasangan)});")
