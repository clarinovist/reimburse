// Bukti bayar, ongkir, dan surat jalan: tujuan unggah, hapus, anggap lunas, dan form isiannya.
import { kirim, sesiKini } from './api.js';
import { bidang, el } from './dom.js';
import { namaToko, nomorPembelian, ribuan, rupiah, uraiRupiah } from './format.js';

export const JUDUL = { bayar: 'Bukti bayar ke toko', ongkir: 'Ongkir' };
const NAMA = { surat_jalan: 'surat jalan', bayar: 'bukti bayar', ongkir: 'ongkir' };
const SIAPA = {
  bayar: 'Penerima (boleh kosong)', ongkir: 'Jasa angkut (boleh kosong)', jasa: 'Dibayar ke (boleh kosong)',
};
const DIBACA = 'Nominal, tanggal, dan penerimanya dibaca otomatis.';
const UNGGAH = {
  surat_jalan: ['Unggah surat jalan', '', 'Fotonya disimpan sebagai bukti barang dikirim. Tidak ada yang perlu diisi.'],
  bayar: ['Unggah bukti bayar', 'Transfer dari kamu ke toko', DIBACA],
  ongkir: ['Unggah bukti ongkir', 'Transfer dari kamu ke jasa angkut', DIBACA],
};

const jalurUnggah = (nota, jenis) => (jenis === 'surat_jalan'
  ? `api/nota/${nota.id}/surat-jalan` : `api/nota/${nota.id}/pengeluaran?jenis=${jenis}`);

export function ajakanTunai(teks, aksi) {
  return el('div', { class: 'tunai' }, el('p', {}, 'Bayar tunai, jadi tidak ada buktinya?'),
    el('button', { type: 'button', class: 'tombol garis', onclick: aksi }, teks));
}

export const ongkirTunai = (aksi) => ajakanTunai('Isi ongkir tunai', aksi);

// `aksi`: kembali(), tunai(), selesai(butir).
export function opsiUnggah(nota, jenis, aksi) {
  const [judul, arah, petunjuk] = UNGGAH[jenis];
  const induk = `${nomorPembelian(nota)}, ${namaToko(nota.toko)}`;
  return {
    kunci: `${nota.id}:${jenis}`, jalur: jalurUnggah(nota, jenis), jenis, banyak: false,
    judul, untuk: arah ? `${induk}. ${arah}` : induk, petunjuk, tarik: 'Tarik fotonya ke sini',
    tambahan: jenis === 'ongkir' ? ongkirTunai(aksi.tunai) : null,
    kaki: () => [el('button', { type: 'button', class: 'tombol garis lebar', onclick: aksi.kembali }, 'Batal')],
    selesai: aksi.selesai,
  };
}

async function jalankan(permintaan, pesan, selesai, konteks) {
  try {
    const nota = await permintaan();
    konteks.pesan(pesan);
    selesai(nota);
  } catch (galat) {
    konteks.galat(galat);
  }
}

export function hapusSuratJalan(nota, selesai, konteks) {
  if (!window.confirm(`Hapus surat jalan di ${nomorPembelian(nota)}?`)) return;
  jalankan(() => kirim('DELETE', `api/nota/${nota.id}/surat-jalan`), 'Surat jalan dihapus.', selesai, konteks);
}

export function hapusPengeluaran(nota, item, selesai, konteks) {
  if (!window.confirm(`Hapus ${NAMA[item.jenis]} di ${nomorPembelian(nota)}?`)) return;
  const pesan = item.jenis === 'ongkir' ? 'Ongkir dihapus.' : 'Bukti bayar dihapus.';
  jalankan(() => kirim('DELETE', `api/pengeluaran/${item.id}`), pesan, selesai, konteks);
}

export function aturLunas(nota, nilai, selesai, konteks) {
  const pesan = nilai ? 'Dianggap lunas.' : 'Tidak lagi dianggap lunas.';
  jalankan(() => kirim('PUT', `api/nota/${nota.id}/lunas`, { anggap_lunas: nilai }), pesan, selesai, konteks);
}

