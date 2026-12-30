// Saldo deposit per supplier: kartu dan daftar di beranda, dan riwayat di halaman supplier.
import { barisRingkas, el } from './dom.js';
import { nomorPembelian, rupiah, tanggalPendek } from './format.js';

export const kartuPegang = (supplier, keterangan) => el('section', { class: 'kartu-titipan' },
  el('h2', {}, 'Uang kakak yang kamu pegang'),
  el('div', { class: 'angka-besar' }, rupiah(supplier.pegang)),
  el('p', {}, keterangan),
  el('a', { class: 'tombol utama lebar', href: `#/unggah/deposit/${supplier.id}/keluar` }, 'Teruskan ke supplier'));

const barisSupplier = (supplier) => barisRingkas({
  href: `#/pemasok/${supplier.id}`,
  judul: supplier.nama,
  keterangan: 'Ketuk untuk lihat riwayatnya',
  angka: rupiah(supplier.saldo),
  tanda: supplier.belum_diperiksa ? el('span', { class: 'tanda' }, 'Ada bukti yang belum diperiksa') : null,
});

export const daftarSaldo = (semua) => el('section', { class: 'panel daftar-saldo', 'aria-label': 'Saldo deposit' },
  el('h2', {}, 'Saldo deposit'), semua.map(barisSupplier));

// Uang dari kakak tidak mengubah saldo, jadi angkanya tanpa tanda.
const ARAH = {
  masuk: { judul: 'Uang masuk', dari: 'Kakak ke kamu', tanda: '' },
  keluar: { judul: 'Transfer ke supplier', dari: 'Kamu ke supplier', tanda: '+ ' },
};

function barisUang(uang) {
  const { judul, dari, tanda } = ARAH[uang.arah];
  return barisRingkas({
    href: `#/uang/${uang.id}`,
    judul,
    keterangan: `${dari}, ${tanggalPendek(uang.tanggal)}`,
    angka: uang.nominal === null ? 'Belum diisi' : `${tanda}${rupiah(uang.nominal)}`,
    tanda: uang.diperiksa ? null : el('span', { class: 'tanda' }, 'Belum diperiksa, belum dihitung'),
    kelas: 'riwayat-uang',
  });
}

const barisPotongan = (nota) => barisRingkas({
  href: `#/nota/${nota.id}`,
  judul: nomorPembelian(nota),
  keterangan: `Potong deposit, ${tanggalPendek(nota.tanggal)}`,
  angka: `- ${rupiah(nota.potong_deposit)}`,
  kelas: 'riwayat-uang',
});

const barisSaldoAwal = (supplier) => barisRingkas({
  judul: 'Saldo awal',
  keterangan: `Diisi sendiri, ${tanggalPendek(supplier.tanggal_saldo_awal)}`,
  angka: `+ ${rupiah(supplier.saldo_awal)}`,
  kelas: 'riwayat-uang',
});

// Terbaru dulu; yang belum bertanggal dianggap paling baru. Di hari yang sama: potongan,
// uang, lalu saldo awal.
function susunRiwayat(supplier) {
  const butir = [
    ...supplier.nota.map((n) => ({ tanggal: n.tanggal, urut: 2, id: n.id, baris: () => barisPotongan(n) })),
    ...supplier.uang.map((u) => ({ tanggal: u.tanggal, urut: 1, id: u.id, baris: () => barisUang(u) })),
    ...(supplier.saldo_awal
      ? [{ tanggal: supplier.tanggal_saldo_awal, urut: 0, id: 0, baris: () => barisSaldoAwal(supplier) }] : []),
  ];
  const kunci = (b) => b.tanggal ?? '9999';
  return [...butir].sort((a, b) => kunci(b).localeCompare(kunci(a)) || b.urut - a.urut || b.id - a.id);
}

export function riwayatSaldo(supplier) {
  const butir = susunRiwayat(supplier);
  return el('section', { class: 'bagian', 'aria-label': 'Riwayat' }, el('h2', {}, 'Riwayat'),
    butir.length ? butir.map((b) => b.baris()) : el('p', { class: 'keterangan' }, 'Belum ada apa-apa di sini.'));
}
