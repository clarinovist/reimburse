// Halaman utama: angka belum direimburse, tab, dan daftar pembelian.
import { api } from './api.js';
import { el } from './dom.js';
import { ajakanPasang } from './pasang.js';
import {
  kalimatSelisih, kapanDiganti, kurangKeToko, namaBarang, namaToko, nomorPembelian, ongkirNota, ribuan, rupiah,
  tanggalPendek,
} from './format.js';

const TAB = [['belum', 'Belum'], ['perlu_dicek', 'Perlu dicek'], ['sudah', 'Sudah'], ['bayar', 'Reimburse']];
const KOLOM = ['Pembelian', 'Tanggal nota', 'Tanggal reimburse', 'Total nota', 'Belum diganti'];
let tab = null;

export function pilihTab(baru) {
  tab = baru;
}

const tombolTambah = () => [
  el('a', { class: 'tombol utama', href: '#/unggah/nota' }, 'Unggah nota'),
  el('a', { class: 'tombol', href: '#/unggah/reimburse' }, 'Catat reimburse'),
];

const judulHalaman = () => el('div', { class: 'judul-baris' },
  el('h1', {}, 'Daftar nota', el('span', { class: 'titik', 'aria-hidden': 'true' }, '.')),
  el('div', { class: 'judul-aksi hanya-pc' }, tombolTambah()));

function ringkasanAtas(ringkasan, nota) {
  const menunggu = nota.flatMap((n) => n.pengeluaran).filter((k) => k.layak).length;
  const keterangan = menunggu
    ? `${menunggu} pembayaran, sudah termasuk ongkir` : 'Tidak ada yang menunggu diganti';
  return el('section', { class: 'kartu-angka' },
    el('h2', {}, 'Belum direimburse'),
    el('div', { class: 'angka-besar' }, rupiah(ringkasan.total_belum)),
    el('p', {}, keterangan));
}

// Baris ringkas di bawah nama toko, hanya untuk HP.
function infoRingkas(nota) {
  const bagian = [`Nota ${tanggalPendek(nota.tanggal, 'tanpa tanggal')}`];
  if (nota.sudah_diganti > 0) {
    bagian.push(`reimburse ${nota.status === 'sudah' ? kapanDiganti(nota) : 'sebagian'}`);
  } else if (ongkirNota(nota)?.diperiksa) bagian.push('termasuk ongkir');
  return bagian.join(', ');
}

// "Dibayar X, kurang Y" untuk nota yang belum lunas dibayar ke toko.
function kurangBayar(nota) {
  const kurang = kurangKeToko(nota);
  return kurang ? el('span', { class: 'kurang' }, `Dibayar ${ribuan(nota.dibayar)}, kurang ${ribuan(kurang)}`) : null;
}

function selNama(tujuan, judul, ...keterangan) {
  return el('th', { scope: 'row' }, el('a', { class: 'baris-tautan', href: tujuan },
    el('span', { class: 'toko' }, judul), keterangan));
}

function barisNota(nota) {
  const barang = namaBarang(nota);
  const belumDiperiksa = nota.diperiksa && nota.status === 'perlu_dicek';
  return el('tr', {},
    selNama(`#/nota/${nota.id}`, namaToko(nota.toko),
      el('span', { class: 'barang' }, `${nomorPembelian(nota)}${barang ? `: ${barang}` : ''}`),
      el('span', { class: 'barang hanya-hp' }, infoRingkas(nota)),
      kurangBayar(nota),
      belumDiperiksa ? el('span', { class: 'tanda' }, 'Ada bukti yang belum diperiksa') : null),
    el('td', { class: 'lain' }, tanggalPendek(nota.tanggal, 'Belum diisi')),
    el('td', { class: 'lain' }, kapanDiganti(nota)),
    el('td', { class: 'lain kanan' }, nota.total === null ? '-' : ribuan(nota.total)),
    el('td', { class: 'angka' }, rupiah(nota.belum_diganti)));
}

function barisBayar(bayar) {
  const status = bayar.jumlah_pengeluaran
    ? `${bayar.jumlah_pengeluaran} pembayaran. ${kalimatSelisih(bayar.selisih)}`
    : 'Belum dicocokkan';
  return el('tr', {},
    selNama(`#/bayar/${bayar.id}`, bayar.catatan || 'Bukti reimburse',
      el('span', { class: 'barang' }, status),
      el('span', { class: 'barang hanya-hp' }, tanggalPendek(bayar.tanggal))),
    el('td', { class: 'lain' }, tanggalPendek(bayar.tanggal)),
    el('td', { class: 'angka' }, rupiah(bayar.nominal)));
}

function tabel(judulKolom, baris) {
  if (!baris.length) return el('p', { class: 'kosong-daftar' }, 'Belum ada apa-apa di sini.');
  return el('table', { class: 'daftar' },
    el('thead', {}, el('tr', {}, judulKolom.map((j) => el('th', { scope: 'col' }, j)))),
    el('tbody', {}, baris));
}

const isiDaftar = ({ nota, bayar }) => (tab === 'bayar'
  ? tabel(['Reimburse', 'Tanggal', 'Nominal'], bayar.map(barisBayar))
  : tabel(KOLOM, nota.filter((n) => n.status === tab).map(barisNota)));

function deretTab(data, ganti) {
  const jumlah = (id) => (id === 'bayar' ? data.bayar.length : data.nota.filter((n) => n.status === id).length);
  return TAB.map(([id, nama]) => el('button', {
    type: 'button', class: 'section-button', 'aria-pressed': String(tab === id), onclick: () => ganti(id),
  }, `${nama} (${jumlah(id)})`));
}

function isiUtama(data) {
  const wadah = el('div', {});
  const segarkan = () => wadah.replaceChildren(
    el('div', { class: 'workspace-sections', role: 'group', 'aria-label': 'Saring daftar' }, deretTab(data, ganti)),
    el('div', { class: 'panel' }, isiDaftar(data)));
  const ganti = (baru) => {
    tab = baru;
    segarkan();
  };
  segarkan();
  return wadah;
}

export async function halamanBeranda() {
  const [ringkasan, nota, bayar] = await Promise.all(
    [api('api/ringkasan'), api('api/nota'), api('api/pembayaran')]);
  if (!tab) tab = !ringkasan.jumlah_belum && ringkasan.jumlah_perlu_dicek ? 'perlu_dicek' : 'belum';
  return el('div', {},
    el('main', { class: 'beranda' },
      ajakanPasang(), judulHalaman(), ringkasanAtas(ringkasan, nota), isiUtama({ nota, bayar })),
    el('nav', { class: 'nav-bawah hanya-hp', 'aria-label': 'Tambah' }, tombolTambah()));
}
