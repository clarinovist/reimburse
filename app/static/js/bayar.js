// Halaman bukti reimburse: periksa, cocokkan dengan pengeluaran, tandai, batalkan.
import { api, kirim, sesiKini } from './api.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { pilihTab } from './beranda.js';
import {
  halamanLepas, judulLepas, jumlahkan, kalimatSelisih, namaKeluar, namaToko, nomorPembelian, ribuan, rupiah,
  tanggalPendek, uraiRupiah,
} from './format.js';

const fotoBukti = (bayar) => el('img', {
  class: 'foto-bukti', src: `api/foto/pembayaran/${bayar.id}`, alt: 'Foto bukti reimburse',
});

const kepalaBukti = () => el('div', {}, el('h1', {}, 'Bukti reimburse'), el('p', {}, 'Transfer dari kakak ke kamu'));

const kerangka = (kiri, kanan) => el('div', {},
  kepalaHalaman('Catat reimburse').simpul,
  el('main', { class: 'dua-kolom cocokkan' },
    el('section', { class: 'panel panel-bukti' }, kiri),
    el('section', { class: 'isian' }, el('div', { class: 'panel kartu' }, kanan))));

// Semua pengeluaran yang cocok dengan `saring`, beserta notanya (null untuk ongkir tanpa nota dan
// jasa), urut dari yang tertua.
function pengeluaranDari({ nota, ongkir }, saring) {
  const semua = [
    ...nota.flatMap((n) => n.pengeluaran.filter(saring).map((k) => ({ ...k, nota: n }))),
    ...ongkir.filter(saring).map((k) => ({ ...k, nota: null })),
  ];
  const kunci = (k) => k.tanggal ?? '9999';
  return [...semua].sort((a, b) => kunci(a).localeCompare(kunci(b)) || a.id - b.id);
}

const tujuanKeluar = (k) => (k.nota ? `#/nota/${k.nota.id}` : halamanLepas(k));

function infoKeluar(k) {
  const judul = k.nota ? namaToko(k.nota.toko) : `${judulLepas(k)}, tanpa nota`;
  const rinci = k.nota
    ? [nomorPembelian(k.nota), namaKeluar(k), tanggalPendek(k.tanggal)]
    : [k.penerima, k.catatan, tanggalPendek(k.tanggal)];
  return el('span', { class: 'info' },
    el('span', { class: 'toko' }, judul),
    el('span', { class: 'barang' }, rinci.filter(Boolean).join(', ')));
}

function formulirBukti(bayar) {
  const tanda = (nilai) => (nilai === null ? 'Tidak ada di foto, isi sendiri' : null);
  const nominal = bidang('Nominal (Rp)', {
    id: 'nominal', inputmode: 'numeric', class: 'tebal',
    value: bayar.nominal === null ? '' : ribuan(bayar.nominal),
  }, tanda(bayar.nominal));
  const tanggal = bidang('Tanggal', { id: 'tanggal', type: 'date', value: bayar.tanggal ?? '' }, tanda(bayar.tanggal));
  const catatan = bidang('Catatan (boleh kosong)', { id: 'catatan', value: bayar.catatan, maxlength: 500 });
  const baca = () => ({
    nominal: uraiRupiah(nominal.input.value), tanggal: tanggal.input.value,
    catatan: catatan.input.value.trim(),
  });
  const takTerbaca = bayar.nominal === null && bayar.tanggal === null
    ? el('p', { class: 'peringatan' }, 'Fotonya tersimpan, tapi tidak terbaca. Isi nominal dan tanggalnya sendiri.')
    : null;
  return { baca, kotak: [takTerbaca, el('div', { class: 'dua' }, nominal.kotak, tanggal.kotak), catatan.kotak] };
}

function saranUsul(usul, belum) {
  if (!belum.some((k) => k.layak)) {
    return 'Tidak ada pembayaran yang menunggu diganti. Simpan dulu nota yang sudah diunggah.';
  }
  if (!usul.pengeluaran_ids.length) return 'Tidak ada kombinasi yang pas otomatis. Centang sendiri yang diganti.';
  if (usul.ambigu) return 'Ada lebih dari satu kombinasi yang pas. Periksa lagi centangnya.';
  return 'Yang jumlahnya pas sudah dicentang. Kamu bisa mengubahnya.';
}

function hitungPilihan(isi, belum, pilihan) {
  const total = jumlahkan(belum.filter((k) => pilihan.includes(k.id)));
  const beda = (isi.nominal ?? 0) - total;
  let kalimat = kalimatSelisih(beda);
  let bisa = true;
  if (!isi.nominal || !isi.tanggal) [kalimat, bisa] = ['Lengkapi nominal dan tanggal', false];
  else if (!pilihan.length) [kalimat, bisa] = ['Centang pembayaran yang diganti', false];
  return { total, beda, kalimat, bisa };
}

