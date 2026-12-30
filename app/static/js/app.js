// Perute berbasis hash, layar masuk, dan pemberitahuan unggahan yang ditinggalkan.
import { el } from './dom.js';
import { muatSesi, pantauTerkunci, pesanGalat, sesiKini } from './api.js';
import { layarMasuk, layarTanpaAkses, pasangKeluar, perbaruiKepala } from './gerbang.js';
import { dengar } from './antrean.js';
import { pantauPasang } from './pasang.js';
import { halamanBeranda } from './beranda.js';
import { halamanNota } from './nota.js';
import { halamanBayar } from './bayar.js';
import { halamanUnggah, statusButir } from './unggah.js';
import { halamanOngkir } from './ongkir.js';
import { halamanJasa } from './jasa.js';
import { halamanDaftarPemasok, halamanPemasok } from './pemasok.js';
import { halamanUang } from './deposit.js';

const layar = document.getElementById('layar');
const pesan = document.getElementById('pesan');
const PESAN_MASUK = { belum: '', habis: 'Sesi habis. Silakan masuk lagi.' };
// 'masuk' atau 'akses' selama halaman biasa tidak boleh digambar.
let gerbang = null;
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
    // Sudah dijawab oleh layar masuk.
    if (galat.status === 401 || galat.isi?.tanpa_akses) return;
    konteks.pesan(pesanGalat(galat), true);
  },
  diBeranda: () => !/^#\/(deposit$|(nota|bayar|unggah|ongkir|jasa|pemasok|uang)\/)/.test(location.hash),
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

// Alamat "#/nama/nomor/...": satu pembuka per nama.
const RUTE = {
  nota: (nomor) => halamanNota(Number(nomor), konteks),
  bayar: (nomor) => halamanBayar(Number(nomor), konteks),
  unggah: (apa, rincian) => halamanUnggah(apa, konteks, rincian),
  ongkir: (nomor) => halamanOngkir(nomor, konteks),
  jasa: (nomor) => halamanJasa(nomor, konteks),
  deposit: () => halamanDaftarPemasok(konteks),
  pemasok: (nomor) => halamanPemasok(Number(nomor), konteks),
  uang: (nomor) => halamanUang(Number(nomor), konteks),
};

function halaman() {
  const [, nama, nomor, ...rincian] = location.hash.split('/');
  return Object.hasOwn(RUTE, nama) ? RUTE[nama](nomor, rincian) : halamanBeranda();
}

// Melepas halaman yang sedang tampil; hasil gambar yang masih berjalan diabaikan.
function lepasHalaman() {
  giliran += 1;
  lepas.forEach((fungsi) => fungsi());
  lepas = [];
  return giliran;
}

function tutupHalaman(jenis, isi) {
  lepasHalaman();
  gerbang = jenis;
  konteks.pesan('');
  layar.replaceChildren(isi);
  perbaruiKepala(sesiKini());
  window.scrollTo(0, 0);
}

const layarGagal = (galat) => el('main', { class: 'tengah panel' },
  el('p', {}, pesanGalat(galat)),
  galat.status === 503
    ? el('button', { type: 'button', class: 'tombol utama', onclick: () => gambar() }, 'Coba lagi')
    : el('a', { class: 'tombol utama', href: '#/', onclick: () => konteks.muatUlang() }, 'Muat daftar nota'));

async function gambar() {
  if (gerbang) return;
  const ini = lepasHalaman();
  try {
    // Hak dan token harus sudah ada sebelum halaman digambar.
    if (!sesiKini().mode) await muatSesi();
    perbaruiKepala(sesiKini());
    const isi = await halaman();
    if (ini !== giliran) return;
    konteks.kotor = false;
    layar.replaceChildren(isi);
  } catch (galat) {
    if (ini !== giliran) return;
    konteks.galat(galat);
    layar.replaceChildren(layarGagal(galat));
  }
}

async function bukaKembali() {
  await muatSesi();
  gerbang = null;
  gambar();
}

pantauTerkunci(({ sebab, pesan: alasan }) => {
  // Token masih diketahui, jadi tombol Keluar tetap bekerja.
  if (sebab === 'dicabut' && sesiKini().csrf) return tutupHalaman('akses', layarTanpaAkses(alasan));
  // Beberapa permintaan bisa gagal berbarengan; layar masuk yang sudah tampil jangan digambar ulang.
  if (gerbang === 'masuk') return null;
  const isi = layarMasuk({ pesan: PESAN_MASUK[sebab] ?? alasan, saatMasuk: bukaKembali });
  return tutupHalaman('masuk', isi);
});
pasangKeluar(konteks.galat);
pantauPasang();

// Unggahan yang selesai saat layarnya tidak sedang dilihat tetap diberitahukan.
dengar((butir) => {
  if (gerbang || !['siap', 'ganda', 'gagal'].includes(butir.status)) return;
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
