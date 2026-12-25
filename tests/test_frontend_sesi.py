"""Frontend: token CSRF di semua permintaan pengubah, masuk dan keluar, 401, dan teks folder."""

import json
import re

import pytest
from bantu_halaman import PERLU_NODE, SUDAH_MASUK, halaman, jalankan

from app.main import FOLDER_STATIS

# `fetch` dan XHR palsu mencatat permintaan; `location` palsu mencatat pindah halaman.
# `jawaban[jalur]` = [status, isi]; yang tidak diatur memakai `bawaan`.
_PALSU = """
const catatan = { fetch: [], xhr: [], pindah: [], kunci: [], galat: [], konsol: [] };
for (const nama of ['log', 'warn', 'error', 'info']) console[nama] = (...a) => catatan.konsol.push(a.map(String).join(' '));
const jawaban = { 'api/saya': [200, SESI] };
let bawaan = [200, { ok: true }];
const jawab = (jalur) => jawaban[jalur] ?? bawaan;
globalThis.location = { assign: (ke) => catatan.pindah.push(ke), replace: (ke) => catatan.pindah.push(ke) };
globalThis.fetch = async (jalur, opsi = {}) => {
  catatan.fetch.push([opsi.method ?? 'GET', jalur, opsi.headers?.['X-CSRF-Token'] ?? null, opsi.body ?? null]);
  const [status, isi] = jawab(jalur);
  return { ok: status < 400, status, json: async () => isi };
};
globalThis.FormData = class { append() {} };
globalThis.XMLHttpRequest = class {
  constructor() { this.kepala = {}; this.pada = {}; this.upload = { addEventListener() {} }; }
  open(metode, jalur) { this.metode = metode; this.jalur = jalur; }
  setRequestHeader(nama, nilai) { this.kepala[nama] = nilai; }
  addEventListener(nama, fungsi) { this.pada[nama] = fungsi; }
  send() {
    catatan.xhr.push([this.metode, this.jalur, this.kepala['X-CSRF-Token'] ?? null]);
    [this.status, this.response] = jawab(this.jalur); this.pada.load();
  }
};
const m = await import(MODUL);
m.pantauTerkunci((kejadian) => catatan.kunci.push(kejadian.sebab));
const diam = () => {};
const gagal = (g) => catatan.galat.push([g.status, g.message]);
SKENARIO
process.stdout.write(JSON.stringify(catatan));
"""

SESI_SERVER = {"akun": "a", "admin": True, "csrf": "rahasia", "mode": "server"}
SESI_LOKAL = {"akun": "lokal", "admin": True, "csrf": None, "mode": "lokal"}


def skenario(naskah, sesi=SESI_SERVER):
    modul = json.dumps((FOLDER_STATIS / "js" / "api.js").as_uri())
    return jalankan(_PALSU.replace("SKENARIO", naskah).replace("SESI", json.dumps(sesi))
                    .replace("MODUL", modul))


_SEMUA_PENGUBAH = """
await m.muatSesi();
await m.api('api/nota');
for (const metode of ['PUT', 'POST', 'DELETE']) await m.kirim(metode, 'api/x', {});
await m.kirim('POST', 'api/pembayaran/1/batal');
await m.unggahFoto('api/nota', {}, diam);
await m.keluar();
"""


@PERLU_NODE
def test_server_mengirim_csrf_dan_keluar_lewat_pintu_reimburse():
    catatan = skenario(_SEMUA_PENGUBAH)

    pengubah = [c[:3] for c in catatan["fetch"] + catatan["xhr"] if c[0] != "GET"]
    assert len(pengubah) == 6
    assert ["POST", "../api/reimburse/logout", "rahasia"] in pengubah
    assert {c[2] for c in pengubah} == {"rahasia"}
    # Keluar memuat ulang halaman ini sendiri, supaya tidak ada sisa data akun lama.
    assert catatan["pindah"] == ["./"]


