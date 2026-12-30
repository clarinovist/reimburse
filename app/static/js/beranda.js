// Halaman utama: angka belum direimburse, tab, dan daftar pembelian.
import { api } from './api.js';
import { el } from './dom.js';
import { ajakanPasang } from './pasang.js';
import { lembarKakakBayar, lembarKamuBayar } from './catat.js';
import { daftarSaldo, kartuPegang } from './saldo.js';
import {
  halamanLepas, judulLepas, kalimatTerpakai, kapanDiganti, kurangKeToko, namaBarang, namaToko, nomorPembelian,
  ongkirNota, ribuan, rupiah, sebagianDiganti, sudahDibayar, tanggalPendek,
} from './format.js';

const TAB = [['belum', 'Belum'], ['perlu_dicek', 'Perlu dicek'], ['sudah', 'Sudah'], ['bayar', 'Reimburse']];
const KOLOM = ['Pembelian', 'Tanggal nota', 'Tanggal reimburse', 'Total nota', 'Belum diganti'];
let tab = null;

export function pilihTab(baru) {
  tab = baru;
}

const tombolTambah = (lembar) => [
  el('a', { class: 'tombol utama', href: '#/unggah/nota' }, 'Unggah nota'),
  ...lembar.map((l) => l.tombol()),
];

const judulHalaman = (lembar) => el('div', { class: 'judul-baris' },
  el('h1', {}, 'Daftar nota', el('span', { class: 'titik', 'aria-hidden': 'true' }, '.')),
  el('div', { class: 'judul-aksi hanya-pc' }, tombolTambah(lembar)));

function keteranganAngka(menunggu, talangan) {
  const bagian = [
    menunggu ? `${menunggu} pembayaran, sudah termasuk ongkir dan jasa` : null,
    talangan > 0 ? `Termasuk talangan deposit ${rupiah(talangan)}` : null,
  ].filter(Boolean);
  return bagian.join('. ') || 'Tidak ada yang menunggu diganti';
}

function ringkasanAtas(ringkasan, { nota, ongkir }) {
  const menunggu = [...nota.flatMap((n) => n.pengeluaran), ...ongkir].filter((k) => k.layak).length;
  return el('section', { class: 'kartu-angka' },
    el('h2', {}, 'Belum direimburse'),
    el('div', { class: 'angka-besar' }, rupiah(ringkasan.total_belum)),
    el('p', {}, keteranganAngka(menunggu, ringkasan.talangan_deposit)));
}

// Kartu angka dan uang yang dipegang: berjajar di PC, bertumpuk di HP.
const kartuAtas = (ringkasan, data, pemasok) => el('div', { class: 'kartu-atas' },
  ringkasanAtas(ringkasan, data),
  pemasok.filter((p) => p.pegang > 0).map((p) => kartuPegang(p, `Untuk deposit ke ${p.nama}.`)));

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
  return kurang
    ? el('span', { class: 'kurang' }, `Dibayar ${ribuan(sudahDibayar(nota))}, kurang ${ribuan(kurang)}`) : null;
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
      nota.potong_deposit > 0 && nota.lunas ? el('span', { class: 'lewat-deposit' }, 'Dibayar dari deposit') : null,
      belumDiperiksa ? el('span', { class: 'tanda' }, 'Ada bukti yang belum diperiksa') : null),
    el('td', { class: 'lain' }, tanggalPendek(nota.tanggal, 'Belum diisi')),
    el('td', { class: 'lain' }, kapanDiganti(nota)),
    el('td', { class: 'lain kanan' }, nota.total === null ? '-' : ribuan(nota.total)),
    el('td', { class: 'angka' }, rupiah(nota.belum_diganti)));
}

function kapanLepas(k) {
  if (k.status === 'sudah') return tanggalPendek(k.tanggal_reimburse);
  return sebagianDiganti(k) ? 'Sebagian' : 'Belum';
}

// Ongkir tanpa nota dan jasa di tabel yang sama dengan pembelian.
function barisLepas(k) {
  const tanggalHp = [tanggalPendek(k.tanggal), sebagianDiganti(k) ? 'reimburse sebagian' : null];
  const rinci = [k.penerima, k.catatan].filter(Boolean).join(', ');
  return el('tr', {},
    selNama(halamanLepas(k), judulLepas(k),
      el('span', { class: 'barang' }, `${rinci ? `${rinci}, ` : ''}tanpa nota`),
      el('span', { class: 'barang hanya-hp' }, tanggalHp.filter(Boolean).join(', ')),
      k.status === 'perlu_dicek' ? el('span', { class: 'tanda' }, 'Belum diperiksa') : null),
    el('td', { class: 'lain' }, tanggalPendek(k.tanggal, 'Belum diisi')),
    el('td', { class: 'lain' }, kapanLepas(k)),
    el('td', { class: 'lain kanan' }, k.nominal === null ? '-' : ribuan(k.nominal)),
    el('td', { class: 'angka' }, rupiah(k.belum_diganti)));
}

// Pembelian, ongkir, dan jasa satu urutan tanggal; yang belum bertanggal di atas.
const gabungDaftar = ({ nota, ongkir }) => [
  ...nota.map((n) => ({ status: n.status, tanggal: n.tanggal, baris: () => barisNota(n) })),
  ...ongkir.map((k) => ({ status: k.status, tanggal: k.tanggal, baris: () => barisLepas(k) })),
].sort((a, b) => (a.tanggal ?? '').localeCompare(b.tanggal ?? ''));

function barisBayar(bayar) {
  const status = bayar.jumlah_pengeluaran
    ? `${bayar.jumlah_pengeluaran} pembayaran. ${kalimatTerpakai(bayar.selisih)}`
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

const isiDaftar = ({ butir, bayar }) => (tab === 'bayar'
  ? tabel(['Reimburse', 'Tanggal', 'Nominal'], bayar.map(barisBayar))
  : tabel(KOLOM, butir.filter((b) => b.status === tab).map((b) => b.baris())));

function deretTab(data, ganti) {
  const jumlah = (id) => (id === 'bayar' ? data.bayar.length : data.butir.filter((b) => b.status === id).length);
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

// Tab pertama: yang perlu dicek hanya bila tidak ada lagi yang belum diganti.
function tabAwal(butir) {
  const ada = (status) => butir.some((b) => b.status === status);
  return !ada('belum') && ada('perlu_dicek') ? 'perlu_dicek' : 'belum';
}

export async function halamanBeranda() {
  const [ringkasan, nota, bayar, angkut, jasa, pemasok] = await Promise.all(
    ['api/ringkasan', 'api/nota', 'api/pembayaran', 'api/ongkir', 'api/jasa', 'api/pemasok']
      .map((jalur) => api(jalur)));
  // Semua yang tanpa nota diperlakukan sama di daftar.
  const ongkir = [...angkut, ...jasa];
  const butir = gabungDaftar({ nota, ongkir });
  if (!tab) tab = tabAwal(butir);
  const lembar = [lembarKamuBayar(pemasok), lembarKakakBayar(pemasok)];
  return el('div', {},
    el('main', { class: 'beranda' },
      ajakanPasang(), judulHalaman(lembar), kartuAtas(ringkasan, { nota, ongkir }, pemasok),
      pemasok.length ? daftarSaldo(pemasok) : null, isiUtama({ butir, bayar })),
    el('nav', { class: 'nav-bawah hanya-hp', 'aria-label': 'Tambah' }, tombolTambah(lembar)),
    lembar.map((l) => l.dialog));
}