// Yang belum layak (nota atau buktinya belum diperiksa) tidak bisa dicentang.
function barisBelumLayak(k) {
  return el('a', { class: 'centang', href: tujuanKeluar(k) }, infoKeluar(k),
    el('span', { class: 'tanda' }, k.diperiksa && k.nota ? 'Periksa dulu notanya' : 'Periksa dulu buktinya'));
}

function barisCentang(k, dicentang, ubah) {
  if (!k.layak) return barisBelumLayak(k);
  const kotak = el('input', { type: 'checkbox', checked: dicentang });
  const baris = el('label', { class: 'centang' }, kotak, infoKeluar(k), el('span', { class: 'angka' }, rupiah(k.nominal)));
  kotak.addEventListener('change', () => ubah(k.id, kotak.checked));
  return baris;
}

function kotakHasil(tandai) {
  const jumlah = el('div', {});
  const total = el('div', { class: 'total-besar' });
  const kalimat = el('strong', {});
  const tombol = el('button', { type: 'button', class: 'tombol utama', onclick: tandai });
  const simpul = el('div', { class: 'hasil', 'aria-live': 'polite' }, el('div', {}, jumlah, total, kalimat), tombol);
  const isi = (hasil, banyak) => {
    jumlah.textContent = `${banyak} pembayaran dipilih`;
    total.textContent = rupiah(hasil.total);
    kalimat.textContent = hasil.kalimat;
    tombol.disabled = !hasil.bisa;
    tombol.textContent = hasil.bisa && hasil.beda !== 0 ? 'Tetap tandai, catat selisih' : 'Tandai sudah direimburse';
    simpul.classList.toggle('beda', !hasil.bisa || hasil.beda !== 0);
  };
  return { simpul, isi, kunci: () => { tombol.disabled = true; } };
}

// "Clear" hanya bila semua pembelian yang tersangkut sudah beres; selain itu "Diganti".
async function layarSelesai(hasil, jumlah, konteks) {
  const [ringkasan, rinci] = await Promise.all(
    [api('api/ringkasan'), api(`api/pembayaran/${hasil.id}`)]);
  const selisih = hasil.selisih ? ` ${kalimatSelisih(hasil.selisih)}.` : '';
  const clear = rinci.nota.every((n) => n.status === 'sudah');
  const tab = rinci.ongkir.length || rinci.nota.some((n) => n.status === 'sudah') ? 'sudah' : 'belum';
  return el('main', { class: 'tengah panel' },
    el('div', { class: 'cap' }, clear ? 'Clear' : 'Diganti'),
    el('h1', {}, `${jumlah} pembayaran sudah diganti kakak`),
    el('p', {}, `Dari transfer ${rupiah(hasil.nominal)}.${selisih} Sisa yang belum direimburse ${rupiah(ringkasan.total_belum)}.`),
    el('a', { class: 'tombol utama', href: '#/', onclick: () => pilihTab(tab) }, 'Lihat di daftar'),
    sesiKini().admin
      ? el('button', { type: 'button', class: 'tombol garis', onclick: () => batalkan(hasil.id, konteks) }, 'Batalkan')
      : null);
}

async function batalkan(nomor, konteks) {
  try {
    await kirim('POST', `api/pembayaran/${nomor}/batal`);
    konteks.buka(`#/bayar/${nomor}`, 'Pasangan dibatalkan. Kembali jadi belum diganti.');
  } catch (galat) {
    konteks.galat(galat);
  }
}

async function hapusBukti(nomor, konteks) {
  if (!window.confirm('Hapus bukti reimburse ini beserta fotonya?')) return;
  try {
    await kirim('DELETE', `api/pembayaran/${nomor}`);
    konteks.buka('#/', 'Bukti reimburse dihapus.');
  } catch (galat) {
    konteks.galat(galat);
  }
}

const panelIsian = (bayar, bukti, konteks) => el('div', {},
  kepalaBukti(), fotoBukti(bayar), bukti.kotak,
  sesiKini().admin ? el('button', {
    type: 'button', class: 'tombol polos bahaya', onclick: () => hapusBukti(bayar.id, konteks),
  }, 'Hapus bukti reimburse') : null);

// Simpan dulu isian transfer, baru pasangkan.
async function kirimPasangan(nomor, bukti, pasangan) {
  await kirim('PUT', `api/pembayaran/${nomor}`, bukti);
  return kirim('POST', `api/pembayaran/${nomor}/pasang`, pasangan);
}

