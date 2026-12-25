"""Frontend: token CSRF di semua permintaan pengubah, 401 ke Shelly, dan teks folder."""

import json
import re
import shutil
import subprocess

import pytest

from app.main import FOLDER_STATIS

# `fetch` dan XHR palsu mencatat permintaan; `location.assign` mencatat pindah halaman.
_PALSU = """
const catatan = { fetch: [], xhr: [], pindah: [] };
let status = 200;
const sesi = SESI;
globalThis.location = { assign: (ke) => catatan.pindah.push(ke) };
globalThis.fetch = async (jalur, opsi = {}) => {
  catatan.fetch.push([opsi.method ?? 'GET', jalur, opsi.headers?.['X-CSRF-Token'] ?? null]);
  const kode = jalur === 'api/saya' ? 200 : status;
  return { ok: kode < 400, status: kode, json: async () => (jalur === 'api/saya' ? sesi : { pesan: 'x' }) };
};
globalThis.FormData = class { append() {} };
globalThis.XMLHttpRequest = class {
  constructor() { this.kepala = {}; this.pada = {}; this.upload = { addEventListener() {} }; }
  open(metode, jalur) { this.metode = metode; this.jalur = jalur; }
  setRequestHeader(nama, nilai) { this.kepala[nama] = nilai; }
  addEventListener(nama, fungsi) { this.pada[nama] = fungsi; }
  send() {
    catatan.xhr.push([this.metode, this.jalur, this.kepala['X-CSRF-Token'] ?? null]);
    this.status = status; this.response = { pesan: 'x' }; this.pada.load();
  }
};
const m = await import(MODUL);
await m.muatSesi();
const diam = () => {};
await m.api('api/nota');
for (const metode of ['PUT', 'POST', 'DELETE']) await m.kirim(metode, 'api/x', {});
await m.kirim('POST', 'api/pembayaran/1/batal');
await m.unggahFoto('api/nota', {}, diam);
await m.keluar();
status = 401;
await m.api('api/nota').catch(diam);
await m.unggahFoto('api/nota', {}, diam).catch(diam);
console.log(JSON.stringify(catatan));
"""


def jalankan(naskah):
    hasil = subprocess.run(["node", "--input-type=module", "-e", naskah],
                           capture_output=True, text=True, timeout=30, check=True)
    return json.loads(hasil.stdout)


def skenario(sesi):
    modul = json.dumps((FOLDER_STATIS / "js" / "api.js").as_uri())
    return jalankan(_PALSU.replace("SESI", json.dumps(sesi)).replace("MODUL", modul))


@pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
def test_server_mengirim_csrf_dan_401_ke_shelly():
    catatan = skenario({"akun": "a", "admin": True, "csrf": "rahasia", "mode": "server"})

    pengubah = [c for c in catatan["fetch"] + catatan["xhr"] if c[0] != "GET"]
    assert len(pengubah) == 7
    assert ["POST", "../api/logout", "rahasia"] in pengubah
    assert {c[2] for c in pengubah} == {"rahasia"}
    assert catatan["pindah"] == ["../", "../", "../"]


@pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
def test_lokal_tanpa_csrf_dan_tanpa_pindah():
    catatan = skenario({"akun": "lokal", "admin": True, "csrf": None, "mode": "lokal"})

    assert {c[2] for c in catatan["fetch"] + catatan["xhr"]} == {None}
    assert catatan["pindah"] == ["../"]  # hanya dari keluar(), bukan dari 401


def test_semua_permintaan_lewat_api_js():
    """Satu tempat saja yang memanggil jaringan, jadi token tidak mungkin terlewat."""
    pola = re.compile(r"\bfetch\(|XMLHttpRequest|sendBeacon|<form[^>]*\baction=")
    temuan = [b.name for b in FOLDER_STATIS.rglob("*")
              if b.suffix in {".js", ".html"} and pola.search(b.read_text("utf-8"))]

    assert temuan == ["api.js"]


@pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
def test_teks_folder_foto():
    modul = json.dumps((FOLDER_STATIS / "js" / "format.js").as_uri())

    assert jalankan(f"const m = await import({modul});"
                    "console.log(JSON.stringify(m.folderPembelian({ id: 3 })));"
                    ) == "pembelian/0003"
