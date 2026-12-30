// Mode "Pembelian N": nota barang, surat jalan, bukti bayar, ongkir, dan jumlahnya.
import { el } from './dom.js';
import { sesiKini } from './api.js';
import {
  adaPenggantian, belumTertutup, buktiBayar, folderPembelian, kalimatDiganti, kalimatPeringatan, kurangKeToko,
  lewatDeposit, namaToko, nomorPembelian, ongkirNota, ribuan, rupiah, tampilBanyak, tanggalPendek,
} from './format.js';
import { aturLunas, hapusPengeluaran, hapusSuratJalan } from './pengeluaran.js';
import { bagianDeposit } from './potong.js';

const tombol = (teks, aksi, kelas = 'garis', label = null) => el('button',
  { type: 'button', class: `tombol ${kelas}`, onclick: aksi, 'aria-label': label }, teks);

function bagian(judul, ...isi) {
  return el('section', { class: 'bagian', 'aria-label': judul }, el('h2', {}, judul), ...isi);
}

function barisBarang(b) {
  const banyak = `${tampilBanyak(b.banyak)}${b.satuan ? ` ${b.satuan}` : ''}`;
  const hitung = b.banyak && b.harga !== null ? `, ${banyak} × ${ribuan(b.harga)}` : '';
  return el('li', {}, el('span', {}, `${b.nama}${hitung}`),
    el('span', {}, b.subtotal === null ? '-' : ribuan(b.subtotal)));
}

function bagianNota(nota, aksi) {
  // Kelebihan transfer sudah disebut di bagian bukti bayar.
  const temuan = nota.peringatan.filter((t) => t.jenis !== 'lebih');
  const terkunci = nota.pengeluaran.some(adaPenggantian);
  return bagian('Nota barang',
    el('div', { class: 'baris-jumlah' }, el('span', {}, 'Total nota'), el('strong', {}, rupiah(nota.total))),
    el('ul', { class: 'barang-baca' }, nota.rincian.map(barisBarang)),
    temuan.length ? el('ul', { class: 'peringatan' }, temuan.map((t) => el('li', {}, kalimatPeringatan(t)))) : null,
    terkunci ? null : tombol('Ubah isian nota', aksi.periksa));
}

function bagianSuratJalan(nota, pakai) {
  if (!nota.surat_jalan) {
    return bagian('Surat jalan', el('p', {}, 'Belum ada, boleh dilewati'),
      tombol('Unggah surat jalan', () => pakai.unggah('surat_jalan')));
  }
  return bagian('Surat jalan', el('p', {}, 'Foto tersimpan. Lihat lewat tombol di atas foto.'),
    sesiKini().admin ? tombol('Hapus', pakai.hapusSuratJalan, 'polos bahaya', 'Hapus surat jalan') : null);
}

function statusKeluar(k) {
  if (adaPenggantian(k)) return [belumTertutup(k) ? 'menunggu' : 'diganti', kalimatDiganti(k)];
  if (!k.diperiksa) return ['menunggu', 'Belum diperiksa, belum dihitung'];
  return ['menunggu', 'Belum diganti kakak'];
}

function barisKeluar(k, nama, pakai) {
  const [kelas, status] = statusKeluar(k);
  const keterangan = [tanggalPendek(k.tanggal), k.penerima, k.cara === 'tunai' ? 'tunai' : null]
    .filter(Boolean).join(', ');
  const ubah = k.diperiksa ? 'Ubah' : 'Periksa';
  return el('div', { class: 'baris-keluar' },
    el('div', { class: 'baris-jumlah' }, el('strong', {}, nama),
      el('strong', {}, k.nominal === null ? 'Belum diisi' : rupiah(k.nominal))),
    el('div', { class: 'keterangan-keluar' }, keterangan),
    el('div', { class: 'aksi-keluar' }, el('span', { class: `cip ${kelas}` }, status),
      adaPenggantian(k) ? null : [
        tombol(ubah, () => pakai.ubah(k), 'polos', `${ubah} ${nama}`),
        sesiKini().admin ? tombol('Hapus', () => pakai.hapus(k), 'polos bahaya', `Hapus ${nama}`) : null,
      ]));
}

