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

// PC: merek dan tombol kembali. HP: panah kembali dan judul halaman.
// `saatMundur` mengembalikan true bila sudah menangani sendiri (mis. menutup form).
export function kepalaHalaman(judul, saatMundur = () => false) {
  const teks = el('strong', { class: 'judul-halaman hanya-hp' }, judul);
  const onclick = (kejadian) => {
    if (saatMundur()) kejadian.preventDefault();
  };
  const simpul = el('header', { class: 'kepala' },
    el('strong', { class: 'merek hanya-pc' }, 'Reimburse'),
    el('a', { class: 'kembali hanya-hp', href: '#/', 'aria-label': 'Kembali', onclick },
      el('span', { 'aria-hidden': 'true' }, '‹')),
    teks,
    el('a', { class: 'tombol garis-terang hanya-pc', href: '#/' }, 'Kembali ke daftar'));
  return { simpul, ubahJudul: (baru) => { teks.textContent = baru; } };
}
