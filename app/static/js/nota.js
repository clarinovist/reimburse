// Halaman satu pembelian: periksa nota, rincian, form bukti bayar dan ongkir, serta layar unggahnya di satu tempat,
// supaya isian nota yang belum disimpan tetap ada saat berpindah.
import { GalatApi, api, kirim } from './api.js';
import { dengar } from './antrean.js';
import { el, kepalaHalaman } from './dom.js';
import { pilihTab } from './beranda.js';
import { panelFoto } from './foto.js';
import { formulirPeriksa } from './periksa.js';
import { rinciPembelian } from './rinci.js';
import { JUDUL, formPengeluaran, opsiUnggah } from './pengeluaran.js';
import { layarUnggah } from './unggah.js';

// Bukti reimburse yang menyangkut pembelian ini, urut dari yang lama.
async function muatBayar(nota) {
  const ids = new Set(nota.pengeluaran.flatMap((k) => k.penggantian.map((g) => g.pembayaran_id)));
  if (!ids.size) return [];
  const semua = await api('api/pembayaran');
  return semua.filter((b) => ids.has(b.id)).reverse();
}

async function muatData(nomor) {
  const [semua, pemasok] = await Promise.all([api('api/nota'), api('api/pemasok')]);
  const nota = semua.find((n) => n.id === nomor);
  if (!nota) throw new GalatApi(404, { pesan: 'Pembelian tidak ditemukan.' });
  return { nota, semua, pemasok, bayar: await muatBayar(nota) };
}

function kerangka() {
  const foto = panelFoto();
  const [periksa, rinci, isianKeluar, unggah] = [el('div', {}), el('div', {}), el('div', {}), el('div', {})];
  const utama = el('main', { class: 'dua-kolom' }, foto.simpul,
    el('section', { class: 'isian' }, periksa, rinci, isianKeluar));
  const tampil = (wadah) => {
    for (const satu of [periksa, rinci, isianKeluar, unggah]) satu.hidden = satu !== wadah;
    utama.hidden = wadah === unggah;
    window.scrollTo(0, 0);
  };
  return { foto, periksa, rinci, isianKeluar, unggah, utama, tampil };
}

// Kerangka halaman beserta kepalanya; `ganti` memilih bagian mana yang tampil.
function bingkai() {
  const bagian = kerangka();
  let mundur = null;
  const kepala = kepalaHalaman('Pembelian', () => Boolean(mundur) && (mundur(), true));
  const ganti = (wadah, judul, kembali = null) => {
    mundur = kembali;
    kepala.ubahJudul(judul);
    bagian.tampil(wadah);
  };
  return { bagian, kepala, ganti };
}

// `ruang`: baca() dan ubah() untuk {data, formulir}, aksi() untuk semua aksi halaman ini.
function aksiData({ baca, ubah, aksi, konteks }) {
  const tampilkanDiFormulir = (nota) => baca().formulir?.perbaruiNota(nota);
  return {
    perbarui: (nota) => {
      ubah({ data: { ...baca().data, nota } });
      tampilkanDiFormulir(nota);
    },
    muat: async () => {
      const data = await muatData(baca().data.nota.id);
      ubah({ data });
      tampilkanDiFormulir(data.nota);
    },
    tersimpan: (nota, semua) => {
      if (!baca().data.nota.diperiksa) pilihTab('belum');
      ubah({ data: { ...baca().data, nota, semua }, formulir: null });
      konteks.kotor = false;
      aksi().rinci();
      // Total yang berubah bisa mengecilkan potongan, jadi saldo supplier ikut berubah.
      if (baca().data.pemasok.length) aksi().segarkanSaldo().catch(konteks.galat);
    },
  };
}

// Menggambar ulang hanya bila rincian masih tampil, supaya isian di form lain tidak hilang.
function aksiDeposit({ baca, ubah, aksi, bagian }) {
  const gambarUlang = () => bagian.rinci.hidden || aksi().rinci();
  return {
    segarkanSaldo: async () => {
      const pemasok = await api('api/pemasok');
      ubah({ data: { ...baca().data, pemasok } });
      gambarUlang();
    },
    potong: async (pemasokId) => {
      aksi().perbarui(await kirim('PUT', `api/nota/${baca().data.nota.id}/deposit`, { pemasok_id: pemasokId }));
      await aksi().muat();
      gambarUlang();
    },
  };
}