// [kalimat, teks tombol, aksi] untuk selisih antara total nota dan yang ditransfer.
function selisihBayar(nota, bukti, pakai) {
  if ((!bukti.length && !nota.potong_deposit) || bukti.some((k) => !k.diperiksa)) return null;
  if (nota.anggap_lunas && nota.sisa > 0) {
    return [`Dianggap lunas, beda ${rupiah(nota.sisa)}`, 'Batalkan', () => pakai.lunas(false)];
  }
  if (nota.sisa > 0) return [`Kurang bayar ke toko ${rupiah(nota.sisa)}`, 'Anggap lunas', () => pakai.lunas(true)];
  if (nota.sisa < 0) return [`Transfer lebih dari total nota, beda ${rupiah(-nota.sisa)}`];
  return null;
}

function ketTanpaBukti(otomatis) {
  if (!otomatis) return 'Belum ada, boleh dilewati';
  if (adaPenggantian(otomatis)) return `Tanpa bukti bayar. ${kalimatDiganti(otomatis)}`;
  return 'Dianggap lunas, tanpa bukti. Kalau dicicil, unggah tiap bukti bayarnya.';
}

function tombolBukti(nota, pakai) {
  const tambah = () => pakai.unggah('bayar');
  if (buktiBayar(nota).length) return nota.lunas ? null : tombol('Tambah bukti bayar', tambah);
  const otomatis = nota.pengeluaran.find((k) => k.otomatis);
  const tertutup = (otomatis && adaPenggantian(otomatis)) || (nota.potong_deposit > 0 && nota.lunas);
  return tertutup ? null : tombol('Unggah bukti bayar', tambah);
}

function bagianBayar(nota, pakai, deposit) {
  const bukti = buktiBayar(nota);
  const otomatis = nota.pengeluaran.find((k) => k.otomatis);
  const selisih = selisihBayar(nota, bukti, pakai);
  return bagian('Bukti bayar ke toko',
    bukti.length || nota.potong_deposit ? null : el('p', {}, ketTanpaBukti(otomatis)),
    bukti.map((k) => barisKeluar(k, `Bayar ke-${k.urutan}`, pakai)),
    deposit,
    selisih ? el('div', { class: 'tawar kurang-bayar' }, el('strong', {}, selisih[0]),
      selisih[1] ? tombol(selisih[1], selisih[2], 'polos') : null) : null,
    tombolBukti(nota, pakai));
}

function bagianOngkir(nota, pakai) {
  const item = ongkirNota(nota);
  if (!item) {
    return bagian('Ongkir', el('p', {}, 'Belum ada, isi kalau pakai jasa angkut'),
      tombol('Tambah ongkir', () => pakai.unggah('ongkir')));
  }
  return bagian('Ongkir', barisKeluar(item, item.penerima ? 'Jasa angkut' : 'Ongkir', pakai));
}

// Nota yang lunas lewat deposit tidak ditagih, jadi tidak disebut "sudah diganti".
const kotakDeposit = (nota) => el('section', { class: 'tagihan sudah', 'aria-label': 'Total' },
  el('strong', {}, 'Dibayar dari deposit'),
  el('div', { class: 'total-besar' }, rupiah(nota.potong_deposit)),
  el('p', {}, 'Nota ini lewat deposit, jadi tidak ditagih ke kakak.'));

function kotakJumlah(nota) {
  if (lewatDeposit(nota)) return kotakDeposit(nota);
  const sudah = nota.status === 'sudah';
  const kurang = kurangKeToko(nota);
  const rinci = (teks, angka) => el('div', { class: 'baris-jumlah' }, el('span', {}, teks), el('strong', {}, rupiah(angka)));
  return el('section', { class: `tagihan ${sudah ? 'sudah' : ''}`, 'aria-label': 'Total' },
    el('strong', {}, sudah ? 'Sudah diganti kakak' : 'Belum diganti kakak'),
    el('div', { class: 'total-besar' }, rupiah(sudah ? nota.sudah_diganti : nota.belum_diganti)),
    !sudah && (nota.sudah_diganti > 0 || kurang > 0) ? el('div', { class: 'ringkas' },
      nota.potong_deposit > 0 ? rinci('Dibayar dari deposit', nota.potong_deposit) : null,
      nota.sudah_diganti > 0 || !nota.potong_deposit ? rinci('Sudah diganti kakak', nota.sudah_diganti) : null,
      rinci('Kurang bayar ke toko', kurang)) : null,
    nota.pengeluaran.some((k) => !k.diperiksa)
      ? el('p', {}, 'Ada bukti yang belum diperiksa, belum ikut dihitung.') : null);
}

