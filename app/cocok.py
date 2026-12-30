"""Usulan pengeluaran yang jumlahnya pas, dan pembagian uang transfer (fungsi murni)."""

from collections.abc import Sequence
from dataclasses import dataclass

# Batas pasangan (jumlah parsial, pengeluaran) yang diperiksa sebelum menyerah.
BATAS_KERJA = 500_000


@dataclass(frozen=True)
class Kandidat:
    id: int
    tanggal: str | None
    nominal: int


@dataclass(frozen=True)
class Usulan:
    pengeluaran_ids: tuple[int, ...]
    ambigu: bool


TANPA_USUL = Usulan((), False)

# jumlah parsial -> (banyak kombinasi, maksimal 2; kombinasi yang paling disukai)
Keadaan = dict[int, tuple[int, tuple[int, ...]]]


def _peringkat(pilihan: tuple[int, ...]) -> tuple[int, tuple[int, ...]]:
    """Paling sedikit dulu, lalu yang memuat yang tertua."""
    return len(pilihan), pilihan


def _gabung(lama: Keadaan, baru: Keadaan) -> Keadaan:
    hasil = dict(lama)
    for jumlah, (banyak, pilihan) in baru.items():
        if jumlah in hasil:
            sebelumnya, terbaik = hasil[jumlah]
            banyak = min(2, banyak + sebelumnya)
            pilihan = min(pilihan, terbaik, key=_peringkat)
        hasil[jumlah] = (banyak, pilihan)
    return hasil


def _cari(totals: Sequence[int], nominal: int, batas: int):
    """Subset-sum atas posisi kandidat; None bila tidak ada atau batas tercapai."""
    keadaan: Keadaan = {0: (1, ())}
    kerja = 0
    for posisi, total in enumerate(totals):
        kerja += len(keadaan)
        if kerja > batas:
            return None
        tambahan = {
            jumlah + total: (banyak, (*pilihan, posisi))
            for jumlah, (banyak, pilihan) in keadaan.items()
            if jumlah + total <= nominal
        }
        keadaan = _gabung(keadaan, tambahan)
    return keadaan.get(nominal)


def alokasikan(pilihan: Sequence[Kandidat], uang: int) -> tuple[tuple[int, int], ...]:
    """Bagikan `uang` menurut urutan `pilihan`; `nominal` tiap kandidat = sisa tagihannya.

    Hasilnya (id, bagian). Yang tidak kebagian tidak ikut, jadi tetap tertagih.
    Disamakan dengan `alokasikan` di app/static/js/hitung.js.
    """
    hasil: tuple[tuple[int, int], ...] = ()
    for k in pilihan:
        bagian = min(uang, k.nominal)
        if bagian <= 0:
            break
        hasil = (*hasil, (k.id, bagian))
        uang -= bagian
    return hasil


def usulkan(kandidat: Sequence[Kandidat], nominal: int, tanggal_bayar: str,
            batas: int = BATAS_KERJA) -> Usulan:
    layak = sorted(
        (k for k in kandidat
         if k.tanggal and k.tanggal <= tanggal_bayar and 0 < k.nominal <= nominal),
        key=lambda k: (k.tanggal, k.id),
    )
    semua = sum(k.nominal for k in layak)
    if nominal <= 0 or semua < nominal:
        return TANPA_USUL
    if semua == nominal:
        # Semua total positif, jadi tidak mungkin ada kombinasi lain.
        return Usulan(tuple(k.id for k in layak), False)
    temuan = _cari([k.nominal for k in layak], nominal, batas)
    if temuan is None:
        return TANPA_USUL
    banyak, pilihan = temuan
    return Usulan(tuple(layak[i].id for i in pilihan), banyak > 1)
