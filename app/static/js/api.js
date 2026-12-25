// Panggilan ke server. Semua kegagalan menjadi GalatApi berpesan ramah.
export class GalatApi extends Error {
  constructor(status, isi) {
    // Reimburse memakai `pesan`; Shelly memakai `detail`, yang bisa berupa daftar saat 422.
    const rinci = typeof isi?.detail === 'string' ? isi.detail : 'Terjadi kesalahan. Coba lagi.';
    super(isi?.pesan ?? rinci);
    this.status = status;
    this.isi = isi ?? {};
  }
}

// Pintu masuk dan keluar milik Shelly, satu tingkat di atas aplikasi ini.
const ALAMAT_MASUK = '../api/reimburse/login';
const ALAMAT_KELUAR = '../api/reimburse/logout';
const METODE_AMAN = ['GET', 'HEAD'];
const SESI_KOSONG = Object.freeze({ akun: null, admin: false, csrf: null, mode: null });
// Siapa yang masuk, diisi dari server. `csrf` null dan mode "lokal" di komputer sendiri.
let sesi = SESI_KOSONG;
let saatTerkunci = () => {};

export const sesiKini = () => sesi;

export function pantauTerkunci(fungsi) {
  saatTerkunci = fungsi;
}

// Hanya di mode server. 401: belum atau tidak lagi masuk. `tanpa_akses`: aksesnya dicabut.
function periksaTerkunci(status, isi) {
  if (sesi.mode === 'lokal') return;
  if (status === 401) {
    const sebab = sesi.mode ? 'habis' : 'belum';
    sesi = SESI_KOSONG;
    saatTerkunci({ sebab });
  } else if (status === 403 && isi?.tanpa_akses) {
    saatTerkunci({ sebab: 'dicabut', pesan: isi.pesan });
  }
}

const kepalaToken = () => (sesi.csrf ? { 'X-CSRF-Token': sesi.csrf } : {});

const denganToken = (opsi = {}) => (METODE_AMAN.includes(opsi.method ?? 'GET')
  ? opsi : { ...opsi, headers: { ...opsi.headers, ...kepalaToken() } });

const tidakTerjangkau = () => new GalatApi(0, { pesan: 'Server tidak terjangkau. Pastikan aplikasinya masih berjalan.' });

export const pesanGalat = (galat) => (galat instanceof GalatApi
  ? galat.message : 'Terjadi kesalahan di halaman. Muat ulang lalu coba lagi.');

async function minta(jalur, opsi) {
  let jawab;
  try {
    jawab = await fetch(jalur, opsi);
  } catch (galat) {
    console.warn('Server tidak terjangkau', galat);
    throw tidakTerjangkau();
  }
  return { jawab, isi: await jawab.json().catch(() => null) };
}

export async function api(jalur, opsi) {
  const { jawab, isi } = await minta(jalur, denganToken(opsi));
  periksaTerkunci(jawab.status, isi);
  if (!jawab.ok || isi === null) throw new GalatApi(jawab.status, isi);
  return isi;
}

export async function muatSesi() {
  sesi = await api('api/saya');
  return sesi;
}

// Galatnya ditangani formulir masuk sendiri, jadi 401 di sini bukan "sesi habis".
export async function masuk(username, password) {
  const { jawab, isi } = await minta(ALAMAT_MASUK, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!jawab.ok) throw new GalatApi(jawab.status, isi);
}

// Halaman dimuat ulang supaya tidak ada data atau antrean akun lama yang tersisa.
export async function keluar() {
  await kirim('POST', ALAMAT_KELUAR, {});
  location.replace('./');
}

export const kirim = (metode, jalur, isi) => api(jalur, {
  method: metode,
  headers: { 'Content-Type': 'application/json' },
  body: isi === undefined ? undefined : JSON.stringify(isi),
});

// XHR, bukan fetch: `saatTerkirim` dipanggil begitu foto sampai, sebelum server selesai membacanya.
export function unggahFoto(jalur, berkas, saatTerkirim) {
  const data = new FormData();
  data.append('foto', berkas);
  return new Promise((selesai, gagal) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', jalur);
    xhr.responseType = 'json';
    for (const [nama, nilai] of Object.entries(kepalaToken())) xhr.setRequestHeader(nama, nilai);
    xhr.upload.addEventListener('load', saatTerkirim);
    xhr.addEventListener('load', () => {
      periksaTerkunci(xhr.status, xhr.response);
      if (xhr.status >= 200 && xhr.status < 300 && xhr.response !== null) selesai(xhr.response);
      else gagal(new GalatApi(xhr.status, xhr.response));
    });
    xhr.addEventListener('error', () => gagal(tidakTerjangkau()));
    xhr.addEventListener('abort', () => gagal(tidakTerjangkau()));
    xhr.send(data);
  });
}
