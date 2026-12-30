// Bagian layar yang sama untuk ongkir tanpa nota dan jasa. `apa`: 'ongkir' atau 'jasa'.
import { kirim, sesiKini } from './api.js';
import { el, kepalaHalaman } from './dom.js';
import { adaPenggantian, belumTertutup, judulLepas, kalimatDiganti, rupiah, tanggalPendek } from './format.js';
import { tombolAksi } from './formulir.js';

function cipStatus(item) {
  let [kelas, teks] = ['menunggu', 'Belum diganti kakak'];
  if (item.status === 'perlu_dicek') teks = 'Belum diperiksa, belum dihitung';
  else if (adaPenggantian(item)) [kelas, teks] = [belumTertutup(item) ? 'menunggu' : 'diganti', kalimatDiganti(item)];
  return el('span', { class: `cip ${kelas}` }, teks);
}

export const kepalaLepas = (item, apa) => el('div', {},
  el('h1', {}, judulLepas(item ?? { jenis: apa })), el('p', {}, 'Tidak perlu nota.'),
  item ? cipStatus(item) : null);

export function tombolHapus(item, apa, konteks) {
  if (!item || !sesiKini().admin) return null;
  return tombolAksi(`Hapus ${apa}`, 'polos bahaya', async () => {
    if (!window.confirm(`Hapus ${apa} ini beserta fotonya?`)) return;
    await kirim('DELETE', `api/pengeluaran/${item.id}`);
    konteks.buka('#/', `${judulLepas({ jenis: apa })} dihapus.`);
  }, konteks);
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
const lepasTerkunci = (item, apa, penerima) => el('section', { class: 'bagian' },
  kepalaLepas(item, apa),
  rincian('Nominal', rupiah(item.nominal)), rincian('Tanggal bayar', tanggalPendek(item.tanggal)),
  rincian('Cara bayar', item.cara === 'tunai' ? 'Tunai' : 'Transfer'),
  rincian(penerima, item.penerima), rincian('Catatan', item.catatan),
  el('p', { class: 'keterangan' }, sesiKini().admin
    ? `Batalkan pasangannya bila ${apa} ini perlu diubah.`
    : `Bila ${apa} ini perlu diubah, minta admin membatalkan pasangannya.`),
  el('div', { class: 'deret-tombol' }, tautanBukti(item),
    el('a', { class: 'tombol garis', href: '#/' }, 'Ke beranda')));

function fotoLepas(item, apa) {
  const sumber = `api/foto/pengeluaran/${item.id}`;
  return el('section', { class: 'panel panel-bukti' },
    el('a', { href: sumber, target: '_blank', rel: 'noopener' },
      el('img', { class: 'foto-bukti', src: sumber, alt: `Foto bukti transfer ${apa}` })));
}

// `item` null untuk yang belum tercatat; `formulir()` hanya dibuat bila masih boleh diubah.
export function layarLepas(item, { apa, penerima, formulir }) {
  const isi = item && adaPenggantian(item) ? lepasTerkunci(item, apa, penerima) : formulir();
  return el('div', {}, kepalaHalaman(judulLepas({ jenis: apa })).simpul,
    el('main', { class: item?.ada_foto ? 'dua-kolom' : 'sempit' },
      item?.ada_foto ? fotoLepas(item, apa) : null, el('section', { class: 'isian' }, isi)));
}
