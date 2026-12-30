// Layar unggah: tarik-lepas dan "Pilih foto" di PC, kamera dan galeri di HP, satu baris per foto.
import { bersihkan, butirUntuk, cobaLagi, dengar, tambah } from './antrean.js';
import { el, kepalaHalaman } from './dom.js';
import { pilihTab } from './beranda.js';
import { api } from './api.js';
import { ajakanTunai, ongkirTunai } from './pengeluaran.js';

const FORMAT = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif';
const BELUM_BERES = ['menunggu', 'mengunggah', 'membaca'];
// Tempat foto yang sama sudah dipakai: [halamannya, sebutannya]. Selain ini: nomor pembelian.
const PEMAKAI = {
  pembayaran: ['bayar', (id) => `Reimburse ${id}`],
  ongkir_lepas: ['ongkir', () => 'ongkir tanpa nota'],
  jasa: ['jasa', () => 'catatan jasa'],
  deposit: ['pemasok', () => 'deposit supplier'],
};
const pemakaiFoto = ({ dipakai }) => PEMAKAI[dipakai] ?? ['nota', (id) => `Pembelian ${id}`];

export function statusButir({ status, jenis, pesan, pemakai }) {
  if (status === 'menunggu') return 'Menunggu giliran';
  if (status === 'mengunggah') return 'Mengunggah...';
  if (status === 'membaca') return jenis === 'surat_jalan' ? 'Menyimpan...' : 'Membaca isi foto...';
  if (status === 'gagal') return `Gagal: ${pesan}`;
  if (status === 'ganda') return `Sudah pernah diunggah, ada di ${pemakaiFoto(pemakai)[1](pemakai.id)}`;
  if (pesan) return 'Tersimpan, belum terbaca. Isi sendiri.';
  if (jenis === 'nota') return 'Siap diperiksa';
  return jenis === 'surat_jalan' ? 'Tersimpan' : 'Selesai dibaca';
}

function gambarKecil(butir) {
  const gambar = el('img', { src: butir.gambar, alt: '' });
  // HEIC tidak bisa dipratinjau di semua browser.
  gambar.addEventListener('error', () => gambar.remove());
  return el('div', { class: 'kecil' }, gambar);
}

function aksiButir(butir, konteks) {
  if (butir.status === 'gagal') {
    return el('button', { type: 'button', class: 'tombol garis', onclick: () => cobaLagi(butir.id) }, 'Coba lagi');
  }
  if (butir.status !== 'ganda') return null;
  const tujuan = `#/${pemakaiFoto(butir.pemakai)[0]}/${butir.pemakai.id}`;
  return el('button', { type: 'button', class: 'tombol garis', onclick: () => konteks.buka(tujuan) }, 'Lihat');
}

const barisButir = (butir, konteks) => el('li', { class: butir.status },
  gambarKecil(butir),
  el('div', { class: 'info' }, el('strong', {}, butir.berkas.name), el('span', { class: 'status' }, statusButir(butir))),
  aksiButir(butir, konteks));

function masukanBerkas(id, label, atribut, pakai) {
  const input = el('input', { type: 'file', id, class: 'sr', tabindex: '-1', ...atribut });
  input.addEventListener('change', () => {
    const berkas = [...input.files];
    input.value = '';
    if (berkas.length) pakai(berkas);
  });
  return [el('label', { class: 'sr', for: id }, label), input];
}

const tombolPilih = (teks, id, kelas) => el('button',
  { type: 'button', class: `tombol ${kelas}`, onclick: () => document.getElementById(id).click() }, teks);

function zonaTarik(tarik, pakai) {
  const zona = el('div', { class: 'zona hanya-pc' }, el('strong', {}, tarik),
    tombolPilih('Pilih foto', 'pilih-galeri', 'utama'));
  zona.addEventListener('dragover', (e) => e.preventDefault());
  zona.addEventListener('drop', (e) => {
    e.preventDefault();
    const berkas = [...e.dataTransfer.files];
    if (berkas.length) pakai(berkas);
  });
  return zona;
}

