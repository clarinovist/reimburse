// Dialog "Catat uang": ongkir, deposit ke supplier, dan reimburse.
import { el } from './dom.js';

const PILIHAN = [
  ['#/unggah/ongkir', 'Ongkir yang kamu bayar'],
  ['#/deposit', 'Deposit ke supplier'],
  ['#/unggah/reimburse', 'Reimburse dari kakak'],
];

// `tombol(kelas)` membuat tombol pembuka; fokus kembali ke tombol yang dipakai.
export function catatUang() {
  let pembuka = null;
  const dialog = el('dialog', { class: 'lembar', 'aria-labelledby': 'judul-catat' });
  const tutup = () => dialog.close();
  dialog.append(el('div', { class: 'lembar-isi' },
    el('h2', { id: 'judul-catat' }, 'Catat uang'),
    PILIHAN.map(([href, teks]) => el('a', { class: 'tombol lebar', href, onclick: tutup }, teks)),
    el('button', { type: 'button', class: 'tombol polos lebar', onclick: tutup }, 'Tutup')));
  // Isi menutupi seluruh dialog, jadi ketukan pada dialognya sendiri berarti ketukan di latar.
  dialog.addEventListener('click', (kejadian) => { if (kejadian.target === dialog) tutup(); });
  dialog.addEventListener('close', () => pembuka?.focus());
  const tombol = (kelas = '') => {
    const simpul = el('button', { type: 'button', class: `tombol ${kelas}`.trim(), 'aria-haspopup': 'dialog' },
      'Catat uang');
    simpul.addEventListener('click', () => {
      pembuka = simpul;
      dialog.showModal();
    });
    return simpul;
  };
  return { dialog, tombol };
}
