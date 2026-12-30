// Pembantu formulir: terkirim sekali saja, dan jawaban lambat tidak menarik pengguna yang sudah pindah.
import { el } from './dom.js';

// Fungsi yang berkata apakah halaman ini masih yang sedang tampil.
export function penandaHalaman(konteks) {
  let tampil = true;
  konteks.saatPindah(() => { tampil = false; });
  return () => tampil;
}

// `alasan()` mengembalikan teks kenapa belum bisa disimpan, atau null. Sesudah berhasil tombol
// tetap terkunci karena halamannya akan diganti.
export function formSimpan({ label, alasan, kirimkan, konteks }, ...isi) {
  let sedang = false;
  const tombol = el('button', { type: 'submit', class: 'tombol utama' });
  const segarkan = () => {
    const sebab = alasan();
    tombol.disabled = sedang || Boolean(sebab);
    tombol.textContent = sebab ?? label;
  };
  const simpan = async (kejadian) => {
    kejadian.preventDefault();
    if (sedang || alasan()) return;
    sedang = true;
    segarkan();
    try {
      await kirimkan();
    } catch (galat) {
      sedang = false;
      konteks.galat(galat);
      segarkan();
    }
  };
  const simpul = el('form', { novalidate: true, onsubmit: simpan }, ...isi);
  simpul.addEventListener('input', segarkan);
  segarkan();
  return { simpul, tombol };
}

// Tombol aksi di luar formulir, terkunci selama permintaannya berjalan.
export function tombolAksi(teks, kelas, kerja, konteks) {
  const tombol = el('button', { type: 'button', class: `tombol ${kelas}` }, teks);
  tombol.addEventListener('click', async () => {
    if (tombol.disabled) return;
    tombol.disabled = true;
    try {
      await kerja();
    } catch (galat) {
      konteks.galat(galat);
    }
    tombol.disabled = false;
  });
  return tombol;
}