function pemilihFoto({ banyak, tarik }, pakai) {
  const terima = (berkas) => pakai(banyak ? berkas : berkas.slice(0, 1));
  return el('div', { class: 'pemilih' },
    zonaTarik(tarik, terima),
    el('div', { class: 'pemilih-hp hanya-hp' },
      tombolPilih('Buka kamera', 'pilih-kamera', 'utama'), tombolPilih('Pilih dari galeri', 'pilih-galeri', 'garis')),
    masukanBerkas('pilih-kamera', 'Ambil foto dengan kamera', { accept: 'image/*', capture: 'environment' }, terima),
    masukanBerkas('pilih-galeri', 'Pilih foto dari galeri', { accept: FORMAT, multiple: banyak }, terima));
}

// Foto nota boleh ditambah terus; tempat satu foto hanya menawarkan lagi setelah gagal.
function perluPemilih(daftar, banyak) {
  if (!daftar.length) return true;
  if (daftar.some((b) => BELUM_BERES.includes(b.status))) return false;
  return banyak || daftar.every((b) => b.status !== 'siap');
}

// `opsi`: kunci, jalur, jenis, judul, untuk, petunjuk, tarik, banyak, tambahan,
// kaki(daftar) dan selesai(butir).
export function layarUnggah(opsi, konteks) {
  bersihkan(opsi.kunci);
  const baris = el('ul', { class: 'baris-unggah', 'aria-live': 'polite' });
  const pemilih = pemilihFoto(opsi, (berkas) => tambah(opsi, berkas));
  const kaki = el('div', { class: 'kaki-unggah' });
  const simpul = el('div', { class: 'unggah', 'data-unggah': opsi.kunci },
    el('div', {}, el('h1', {}, opsi.judul), el('p', {}, opsi.untuk)),
    el('div', { class: 'panel kartu' },
      pemilih, el('p', {}, opsi.petunjuk),
      el('p', { class: 'keterangan' }, 'JPG, PNG, WebP, atau HEIC dari iPhone. Maksimal 15 MB per foto.'),
      opsi.tambahan ?? null, baris, kaki));
  const segarkan = () => {
    const daftar = butirUntuk(opsi.kunci);
    baris.replaceChildren(...daftar.map((b) => barisButir(b, konteks)));
    pemilih.hidden = !perluPemilih(daftar, opsi.banyak);
    kaki.replaceChildren(...opsi.kaki(daftar));
  };
  konteks.saatPindah(dengar((butir) => {
    if (butir.kunci !== opsi.kunci) return;
    segarkan();
    // Hanya lanjut bila pengguna masih menunggu di layar ini.
    if (butir.status === 'siap' && simpul.offsetParent !== null) opsi.selesai?.(butir);
  }));
  segarkan();
  return simpul;
}

const tombolKaki = (teks, aksi, kelas = 'garis') => el('button',
  { type: 'button', class: `tombol ${kelas} lebar`, onclick: aksi }, teks);

function kakiNota(daftar, konteks) {
  const selesai = daftar.length > 0 && daftar.every((b) => !BELUM_BERES.includes(b.status));
  const baru = daftar.filter((b) => b.status === 'siap');
  const lanjut = () => {
    if (baru.length) return konteks.buka(`#/nota/${baru[0].hasil.id}`);
    pilihTab('perlu_dicek');
    return konteks.buka('#/');
  };
  return [
    selesai ? tombolKaki(baru.length ? `Periksa ${baru.length} nota` : 'Lihat yang perlu dicek', lanjut, 'utama') : null,
    tombolKaki(selesai ? 'Nanti saja' : 'Batal', () => konteks.buka('#/')),
  ].filter(Boolean);
}

function opsiNota(konteks) {
  return {
    kunci: 'nota', jalur: 'api/nota', jenis: 'nota', banyak: true,
    judul: 'Unggah nota', untuk: 'Satu foto untuk satu nota', tarik: 'Tarik foto nota ke sini',
    petunjuk: 'Boleh beberapa nota sekaligus, tanggalnya boleh beda-beda.',
    kaki: (daftar) => kakiNota(daftar, konteks),
  };
}

