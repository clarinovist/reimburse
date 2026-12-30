// Jasa (mis. jasa pilah): isi tunai atau periksa hasil unggahan, dan lihat yang sudah diganti.
import { api, kirim } from './api.js';
import { pilihTab } from './beranda.js';
import { bidang, el } from './dom.js';
import { formSimpan, penandaHalaman } from './formulir.js';
import { kepalaLepas, layarLepas, tombolHapus } from './lepas.js';
import { alasanBelumBisa, bidangUang, catatanFoto, pilihanCara } from './pengeluaran.js';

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
    kepalaLepas(item, 'jasa'), pilihanCara(item, () => konteks.buka('#/unggah/jasa'), 'jasa'),
    catatanFoto(item, 'jasa'), isian.kotak);
  simpul.append(el('div', { class: 'deret-tombol' }, tombol, el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));
  const hapus = tombolHapus(item, 'jasa', konteks);
  if (hapus) simpul.append(hapus);
  return simpul;
}

// `nomor` "baru" untuk jasa tunai yang belum tercatat.
export async function halamanJasa(nomor, konteks) {
  const [item, semua] = await Promise.all(
    [nomor === 'baru' ? null : api(`api/jasa/${Number(nomor)}`), api('api/jasa')]);
  return layarLepas(item, {
    apa: 'jasa', penerima: 'Dibayar ke', formulir: () => formulirJasa(item, semua, konteks),
  });
}
