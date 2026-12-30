"""Seluruh frontend dijalankan di node di atas DOM palsu: app.js sendiri yang memilih layar."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.main import FOLDER_STATIS

PERLU_NODE = pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
DOM_PALSU = Path(__file__).parent / "dom_palsu.mjs"


def jalankan(naskah):
    hasil = subprocess.run(["node", "--input-type=module", "-e", naskah],
                           capture_output=True, text=True, timeout=30, check=False)
    assert hasil.returncode == 0, hasil.stderr
    return json.loads(hasil.stdout)


_NASKAH = """
const { dom, perangkat, tunggu } = await import(DOM);
// Kunci "METODE jalur" menang atas "jalur"; nilainya boleh Promise untuk jawaban yang lambat.
const jawaban = { 'api/saya': [401, { pesan: 'Belum masuk.' }],
  'api/ringkasan': [200, { total_belum: 1000, jumlah_belum: 1, jumlah_perlu_dicek: 0 }],
  'api/nota': [200, []], 'api/pembayaran': [200, []], 'api/ongkir': [200, []], 'api/jasa': [200, []],
  'api/pemasok': [200, []] };
const pindah = [];
const permintaan = [];
let alamat = '';
// Seperti browser: mengganti hash memicu `hashchange`.
globalThis.location = {
  get hash() { return alamat; },
  set hash(baru) { alamat = baru; setTimeout(() => globalThis.picuJendela('hashchange')); },
  assign: (ke) => pindah.push(ke), replace: (ke) => pindah.push(ke),
};
globalThis.fetch = async (jalur, opsi = {}) => {
  const metode = opsi.method ?? 'GET';
  permintaan.push([metode, jalur, opsi.body ? JSON.parse(opsi.body) : null]);
  const [status, isi] = await (jawaban[`${metode} ${jalur}`] ?? jawaban[jalur]);
  return { ok: status < 400, status, json: async () => isi };
};
console.warn = () => {};
AWAL
await import(APP);
const rekam = () => ({ layar: dom.cari('layar').teks(), nama: dom.cari('nama-akun').teks(),
  keluar: !dom.cari('keluar').hidden });
const masukkan = async (sandi) => {
  dom.cari('masuk-nama').value = 'budi';
  dom.cari('masuk-sandi').value = sandi;
  dom.cari('layar').formulir().picu('submit');
  await tunggu();
};
const hasil = {};
SKENARIO
process.stdout.write(JSON.stringify({ ...hasil, pindah }));
"""


def halaman(naskah, awal=""):
    return jalankan(_NASKAH.replace("SKENARIO", naskah).replace("AWAL", awal)
                    .replace("DOM", json.dumps(DOM_PALSU.as_uri()))
                    .replace("APP", json.dumps((FOLDER_STATIS / "js" / "app.js").as_uri())))


SUDAH_MASUK = """
jawaban['../api/reimburse/login'] = [200, { username: 'budi', role: 'reimburse', csrf: 't' }];
jawaban['api/saya'] = [200, { akun: 'budi', admin: false, csrf: 't', mode: 'server' }];
"""
