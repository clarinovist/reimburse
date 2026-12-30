// Ongkir tanpa nota: isi tunai atau periksa hasil unggahan, dan lihat yang sudah diganti.
import { api, kirim, sesiKini } from './api.js';
import { pilihTab } from './beranda.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { adaPenggantian, belumTertutup, kalimatDiganti, rupiah, tanggalPendek } from './format.js';
import { formSimpan, penandaHalaman, tombolAksi } from './formulir.js';
import { alasanBelumBisa, bidangUang, catatanFoto, pilihanCara } from './pengeluaran.js';

function cipOngkir(item) {
  let [kelas, teks] = ['menunggu', 'Belum diganti kakak'];
  if (item.status === 'perlu_dicek') teks = 'Belum diperiksa, belum dihitung';
  else if (adaPenggantian(item)) [kelas, teks] = [belumTertutup(item) ? 'menunggu' : 'diganti', kalimatDiganti(item)];
  return el('span', { class: `cip ${kelas}` }, teks);
}

const kepalaOngkir = (item) => el('div', {}, el('h1', {}, 'Ongkir'), el('p', {}, 'Tidak perlu nota.'),
  item ? cipOngkir(item) : null);

function tombolHapus(item, konteks) {
  if (!item || !sesiKini().admin) return null;
  return tombolAksi('Hapus ongkir', 'polos bahaya', async () => {
    if (!window.confirm('Hapus ongkir ini beserta fotonya?')) return;
    await kirim('DELETE', `api/pengeluaran/${item.id}`);
    konteks.buka('#/', 'Ongkir dihapus.');
  }, konteks);
}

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
    kepalaOngkir(item), pilihanCara(item, () => konteks.buka('#/unggah/ongkir')),
    catatanFoto(item), isian.kotak, catatan.kotak);
  simpul.append(el('div', { class: 'deret-tombol' }, tombol, el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));
  const hapus = tombolHapus(item, konteks);
  if (hapus) simpul.append(hapus);
  return simpul;
}

const rincian = (nama, nilai) => (nilai
  ? el('div', { class: 'baris-jumlah' }, el('span', {}, nama), el('strong', {}, nilai)) : null);

// Satu tautan per transfer; yang dicicil punya beberapa, dibedakan tanggal dan bagiannya.
function tautanBukti({ penggantian }) {
  return penggantian.map((g, i) => el('a',
    { class: `tombol ${i ? 'garis' : 'utama'}`, href: `#/bayar/${g.pembayaran_id}` },
    penggantian.length === 1 ? 'Buka bukti reimburse'
      : `Buka bukti ${tanggalPendek(g.tanggal)}, ${rupiah(g.nominal)}`));
}

// Sudah diganti walau sebagian: hanya dibaca, perubahan lewat pembatalan pasangannya.
const ongkirTerkunci = (item) => el('section', { class: 'bagian' },
  kepalaOngkir(item),
  rincian('Nominal', rupiah(item.nominal)), rincian('Tanggal bayar', tanggalPendek(item.tanggal)),
  rincian('Cara bayar', item.cara === 'tunai' ? 'Tunai' : 'Transfer'),
  rincian('Jasa angkut', item.penerima), rincian('Catatan', item.catatan),
  el('p', { class: 'keterangan' }, sesiKini().admin
    ? 'Batalkan pasangannya bila ongkir ini perlu diubah.'
    : 'Bila ongkir ini perlu diubah, minta admin membatalkan pasangannya.'),
  el('div', { class: 'deret-tombol' }, tautanBukti(item),
    el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));

function fotoOngkir(item) {
  const sumber = `api/foto/pengeluaran/${item.id}`;
  return el('section', { class: 'panel panel-bukti' },
    el('a', { href: sumber, target: '_blank', rel: 'noopener' },
      el('img', { class: 'foto-bukti', src: sumber, alt: 'Foto bukti transfer ongkir' })));
}

// `nomor` "baru" untuk ongkir tunai yang belum tercatat.
export async function halamanOngkir(nomor, konteks) {
  const item = nomor === 'baru' ? null : await api(`api/ongkir/${Number(nomor)}`);
  const isi = item && adaPenggantian(item) ? ongkirTerkunci(item) : formulirOngkir(item, konteks);
  return el('div', {}, kepalaHalaman('Ongkir').simpul,
    el('main', { class: item?.ada_foto ? 'dua-kolom' : 'sempit' },
      item?.ada_foto ? fotoOngkir(item) : null, el('section', { class: 'isian' }, isi)));
}