function opsiReimburse(konteks) {
  return {
    kunci: 'reimburse', jalur: 'api/pembayaran', jenis: 'reimburse', banyak: false,
    judul: 'Unggah bukti reimburse', untuk: 'Transfer dari kakak ke kamu', tarik: 'Tarik fotonya ke sini',
    petunjuk: 'Nominal dan tanggalnya dibaca otomatis, lalu dicocokkan dengan pembelianmu.',
    kaki: () => [tombolKaki('Batal', () => konteks.buka('#/'))],
    selesai: (butir) => konteks.buka(`#/bayar/${butir.hasil.id}`, butir.pesan ?? '', Boolean(butir.pesan)),
  };
}

const selesaiKe = (halaman, konteks) => (butir) => konteks.buka(
  `#/${halaman}/${butir.hasil.id}`, butir.pesan ?? '', Boolean(butir.pesan));

function opsiOngkir(konteks) {
  return {
    kunci: 'ongkir', jalur: 'api/ongkir', jenis: 'ongkir', banyak: false,
    judul: 'Unggah bukti ongkir', untuk: 'Transfer dari kamu ke jasa angkut, tanpa nota',
    tarik: 'Tarik fotonya ke sini', petunjuk: 'Nominal, tanggal, dan penerimanya dibaca otomatis.',
    tambahan: ongkirTunai(() => konteks.buka('#/ongkir/baru')),
    kaki: () => [tombolKaki('Batal', () => konteks.buka('#/'))],
    selesai: selesaiKe('ongkir', konteks),
  };
}

function opsiJasa(konteks) {
  return {
    kunci: 'jasa', jalur: 'api/jasa', jenis: 'jasa', banyak: false,
    judul: 'Unggah bukti jasa', untuk: 'Transfer dari kamu untuk jasa, tanpa nota',
    tarik: 'Tarik fotonya ke sini', petunjuk: 'Nominal, tanggal, dan penerimanya dibaca otomatis.',
    tambahan: ajakanTunai('Isi jasa tunai', () => konteks.buka('#/jasa/baru')),
    kaki: () => [tombolKaki('Batal', () => konteks.buka('#/'))],
    selesai: selesaiKe('jasa', konteks),
  };
}

const DEPOSIT = {
  masuk: ['Unggah bukti dari kakak', 'Kakak ke kamu'],
  keluar: ['Unggah bukti ke supplier', 'Kamu ke supplier'],
};

async function opsiDeposit([nomor, arah], konteks) {
  const supplier = await api(`api/pemasok/${Number(nomor)}`);
  const pilih = Object.hasOwn(DEPOSIT, arah) ? arah : 'masuk';
  const [judul, untuk] = DEPOSIT[pilih];
  return {
    kunci: `deposit:${supplier.id}:${pilih}`, jalur: `api/pemasok/${supplier.id}/deposit?arah=${pilih}`,
    jenis: 'deposit', banyak: false, judul, untuk: `${supplier.nama}. ${untuk}`,
    tarik: 'Tarik fotonya ke sini', petunjuk: 'Nominal dan tanggalnya dibaca otomatis.',
    kaki: () => [tombolKaki('Batal', () => konteks.buka(`#/pemasok/${supplier.id}`))],
    selesai: selesaiKe('uang', konteks),
    kembali: { tujuan: `#/pemasok/${supplier.id}`, label: 'Kembali ke supplier' },
  };
}

const PILIHAN = {
  nota: (_, konteks) => opsiNota(konteks),
  reimburse: (_, konteks) => opsiReimburse(konteks),
  ongkir: (_, konteks) => opsiOngkir(konteks),
  jasa: (_, konteks) => opsiJasa(konteks),
  deposit: opsiDeposit,
};

// `rincian`: potongan alamat sesudah jenisnya (supplier dan arah untuk deposit).
export async function halamanUnggah(apa, konteks, rincian = []) {
  const susun = Object.hasOwn(PILIHAN, apa) ? PILIHAN[apa] : PILIHAN.nota;
  const opsi = await susun(rincian, konteks);
  return el('div', {}, kepalaHalaman(opsi.judul, undefined, opsi.kembali).simpul,
    el('main', {}, layarUnggah(opsi, konteks)));
}
