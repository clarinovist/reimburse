// Antrean unggah. Terpisah dari tampilan, jadi tetap jalan bila layarnya ditinggalkan.
// Satu tujuan diunggah berurutan; gagal satu tidak menghentikan yang lain.
import { pesanGalat, unggahFoto } from './api.js';

let semua = [];
let nomor = 0;
const pendengar = new Set();
const rantai = new Map();

export const butirUntuk = (kunci) => semua.filter((b) => b.kunci === kunci);

export function dengar(fungsi) {
  pendengar.add(fungsi);
  return () => pendengar.delete(fungsi);
}

function siarkan(butir) {
  for (const fungsi of [...pendengar]) {
    try {
      fungsi(butir);
    } catch (galat) {
      console.warn('Tampilan unggah gagal disegarkan', galat);
    }
  }
}

function ubah(id, isi) {
  semua = semua.map((b) => (b.id === id ? { ...b, ...isi } : b));
  const baru = semua.find((b) => b.id === id);
  siarkan(baru);
  return baru;
}

async function kirim(id) {
  const butir = ubah(id, { status: 'mengunggah', pesan: null });
  try {
    const hasil = await unggahFoto(butir.jalur, butir.berkas, () => ubah(id, { status: 'membaca' }));
    ubah(id, { status: 'siap', hasil, pesan: hasil.pesan ?? null });
  } catch (galat) {
    console.warn(galat);
    const ganda = galat.status === 409 && Boolean(galat.isi?.dipakai);
    ubah(id, { status: ganda ? 'ganda' : 'gagal', pesan: pesanGalat(galat), pemakai: ganda ? galat.isi : null });
  }
}

function antrekan({ id, kunci }) {
  const sebelum = rantai.get(kunci) ?? Promise.resolve();
  rantai.set(kunci, sebelum.then(() => kirim(id)));
}

// `tujuan`: kunci, jalur, jenis, judul.
export function tambah(tujuan, berkas) {
  const baru = berkas.map((satu) => {
    nomor += 1;
    const { kunci, jalur, jenis, judul } = tujuan;
    return { id: nomor, kunci, jalur, jenis, judul, berkas: satu, gambar: URL.createObjectURL(satu), status: 'menunggu' };
  });
  semua = [...semua, ...baru];
  baru.forEach((b) => {
    siarkan(b);
    antrekan(b);
  });
}

export function cobaLagi(id) {
  antrekan(ubah(id, { status: 'menunggu', pesan: null }));
}

// Saat layar unggah dibuka lagi, yang sudah beres dibuang; yang berjalan dan yang gagal tetap ada.
export function bersihkan(kunci) {
  const beres = (b) => b.kunci === kunci && (b.status === 'siap' || b.status === 'ganda');
  semua.filter(beres).forEach((b) => URL.revokeObjectURL(b.gambar));
  semua = semua.filter((b) => !beres(b));
}
