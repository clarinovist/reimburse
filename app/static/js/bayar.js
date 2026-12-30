// Halaman bukti reimburse: periksa, cocokkan dengan pengeluaran, tandai, batalkan.
import { api, kirim, sesiKini } from './api.js';
import { bidang, el, kepalaHalaman } from './dom.js';
import { pilihTab } from './beranda.js';
import {
  belumTertutup, halamanLepas, judulLepas, kalimatSelisih, kalimatTerpakai, namaKeluar, namaToko, nomorPembelian,
  ribuan, rupiah, sebagianDiganti, tanggalPendek, uraiRupiah,
} from './format.js';
import { alokasikan } from './hitung.js';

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
  if (!usul.pengeluaran_ids.length) {
    return 'Tidak ada kombinasi yang pas otomatis. Centang sendiri yang diganti; '
      + 'kalau uangnya kurang, sisanya tetap ditagih.';
  }
  if (usul.ambigu) return 'Ada lebih dari satu kombinasi yang pas. Centang sendiri yang diganti.';
  return 'Yang jumlahnya pas sudah dicentang. Kamu bisa mengubahnya.';
}

// Yang ambigu tidak dicentang: admin yang memilih.
const centangAwal = (usul) => (usul.ambigu ? [] : usul.pengeluaran_ids);

const kalimatPilihan = (beda) => (beda < 0
  ? `Transfer kurang ${rupiah(-beda)}, sisanya tetap ditagih` : kalimatSelisih(beda));

// `pilihan` menurut urutan centang; urutan itu juga yang dipakai server membagi uangnya.
function hitungPilihan(isi, belum, pilihan) {
  const dipilih = pilihan.map((id) => belum.find((k) => k.id === id)).filter(Boolean);
  const total = dipilih.reduce((jumlah, k) => jumlah + k.belum_diganti, 0);
  const beda = (isi.nominal ?? 0) - total;
  let kalimat = kalimatPilihan(beda);
  let bisa = true;
  if (!isi.nominal || !isi.tanggal) [kalimat, bisa] = ['Lengkapi nominal dan tanggal', false];
  else if (!pilihan.length) [kalimat, bisa] = ['Centang pembayaran yang diganti', false];
  const kurang = bisa && beda < 0;
  return { total, beda, kalimat, bisa, kurang, bagian: kurang ? alokasikan(dipilih, isi.nominal) : null };
}

// Keterangan di baris tercentang yang tidak tertutup penuh oleh transfer ini.
function teksKebagian(k, { bagian }) {
  const dapat = bagian?.get(k.id) ?? 0;
  if (!bagian || dapat === k.belum_diganti) return null;
  return dapat ? `Diganti ${rupiah(dapat)}, sisa ${rupiah(k.belum_diganti - dapat)}` : 'Belum kebagian';
}

// Yang belum layak (nota atau buktinya belum diperiksa) tidak bisa dicentang.
function barisBelumLayak(k) {
  return el('a', { class: 'centang', href: tujuanKeluar(k) }, infoKeluar(k),
    el('span', { class: 'tanda' }, k.diperiksa && k.nota ? 'Periksa dulu notanya' : 'Periksa dulu buktinya'));
}

// `tandai(hasil)` memperbarui keterangan barisnya mengikuti hitungan terbaru.
function barisCentang(k, dicentang, ubah) {
  if (!k.layak) return { simpul: barisBelumLayak(k), tandai: () => {} };
  const kotak = el('input', { type: 'checkbox', checked: dicentang });
  const info = infoKeluar(k);
  const kebagian = el('span', { class: 'tanda', hidden: true });
  if (k.sudah_diganti > 0) info.append(el('span', { class: 'barang' }, `sisa dari ${rupiah(k.nominal)}`));
  info.append(kebagian);
  const simpul = el('label', { class: 'centang' }, kotak, info,
    el('span', { class: 'angka' }, rupiah(k.belum_diganti)));
  kotak.addEventListener('change', () => ubah(k.id, kotak.checked));
  const tandai = (hasil) => {
    const teks = kotak.checked ? teksKebagian(k, hasil) : null;
    kebagian.textContent = teks ?? '';
    kebagian.hidden = !teks;
  };
  return { simpul, tandai };
}

function labelTombol({ bisa, beda }) {
  if (!bisa || beda === 0) return 'Tandai sudah direimburse';
  return beda < 0 ? 'Tandai, sisanya tetap ditagih' : 'Tetap tandai, catat selisih';
}

function kotakHasil(tandai) {
  const jumlah = el('div', {});
  const total = el('div', { class: 'total-besar' });
  const kalimat = el('strong', {});
  const petunjuk = el('div', { hidden: true });
  const tombol = el('button', { type: 'button', class: 'tombol utama', onclick: tandai });
  const simpul = el('div', { class: 'hasil', 'aria-live': 'polite' },
    el('div', {}, jumlah, total, kalimat, petunjuk), tombol);
  const isi = (hasil, banyak) => {
    jumlah.textContent = `${banyak} pembayaran dipilih`;
    total.textContent = rupiah(hasil.total);
    kalimat.textContent = hasil.kalimat;
    petunjuk.textContent = hasil.kurang ? 'Yang dicentang lebih dulu ditutup lebih dulu.' : '';
    petunjuk.hidden = !hasil.kurang;
    tombol.disabled = !hasil.bisa;
    tombol.textContent = labelTombol(hasil);
    simpul.classList.toggle('beda', !hasil.bisa || hasil.beda !== 0);
  };
  return { simpul, isi, kunci: () => { tombol.disabled = true; } };
}

