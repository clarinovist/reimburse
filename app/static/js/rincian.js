// Editor rincian per baris barang. Keadaan diganti, tidak diubah di tempat.
import { el } from './dom.js';
import { ribuan, tampilBanyak, uraiBanyak, uraiRupiah } from './format.js';
import { periksaHitungan } from './hitung.js';

const MAKS_BARIS = 100;
const KOLOM = [
  ['nama', 'Nama', { maxlength: 200 }],
  ['satuan', 'Satuan', { maxlength: 20 }],
  ['banyak', 'Banyak', { inputmode: 'decimal' }],
  ['harga', 'Harga', { inputmode: 'numeric' }],
  ['subtotal', 'Subtotal', { inputmode: 'numeric' }],
];
let nomorKunci = 0;

const teksRupiah = (angka) => (angka === null ? '' : ribuan(angka));

function keTeks(baris) {
  nomorKunci += 1;
  return {
    kunci: nomorKunci,
    nama: baris?.nama ?? '',
    banyak: tampilBanyak(baris?.banyak),
    satuan: baris?.satuan ?? '',
    harga: teksRupiah(baris?.harga ?? null),
    subtotal: teksRupiah(baris?.subtotal ?? null),
  };
}

const keNilai = (b) => ({
  nama: b.nama.trim(),
  banyak: uraiBanyak(b.banyak) || null,
  satuan: b.satuan.trim() || null,
  harga: uraiRupiah(b.harga),
  subtotal: uraiRupiah(b.subtotal),
});

function pesanBeda(baris) {
  const [temuan] = periksaHitungan([keNilai(baris)], null);
  return temuan ? `Hitungannya ${ribuan(temuan.hasil)}, beda ${ribuan(temuan.beda)}` : '';
}

function selIsian(baris, [kolom, label, atribut], ubah) {
  const id = `baris-${baris.kunci}-${kolom}`;
  const input = el('input', { ...atribut, id, value: baris[kolom], autocomplete: 'off' });
  input.addEventListener('input', () => ubah(baris.kunci, kolom, input.value));
  return el('div', { class: `sel-${kolom}` }, el('label', { for: id }, label), input);
}

function barisIsian(baris, urutan, ubah, hapus) {
  const [nama, satuan, ...angka] = KOLOM;
  const beda = el('p', { class: 'peringatan beda', 'aria-live': 'polite' }, pesanBeda(baris));
  beda.hidden = !beda.textContent;
  const ubahBaris = (kunci, kolom, nilai) => {
    beda.textContent = pesanBeda(ubah(kunci, kolom, nilai));
    beda.hidden = !beda.textContent;
  };
  return el('li', {},
    el('div', { class: 'baris-atas' }, selIsian(baris, nama, ubahBaris), selIsian(baris, satuan, ubahBaris),
      el('button', {
        type: 'button', class: 'tombol polos hapus-baris', 'aria-label': `Hapus barang ${urutan}`,
        onclick: () => hapus(baris.kunci),
      }, el('span', { 'aria-hidden': 'true' }, '×'))),
    el('div', { class: 'baris-angka' }, angka.map((kolom) => selIsian(baris, kolom, ubahBaris))),
    beda);
}

function bacaBaris(semua) {
  const terisi = semua.filter((b) => KOLOM.some(([kolom]) => b[kolom].trim()));
  const tanpaNama = terisi.findIndex((b) => !b.nama.trim());
  const salahBanyak = terisi.findIndex((b) => uraiBanyak(b.banyak) === null);
  let galat = null;
  if (tanpaNama >= 0) galat = `Isi nama barang baris ${tanpaNama + 1}`;
  else if (salahBanyak >= 0) galat = `Perbaiki banyak di baris ${salahBanyak + 1}`;
  return { rincian: terisi.map(keNilai), galat };
}

export function editorRincian(awal, saatBerubah) {
  let daftar = awal.map(keTeks);
  const badan = el('ol', { class: 'daftar-barang' });
  const kosong = el('p', { class: 'kosong' }, 'Belum ada rincian barang.');
  const ubah = (kunci, kolom, nilai) => {
    daftar = daftar.map((b) => (b.kunci === kunci ? { ...b, [kolom]: nilai } : b));
    return daftar.find((b) => b.kunci === kunci);
  };
  const gambar = () => {
    badan.replaceChildren(...daftar.map((b, i) => barisIsian(b, i + 1, ubah, hapus)));
    kosong.hidden = daftar.length > 0;
    tombolTambah.disabled = daftar.length >= MAKS_BARIS;
  };
  const hapus = (kunci) => {
    daftar = daftar.filter((b) => b.kunci !== kunci);
    gambar();
    saatBerubah();
  };
  const tambah = () => {
    daftar = [...daftar, keTeks(null)];
    gambar();
    badan.querySelector('li:last-child input').focus();
    saatBerubah();
  };
  const tombolTambah = el('button', { type: 'button', class: 'tombol garis', onclick: tambah }, 'Tambah barang');
  gambar();
  const simpul = el('fieldset', { class: 'kotak-rincian' },
    el('legend', {}, 'Barang'), badan, kosong, tombolTambah);
  return { simpul, baca: () => bacaBaris(daftar) };
}
