// Hitungan saat mengetik. Peringatannya sama persis dengan app/rincian.py (diuji bersama).
// Desimal dihitung dengan BigInt, tidak pernah float.
const SKALA = 1000000n;

function keSkala(teks) {
  const [bulat, pecahan = ''] = teks.split('.');
  return BigInt(bulat) * SKALA + BigInt(pecahan.padEnd(6, '0'));
}

function selisih(baris, hasil, tertulis) {
  return hasil === tertulis ? null : { baris, hasil, tertulis, beda: Math.abs(hasil - tertulis) };
}

function periksaBaris({ banyak, harga, subtotal }, nomor) {
  if (banyak === null || harga === null || subtotal === null) return null;
  const hasil = Number((keSkala(banyak) * BigInt(harga) + SKALA / 2n) / SKALA);
  return selisih(nomor, hasil, subtotal);
}

export function periksaHitungan(rincian, total) {
  const temuan = rincian.map((baris, i) => periksaBaris(baris, i + 1));
  const subtotal = rincian.map((baris) => baris.subtotal);
  if (subtotal.length && total !== null && !subtotal.includes(null)) {
    temuan.push(selisih(null, subtotal.reduce((a, b) => a + b, 0), total));
  }
  return temuan.filter(Boolean);
}

// Sama dengan `alokasikan` di app/cocok.py: uang mengisi menurut urutan `pilihan`; yang tidak
// kebagian tidak ikut. Hasilnya Map id ke bagiannya.
export function alokasikan(pilihan, uang) {
  let sisa = uang;
  const bagian = pilihan.map((k) => {
    const dapat = Math.max(Math.min(sisa, k.belum_diganti), 0);
    sisa -= dapat;
    return [k.id, dapat];
  });
  return new Map(bagian.filter(([, dapat]) => dapat > 0));
}

const HARI_MS = 86400000;
const BATAS_HARI = 90;

// Sama dengan app/peringatan.py. Kedua tanggal berbentuk YYYY-MM-DD.
export function periksaTanggal(tanggal, hariIni) {
  if (!tanggal) return null;
  const selisih = (Date.parse(hariIni) - Date.parse(tanggal)) / HARI_MS;
  return selisih >= 0 && selisih <= BATAS_HARI ? null : 'Cek lagi tanggal dan tahunnya';
}