const milikTransfer = (nomor) => (k) => k.penggantian.some((g) => g.pembayaran_id === nomor);

function kalimatSebagian(rinci, nomor) {
  const banyak = pengeluaranDari(rinci, milikTransfer(nomor)).filter(sebagianDiganti).length;
  return banyak ? ` ${banyak} di antaranya baru sebagian.` : '';
}

// "Clear" hanya bila transfernya cukup dan semua yang tersangkut sudah beres; selain itu
// "Diganti". `beda` = nominal transfer dikurangi jumlah yang dicentang.
async function layarSelesai(hasil, beda, konteks) {
  const [ringkasan, rinci] = await Promise.all(
    [api('api/ringkasan'), api(`api/pembayaran/${hasil.id}`)]);
  const selisih = beda ? ` ${kalimatPilihan(beda)}.` : '';
  const tersangkut = [...rinci.nota, ...rinci.ongkir];
  const clear = beda >= 0 && tersangkut.every((x) => x.status === 'sudah');
  const tab = tersangkut.some((x) => x.status === 'sudah') ? 'sudah' : 'belum';
  const sisa = `Sisa yang belum direimburse ${rupiah(ringkasan.total_belum)}.`;
  return el('main', { class: 'tengah panel' },
    el('div', { class: 'cap' }, clear ? 'Clear' : 'Diganti'),
    el('h1', {}, `${hasil.jumlah_pengeluaran} pembayaran sudah diganti kakak`),
    el('p', {}, `Dari transfer ${rupiah(hasil.nominal)}.${selisih}${kalimatSebagian(rinci, hasil.id)} ${sisa}`),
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

// Urutan centang: yang dicentang ulang pindah ke paling akhir.
function setelahCentang(pilihan, id, ya) {
  const lain = pilihan.filter((x) => x !== id);
  return ya ? [...lain, id] : lain;
}

function gambarBaris(daftar, belum, pilihan, ubah) {
  const baris = belum.map((k) => barisCentang(k, pilihan.includes(k.id), ubah));
  daftar.replaceChildren(...baris.map((b) => b.simpul));
  return baris;
}

async function tampilkanSelesai(halaman, terpasang, beda, konteks) {
  konteks.kotor = false;
  konteks.pesan('');
  const selesai = await layarSelesai(terpasang, beda, konteks);
  halaman.replaceChildren(kepalaHalaman('Selesai').simpul, selesai);
}

function halamanCocokkan(bayar, belum, usulAwal, konteks) {
  let keadaan = { usul: usulAwal, pilihan: centangAwal(usulAwal), disentuh: false };
  let antre = Promise.resolve();
  let baris = [];
  const bukti = formulirBukti(bayar);
  const saran = el('p', {});
  const daftar = el('div', { class: 'daftar-centang' });
  const hasil = kotakHasil(() => tandai());
  const segarkan = () => {
    const hitung = hitungPilihan(bukti.baca(), belum, keadaan.pilihan);
    hasil.isi(hitung, keadaan.pilihan.length);
    baris.forEach((b) => b.tandai(hitung));
  };
  const centang = (id, ya) => {
    keadaan = { ...keadaan, disentuh: true, pilihan: setelahCentang(keadaan.pilihan, id, ya) };
    segarkan();
  };
  const gambar = () => {
    saran.textContent = saranUsul(keadaan.usul, belum);
    baris = gambarBaris(daftar, belum, keadaan.pilihan, centang);
    segarkan();
  };
  const simpanBukti = async () => {
    const isi = bukti.baca();
    if (!isi.nominal || !isi.tanggal) return;
    await kirim('PUT', `api/pembayaran/${bayar.id}`, isi);
    const usul = await api(`api/pembayaran/${bayar.id}/usulan`);
    keadaan = { ...keadaan, usul, pilihan: keadaan.disentuh ? keadaan.pilihan : centangAwal(usul) };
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
      await tampilkanSelesai(halaman, await kirimPasangan(bayar.id, bukti.baca(), isi), beda, konteks);
    } catch (galat) {
      if (galat.status === 409) konteks.muatUlang();
      konteks.galat(galat);
      segarkan();
    }
  }
  gambar();
  return halaman;
}

// Yang tampil hanya bagian dari transfer ini.
function barisTerpasang(k, nomor) {
  const { nominal } = k.penggantian.find((g) => g.pembayaran_id === nomor);
  const info = infoKeluar(k);
  if (nominal < k.nominal) info.append(el('span', { class: 'barang' }, `dari ${rupiah(k.nominal)}`));
  return el('a', { class: 'centang', href: tujuanKeluar(k) }, info,
    el('span', { class: 'angka' }, rupiah(nominal)));
}

function halamanTerpasang(bayar, konteks) {
  const kiri = [kepalaBukti(), fotoBukti(bayar),
    el('div', { class: 'total-besar' }, rupiah(bayar.nominal)),
    el('p', {}, `${tanggalPendek(bayar.tanggal)}${bayar.catatan ? `. ${bayar.catatan}` : ''}`)];
  const daftar = pengeluaranDari(bayar, milikTransfer(bayar.id))
    .map((k) => barisTerpasang(k, bayar.id));
  const kanan = [
    el('h2', {}, `${bayar.jumlah_pengeluaran} pembayaran sudah diganti`),
    el('p', {}, `Jumlah yang diganti ${rupiah(bayar.total_terpasang)}. ${kalimatTerpakai(bayar.selisih)}.`),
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
  const belum = pengeluaranDari({ nota, ongkir: [...ongkir, ...jasa] }, belumTertutup);
  return halamanCocokkan(bayar, belum, usul, konteks);
}
