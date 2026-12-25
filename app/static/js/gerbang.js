// Kepala aplikasi, layar masuk, dan layar saat akses dicabut (mode server).
import { keluar, masuk, pesanGalat } from './api.js';
import { el } from './dom.js';

export function perbaruiKepala({ akun, mode }) {
  const diServer = mode === 'server';
  document.getElementById('nama-akun').textContent = diServer ? akun : '';
  document.getElementById('keluar').hidden = !diServer;
}

export function pasangKeluar(saatGagal) {
  const tombol = document.getElementById('keluar');
  tombol.addEventListener('click', async () => {
    tombol.disabled = true;
    try {
      await keluar();
    } catch (galat) {
      saatGagal(galat);
      tombol.disabled = false;
    }
  });
}

function isianMasuk() {
  const nama = el('input', {
    id: 'masuk-nama', autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false',
    required: true, maxlength: 64,
  });
  const sandi = el('input', {
    id: 'masuk-sandi', type: 'password', autocomplete: 'current-password', required: true, maxlength: 256,
  });
  return { nama, sandi };
}

// `saatMasuk` mengambil sesi baru lalu menggambar halaman; galatnya tampil di formulir ini.
export function layarMasuk({ pesan, saatMasuk }) {
  const { nama, sandi } = isianMasuk();
  const galat = el('p', { class: 'galat-isian', role: 'alert' }, pesan);
  const tombol = el('button', { type: 'submit', class: 'tombol utama lebar' }, 'Masuk');
  const kirimMasuk = async (kejadian) => {
    kejadian.preventDefault();
    if (tombol.disabled) return;
    tombol.disabled = true;
    galat.textContent = '';
    try {
      await masuk(nama.value, sandi.value);
      await saatMasuk();
    } catch (kesalahan) {
      galat.textContent = pesanGalat(kesalahan);
    } finally {
      sandi.value = '';
      tombol.disabled = false;
    }
  };
  return el('main', { class: 'layar-masuk' },
    el('form', { class: 'panel kartu-masuk', onsubmit: kirimMasuk },
      el('p', { class: 'eyebrow' }, 'APLIKASI REIMBURSE'),
      el('h1', {}, 'Masuk ke Reimburse'),
      el('p', { class: 'petunjuk' }, 'Pakai akun Shelly yang sudah diberi akses oleh admin.'),
      el('label', { for: 'masuk-nama' }, 'Nama pengguna'), nama,
      el('label', { for: 'masuk-sandi' }, 'Kata sandi'), sandi,
      galat, tombol));
}

export const layarTanpaAkses = (pesan) => el('main', { class: 'tengah panel' },
  el('p', { role: 'alert' }, pesan),
  el('p', {}, 'Tekan Keluar di kanan atas untuk masuk dengan akun lain.'));
