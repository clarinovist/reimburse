// Pembuat elemen. Teks selalu masuk sebagai text node, tidak pernah sebagai HTML.

const PROPERTI = new Set(['value', 'checked', 'disabled', 'hidden']);

export function el(tag, atribut = {}, ...anak) {
  const simpul = document.createElement(tag);
  for (const [nama, nilai] of Object.entries(atribut)) {
    if (nama.startsWith('on')) simpul.addEventListener(nama.slice(2), nilai);
    else if (PROPERTI.has(nama)) simpul[nama] = nilai;
    else if (nilai !== null && nilai !== undefined && nilai !== false) {
      simpul.setAttribute(nama, nilai === true ? '' : nilai);
    }
  }
  simpul.append(...anak.flat().filter((a) => a !== null && a !== undefined && a !== false));
  return simpul;
}

export function bidang(label, atribut, catatan = null) {
  const input = el('input', { ...atribut });
  const tanda = el('span', { class: 'tanda', hidden: !catatan }, catatan ?? '');
  input.addEventListener('input', () => { tanda.hidden = true; });
  const kotak = el('div', { class: 'bidang' }, el('label', { for: atribut.id }, label), input, tanda);
  return { kotak, input };
}

// Satu baris daftar: judul dan keterangan di kiri, angka di kanan. Tanpa `href` tidak bisa diketuk.
export function barisRingkas({ href = null, judul, keterangan, angka, tanda = null, kelas = '' }) {
  return el(href ? 'a' : 'div', { class: `baris-ringkas ${kelas}`.trim(), href },
    el('span', { class: 'info' }, el('span', { class: 'toko' }, judul),
      el('span', { class: 'barang' }, keterangan), tanda),
    el('span', { class: 'angka' }, angka));
}

// Baris di bawah kepala aplikasi: tombol kembali, dan di HP judul halaman.
// `saatMundur` mengembalikan true bila sudah menangani sendiri (mis. menutup form).
export function kepalaHalaman(judul, saatMundur = () => false,
  { tujuan = '#/', label = 'Kembali ke daftar' } = {}) {
  const teks = el('strong', { class: 'judul-halaman hanya-hp' }, judul);
  const onclick = (kejadian) => {
    if (saatMundur()) kejadian.preventDefault();
  };
  const simpul = el('nav', { class: 'jejak', 'aria-label': 'Halaman' },
    el('a', { class: 'kembali', href: tujuan, onclick },
      el('span', { class: 'panah', 'aria-hidden': 'true' }, '‹'),
      el('span', { class: 'teks-kembali' }, label)),
    teks);
  return { simpul, ubahJudul: (baru) => { teks.textContent = baru; } };
}
