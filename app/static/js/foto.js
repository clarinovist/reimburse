// Panel foto pembelian, dengan tombol untuk berpindah antar dokumennya.
import { el } from './dom.js';
import { namaToko } from './format.js';

function daftarFoto({ nota, bayar }) {
  const surat = nota.surat_jalan ? {
    id: 'surat_jalan', nama: 'Surat jalan', alt: 'Foto surat jalan',
    sumber: `api/foto/surat-jalan/${nota.id}?v=${encodeURIComponent(nota.surat_jalan.dibuat)}`,
  } : null;
  const keluar = nota.pengeluaran.filter((k) => k.ada_foto).map((k) => ({
    id: `k${k.id}`,
    nama: k.jenis === 'ongkir' ? 'Ongkir' : `Bayar ${k.urutan}`,
    alt: `Foto bukti transfer ${k.jenis === 'ongkir' ? 'ongkir' : 'ke toko'}`,
    sumber: `api/foto/pengeluaran/${k.id}`,
  }));
  const reimburse = bayar.map((b, i) => ({
    id: `r${b.id}`, nama: bayar.length > 1 ? `Reimburse ${i + 1}` : 'Reimburse',
    alt: 'Foto bukti reimburse', sumber: `api/foto/pembayaran/${b.id}`,
  }));
  return [
    { id: 'nota', nama: 'Nota', alt: `Foto nota ${namaToko(nota.toko)}`, sumber: `api/foto/nota/${nota.id}` },
    surat, ...keluar, ...reimburse,
  ].filter(Boolean);
}

export function panelFoto() {
  const tombolFoto = el('div', { class: 'workspace-sections', role: 'group', 'aria-label': 'Pilih foto' });
  const gambar = el('img', {});
  const tautan = el('a', { class: 'hanya-pc', target: '_blank', rel: 'noopener' }, 'Buka foto ukuran penuh');
  const perbesar = el('button', { type: 'button', class: 'tombol ganti-foto hanya-hp' }, 'Lihat foto utuh');
  const simpul = el('section', { class: 'panel-foto', 'aria-label': 'Foto dokumen' }, tombolFoto, gambar, perbesar, tautan);
  perbesar.addEventListener('click', () => {
    const utuh = simpul.classList.toggle('utuh');
    perbesar.textContent = utuh ? 'Perkecil foto' : 'Lihat foto utuh';
  });
  // `bertombol`: tampilkan tombol pindah foto bila ada lebih dari satu.
  const tampil = (data, lihat, bertombol) => {
    const semua = daftarFoto(data);
    const aktif = semua.find((f) => f.id === lihat) ?? semua[0];
    gambar.src = aktif.sumber;
    gambar.alt = aktif.alt;
    tautan.href = aktif.sumber;
    tombolFoto.hidden = !bertombol || semua.length < 2;
    tombolFoto.replaceChildren(...semua.map((f) => el('button', {
      type: 'button', class: 'section-button', 'aria-pressed': String(f.id === aktif.id),
      onclick: () => tampil(data, f.id, bertombol),
    }, f.nama)));
  };
  return { simpul, tampil };
}
