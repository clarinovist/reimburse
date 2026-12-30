// Potongan deposit di halaman pembelian: potong, potong lagi, dan lepas.
import { el } from './dom.js';
import { adaPenggantian, buktiBayar, jumlahkan, rupiah } from './format.js';
import { tombolAksi } from './formulir.js';

const rapikan = (nama) => nama.replace(/\s+/g, '').toLowerCase();

// Yang masih bersaldo; yang namanya sama dengan toko diusulkan paling atas, tidak pernah otomatis.
function bisaDipakai(semua, toko) {
  const sama = (p) => Number(rapikan(p.nama) === rapikan(toko));
  return semua.filter((p) => p.saldo > 0).sort((a, b) => sama(b) - sama(a));
}

// Belum ditutup bukti bayar, dan tidak ada yang membuat server menolak.
function bolehDipotong(nota) {
  const bukti = buktiBayar(nota);
  if (bukti.some((k) => !k.diperiksa)) return false;
  if (nota.pengeluaran.some((k) => k.otomatis && adaPenggantian(k))) return false;
  return nota.total > jumlahkan(bukti);
}

const saldoDi = (p) => el('p', { class: 'keterangan' }, `Saldo di ${p.nama}: ${rupiah(p.saldo)}`);

function potonganAda(nota, semua, atur, konteks) {
  const { id, nama } = nota.pemasok;
  const supplier = semua.find((p) => p.id === id);
  const lagi = nota.sisa > 0 && !nota.anggap_lunas && supplier?.saldo > 0 && bolehDipotong(nota);
  return el('div', { class: 'baris-keluar potongan' },
    el('div', { class: 'baris-jumlah' }, el('strong', {}, 'Dipotong dari deposit'),
      el('strong', {}, rupiah(nota.potong_deposit))),
    el('div', { class: 'aksi-keluar' },
      el('a', { class: 'tautan-supplier', href: `#/pemasok/${id}` }, nama),
      tombolAksi('Lepas', 'polos', () => atur(null), konteks)),
    lagi ? saldoDi(supplier) : null,
    lagi ? tombolAksi('Potong lagi', 'garis', () => atur(id), konteks) : null);
}

// Satu supplier: langsung. Lebih dari satu: pilih dulu.
function tawaranPotong(pilihan, atur, konteks) {
  if (pilihan.length === 1) {
    return el('div', { class: 'tawaran-potong' }, saldoDi(pilihan[0]),
      tombolAksi('Potong dari deposit', 'garis', () => atur(pilihan[0].id), konteks));
  }
  const wadah = el('div', { class: 'tawaran-potong' });
  const buka = el('button', { type: 'button', class: 'tombol garis' }, 'Potong dari deposit');
  buka.addEventListener('click', () => wadah.replaceChildren(
    el('p', {}, 'Potong dari supplier mana?'),
    ...pilihan.map((p) => tombolAksi(`${p.nama}, saldo ${rupiah(p.saldo)}`, 'garis lebar',
      () => atur(p.id), konteks))));
  wadah.append(buka);
  return wadah;
}

// `atur(pemasokId | null)` memotong atau melepas, lalu menggambar ulang.
export function bagianDeposit(nota, semua, atur, konteks) {
  if (nota.potong_deposit > 0) return potonganAda(nota, semua, atur, konteks);
  const pilihan = bisaDipakai(semua, nota.toko);
  return pilihan.length && bolehDipotong(nota) ? tawaranPotong(pilihan, atur, konteks) : null;
}