const buktiReimburse = (daftar) => (daftar.length ? bagian('Bukti reimburse',
  daftar.map((b) => el('div', { class: 'baris-keluar' },
    el('div', { class: 'baris-jumlah' }, el('span', {}, tanggalPendek(b.tanggal)), el('strong', {}, rupiah(b.nominal))),
    el('a', { class: 'tombol garis', href: `#/bayar/${b.id}` }, 'Buka bukti reimburse'))),
  el('p', { class: 'keterangan' }, sesiKini().admin
    ? 'Batalkan pasangannya bila yang sudah diganti perlu diubah.'
    : 'Bila yang sudah diganti perlu diubah, minta admin membatalkan pasangannya.')) : null);

function tombolLanjut(nota, semua) {
  const berikut = semua.find((n) => !n.diperiksa && n.id !== nota.id);
  return berikut
    ? el('a', { class: 'tombol utama lebar', href: `#/nota/${berikut.id}` }, 'Periksa nota berikutnya')
    : el('a', { class: 'tombol utama lebar', href: '#/' }, 'Selesai, ke daftar');
}

function statusNota(nota) {
  if (lewatDeposit(nota)) return 'Dibayar dari deposit';
  if (nota.status === 'sudah') return `Sudah direimburse ${tanggalPendek(nota.tanggal_reimburse)}`;
  if (nota.status === 'perlu_dicek') return 'Perlu dicek';
  return nota.sudah_diganti > 0 ? 'Baru sebagian yang diganti' : 'Belum direimburse';
}

// "Diunggah oleh X, tanggal". Data sebelum ada pencatatan tidak punya keterangan ini.
function riwayat({ diunggah, diubah }) {
  const baris = [['Diunggah', diunggah], ['Terakhir diubah', diubah]].filter(([, catatan]) => catatan);
  return baris.map(([apa, { akun, waktu }]) => el('p', { class: 'riwayat' },
    `${apa} oleh ${akun}, ${tanggalPendek(waktu.slice(0, 10))}`));
}

export function rinciPembelian({ nota, semua, bayar, pemasok }, aksi, konteks) {
  const gambarUlang = (baru) => {
    aksi.perbarui(baru);
    aksi.rinci();
  };
  const pakai = {
    unggah: (jenis) => aksi.unggah(jenis, 'rinci'),
    ubah: (k) => aksi.keluar(k.jenis, k.id, 'rinci'),
    hapus: (k) => hapusPengeluaran(nota, k, gambarUlang, konteks),
    hapusSuratJalan: () => hapusSuratJalan(nota, gambarUlang, konteks),
    lunas: (nilai) => aturLunas(nota, nilai, gambarUlang, konteks),
  };
  return el('div', { class: 'rinci' },
    el('div', {}, el('h1', {}, nomorPembelian(nota)),
      el('p', {}, `${namaToko(nota.toko)}, nota ${tanggalPendek(nota.tanggal)}. ${statusNota(nota)}.`),
      riwayat(nota.jejak)),
    bagianNota(nota, aksi), bagianSuratJalan(nota, pakai),
    bagianBayar(nota, pakai, bagianDeposit(nota, pemasok, aksi.potong, konteks)), bagianOngkir(nota, pakai),
    kotakJumlah(nota), buktiReimburse(bayar),
    el('p', { class: 'folder' }, `Folder foto: ${folderPembelian(nota)}`),
    tombolLanjut(nota, semua));
}