@PERLU_NODE
def test_lokal_tanpa_csrf_dan_tanpa_layar_masuk():
    catatan = skenario("""
await m.muatSesi();
await m.kirim('PUT', 'api/x', {});
bawaan = [401, { pesan: 'x' }];
await m.api('api/nota').catch(gagal);
""", SESI_LOKAL)

    assert {c[2] for c in catatan["fetch"]} == {None}
    assert (catatan["kunci"], catatan["pindah"]) == ([], [])


@PERLU_NODE
def test_401_memberi_tahu_tanpa_pindah_halaman():
    catatan = skenario("""
jawaban['api/saya'] = [401, { pesan: 'belum' }];
await m.muatSesi().catch(gagal);
jawaban['api/saya'] = [200, SESI];
await m.muatSesi();
bawaan = [401, { pesan: 'x' }];
await m.api('api/nota').catch(gagal);
await m.muatSesi();
await m.unggahFoto('api/nota', {}, diam).catch(gagal);
""".replace("SESI", json.dumps(SESI_SERVER)))

    assert catatan["kunci"] == ["belum", "habis", "habis"]
    assert catatan["pindah"] == []


@PERLU_NODE
def test_sesi_dilupakan_setelah_401():
    catatan = skenario("""
await m.muatSesi();
bawaan = [401, { pesan: 'x' }];
await m.api('api/nota').catch(gagal);
bawaan = [200, {}];
await m.kirim('POST', 'api/x', {});
""")

    assert catatan["fetch"][-1][2] is None


@PERLU_NODE
def test_hanya_403_pencabutan_akses_yang_mengunci():
    catatan = skenario("""
await m.muatSesi();
bawaan = [403, { pesan: 'Hanya admin.' }];
await m.kirim('DELETE', 'api/x').catch(gagal);
bawaan = [503, { pesan: 'sibuk' }];
await m.api('api/nota').catch(gagal);
bawaan = [403, { pesan: 'dicabut', tanpa_akses: true }];
await m.api('api/nota').catch(gagal);
""")

    assert catatan["kunci"] == ["dicabut"]
    assert catatan["galat"] == [[403, "Hanya admin."], [503, "sibuk"], [403, "dicabut"]]


@PERLU_NODE
def test_masuk_mengirim_json_ke_shelly():
    catatan = skenario("await m.masuk('budi', 'sandi-uji');")

    ((metode, jalur, token, isi),) = catatan["fetch"]
    assert (metode, jalur, token) == ("POST", "../api/reimburse/login", None)
    assert json.loads(isi) == {"username": "budi", "password": "sandi-uji"}


@PERLU_NODE
@pytest.mark.parametrize(("status", "detail", "pesan"), [
    (401, "Nama pengguna atau kata sandi salah.", "Nama pengguna atau kata sandi salah."),
    (403, "Akun ini belum diberi akses Reimburse.", "Akun ini belum diberi akses Reimburse."),
    (429, "Terlalu banyak percobaan.", "Terlalu banyak percobaan."),
    (503, "Sedang sibuk.", "Sedang sibuk."),
    (422, [{"msg": "panjang"}], "Terjadi kesalahan. Coba lagi."),
])
def test_masuk_gagal_menampilkan_detail(status, detail, pesan):
    catatan = skenario(f"""
jawaban['../api/reimburse/login'] = [{status}, {json.dumps({"detail": detail})}];
await m.masuk('budi', 'sandi-uji').catch(gagal);
""")

    assert catatan["galat"] == [[status, pesan]]
    # Galat masuk urusan formulirnya sendiri, dan sandi tidak pernah ditulis ke konsol.
    assert catatan["kunci"] == []
    assert not any("sandi-uji" in baris for baris in catatan["konsol"])


