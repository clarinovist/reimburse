// Daftar supplier dengan formulir tambah, dan halaman satu supplier.
import { api, kirim } from './api.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { ribuan, rupiah, uraiRupiah } from './format.js';
import { formSimpan, penandaHalaman } from './formulir.js';
import { daftarSaldo, kartuPegang, riwayatSaldo } from './saldo.js';

function alasanBelumBisa({ nama, saldo_awal: saldoAwal, tanggal_saldo_awal: tanggal }) {
  if (!nama) return 'Isi nama supplier dulu';
  return saldoAwal && !tanggal ? 'Isi tanggal saldo awal' : null;
}

// `supplier` null untuk menambah; `tersimpan(hasil)` hanya dipanggil bila halamannya masih tampil.
function formulirPemasok(supplier, { label, judul, tersimpan }, konteks) {
  const tampil = penandaHalaman(konteks);
  const nama = bidang('Nama supplier',
    { id: 'nama-pemasok', maxlength: 200, autocomplete: 'off', value: supplier?.nama ?? '' });
  const saldo = bidang('Saldo awal (Rp, boleh kosong)', {
    id: 'saldo-awal', inputmode: 'numeric', class: 'tebal',
    value: supplier?.saldo_awal ? ribuan(supplier.saldo_awal) : '',
  });
  const tanggal = bidang('Tanggal saldo awal',
    { id: 'tanggal-saldo', type: 'date', value: supplier?.tanggal_saldo_awal ?? '' });
  const baca = () => ({
    nama: nama.input.value.trim(), saldo_awal: uraiRupiah(saldo.input.value) ?? 0,
    tanggal_saldo_awal: tanggal.input.value || null,
  });
  const kirimkan = async () => {
    const hasil = await (supplier
      ? kirim('PUT', `api/pemasok/${supplier.id}`, baca()) : kirim('POST', 'api/pemasok', baca()));
    if (tampil()) tersimpan(hasil);
    else konteks.pesan('Supplier tersimpan.');
  };
  const { simpul, tombol } = formSimpan({ label, alasan: () => alasanBelumBisa(baca()), kirimkan, konteks },
    el('h2', {}, judul), nama.kotak, saldo.kotak, tanggal.kotak,
    el('p', { class: 'keterangan' }, 'Deposit yang sudah ada di supplier sebelum dicatat di sini. Tidak ditagih.'));
  simpul.append(el('div', { class: 'deret-tombol' }, tombol));
  return simpul;
}

const halaman = (kepala, ...isi) => el('div', {}, kepala.simpul, el('main', { class: 'sempit' }, ...isi));

export async function halamanDaftarPemasok(konteks) {
  const semua = await api('api/pemasok');
  const tambah = formulirPemasok(null, {
    label: 'Tambah supplier', judul: 'Supplier baru',
    tersimpan: (hasil) => konteks.buka(`#/pemasok/${hasil.id}`, 'Supplier ditambahkan.'),
  }, konteks);
  return halaman(kepalaHalaman('Supplier'),
    el('h1', {}, 'Deposit ke supplier'),
    semua.length ? daftarSaldo(semua) : el('p', {}, 'Belum ada supplier. Tambahkan dulu di bawah.'),
    el('section', { class: 'isian' }, tambah));
}

const kartuSaldo = (supplier) => el('section', { class: 'kartu-angka' },
  el('h2', {}, 'Saldo deposit'), el('div', { class: 'angka-besar' }, rupiah(supplier.saldo)),
  el('p', {}, 'Yang masih bisa dipotong untuk nota berikutnya.'));

const kartuTalangan = (supplier) => el('section', { class: 'kartu-titipan' },
  el('h2', {}, 'Kamu talangi dulu'), el('div', { class: 'angka-besar' }, rupiah(supplier.talangan)),
  el('p', {}, 'Ikut dihitung di Belum direimburse sampai uang masuk dari kakak dicatat.'));

// Selama ada uang yang dipegang, tombol utamanya "Teruskan ke supplier" di kartunya.
const tombolUang = (supplier) => el('div', { class: 'deret-tombol' },
  el('a', { class: `tombol${supplier.pegang > 0 ? '' : ' utama'}`, href: `#/unggah/deposit/${supplier.id}/masuk` }, 'Uang masuk dari kakak'),
  el('a', { class: 'tombol', href: `#/unggah/deposit/${supplier.id}/keluar` }, 'Transfer ke supplier'));

// Formulir ubah baru dibuat saat diminta.
function bagianUbah(supplier, konteks) {
  const wadah = el('section', { class: 'isian' });
  const buka = el('button', { type: 'button', class: 'tombol garis' }, 'Ubah nama atau saldo awal');
  buka.addEventListener('click', () => {
    wadah.replaceChildren(formulirPemasok(supplier, {
      label: 'Simpan perubahan', judul: 'Ubah supplier',
      tersimpan: () => konteks.buka(`#/pemasok/${supplier.id}`, 'Tersimpan.'),
    }, konteks));
  });
  wadah.append(buka);
  return wadah;
}

export async function halamanPemasok(nomor, konteks) {
  const supplier = await api(`api/pemasok/${nomor}`);
  return halaman(kepalaHalaman('Supplier'),
    el('h1', {}, supplier.nama),
    kartuSaldo(supplier),
    supplier.pegang > 0 ? kartuPegang(supplier, 'Belum diteruskan ke supplier.') : null,
    supplier.talangan > 0 ? kartuTalangan(supplier) : null,
    tombolUang(supplier),
    riwayatSaldo(supplier),
    bagianUbah(supplier, konteks));
}
