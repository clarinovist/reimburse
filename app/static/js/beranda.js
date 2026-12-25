// Halaman utama: angka belum direimburse, tab, dan daftar pembelian.
import { api, keluar, sesiKini } from './api.js';
import { el } from './dom.js';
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

const tombolTambah = (kelasUtama, kelasKedua) => [
  el('a', { class: `tombol ${kelasUtama}`, href: '#/unggah/nota' }, 'Unggah nota'),
  el('a', { class: `tombol ${kelasKedua}`, href: '#/unggah/reimburse' }, 'Catat reimburse'),
];

const tombolKeluar = (konteks) => el('button', {
  type: 'button',
  class: 'ke-shelly',
  async onclick(e) {
    const tombol = e.currentTarget;
    tombol.disabled = true;
    try {
      await keluar();
    } catch (galat) {
      konteks.galat(galat);
      tombol.disabled = false;
    }
  },
}, 'Keluar');

// Hanya di server aplikasi ini berada di bawah halaman Shelly. Akun khusus Reimburse
// langsung dikembalikan ke sini oleh Shelly, jadi yang diberikan tombol keluar.
function keShelly(konteks) {
  const { mode, khusus } = sesiKini();
  if (mode !== 'server') return null;
  if (khusus) return tombolKeluar(konteks);
  return el('a', { class: 'ke-shelly', href: '../' }, el('span', { 'aria-hidden': 'true' }, '‹'), 'Kembali ke Shelly');
}

const kepala = (konteks) => el('header', { class: 'kepala hanya-pc' },
  el('strong', { class: 'merek' }, 'Reimburse'), keShelly(konteks), tombolTambah('terang', 'garis-terang'));

function ringkasanAtas(ringkasan, nota, konteks) {
  const menunggu = nota.flatMap((n) => n.pengeluaran).filter((k) => k.layak).length;
  const keterangan = menunggu
    ? `${menunggu} pembayaran, sudah termasuk ongkir` : 'Tidak ada yang menunggu diganti';
  return el('section', { class: 'ringkasan' },
    el('div', { class: 'baris-merek hanya-hp' },
      el('strong', { class: 'merek' }, 'Reimburse'), keShelly(konteks)),
    el('h1', {}, 'Belum direimburse'),
    el('div', { class: 'angka-besar' }, rupiah(ringkasan.total_belum)),
    el('div', {}, keterangan));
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
  if (!baris.length) return el('p', { class: 'kosong' }, 'Belum ada apa-apa di sini.');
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
    type: 'button', class: 'tab', 'aria-pressed': String(tab === id), onclick: () => ganti(id),
  }, `${nama} (${jumlah(id)})`));
}

function isiUtama(data) {
  const wadah = el('main', { class: 'utama-beranda' });
  const segarkan = () => wadah.replaceChildren(
    el('div', { class: 'deret-tab' }, deretTab(data, ganti)), isiDaftar(data));
  const ganti = (baru) => {
    tab = baru;
    segarkan();
  };
  segarkan();
  return wadah;
}

export async function halamanBeranda(konteks) {
  const [ringkasan, nota, bayar] = await Promise.all(
    [api('api/ringkasan'), api('api/nota'), api('api/pembayaran')]);
  if (!tab) tab = !ringkasan.jumlah_belum && ringkasan.jumlah_perlu_dicek ? 'perlu_dicek' : 'belum';
  return el('div', { class: 'beranda' },
    kepala(konteks), ringkasanAtas(ringkasan, nota, konteks), isiUtama({ nota, bayar }),
    el('nav', { class: 'nav-bawah hanya-hp', 'aria-label': 'Tambah' }, tombolTambah('utama', 'garis')));
}
