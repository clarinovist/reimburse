"""Cadangan database harian ke bucket (mode server).

Pulihkan: hentikan aplikasi, unduh objek `cadangan/db/<tanggal>.sqlite3.gz`, lalu
`gunzip` menjadi `reimburse.sqlite3` di folder data.
"""

import gzip
import logging
import re
import sqlite3
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.r2 import GALAT_R2, sebab

log = logging.getLogger("reimburse")

AWALAN = "cadangan/db/"
SIMPAN_HARI = 30
# Sekali sejam: dipakai untuk mengulang yang gagal dan mengenali hari baru.
JEDA_DETIK = 3600
_POLA = re.compile(r"cadangan/db/([0-9]{4}-[0-9]{2}-[0-9]{2})\.sqlite3\.gz")
_GALAT = (*GALAT_R2, sqlite3.Error)


def salin(berkas_db: Path, tujuan: Path) -> None:
    """Salinan konsisten lewat API backup SQLite."""
    with closing(sqlite3.connect(berkas_db)) as sumber, \
            closing(sqlite3.connect(tujuan)) as hasil:
        sumber.backup(hasil)


def _salinan_gz(berkas_db: Path) -> bytes:
    with tempfile.TemporaryDirectory(dir=berkas_db.parent) as sementara:
        tujuan = Path(sementara) / "salinan.sqlite3"
        salin(berkas_db, tujuan)
        return gzip.compress(tujuan.read_bytes())


def _daftar(klien: Any, bucket: str) -> Iterator[str]:
    lanjutan: dict = {}
    while True:
        halaman = klien.list_objects_v2(Bucket=bucket, Prefix=AWALAN, **lanjutan)
        yield from (objek["Key"] for objek in halaman.get("Contents", ()))
        if not halaman.get("IsTruncated"):
            return
        lanjutan = {"ContinuationToken": halaman["NextContinuationToken"]}


def _kedaluwarsa(nama: str, hari_ini: date) -> bool:
    """Hanya nama yang cocok persis pola cadangan yang boleh dianggap usang."""
    cocok = _POLA.fullmatch(nama)
    if not cocok:
        return False
    try:
        tanggal = date.fromisoformat(cocok.group(1))
    except ValueError:
        return False
    return tanggal <= hari_ini - timedelta(days=SIMPAN_HARI)


def cadangkan(klien: Any, bucket: str, berkas_db: Path, hari_ini: date) -> str:
    """Unggah cadangan hari ini, lalu hapus yang lebih tua dari SIMPAN_HARI."""
    nama = f"{AWALAN}{hari_ini.isoformat()}.sqlite3.gz"
    klien.put_object(Bucket=bucket, Key=nama, Body=_salinan_gz(berkas_db),
                     ContentType="application/gzip")
    for usang in [n for n in _daftar(klien, bucket) if _kedaluwarsa(n, hari_ini)]:
        klien.delete_object(Bucket=bucket, Key=usang)
    return nama


def coba(klien: Any, bucket: str, berkas_db: Path, hari_ini: date) -> bool:
    try:
        nama = cadangkan(klien, bucket, berkas_db, hari_ini)
    except _GALAT as galat:
        log.error("Cadangan database gagal: %s. Dicoba lagi sejam lagi.", sebab(galat))
        return False
    log.info("Cadangan database tersimpan: %s", nama)
    return True


def jaga(berhenti: threading.Event, sekali: Callable[[date], bool],
         hari_ini: Callable[[], date] = date.today) -> None:
    """Saat mulai dan setiap hari baru; yang gagal diulang pada putaran berikutnya."""
    selesai = None
    while True:
        hari = hari_ini()
        if hari != selesai:
            try:
                selesai = hari if sekali(hari) else selesai
            except Exception:  # utas cadangan tidak boleh mati diam-diam
                log.exception("Cadangan database gagal tak terduga.")
        if berhenti.wait(JEDA_DETIK):
            return


def mulai(klien: Any, bucket: str, berkas_db: Path) -> Callable[[], None]:
    """Jalankan di utas latar. Mengembalikan fungsi untuk menghentikannya."""
    berhenti = threading.Event()
    utas = threading.Thread(
        target=jaga, name="cadangan", daemon=True,
        args=(berhenti, lambda hari: coba(klien, bucket, berkas_db, hari)))
    utas.start()

    def hentikan() -> None:
        berhenti.set()
        utas.join(timeout=5)

    return hentikan