function aksiTampil({ baca, ubah, aksi, konteks, bagian, ganti }) {
  return {
    rinci: (lihat = 'nota') => {
      bagian.rinci.replaceChildren(rinciPembelian(baca().data, aksi(), konteks));
      ganti(bagian.rinci, 'Pembelian');
      bagian.foto.tampil(baca().data, lihat, true);
    },
    periksa: () => {
      if (!baca().formulir) {
        const formulir = formulirPeriksa(baca().data, aksi(), konteks);
        ubah({ formulir });
        bagian.periksa.replaceChildren(formulir.simpul);
      }
      baca().formulir.perbaruiNota(baca().data.nota);
      ganti(bagian.periksa, 'Periksa nota');
      bagian.foto.tampil(baca().data, 'nota', false);
    },
  };
}

function aksiDokumen({ baca, aksi, konteks, bagian, ganti }) {
  // Baru pindah setelah data terbaru dimuat, dan hanya bila masih menunggu di layar unggah.
  const sesudahUnggah = (jenis, asal) => (butir) => aksi().muat().then(() => {
    if (bagian.unggah.hidden || !bagian.unggah.isConnected) return;
    konteks.pesan(butir.pesan ?? '', Boolean(butir.pesan));
    if (jenis === 'surat_jalan') aksi().rinci(jenis);
    else aksi().keluar(jenis, butir.hasil.pengeluaran_id, asal);
  }).catch(konteks.galat);
  return {
    // Form bukti bayar atau ongkir; `id` null hanya untuk ongkir tunai baru.
    keluar: (jenis, id, asal) => {
      const { data } = baca();
      const item = data.nota.pengeluaran.find((k) => (id ? k.id === id : k.jenis === jenis)) ?? null;
      bagian.isianKeluar.replaceChildren(formPengeluaran(data.nota, { jenis, item }, {
        perbarui: aksi().perbarui, kembali: () => aksi()[asal](), unggah: () => aksi().unggah(jenis, asal),
      }, konteks));
      ganti(bagian.isianKeluar, JUDUL[jenis], () => aksi()[asal]());
      bagian.foto.tampil(data, item?.ada_foto ? `k${item.id}` : 'nota', false);
    },
    unggah: (jenis, asal) => {
      const opsi = opsiUnggah(baca().data.nota, jenis, {
        kembali: () => aksi()[asal](),
        tunai: () => aksi().keluar('ongkir', null, asal),
        selesai: sesudahUnggah(jenis, asal),
      });
      bagian.unggah.replaceChildren(layarUnggah(opsi, konteks));
      ganti(bagian.unggah, opsi.judul, () => aksi()[asal]());
    },
  };
}

// Unggahan yang selesai saat sudah kembali ke rincian ikut ditampilkan.
function pantauUnggahan({ baca, aksi, konteks, bagian }) {
  konteks.saatPindah(dengar(({ kunci, status }) => {
    if (status !== 'siap' || !kunci.startsWith(`${baca().data.nota.id}:`) || bagian.rinci.hidden) return;
    aksi().muat().then(() => bagian.rinci.hidden || aksi().rinci()).catch(konteks.galat);
  }));
}

function halamanPembelian(awal, konteks) {
  let keadaan = { data: awal, formulir: null };
  const { bagian, kepala, ganti } = bingkai();
  let aksi = null;
  const ruang = {
    baca: () => keadaan,
    ubah: (perubahan) => { keadaan = { ...keadaan, ...perubahan }; },
    aksi: () => aksi,
    konteks, bagian, ganti,
  };
  aksi = { ...aksiData(ruang), ...aksiDeposit(ruang), ...aksiTampil(ruang), ...aksiDokumen(ruang) };
  pantauUnggahan(ruang);
  if (awal.nota.diperiksa) aksi.rinci();
  else aksi.periksa();
  return el('div', {}, kepala.simpul, bagian.utama, el('main', { class: 'wadah-unggah' }, bagian.unggah));
}

export async function halamanNota(nomor, konteks) {
  return halamanPembelian(await muatData(nomor), konteks);
}