function pantauIsian(panel, konteks, saatKetik, saatSelesai) {
  panel.addEventListener('input', () => {
    konteks.kotor = true;
    saatKetik();
  });
  panel.addEventListener('change', saatSelesai);
}

function halamanCocokkan(bayar, belum, usulAwal, konteks) {
  let keadaan = { usul: usulAwal, pilihan: usulAwal.pengeluaran_ids, disentuh: false };
  let antre = Promise.resolve();
  const bukti = formulirBukti(bayar);
  const saran = el('p', {});
  const daftar = el('div', { class: 'daftar-centang' });
  const hasil = kotakHasil(() => tandai());
  const segarkan = () => hasil.isi(hitungPilihan(bukti.baca(), belum, keadaan.pilihan), keadaan.pilihan.length);
  const centang = (id, ya) => {
    const sisa = keadaan.pilihan.filter((x) => x !== id);
    keadaan = { ...keadaan, disentuh: true, pilihan: ya ? [...sisa, id] : sisa };
    segarkan();
  };
  const gambar = () => {
    saran.textContent = saranUsul(keadaan.usul, belum);
    daftar.replaceChildren(...belum.map((k) => barisCentang(k, keadaan.pilihan.includes(k.id), centang)));
    segarkan();
  };
  const simpanBukti = async () => {
    const isi = bukti.baca();
    if (!isi.nominal || !isi.tanggal) return;
    await kirim('PUT', `api/pembayaran/${bayar.id}`, isi);
    const usul = await api(`api/pembayaran/${bayar.id}/usulan`);
    keadaan = { ...keadaan, usul, pilihan: keadaan.disentuh ? keadaan.pilihan : usul.pengeluaran_ids };
    gambar();
  };
  const isiBukti = panelIsian(bayar, bukti, konteks);
  pantauIsian(isiBukti, konteks, segarkan, () => { antre = antre.then(simpanBukti).catch(konteks.galat); });
  const halaman = kerangka(isiBukti, [el('h2', {}, 'Untuk pembayaran yang mana?'), saran, daftar, hasil.simpul]);
  async function tandai() {
    hasil.kunci();
    const { beda } = hitungPilihan(bukti.baca(), belum, keadaan.pilihan);
    try {
      await antre;
      const isi = { pengeluaran_ids: keadaan.pilihan, terima_selisih: beda !== 0 };
      const terpasang = await kirimPasangan(bayar.id, bukti.baca(), isi);
      konteks.kotor = false;
      konteks.pesan('');
      const selesai = await layarSelesai(terpasang, isi.pengeluaran_ids.length, konteks);
      halaman.replaceChildren(kepalaHalaman('Selesai').simpul, selesai);
    } catch (galat) {
      if (galat.status === 409) konteks.muatUlang();
      konteks.galat(galat);
      segarkan();
    }
  }
  gambar();
  return halaman;
}

function halamanTerpasang(bayar, konteks) {
  const kiri = [kepalaBukti(), fotoBukti(bayar),
    el('div', { class: 'total-besar' }, rupiah(bayar.nominal)),
    el('p', {}, `${tanggalPendek(bayar.tanggal)}${bayar.catatan ? `. ${bayar.catatan}` : ''}`)];
  const daftar = pengeluaranDari(bayar, (k) => k.pembayaran_id === bayar.id)
    .map((k) => el('a', { class: 'centang', href: tujuanKeluar(k) },
      infoKeluar(k), el('span', { class: 'angka' }, rupiah(k.nominal))));
  const kanan = [
    el('h2', {}, `${bayar.jumlah_pengeluaran} pembayaran sudah diganti`),
    el('p', {}, `Jumlah yang diganti ${rupiah(bayar.total_terpasang)}. ${kalimatSelisih(bayar.selisih)}.`),
    el('div', { class: 'daftar-centang' }, daftar),
    sesiKini().admin ? el('button', {
      type: 'button', class: 'tombol garis',
      onclick: () => window.confirm('Batalkan pasangan transfer ini?') && batalkan(bayar.id, konteks),
    }, 'Batalkan') : null,
  ];
  return kerangka(kiri, kanan);
}

export async function halamanBayar(nomor, konteks) {
  const bayar = await api(`api/pembayaran/${nomor}`);
  if (bayar.jumlah_pengeluaran) return halamanTerpasang(bayar, konteks);
  const [nota, ongkir, jasa, usul] = await Promise.all(
    [api('api/nota'), api('api/ongkir'), api('api/jasa'), api(`api/pembayaran/${nomor}/usulan`)]);
  const belum = pengeluaranDari({ nota, ongkir: [...ongkir, ...jasa] }, (k) => !k.pembayaran_id);
  return halamanCocokkan(bayar, belum, usul, konteks);
}
