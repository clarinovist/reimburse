// DOM seperlunya untuk menjalankan frontend di node, tanpa dependensi.
class Simpul {
  constructor(tag, atribut = {}) {
    this.tag = tag;
    this.atribut = { ...atribut };
    this.anak = [];
    this.pendengar = {};
    this.value = '';
    this.hidden = false;
    this.disabled = false;
    this.kelas = new Set();
    this.classList = {
      add: (nama) => this.kelas.add(nama),
      contains: (nama) => this.kelas.has(nama),
      toggle: (nama, ya = !this.kelas.has(nama)) => { this.kelas[ya ? 'add' : 'delete'](nama); return ya; },
    };
  }

  setAttribute(nama, nilai) { this.atribut[nama] = String(nilai); }
  addEventListener(nama, fungsi) { this.pendengar[nama] = [...(this.pendengar[nama] ?? []), fungsi]; }
  append(...anak) { this.anak = [...this.anak, ...anak]; }
  replaceChildren(...anak) { this.anak = anak; }
  set textContent(teks) { this.anak = [String(teks)]; }
  get textContent() { return this.teks(); }
  teks() { return this.anak.map((a) => (a instanceof Simpul ? a.teks() : String(a))).join(' '); }
  semua() { return this.anak.filter((a) => a instanceof Simpul).flatMap((a) => [a, ...a.semua()]); }
  formulir() { return this.semua().find((s) => s.tag === 'form'); }
  showModal() { this.open = true; }
  close() { this.open = false; this.picu('close'); }
  focus() { fokus = this; }
  picu(nama, tambahan = {}) {
    const kejadian = {
      defaultPrevented: false, preventDefault() { this.defaultPrevented = true; },
      currentTarget: this, target: this, ...tambahan,
    };
    for (const fungsi of this.pendengar[nama] ?? []) fungsi(kejadian);
    return kejadian;
  }
}

let fokus = null;

const badan = new Simpul('body');
badan.append(
  new Simpul('span', { id: 'nama-akun' }), new Simpul('button', { id: 'keluar' }),
  new Simpul('div', { id: 'pesan' }), new Simpul('div', { id: 'layar' }),
);
badan.semua().find((s) => s.atribut.id === 'keluar').hidden = true;

const jendela = new Simpul('window');

export const dom = {
  cari: (id) => badan.semua().find((s) => s.atribut.id === id) ?? null,
  fokus: () => fokus,
};

globalThis.document = {
  createElement: (tag) => new Simpul(tag),
  getElementById: dom.cari,
  querySelector: () => null,
};
// Bagian yang diubah-ubah test: standalone, userAgent, dan penyimpanan.
export const perangkat = {
  standalone: false, userAgent: 'Android', simpanan: new Map(), simpananRusak: false,
  // Jawaban untuk window.confirm, dan pertanyaan yang pernah diajukan.
  setuju: true, ditanya: [],
};

const pakaiSimpanan = (aksi) => {
  if (perangkat.simpananRusak) throw new Error('penyimpanan dimatikan');
  return aksi(perangkat.simpanan);
};

globalThis.window = {
  addEventListener: (nama, fungsi) => jendela.addEventListener(nama, fungsi),
  scrollTo() {},
  confirm: (teks) => { perangkat.ditanya.push(teks); return perangkat.setuju; },
  matchMedia: () => ({ matches: perangkat.standalone }),
  get navigator() { return { userAgent: perangkat.userAgent, platform: 'Linux', maxTouchPoints: 0 }; },
  localStorage: {
    getItem: (kunci) => pakaiSimpanan((s) => s.get(kunci) ?? null),
    setItem: (kunci, nilai) => pakaiSimpanan((s) => s.set(kunci, String(nilai))),
  },
};
globalThis.picuJendela = (nama, tambahan) => jendela.picu(nama, tambahan);

export const tunggu = () => new Promise((selesai) => setTimeout(selesai, 20));
