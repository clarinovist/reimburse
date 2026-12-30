"""Satu-satunya tempat uang dihitung: dari `pengeluaran`, dan deposit dari `uang_deposit`.

Semuanya dipakai sebagai pengganti tabel, mis. `FROM {NOTA_BERUANG} n`.

PENGELUARAN   : kolom pengeluaran + `sudah_diganti`, `belum_diganti` (sisa yang masih
                ditagih), `tanggal_reimburse` (transfer terakhir), dan `layak`
                (boleh dipasang: sudah diperiksa dan belum tertutup penuh).
NOTA_BERUANG  : kolom nota + `dibayar`, `sisa`, `lunas`, `belum_diganti`,
                `sudah_diganti`, `tanggal_terakhir`, dan `status`.
                `dibayar` hanya uang dari pengguna; potongan deposit terpisah.
PEMASOK_BERUANG : kolom pemasok + `saldo` (titipan di supplier), `pegang` (uang kakak
                  yang belum diteruskan), `talangan` (diteruskan lebih dulu), dan
                  `belum_diperiksa`. Hanya uang yang sudah diperiksa yang dihitung.
"""

# Dijumlahkan per pengeluaran lebih dulu, supaya yang dicicil tidak berlipat.
_PENGELUARAN_DIHITUNG = """(
    SELECT k.*, COALESCE(g.jumlah, 0) AS sudah_diganti,
        g.tanggal_terakhir AS tanggal_reimburse,
        (k.diperiksa = 1 AND (k.nota_id IS NULL OR n.diperiksa = 1)
         AND COALESCE(k.nominal, 0) > COALESCE(g.jumlah, 0)) AS layak
    FROM pengeluaran k
    LEFT JOIN nota n ON n.id = k.nota_id
    LEFT JOIN (
        SELECT c.pengeluaran_id, SUM(c.nominal) AS jumlah,
            MAX(p.tanggal) AS tanggal_terakhir
        FROM penggantian c
        JOIN pembayaran p ON p.id = c.pembayaran_id
        GROUP BY c.pengeluaran_id
    ) g ON g.pengeluaran_id = k.id
)"""

PENGELUARAN = f"""(
    SELECT d.*, IIF(d.layak, d.nominal - d.sudah_diganti, 0) AS belum_diganti
    FROM {_PENGELUARAN_DIHITUNG} d
)"""

_PER_NOTA = f"""(
    SELECT nota_id,
        SUM(CASE WHEN jenis = 'bayar' AND diperiksa = 1 THEN nominal ELSE 0 END) AS dibayar,
        SUM(belum_diganti) AS belum_diganti,
        SUM(sudah_diganti) AS sudah_diganti,
        SUM(diperiksa = 0) AS belum_diperiksa,
        SUM(nominal IS NULL OR sudah_diganti < nominal) AS terbuka,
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
            n.total - COALESCE(u.dibayar, 0) - n.potong_deposit AS sisa,
            COALESCE(n.anggap_lunas = 1
                OR n.total <= COALESCE(u.dibayar, 0) + n.potong_deposit, 0) AS lunas,
            COALESCE(u.belum_diganti, 0) AS belum_diganti,
            COALESCE(u.sudah_diganti, 0) AS sudah_diganti,
            COALESCE(u.belum_diperiksa, 0) AS belum_diperiksa,
            COALESCE(u.terbuka, 0) AS terbuka,
            u.tanggal_terakhir
        FROM nota n
        LEFT JOIN {_PER_NOTA} u ON u.nota_id = n.id
    ) d
)"""

# Tiap tabel anak dijumlahkan sendiri, supaya hasilnya tidak berlipat.
PEMASOK_BERUANG = """(
    SELECT s.*,
        s.saldo_awal + COALESCE(u.keluar, 0) - COALESCE(t.dipotong, 0) AS saldo,
        MAX(COALESCE(u.masuk, 0) - COALESCE(u.keluar, 0), 0) AS pegang,
        MAX(COALESCE(u.keluar, 0) - COALESCE(u.masuk, 0), 0) AS talangan,
        COALESCE(u.belum_diperiksa, 0) AS belum_diperiksa
    FROM pemasok s
    LEFT JOIN (
        SELECT pemasok_id,
            SUM(IIF(arah = 'masuk' AND diperiksa = 1, nominal, 0)) AS masuk,
            SUM(IIF(arah = 'keluar' AND diperiksa = 1, nominal, 0)) AS keluar,
            SUM(diperiksa = 0) AS belum_diperiksa
        FROM uang_deposit
        GROUP BY pemasok_id
    ) u ON u.pemasok_id = s.id
    LEFT JOIN (
        SELECT pemasok_id, SUM(potong_deposit) AS dipotong
        FROM nota
        WHERE pemasok_id IS NOT NULL
        GROUP BY pemasok_id
    ) t ON t.pemasok_id = s.id
)"""
