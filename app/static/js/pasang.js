// Ajakan memasang Reimburse di layar utama, seperti Gudang. Tanpa service worker:
// nota dan bukti memang butuh koneksi.
import { sesiKini } from './api.js';
import { el } from './dom.js';

const KUNCI_DITUTUP = 'reimburse-pasang-ditutup';
// Tawaran dari browser (beforeinstallprompt) dan kotak ajakan yang sedang tampil.
let tawaran = null;
let kotak = null;

function sudahDitutup() {
  try {
    return window.localStorage.getItem(KUNCI_DITUTUP) === '1';
  } catch (galat) {
    console.warn('Penyimpanan tidak tersedia', galat);
    return false;
  }
}

function ingatDitutup() {
  try {
    window.localStorage.setItem(KUNCI_DITUTUP, '1');
  } catch (galat) {
    // Tidak fatal: ajakannya hanya muncul lagi nanti.
    console.warn('Penyimpanan tidak tersedia', galat);
  }
}

const sudahTerpasang = () => window.matchMedia('(display-mode: standalone)').matches
  || window.navigator.standalone === true;

function perangkatApple() {
  const { userAgent, platform, maxTouchPoints } = window.navigator;
  return /iphone|ipad|ipod/i.test(userAgent) || (platform === 'MacIntel' && maxTouchPoints > 1);
}

async function pasang() {
  const dialog = tawaran;
  if (!dialog) return;
  tawaran = null;
  segarkan();
  try {
    await dialog.prompt();
  } catch (galat) {
    console.warn('Dialog pasang tidak bisa dibuka', galat);
  }
}

const tombol = (teks, kelas, aksi) => el('button', { type: 'button', class: `tombol ${kelas}`, onclick: aksi }, teks);

function tutup() {
  ingatDitutup();
  segarkan();
  // Juga bila penyimpanan dimatikan: tetap hilang dari layar ini.
  kotak.hidden = true;
}

// iPhone dan iPad tidak punya dialog pasang, jadi hanya diberi petunjuk.
function isiAjakan() {
  if (sudahTerpasang() || sudahDitutup()) return null;
  if (tawaran) return [el('p', {}, 'Pasang Reimburse di layar utama.'), tombol('Pasang aplikasi', 'utama', pasang)];
  if (!perangkatApple()) return null;
  return [el('p', {}, el('strong', {}, 'Pasang di iPhone/iPad:'), ' ketuk Bagikan → Tambah ke Layar Utama.')];
}

function segarkan() {
  if (!kotak) return;
  const isi = isiAjakan();
  kotak.hidden = !isi;
  kotak.replaceChildren(...(isi ? [...isi, tombol('Tutup', '', tutup)] : []));
}

export function pantauPasang() {
  window.addEventListener('beforeinstallprompt', (kejadian) => {
    kejadian.preventDefault();
    tawaran = kejadian;
    segarkan();
  });
  window.addEventListener('appinstalled', () => {
    tawaran = null;
    segarkan();
  });
}

// Di mode lokal tidak ada yang dipasang di HP.
export function ajakanPasang() {
  if (sesiKini().mode !== 'server') return null;
  kotak = el('div', { class: 'ajakan' });
  segarkan();
  return kotak;
}
