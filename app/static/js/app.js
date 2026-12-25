// Perute berbasis hash dan pemberitahuan unggahan yang ditinggalkan.
import { el } from './dom.js';
import { muatSesi, pesanGalat, sesiKini } from './api.js';
import { dengar } from './antrean.js';
import { halamanBeranda } from './beranda.js';
import { halamanNota } from './nota.js';
import { halamanBayar } from './bayar.js';
import { halamanUnggah, statusButir } from './unggah.js';

const layar = document.getElementById('layar');
const pesan = document.getElementById('pesan');
let giliran = 0;
let pesanBerikut = [''];
let lepas = [];

export const konteks = {
  kotor: false,
  pesan(teks, gagal = false) {
    pesan.textContent = teks;
    pesan.classList.toggle('gagal', gagal);
    pesan.hidden = !teks;
  },
  galat(galat) {
    console.warn(galat);
    konteks.pesan(pesanGalat(galat), true);
  },
  diBeranda: () => !/^#\/(nota|bayar|unggah)\//.test(location.hash),
  // Pesan ikut dibawa karena pindah halaman menghapus pesan lama.
  buka(tujuan, teks = '', gagal = false) {
    if ((location.hash || '#/') === tujuan) {
      konteks.pesan(teks, gagal);
      gambar();
      return;
    }
    pesanBerikut = [teks, gagal];
    location.hash = tujuan;
  },
  muatUlang: () => gambar(),
  // Fungsi yang dipanggil saat halaman ini diganti.
  saatPindah(fungsi) {
    lepas = [...lepas, fungsi];
  },
};

function halaman() {
  const [, nama, nomor] = location.hash.split('/');
  if (nama === 'nota') return halamanNota(Number(nomor), konteks);
  if (nama === 'bayar') return halamanBayar(Number(nomor), konteks);
  if (nama === 'unggah') return halamanUnggah(nomor, konteks);
  return halamanBeranda(konteks);
}

async function gambar() {
  const ini = ++giliran;
  lepas.forEach((fungsi) => fungsi());
  lepas = [];
  try {
    // Hak dan token harus sudah ada sebelum halaman digambar.
    if (!sesiKini().mode) await muatSesi();
    const isi = await halaman();
    if (ini !== giliran) return;
    konteks.kotor = false;
    layar.replaceChildren(isi);
  } catch (galat) {
    if (ini !== giliran) return;
    konteks.galat(galat);
    layar.replaceChildren(el('main', { class: 'tengah' },
      el('p', {}, pesanGalat(galat)),
      el('a', { class: 'tombol utama', href: '#/', onclick: () => konteks.muatUlang() }, 'Muat daftar nota'),
      // Akses dicabut atau Shelly tidak menjawab: beri jalan keluar.
      [403, 503].includes(galat.status) ? el('a', { class: 'tombol garis', href: '../' }, 'Kembali ke Shelly') : null));
  }
}

// Unggahan yang selesai saat layarnya tidak sedang dilihat tetap diberitahukan.
dengar((butir) => {
  if (!['siap', 'ganda', 'gagal'].includes(butir.status)) return;
  if (document.querySelector(`[data-unggah="${butir.kunci}"]`)?.offsetParent) return;
  konteks.pesan(`${butir.judul}: ${statusButir(butir)}`, butir.status !== 'siap');
  if (konteks.diBeranda()) konteks.muatUlang();
});

// Foto yang jatuh di luar area tarik tidak boleh membuat browser membuka berkasnya.
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => e.preventDefault());
window.addEventListener('hashchange', () => {
  konteks.pesan(...pesanBerikut);
  pesanBerikut = [''];
  window.scrollTo(0, 0);
  gambar();
});
gambar();
