// Panggilan ke server. Semua kegagalan menjadi GalatApi berpesan ramah.
export class GalatApi extends Error {
  constructor(status, isi) {
    super(isi?.pesan ?? 'Terjadi kesalahan. Coba lagi.');
    this.status = status;
    this.isi = isi ?? {};
  }
}

const METODE_AMAN = ['GET', 'HEAD'];
// Siapa yang masuk, diisi sekali dari server. `csrf` null dan mode "lokal" di komputer sendiri.
let sesi = { akun: null, admin: false, csrf: null, mode: null, khusus: false };

export const sesiKini = () => sesi;

// 401 hanya terjadi di mode server: kembali ke halaman Shelly untuk masuk lagi.
function periksaSesiHabis(status) {
  if (status === 401 && sesi.mode !== 'lokal') location.assign('../');
}

const kepalaToken = () => (sesi.csrf ? { 'X-CSRF-Token': sesi.csrf } : {});

const denganToken = (opsi = {}) => (METODE_AMAN.includes(opsi.method ?? 'GET')
  ? opsi : { ...opsi, headers: { ...opsi.headers, ...kepalaToken() } });

const tidakTerjangkau = () => new GalatApi(0, { pesan: 'Server tidak terjangkau. Pastikan aplikasinya masih berjalan.' });

export const pesanGalat = (galat) => (galat instanceof GalatApi
  ? galat.message : 'Terjadi kesalahan di halaman. Muat ulang lalu coba lagi.');

export async function api(jalur, opsi) {
  let jawab;
  try {
    jawab = await fetch(jalur, denganToken(opsi));
  } catch (galat) {
    console.warn('Server tidak terjangkau', galat);
    throw tidakTerjangkau();
  }
  const isi = await jawab.json().catch(() => null);
  periksaSesiHabis(jawab.status);
  if (!jawab.ok || isi === null) throw new GalatApi(jawab.status, isi);
  return isi;
}

export async function muatSesi() {
  sesi = await api('api/saya');
  return sesi;
}

// Sesi milik Shelly, jadi keluarnya juga lewat Shelly.
export async function keluar() {
  await kirim('POST', '../api/logout', {});
  location.assign('../');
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
      periksaSesiHabis(xhr.status);
      if (xhr.status >= 200 && xhr.status < 300 && xhr.response !== null) selesai(xhr.response);
      else gagal(new GalatApi(xhr.status, xhr.response));
    });
    xhr.addEventListener('error', () => gagal(tidakTerjangkau()));
    xhr.addEventListener('abort', () => gagal(tidakTerjangkau()));
    xhr.send(data);
  });
}
