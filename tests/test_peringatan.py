"""Peringatan tanggal nota: di masa depan atau lebih dari 90 hari lalu."""

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from bantu import isian, nota_menurut_id, unggah

from app.peringatan import periksa_tanggal

JS_HITUNG = Path(__file__).parent.parent / "app" / "static" / "js" / "hitung.js"
HARI = date(2026, 12, 25)
PESAN = "Cek lagi tanggal dan tahunnya"

# (tanggal nota, perlu diperingatkan). Dipakai Python dan JavaScript.
KASUS = [
    ("2026-12-25", False), ("2026-12-26", True), ("2027-01-02", True),
    ("2026-09-26", False), ("2026-09-25", True), ("2025-12-20", True),
    (None, False), ("", False),
]


@pytest.mark.parametrize(("tanggal", "perlu"), KASUS)
def test_periksa_tanggal(tanggal, perlu):
    harapan = [{"jenis": "tanggal", "tanggal": tanggal, "pesan": PESAN}] if perlu else []

    assert periksa_tanggal(tanggal, HARI) == harapan


def test_batasnya_tepat_90_hari():
    assert (HARI - date(2026, 9, 26)).days == 90


@pytest.mark.skipif(not shutil.which("node"), reason="node tidak tersedia")
def test_javascript_sama_dengan_python():
    naskah = (
        f"import {{ periksaTanggal }} from {json.dumps(JS_HITUNG.as_uri())};"
        f"const kasus = {json.dumps([t for t, _ in KASUS])};"
        "console.log(JSON.stringify("
        f"kasus.map((t) => periksaTanggal(t, {json.dumps(HARI.isoformat())}))));"
    )

    keluaran = subprocess.run(
        ["node", "--input-type=module", "-e", naskah],
        capture_output=True, text=True, timeout=30, check=True,
    ).stdout

    assert json.loads(keluaran) == [PESAN if perlu else None for _, perlu in KASUS]


@pytest.mark.parametrize("tanggal", ["2026-12-26", "2025-12-01"])
def test_peringatan_tanggal_tidak_menghalangi_simpan(klien, tanggal):
    nomor = unggah(klien).json()["id"]

    jawab = klien.put(f"/api/nota/{nomor}", json=isian(tanggal=tanggal))

    assert jawab.status_code == 200
    assert [p["pesan"] for p in jawab.json()["peringatan"]] == [PESAN]
    assert nota_menurut_id(klien)[nomor]["status"] == "belum"


def test_draf_ai_dengan_tahun_salah_diperingatkan(klien, ai):
    ai.nota = {**ai.nota, "tanggal": "2025-12-20"}

    isi = unggah(klien).json()

    assert [p["pesan"] for p in isi["peringatan"]] == [PESAN]
