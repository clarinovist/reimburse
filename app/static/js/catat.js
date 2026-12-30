// Dua lembar pilihan menurut siapa yang membayar: "Kamu bayar" dan "Kakak bayar".
import { el } from './dom.js';

// Tanpa supplier, pilihan depositnya menuju daftar supplier untuk menambah dulu.
const pilihanDeposit = (pemasok, arah, awalan) => (pemasok.length
  ? pemasok.map(({ id, nama }) => [`#/unggah/deposit/${id}/${arah}`, `${awalan} ${nama}`])
  : [['#/deposit', `${awalan} supplier`]]);

// `tombol(kelas)` membuat tombol pembuka; fokus kembali ke tombol yang dipakai.
function lembar({ id, judul, arti, pilihan }) {
  let pembuka = null;
  const dialog = el('dialog', { class: 'lembar', 'aria-labelledby': id });
  const tutup = () => dialog.close();
  dialog.append(el('div', { class: 'lembar-isi' },
    el('h2', { id }, judul),
    el('p', {}, arti),
    pilihan.map(([href, teks]) => el('a', { class: 'tombol lebar', href, onclick: tutup }, teks)),
    el('button', { type: 'button', class: 'tombol polos lebar', onclick: tutup }, 'Tutup')));
  // Isi menutupi seluruh dialog, jadi ketukan pada dialognya sendiri berarti ketukan di latar.
  dialog.addEventListener('click', (kejadian) => { if (kejadian.target === dialog) tutup(); });
  dialog.addEventListener('close', () => pembuka?.focus());
  const tombol = (kelas = '') => {
    const simpul = el('button', { type: 'button', class: `tombol ${kelas}`.trim(), 'aria-haspopup': 'dialog' },
      judul);
    simpul.addEventListener('click', () => {
      pembuka = simpul;
      dialog.showModal();
    });
    return simpul;
  };
  return { dialog, tombol };
}

export const lembarKamuBayar = (pemasok) => lembar({
  id: 'judul-kamu-bayar',
  judul: 'Kamu bayar',
  arti: 'Uang yang keluar dari kamu.',
  pilihan: [
    ['#/unggah/nota', 'Bayar supplier (unggah nota)'],
    ['#/unggah/ongkir', 'Ongkir'],
    ['#/unggah/jasa', 'Jasa'],
    ...pilihanDeposit(pemasok, 'keluar', 'Deposit ke'),
    ...(pemasok.length ? [['#/deposit', 'Supplier baru']] : []),
  ],
});

export const lembarKakakBayar = (pemasok) => lembar({
  id: 'judul-kakak-bayar',
  judul: 'Kakak bayar',
  arti: 'Uang yang masuk dari kakak ke kamu.',
  pilihan: [
    ['#/unggah/reimburse', 'Reimburse talanganmu'],
    ...pilihanDeposit(pemasok, 'masuk', 'Titipan deposit untuk'),
  ],
});
