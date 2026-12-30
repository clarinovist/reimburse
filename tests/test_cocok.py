import pytest

from app.cocok import Kandidat, alokasikan, usulkan

TANPA_USUL = ((), False)


def k(nomor, nominal, tanggal="2026-12-01"):
    return Kandidat(id=nomor, tanggal=tanggal, nominal=nominal)


def hasil(kandidat, nominal, tanggal="2026-12-24", **opsi):
    usul = usulkan(kandidat, nominal, tanggal, **opsi)
    return usul.pengeluaran_ids, usul.ambigu


def test_memilih_semua_kandidat_bila_jumlahnya_pas():
    assert hasil([k(1, 100), k(2, 200), k(3, 300)], 600) == ((1, 2, 3), False)


def test_memilih_satu_nota_yang_pas():
    assert hasil([k(1, 100), k(2, 250), k(3, 400)], 250) == ((2,), False)


def test_memilih_kombinasi_beberapa_nota():
    assert hasil([k(1, 100), k(2, 250), k(3, 400)], 500) == ((1, 3), False)


def test_satu_nota_didahulukan_dan_ditandai_ambigu():
    kandidat = [k(1, 100), k(2, 200), k(3, 300), k(4, 600), k(5, 50)]

    assert hasil(kandidat, 600) == ((4,), True)


def test_jumlah_nota_paling_sedikit_didahulukan():
    kandidat = [k(1, 100), k(2, 100), k(3, 100), k(4, 150), k(5, 150)]

    assert hasil(kandidat, 300) == ((4, 5), True)


def test_nota_tertua_didahulukan_bila_jumlahnya_sama():
    kandidat = [
        k(1, 50, "2026-12-09"), k(2, 50, "2026-12-03"), k(3, 50, "2026-12-05"),
    ]

    assert hasil(kandidat, 100) == ((2, 3), True)


def test_nota_setelah_tanggal_transfer_tidak_diusulkan():
    kandidat = [k(1, 100, "2026-12-24"), k(2, 100, "2026-12-25")]

    assert hasil(kandidat, 100) == ((1,), False)


def test_nota_tanpa_tanggal_bukan_kandidat():
    assert hasil([k(1, 100, None)], 100) == TANPA_USUL


@pytest.mark.parametrize("nominal", [999, 150, 0, -5])
def test_kosong_bila_tidak_ada_kombinasi(nominal):
    assert hasil([k(1, 100), k(2, 200)], nominal) == TANPA_USUL


def test_kosong_tanpa_kandidat():
    assert hasil([], 100) == TANPA_USUL


def test_kosong_bila_batas_kerja_tercapai():
    kandidat = [k(i, 1000 + i) for i in range(1, 30)]
    nominal = sum(x.nominal for x in kandidat[:10])

    assert hasil(kandidat, nominal, batas=50) == TANPA_USUL


def test_tetap_menemukan_usul_pada_puluhan_nota():
    kandidat = [k(i, 5000 * i) for i in range(1, 61)]

    ids, ambigu = hasil(kandidat, 5000 * 3)

    assert ids == (3,)
    assert ambigu is True


@pytest.mark.parametrize(("uang", "harapan"), [
    (600, ((3, 300), (1, 100), (2, 200))),
    (900, ((3, 300), (1, 100), (2, 200))),
    (350, ((3, 300), (1, 50))),
    (300, ((3, 300),)),
    (10, ((3, 10),)),
    (0, ()),
])
def test_alokasi_mengisi_menurut_urutan_yang_diberikan(uang, harapan):
    pilihan = [k(3, 300, "2026-12-09"), k(1, 100), k(2, 200, "2026-12-05")]

    assert alokasikan(pilihan, uang) == harapan


def test_alokasi_tanpa_pilihan_kosong():
    assert alokasikan([], 100) == ()


def test_masukan_tidak_diubah():
    kandidat = [k(2, 100, "2026-12-05"), k(1, 100, "2026-12-01")]
    salinan = list(kandidat)

    hasil(kandidat, 100)

    assert kandidat == salinan
