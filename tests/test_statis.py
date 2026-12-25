"""Berkas statis hanya memakai alamat relatif supaya bisa dipasang di bawah sub-alamat."""

import re

from app.main import FOLDER_STATIS

# Alamat dalam tanda kutip, atribut href/src/action, atau url() CSS yang diawali "/".
_ALAMAT_AKAR = re.compile(
    r"""['"`]/(?=[\w.?/-])|(?:href|src|action)\s*[=:]\s*['"`]/|url\(\s*['"]?/""")


def test_berkas_statis_tidak_memuat_alamat_yang_diawali_garis_miring():
    temuan = [
        f"{berkas.relative_to(FOLDER_STATIS)}:{nomor}: {baris.strip()}"
        for berkas in sorted(FOLDER_STATIS.rglob("*"))
        if berkas.suffix in {".html", ".css", ".js", ".webmanifest"}
        for nomor, baris in enumerate(berkas.read_text(encoding="utf-8").splitlines(), 1)
        if _ALAMAT_AKAR.search(baris)
    ]

    assert temuan == []