@PERLU_NODE
def test_layar_masuk_galat_lalu_berhasil():
    catatan = halaman("""
await tunggu();
hasil.awal = rekam();
jawaban['../api/reimburse/login'] = [401, { detail: 'Nama pengguna atau kata sandi salah.' }];
await masukkan('keliru');
hasil.gagal = { ...rekam(), sandi: dom.cari('masuk-sandi').value };
SUDAH_MASUK
await masukkan('benar');
hasil.masuk = rekam();
""".replace("SUDAH_MASUK", SUDAH_MASUK))

    for potongan in ("APLIKASI REIMBURSE", "Masuk ke Reimburse", "Nama pengguna", "Kata sandi",
                     "Pakai akun Shelly yang sudah diberi akses oleh admin."):
        assert potongan in catatan["awal"]["layar"]
    assert "Sesi habis" not in catatan["awal"]["layar"]
    assert catatan["awal"]["keluar"] is False
    assert "Nama pengguna atau kata sandi salah." in catatan["gagal"]["layar"]
    assert catatan["gagal"]["sandi"] == ""
    assert "Belum direimburse" in catatan["masuk"]["layar"]
    assert (catatan["masuk"]["nama"], catatan["masuk"]["keluar"]) == ("budi", True)
    assert catatan["pindah"] == []


@PERLU_NODE
@pytest.mark.parametrize(("status", "isi", "pesan"), [
    (401, {"pesan": "Belum masuk."}, "Sesi habis. Silakan masuk lagi."),
    (403, {"pesan": "Akses dicabut.", "tanpa_akses": True}, "Akses dicabut."),
])
def test_sesi_putus_di_tengah_pemakaian(status, isi, pesan):
    catatan = halaman(f"""
await tunggu();
hasil.awal = rekam();
for (const jalur of ['api/ringkasan', 'api/nota', 'api/pembayaran']) jawaban[jalur] = [{status}, {json.dumps(isi)}];
globalThis.picuJendela('hashchange');
await tunggu();
hasil.putus = rekam();
""", awal=SUDAH_MASUK)

    assert "Belum direimburse" in catatan["awal"]["layar"]
    assert pesan in catatan["putus"]["layar"]
    # 401: layar masuk. 403: tombol Keluar tetap ada karena token masih diketahui.
    assert ("Masuk ke Reimburse" in catatan["putus"]["layar"]) is (status == 401)
    assert catatan["putus"]["keluar"] is (status == 403)
    assert catatan["pindah"] == []


@PERLU_NODE
def test_403_saat_dibuka_kembali_ke_layar_masuk():
    """Tanpa api/saya token tidak diketahui, jadi jalan keluarnya masuk ulang."""
    catatan = halaman("await tunggu(); hasil.tolak = rekam();", awal=(
        "jawaban['api/saya'] = [403, { pesan: 'Akun ini tidak punya akses ke Reimburse.',"
        " tanpa_akses: true }];"))

    assert "Masuk ke Reimburse" in catatan["tolak"]["layar"]
    assert "tidak punya akses" in catatan["tolak"]["layar"]
    assert catatan["tolak"]["keluar"] is False


@PERLU_NODE
def test_503_memberi_tombol_coba_lagi():
    catatan = halaman("await tunggu(); hasil.sibuk = rekam();", awal=(
        "jawaban['api/saya'] = [503, { pesan: 'Akun belum bisa diperiksa.' }];"))

    assert "Akun belum bisa diperiksa." in catatan["sibuk"]["layar"]
    assert "Coba lagi" in catatan["sibuk"]["layar"]
    assert "Masuk ke Reimburse" not in catatan["sibuk"]["layar"]


def test_semua_permintaan_lewat_api_js():
    """Satu tempat saja yang memanggil jaringan, jadi token tidak mungkin terlewat."""
    pola = re.compile(r"\bfetch\(|XMLHttpRequest|sendBeacon|<form[^>]*\baction=")
    temuan = [b.name for b in FOLDER_STATIS.rglob("*")
              if b.suffix in {".js", ".html"} and pola.search(b.read_text("utf-8"))]

    assert temuan == ["api.js"]


@PERLU_NODE
def test_teks_folder_foto():
    modul = json.dumps((FOLDER_STATIS / "js" / "format.js").as_uri())

    assert jalankan(f"const m = await import({modul});"
                    "console.log(JSON.stringify(m.folderPembelian({ id: 3 })));"
                    ) == "pembelian/0003"
