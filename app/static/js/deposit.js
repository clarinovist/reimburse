// Periksa satu bukti uang deposit: foto, nominal, tanggal, simpan, hapus.
import { api, kirim, sesiKini } from './api.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { ribuan, uraiRupiah } from './format.js';
import { formSimpan, penandaHalaman, tombolAksi } from './formulir.js';

const ARAH = {
  masuk: ['Uang masuk dari kakak', 'Kakak ke kamu. Tidak mengubah saldo supplier.'],
  keluar: ['Transfer ke supplier', 'Kamu ke supplier. Menambah saldo deposit.'],
};

function catatanFoto(uang) {
  if (uang.diperiksa) return null;
  return uang.nominal || uang.tanggal
    ? el('p', { class: 'catatan' }, 'Terisi otomatis dari foto. Cocokkan dengan buktinya.')
    : el('p', { class: 'peringatan' }, 'Fotonya tersimpan, tapi belum terbaca. Isi nominal dan tanggalnya sendiri.');
}

function alasanBelumBisa({ nominal, tanggal }) {
  if (!nominal) return 'Isi nominal dulu';
  return tanggal ? null : 'Isi tanggal dulu';
}

function tombolHapus(uang, kembali, konteks) {
  if (!sesiKini().admin) return null;
  return tombolAksi('Hapus bukti', 'polos bahaya', async () => {
    if (!window.confirm('Hapus bukti deposit ini beserta fotonya?')) return;
    await kirim('DELETE', `api/deposit/${uang.id}`);
    konteks.buka(kembali, 'Bukti deposit dihapus.');
  }, konteks);
}

function formulirUang(uang, supplier, konteks) {
  const kembali = `#/pemasok/${supplier.id}`;
  const tampil = penandaHalaman(konteks);
  const [judul, arti] = ARAH[uang.arah];
  const nominal = bidang('Nominal (Rp)', {
    id: 'nominal-uang', inputmode: 'numeric', class: 'tebal',
    value: uang.nominal ? ribuan(uang.nominal) : '',
  });
  const tanggal = bidang('Tanggal transfer', { id: 'tanggal-uang', type: 'date', value: uang.tanggal ?? '' });
  const baca = () => ({ nominal: uraiRupiah(nominal.input.value), tanggal: tanggal.input.value });
  const kirimkan = async () => {
    await kirim('PUT', `api/deposit/${uang.id}`, baca());
    if (tampil()) konteks.buka(kembali, 'Tersimpan.');
    else konteks.pesan('Bukti deposit tersimpan.');
  };
  const { simpul, tombol } = formSimpan({ label: 'Simpan', alasan: () => alasanBelumBisa(baca()), kirimkan, konteks },
    el('div', {}, el('h1', {}, judul), el('p', {}, `${supplier.nama}. ${arti}`)),
    catatanFoto(uang), el('div', { class: 'dua' }, nominal.kotak, tanggal.kotak));
  simpul.append(el('div', { class: 'deret-tombol' }, tombol,
    el('a', { class: 'tombol garis', href: kembali }, 'Batal')));
  const hapus = tombolHapus(uang, kembali, konteks);
  if (hapus) simpul.append(hapus);
  return simpul;
}

export async function halamanUang(nomor, konteks) {
  const uang = await api(`api/deposit/${nomor}`);
  const supplier = await api(`api/pemasok/${uang.pemasok_id}`);
  const sumber = `api/foto/deposit/${uang.id}`;
  const kepala = kepalaHalaman('Bukti deposit', undefined,
    { tujuan: `#/pemasok/${supplier.id}`, label: 'Kembali ke supplier' });
  return el('div', {}, kepala.simpul,
    el('main', { class: 'dua-kolom' },
      el('section', { class: 'panel panel-bukti' },
        el('a', { href: sumber, target: '_blank', rel: 'noopener' },
          el('img', { class: 'foto-bukti', src: sumber, alt: 'Foto bukti transfer deposit' }))),
      el('section', { class: 'isian' }, formulirUang(uang, supplier, konteks))));
}
