// Ongkir tanpa nota: isi tunai atau periksa hasil unggahan, dan lihat yang sudah diganti.
import { api, kirim } from './api.js';
import { pilihTab } from './beranda.js';
import { bidang, el } from './dom.js';
import { formSimpan, penandaHalaman } from './formulir.js';
import { kepalaLepas, layarLepas, tombolHapus } from './lepas.js';
import { alasanBelumBisa, bidangUang, catatanFoto, pilihanCara } from './pengeluaran.js';

function formulirOngkir(item, konteks) {
  const tampil = penandaHalaman(konteks);
  const isian = bidangUang('ongkir', item);
  const catatan = bidang('Catatan (boleh kosong)',
    { id: 'catatan-ongkir', maxlength: 500, autocomplete: 'off', value: item?.catatan ?? '' });
  const baca = () => ({ ...isian.baca(), catatan: catatan.input.value.trim() });
  const kirimkan = async () => {
    const hasil = await (item
      ? kirim('PUT', `api/pengeluaran/${item.id}`, baca()) : kirim('POST', 'api/ongkir/tunai', baca()));
    pilihTab('belum');
    if (tampil()) konteks.buka(`#/ongkir/${hasil.id}`, 'Ongkir tersimpan.');
    else konteks.pesan('Ongkir tersimpan.');
  };
  const { simpul, tombol } = formSimpan(
    { label: 'Simpan ongkir', alasan: () => alasanBelumBisa(baca()), kirimkan, konteks },
    kepalaLepas(item, 'ongkir'), pilihanCara(item, () => konteks.buka('#/unggah/ongkir')),
    catatanFoto(item), isian.kotak, catatan.kotak);
  simpul.append(el('div', { class: 'deret-tombol' }, tombol, el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));
  const hapus = tombolHapus(item, 'ongkir', konteks);
  if (hapus) simpul.append(hapus);
  return simpul;
}

// `nomor` "baru" untuk ongkir tunai yang belum tercatat.
export async function halamanOngkir(nomor, konteks) {
  const item = nomor === 'baru' ? null : await api(`api/ongkir/${Number(nomor)}`);
  return layarLepas(item, {
    apa: 'ongkir', penerima: 'Jasa angkut', formulir: () => formulirOngkir(item, konteks),
  });
}
