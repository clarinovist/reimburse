// Jasa (mis. jasa pilah): isi tunai atau periksa hasil unggahan, dan lihat yang sudah diganti.
import { api, kirim, sesiKini } from './api.js';
import { pilihTab } from './beranda.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { rupiah, tanggalPendek } from './format.js';
import { formSimpan, penandaHalaman, tombolAksi } from './formulir.js';
import { alasanBelumBisa, bidangUang, catatanFoto, pilihanCara } from './pengeluaran.js';

const STATUS = {
  perlu_dicek: ['menunggu', () => 'Belum diperiksa, belum dihitung'],
  belum: ['menunggu', () => 'Belum diganti kakak'],
  sudah: ['diganti', (k) => `Sudah diganti ${tanggalPendek(k.tanggal_reimburse)}`],
};

// Bukti reimburse yang mengganti jasa ini; kosong bila belum diganti.
const buktiPengganti = (item) => item?.pembayaran_id;

const kepalaJasa = (item) => {
  const [kelas, teks] = item ? STATUS[item.status] : [];
  return el('div', {}, el('h1', {}, item?.nama || 'Jasa'), el('p', {}, 'Tidak perlu nota.'),
    item ? el('span', { class: `cip ${kelas}` }, teks(item)) : null);
};

function tombolHapus(item, konteks) {
  if (!item || !sesiKini().admin) return null;
  return tombolAksi('Hapus jasa', 'polos bahaya', async () => {
    if (!window.confirm('Hapus jasa ini beserta fotonya?')) return;
    await kirim('DELETE', `api/pengeluaran/${item.id}`);
    konteks.buka('#/', 'Jasa dihapus.');
  }, konteks);
}

// Nama yang pernah dipakai, ditawarkan lagi saat mengetik.
function bidangNama(item, semua) {
  const nama = bidang('Nama jasa', {
    id: 'nama-jasa', list: 'daftar-jasa', maxlength: 100, autocomplete: 'off',
    placeholder: 'Jasa pilah', value: item?.nama ?? '',
  });
  const pernah = [...new Set(semua.map((k) => k.nama).filter(Boolean))];
  nama.kotak.append(el('datalist', { id: 'daftar-jasa' }, pernah.map((n) => el('option', { value: n }))));
  return nama;
}

function isianJasa(item, semua) {
  const nama = bidangNama(item, semua);
  const uang = bidangUang('jasa', item);
  const catatan = bidang('Catatan (boleh kosong)',
    { id: 'catatan-jasa', maxlength: 500, autocomplete: 'off', value: item?.catatan ?? '' });
  const baca = () => ({ ...uang.baca(), nama: nama.input.value.trim(), catatan: catatan.input.value.trim() });
  return { baca, kotak: [nama.kotak, ...uang.kotak, catatan.kotak] };
}

const alasanJasa = (isi) => (isi.nama ? alasanBelumBisa(isi) : 'Isi nama jasa dulu');

async function simpanJasa(item, isi, konteks, tampil) {
  const hasil = await (item
    ? kirim('PUT', `api/pengeluaran/${item.id}`, isi) : kirim('POST', 'api/jasa/tunai', isi));
  pilihTab('belum');
  if (tampil()) konteks.buka(`#/jasa/${hasil.id}`, 'Jasa tersimpan.');
  else konteks.pesan('Jasa tersimpan.');
}

function formulirJasa(item, semua, konteks) {
  const tampil = penandaHalaman(konteks);
  const isian = isianJasa(item, semua);
  const { simpul, tombol } = formSimpan(
    {
      label: 'Simpan jasa', alasan: () => alasanJasa(isian.baca()), konteks,
      kirimkan: () => simpanJasa(item, isian.baca(), konteks, tampil),
    },
    kepalaJasa(item), pilihanCara(item, () => konteks.buka('#/unggah/jasa'), 'jasa'),
    catatanFoto(item, 'jasa'), isian.kotak);
  simpul.append(el('div', { class: 'deret-tombol' }, tombol, el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));
  const hapus = tombolHapus(item, konteks);
  if (hapus) simpul.append(hapus);
  return simpul;
}

const rincian = (nama, nilai) => (nilai
  ? el('div', { class: 'baris-jumlah' }, el('span', {}, nama), el('strong', {}, nilai)) : null);

// Sudah diganti: hanya dibaca, perubahan lewat pembatalan pasangannya.
const jasaTerkunci = (item) => el('section', { class: 'bagian' },
  kepalaJasa(item),
  rincian('Nominal', rupiah(item.nominal)), rincian('Tanggal bayar', tanggalPendek(item.tanggal)),
  rincian('Cara bayar', item.cara === 'tunai' ? 'Tunai' : 'Transfer'),
  rincian('Dibayar ke', item.penerima), rincian('Catatan', item.catatan),
  el('p', { class: 'keterangan' }, sesiKini().admin
    ? 'Batalkan pasangannya bila jasa ini perlu diubah.'
    : 'Bila jasa ini perlu diubah, minta admin membatalkan pasangannya.'),
  el('div', { class: 'deret-tombol' },
    el('a', { class: 'tombol utama', href: `#/bayar/${buktiPengganti(item)}` }, 'Buka bukti reimburse'),
    el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));

function fotoJasa(item) {
  const sumber = `api/foto/pengeluaran/${item.id}`;
  return el('section', { class: 'panel panel-bukti' },
    el('a', { href: sumber, target: '_blank', rel: 'noopener' },
      el('img', { class: 'foto-bukti', src: sumber, alt: 'Foto bukti transfer jasa' })));
}

// `nomor` "baru" untuk jasa tunai yang belum tercatat.
export async function halamanJasa(nomor, konteks) {
  const [item, semua] = await Promise.all(
    [nomor === 'baru' ? null : api(`api/jasa/${Number(nomor)}`), api('api/jasa')]);
  const isi = buktiPengganti(item) ? jasaTerkunci(item) : formulirJasa(item, semua, konteks);
  return el('div', {}, kepalaHalaman('Jasa').simpul,
    el('main', { class: item?.ada_foto ? 'dua-kolom' : 'sempit' },
      item?.ada_foto ? fotoJasa(item) : null, el('section', { class: 'isian' }, isi)));
}