// Yang sudah tercatat tidak bisa ditukar caranya; yang baru: Transfer membuka layar unggah.
// `apa`: 'ongkir' atau 'jasa', untuk kalimatnya.
export function pilihanCara(item, unggah, apa = 'ongkir') {
  const cara = item?.cara ?? 'tunai';
  const satu = (nilai, teks, aksi) => el('button', {
    type: 'button', class: 'section-button', 'aria-pressed': String(cara === nilai),
    disabled: Boolean(item) && cara !== nilai, onclick: aksi,
  }, teks);
  const diam = () => {};
  return el('div', {},
    el('div', { class: 'workspace-sections deret-cara', role: 'group', 'aria-label': 'Cara bayar' },
      satu('transfer', 'Transfer', item ? diam : unggah), satu('tunai', 'Tunai', diam)),
    item ? el('p', { class: 'keterangan' }, sesiKini().admin
      ? `Untuk mengganti cara, hapus dulu ${apa}nya.`
      : `Untuk mengganti cara, minta admin menghapus ${apa}nya dulu.`) : null);
}

export function catatanFoto(item, apa = 'ongkir') {
  if (!item?.ada_foto) {
    return el('p', { class: 'peringatan' }, `Tidak ada bukti transfer ${apa}. Isi sendiri nominal dan tanggalnya.`);
  }
  if (item.diperiksa) return null;
  return item.nominal || item.tanggal
    ? el('p', { class: 'catatan' }, 'Terisi otomatis dari foto. Cocokkan dengan buktinya.')
    : el('p', { class: 'peringatan' }, 'Fotonya tersimpan, tapi tidak terbaca. Isi nominal dan tanggalnya sendiri.');
}

export function bidangUang(jenis, item) {
  const isi = item ?? {};
  const terbaca = isi.ada_foto && !isi.diperiksa && (isi.nominal || isi.tanggal);
  const tanda = (nilai) => (terbaca && !nilai ? 'Tidak ada di foto, isi sendiri' : null);
  const nominal = bidang('Nominal (Rp)', {
    id: 'nominal-keluar', inputmode: 'numeric', class: 'tebal', value: isi.nominal ? ribuan(isi.nominal) : '',
  }, tanda(isi.nominal));
  const tanggal = bidang('Tanggal bayar',
    { id: 'tanggal-keluar', type: 'date', value: isi.tanggal ?? '' }, tanda(isi.tanggal));
  const penerima = bidang(SIAPA[jenis],
    { id: 'penerima-keluar', maxlength: 200, autocomplete: 'off', value: isi.penerima ?? '' });
  const baca = () => ({
    nominal: uraiRupiah(nominal.input.value), tanggal: tanggal.input.value, penerima: penerima.input.value.trim(),
  });
  return { baca, kotak: [el('div', { class: 'dua' }, nominal.kotak, tanggal.kotak), penerima.kotak] };
}

export function alasanBelumBisa({ nominal, tanggal }) {
  if (!nominal) return 'Isi nominal dulu';
  return tanggal ? null : 'Isi tanggal dulu';
}

// `item` null hanya untuk ongkir tunai baru.
// `aksi`: perbarui(nota) menerima data baru, kembali() menutup form, unggah() membuka layar unggah.
export function formPengeluaran(nota, { jenis, item }, aksi, konteks) {
  const judul = jenis === 'bayar' ? `Bayar ke toko, ke-${item.urutan}` : JUDUL.ongkir;
  const isian = bidangUang(jenis, item);
  const tombol = el('button', { type: 'submit', class: 'tombol utama' });
  const segarkan = () => {
    const alasan = alasanBelumBisa(isian.baca());
    tombol.disabled = Boolean(alasan);
    tombol.textContent = alasan ?? `Simpan ${NAMA[jenis]}`;
  };
  const simpan = async (kejadian) => {
    kejadian.preventDefault();
    if (alasanBelumBisa(isian.baca())) return;
    tombol.disabled = true;
    try {
      aksi.perbarui(await (item
        ? kirim('PUT', `api/pengeluaran/${item.id}`, isian.baca())
        : kirim('POST', `api/nota/${nota.id}/ongkir-tunai`, isian.baca())));
      konteks.pesan(`${JUDUL[jenis]} tersimpan.`);
      aksi.kembali();
    } catch (galat) {
      konteks.galat(galat);
      segarkan();
    }
  };
  const simpul = el('form', { novalidate: true, onsubmit: simpan },
    el('div', {}, el('h1', {}, judul), el('p', {}, `${nomorPembelian(nota)}, total nota ${rupiah(nota.total)}`)),
    jenis === 'ongkir' ? pilihanCara(item, aksi.unggah) : null,
    catatanFoto(item), isian.kotak,
    el('div', { class: 'deret-tombol' }, tombol,
      el('button', { type: 'button', class: 'tombol garis', onclick: aksi.kembali }, 'Batal')));
  simpul.addEventListener('input', segarkan);
  segarkan();
  return simpul;
}
