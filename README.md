# Reimburse

Mencatat nota yang ditalangi dan menandai mana yang sudah direimburse. Ongkir bisa dicatat dengan
atau tanpa nota. Jasa (mis. jasa pilah) dicatat sebagai talangan tersendiri lewat "Kamu bayar" lalu
"Jasa", dan ditagihkan seperti ongkir. Semua talangan milik satu orang. Berjalan di komputer sendiri (mode `lokal`, bawaan) atau di server di samping
Shelly (mode `server`).

## Menjalankan

```sh
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m app.main
```

Buka http://127.0.0.1:8090. Hentikan dengan Ctrl+C.

Di mode lokal tidak ada login, jadi aplikasi hanya melayani komputer ini. Untuk dibuka dari HP,
pasang di server (di bawah): di sana ada layar masuk sendiri yang memakai akun Shelly.

## Reimburse yang kurang

Transfer yang lebih kecil dari yang dicentang tidak menghapus kekurangannya: sisanya tetap
tertagih, dan satu pengeluaran boleh dicicil oleh beberapa transfer. Uang mengisi menurut urutan
centang (yang dicentang lebih dulu ditutup lebih dulu; yang tidak kebagian tetap utuh), sedangkan
daftarnya tetap urut dari yang tertua. Pengeluaran yang sudah diganti walau sebagian terkunci
sampai pasangannya dibatalkan; membatalkan satu transfer tidak mengganggu cicilan dari transfer
lain. Transfer yang lebih besar dicatat sebagai selisih.

## Deposit ke supplier

Deposit memakai uang kakak yang hanya lewat, jadi tidak ditagih. Untuk tiap supplier dicatat saldo
awal, uang masuk dari kakak, dan transfer ke supplier; nota bisa memotong saldonya.

- Saldo supplier = saldo awal + transfer ke supplier - potongan nota, dan tidak pernah minus.
- Uang kakak yang belum diteruskan tampil sebagai "Uang kakak yang kamu pegang". Kalau transfer ke
  supplier lebih dulu, selisihnya ikut "Belum direimburse" sampai uang dari kakak dicatat.
- Satu transfer yang mencakup deposit sekaligus reimburse belum bisa dipecah.

## Membaca foto otomatis

Kunci OpenRouter diambil dari env `OPENROUTER_API_KEY`, atau dari berkas
`~/.config/openrouter/key`. Tanpa kunci aplikasi tetap jalan; isian nota diisi manual.

Saat kunci ada, versi kecil setiap foto dikirim ke OpenRouter untuk dibaca (penyedia yang
menyimpan data ditolak lewat `data_collection: deny`).

Model bawaan `deepseek/deepseek-v4.1-flash-1214`. Ganti dengan:

```sh
REIMBURSE_MODEL=nama/model .venv/bin/python -m app.main
```

Model pengganti harus bisa membaca gambar dan mendukung `json_schema`.

## Letak data dan cadangan

Semua data ada di folder `data/` (tidak masuk Git): `reimburse.sqlite3` dan `foto/`.
Letaknya bisa dipindah dengan env `REIMBURSE_DATA`.

Cadangkan dengan menghentikan aplikasi, lalu salin seluruh folder:

```sh
cp -R data ~/cadangan-reimburse-$(date +%Y-%m-%d)
```

Untuk memulihkan, hentikan aplikasi dan kembalikan folder itu sebagai `data/`.

Saat database lama pertama kali dibuka oleh versi yang mengubah bentuknya, isinya disalin dulu ke
`data/reimburse.sebelum-v3.sqlite3`. Kembali ke versi aplikasi lama berarti memulihkan salinan itu;
catatan sesudahnya tidak ikut.

## Pasang di server bersama Shelly

Reimburse berjalan sebagai kontainer kedua di `/shelly/reimburse/`, dengan layar masuk dan
cookie sesi sendiri (`shelly_reimburse`); cookie dashboard Shelly tidak berlaku di sini. Akun dan
kata sandinya tetap milik Shelly, dan aksesnya diperiksa ke Shelly pada setiap permintaan data;
akses hanya bisa diberikan atau dicabut dari Shelly. Yang terbuka tanpa masuk hanya berkas statis
(halaman, skrip, gaya, ikon, manifest) dan `/api/sehat`. Hanya admin yang bisa menghapus dan
membatalkan pasangan reimburse. Foto disimpan di R2.

Di HP, Reimburse bisa dipasang di layar utama sebagai aplikasi sendiri (di Android lewat tombol
"Pasang aplikasi" di beranda; di iPhone/iPad lewat Bagikan → Tambah ke Layar Utama). Tidak ada
mode offline.

Kurang satu saja isian `.env`, aplikasi menolak hidup.

1. Siapkan Shelly yang sudah punya `POST /shelly/api/reimburse/login`,
   `POST /shelly/api/reimburse/logout`, dan `GET /shelly/api/reimburse/me`.
2. Di R2 buat bucket privat khusus Reimburse dan token yang hanya bisa membuka bucket itu.
3. Di server, dalam folder proyek:

   ```sh
   cp .env.example .env && chmod 600 .env   # lalu isi
   mkdir -p data && chown 10002:10002 data && chmod 700 data
   ```

4. Image dibangun GitHub Actions (`.github/workflows/ci.yml`), bukan di laptop atau VPS. Unduh artefak
   `image.tar.gz`, cocokkan `sha256`, salin ke server, lalu `docker load -i image.tar.gz`.
5. Jalankan dan periksa:

   ```sh
   docker compose up -d --no-build
   curl -fsS http://127.0.0.1:8094/api/sehat
   ```

6. Pasang rute nginx (sebagai root): `python3 deploy/pasang-nginx.py`. Bila port 8094 terpakai,
   ganti di `compose.yaml` dan `deploy/pasang-nginx.py`.

### Cadangan dan pemulihan di server

Database dicadangkan ke bucket saat aplikasi mulai dan setiap hari, ke
`cadangan/db/YYYY-MM-DD.sqlite3.gz`, disimpan 30 hari. Kegagalan tercatat di log
(`docker compose logs`) dan dicoba lagi sejam kemudian. Foto sudah berada di bucket yang sama.

Memulihkan:

```sh
docker compose down
# unduh cadangan yang dipilih dari bucket (mis. lewat dashboard R2), lalu:
gunzip -c 2026-12-25.sqlite3.gz > data/reimburse.sqlite3
chown 10002:10002 data/reimburse.sqlite3
docker compose up -d --no-build
```

## Test

```sh
uv pip install --python .venv/bin/python -r requirements-dev.txt
nice -n 10 .venv/bin/python -m pytest
```

Test memakai AI palsu dan folder sementara; tidak menyentuh jaringan atau `data/`.
