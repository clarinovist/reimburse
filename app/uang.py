"""Satu-satunya tempat uang dihitung, selalu dari jumlah `pengeluaran`.

Keduanya dipakai sebagai pengganti tabel, mis. `FROM {NOTA_BERUANG} n`.

PENGELUARAN   : kolom pengeluaran + `tanggal_reimburse` + `layak` (boleh dipasang).
NOTA_BERUANG  : kolom nota + `dibayar`, `sisa`, `lunas`, `belum_diganti`,
                `sudah_diganti`, `tanggal_terakhir`, dan `status`.
"""

PENGELUARAN = """(
    SELECT k.*, p.tanggal AS tanggal_reimburse,
        (k.diperiksa = 1 AND n.diperiksa = 1 AND COALESCE(k.nominal, 0) > 0
         AND k.pembayaran_id IS NULL) AS layak
    FROM pengeluaran k
    JOIN nota n ON n.id = k.nota_id
    LEFT JOIN pembayaran p ON p.id = k.pembayaran_id
)"""

_PER_NOTA = f"""(
    SELECT nota_id,
        SUM(CASE WHEN jenis = 'bayar' AND diperiksa = 1 THEN nominal ELSE 0 END) AS dibayar,
        SUM(CASE WHEN layak THEN nominal ELSE 0 END) AS belum_diganti,
        SUM(CASE WHEN pembayaran_id IS NOT NULL THEN nominal ELSE 0 END) AS sudah_diganti,
        SUM(diperiksa = 0) AS belum_diperiksa,
        SUM(pembayaran_id IS NULL) AS terbuka,
        MAX(tanggal_reimburse) AS tanggal_terakhir
    FROM {PENGELUARAN}
    GROUP BY nota_id
)"""

NOTA_BERUANG = f"""(
    SELECT d.*,
        CASE
            WHEN d.diperiksa = 0 OR d.belum_diperiksa > 0 THEN 'perlu_dicek'
            WHEN d.lunas AND d.terbuka = 0 THEN 'sudah'
            ELSE 'belum'
        END AS status
    FROM (
        SELECT n.*,
            COALESCE(u.dibayar, 0) AS dibayar,
            n.total - COALESCE(u.dibayar, 0) AS sisa,
            COALESCE(n.anggap_lunas = 1 OR n.total <= COALESCE(u.dibayar, 0), 0) AS lunas,
            COALESCE(u.belum_diganti, 0) AS belum_diganti,
            COALESCE(u.sudah_diganti, 0) AS sudah_diganti,
            COALESCE(u.belum_diperiksa, 0) AS belum_diperiksa,
            COALESCE(u.terbuka, 0) AS terbuka,
            u.tanggal_terakhir
        FROM nota n
        LEFT JOIN {_PER_NOTA} u ON u.nota_id = n.id
    ) d
)"""
