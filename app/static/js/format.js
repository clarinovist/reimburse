// Format tampilan dan pembacaan isian. Tanpa DOM.
const BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const POLA_RIBUAN = /^[1-9]\d{0,2}(\.\d{3})+$/;
const POLA_BANYAK = /^\d{1,9}(\.\d{1,6})?$/;

export const ribuan = (angka) => String(angka).replace(/\B(?=(\d{3})+(?!\d))/g, '.');

export const rupiah = (angka) => (angka === null ? 'Belum diisi' : `Rp${ribuan(angka)}`);

export const namaToko = (toko) => toko || 'Tanpa nama toko';

// Judul dan halaman pengeluaran tanpa nota: ongkir atau jasa.
export const judulLepas = (k) => (k.jenis === 'jasa' ? k.nama || 'Jasa' : 'Ongkir');
export const halamanLepas = (k) => `#/${k.jenis === 'jasa' ? 'jasa' : 'ongkir'}/${k.id}`;

export const namaBarang = (nota) => nota.rincian.map((b) => b.nama).filter(Boolean).join(', ');

export const jumlahkan = (daftar) => daftar.reduce((jumlah, k) => jumlah + (k.nominal ?? 0), 0);

// Sudah diganti walau baru sebagian: terkunci.
export const adaPenggantian = (k) => k.sudah_diganti > 0;

// Belum tertutup penuh, termasuk yang belum bernominal.
export const belumTertutup = (k) => k.nominal === null || k.sudah_diganti < k.nominal;

export const sebagianDiganti = (k) => adaPenggantian(k) && belumTertutup(k);

// Untuk pengeluaran yang sudah ada penggantinya.
export const kalimatDiganti = (k) => (belumTertutup(k)
  ? `Diganti sebagian ${rupiah(k.sudah_diganti)}, sisa ${rupiah(k.belum_diganti)}`
  : `Sudah diganti ${tanggalPendek(k.tanggal_reimburse)}`);

export const nomorPembelian = (nota) => `Pembelian ${nota.id}`;

export const folderPembelian = (nota) => `pembelian/${String(nota.id).padStart(4, '0')}`;

// Yang sudah tertutup ke toko: uang dari pengguna ditambah potongan deposit.
export const sudahDibayar = (nota) => nota.dibayar + (nota.potong_deposit ?? 0);

// Nota yang lunas lewat deposit dan tidak pernah ada yang diganti kakak.
export const lewatDeposit = (nota) => nota.status === 'sudah' && nota.potong_deposit > 0 && !nota.sudah_diganti;

// Bukti bayar yang diunggah, tanpa pengeluaran otomatis.
export const buktiBayar = (nota) => nota.pengeluaran.filter((k) => k.jenis === 'bayar' && !k.otomatis);

// Kekurangan ke toko yang layak ditampilkan; 0 selama masih ada bukti bayar yang belum diperiksa.
export function kurangKeToko(nota) {
  const menunggu = buktiBayar(nota).some((k) => !k.diperiksa);
  return !nota.diperiksa || nota.lunas || menunggu ? 0 : Math.max(nota.sisa ?? 0, 0);
}

export const ongkirNota = (nota) => nota.pengeluaran.find((k) => k.jenis === 'ongkir') ?? null;

export function namaKeluar(k) {
  if (k.jenis === 'ongkir') return 'ongkir';
  return k.otomatis ? 'total nota' : `bayar ke-${k.urutan}`;
}

// "Belum", "Sebagian", atau tanggal reimburse terakhir bila sudah semua.
export function kapanDiganti(nota) {
  if (lewatDeposit(nota)) return 'Dari deposit';
  if (nota.status === 'sudah') return tanggalPendek(nota.tanggal_reimburse);
  return nota.sudah_diganti > 0 ? 'Sebagian' : 'Belum';
}

export function kalimatSelisih(selisih) {
  if (selisih === 0) return 'Pas dengan nominal transfer';
  return selisih > 0 ? `Transfer lebih ${rupiah(selisih)}` : `Transfer kurang ${rupiah(-selisih)}`;
}

// Untuk transfer yang sudah dipasang: bisa saja ada yang baru tertutup sebagian.
export const kalimatTerpakai = (selisih) => (selisih === 0 ? 'Uangnya terpakai semua' : kalimatSelisih(selisih));

export function tanggalPendek(teks, kosong = 'Tanpa tanggal') {
  if (!teks) return kosong;
  const [tahun, bulan, hari] = teks.split('-').map(Number);
  const pendek = `${hari} ${BULAN[bulan - 1]}`;
  return tahun === new Date().getFullYear() ? pendek : `${pendek} ${tahun}`;
}

// Tanggal menurut jam perangkat, bukan UTC.
export function tanggalLokal(kini = new Date()) {
  const dua = (angka) => String(angka).padStart(2, '0');
  return `${kini.getFullYear()}-${dua(kini.getMonth() + 1)}-${dua(kini.getDate())}`;
}

// "385.000" atau "385.000,00" menjadi 385000; kosong menjadi null.
export function uraiRupiah(teks) {
  const angka = teks.trim().replace(/,\d{0,2}$/, '').replace(/\D/g, '');
  return angka ? Number(angka) : null;
}

// '' bila kosong, null bila tidak sah, selain itu desimal bertitik ("5776.99").
export function uraiBanyak(teks) {
  const rapat = teks.replace(/\s/g, '');
  if (!rapat) return '';
  let angka = rapat;
  if (rapat.includes(',')) angka = rapat.replace(/\./g, '').replace(',', '.');
  else if (POLA_RIBUAN.test(rapat)) angka = rapat.replace(/\./g, '');
  return POLA_BANYAK.test(angka) && Number(angka) > 0 ? angka : null;
}

export function tampilBanyak(teks) {
  if (!teks) return '';
  const [bulat, pecahan] = teks.split('.');
  return pecahan ? `${ribuan(bulat)},${pecahan}` : ribuan(bulat);
}

export function kalimatPeringatan({ jenis, pesan, baris, hasil, tertulis, beda }) {
  if (jenis === 'tanggal') return `${pesan}.`;
  if (jenis === 'lebih') return `${pesan}, beda ${rupiah(beda)}.`;
  const awal = baris === null
    ? `Jumlah rincian ${ribuan(hasil)}, total di nota ${ribuan(tertulis)}`
    : `Baris ${baris}: banyak x harga = ${ribuan(hasil)}, di nota ${ribuan(tertulis)}`;
  return `${awal} (beda ${ribuan(beda)}).`;
}
