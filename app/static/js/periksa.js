// Mode "Periksa hasil bacaan": isian nota dan rincian barang.
import { api, kirim, sesiKini } from './api.js';
import { bidang, el } from './dom.js';
import {
  buktiBayar, nomorPembelian, ribuan, tanggalLokal, tanggalPendek, uraiRupiah,
} from './format.js';
import { periksaHitungan, periksaTanggal } from './hitung.js';
import { editorRincian } from './rincian.js';

function tombolHariIni(tanggal) {
  const tombol = el('button', { type: 'button', class: 'tombol gelap hari-ini' }, 'Hari ini');
  tombol.addEventListener('click', () => {
    tanggal.input.value = tanggalLokal();
    tanggal.input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  return tombol;
}

function bidangNota(nota) {
  const kosongSemua = !nota.toko && !nota.tanggal && nota.total === null && !nota.rincian.length;
  const tandai = !nota.diperiksa && !kosongSemua;
  const tanda = (nilai) => (tandai && !nilai ? 'Tidak ada di foto, isi sendiri' : null);
  const tanggal = bidang('Tanggal nota', { id: 'tanggal', type: 'date', value: nota.tanggal ?? '' }, tanda(nota.tanggal));
  tanggal.input.after(tombolHariIni(tanggal));
  tanggal.kotak.classList.add('dengan-tombol');
  const toko = bidang('Toko (boleh kosong)', {
    id: 'toko', value: nota.toko, maxlength: 200, autocomplete: 'off', placeholder: 'Tidak ada di foto',
  });
  const total = bidang('Total nota', {
    id: 'total', inputmode: 'numeric', class: 'tebal', value: nota.total === null ? '' : ribuan(nota.total),
  }, tanda(nota.total));
  return { tanggal, toko, total, kosongSemua };
}

// Tawaran mengisi tanggal dan toko yang masih kosong dari bukti bayar. Hanya bila diketuk.
function kotakTawar(isian, bukaBukti) {
  const teks = el('span', {});
  const tombol = el('button', { type: 'button', class: 'tombol garis' });
  const simpul = el('div', { class: 'tawar' }, teks, tombol);
  let bukti = null;
  const isiKosong = (input, nilai) => {
    if (input.value.trim() || !nilai) return;
    input.value = nilai;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  };
  tombol.addEventListener('click', () => {
    if (!bukti) return bukaBukti();
    isiKosong(isian.tanggal.input, bukti.tanggal);
    return isiKosong(isian.toko.input, bukti.penerima);
  });
  const segarkan = (baru) => {
    bukti = baru;
    const tanpaTanggal = !isian.tanggal.input.value;
    const tanpaToko = !isian.toko.input.value.trim();
    simpul.hidden = bukti
      ? !((tanpaTanggal && bukti.tanggal) || (tanpaToko && bukti.penerima))
      : !tanpaTanggal;
    teks.textContent = bukti
      ? `Bukti bayar: ${tanggalPendek(bukti.tanggal)}, ${bukti.penerima || 'tanpa nama'}`
      : 'Punya bukti transfer ke toko? Tanggal dan nama tokonya bisa diambil dari sana.';
    tombol.textContent = bukti ? 'Pakai dari bukti bayar' : 'Unggah bukti bayar';
  };
  return { simpul, segarkan };
}

function alasanBelumBisa(isi) {
  if (!isi.tanggal) return 'Isi tanggal dulu';
  if (!isi.total) return 'Isi total dulu';
  return isi.galat;
}

function pesanTotal(isi) {
  const lengkap = isi.rincian.length > 0 && isi.rincian.every((b) => b.subtotal !== null);
  if (!lengkap || isi.total === null) return 'Sesuai yang tertulis di nota';
  const beda = periksaHitungan(isi.rincian, isi.total).find((t) => t.baris === null);
  return beda
    ? `Jumlah barang ${ribuan(beda.hasil)}, beda ${ribuan(beda.beda)}. Yang dipakai total tertulis.`
    : 'Cocok dengan jumlah semua barang';
}

async function hapusPembelian(nota, konteks) {
  if (!window.confirm('Hapus pembelian ini beserta semua fotonya?')) return;
  try {
    await kirim('DELETE', `api/nota/${nota.id}`);
    konteks.buka('#/', 'Pembelian dihapus.');
  } catch (galat) {
    konteks.galat(galat);
  }
}

function kepalaPeriksa({ nota, semua }, kosongSemua) {
  const menunggu = semua.filter((n) => !n.diperiksa).length;
  let urutan = 'Cocokkan dengan fotonya';
  if (kosongSemua) urutan = 'Foto belum terbaca otomatis. Isi manual';
  else if (menunggu > 1 && !nota.diperiksa) urutan = `${menunggu} nota perlu dicek, ini salah satunya`;
  return el('div', {}, el('h1', {}, nota.diperiksa ? 'Ubah isian nota' : 'Periksa hasil bacaan'),
    el('p', {}, `${nomorPembelian(nota)}. ${urutan}.`));
}

function pengirim({ nota, baca, tombol, segarkan }, aksi, konteks) {
  return async (kejadian) => {
    kejadian.preventDefault();
    const { galat, ...isi } = baca();
    if (alasanBelumBisa({ ...isi, galat })) return;
    tombol.disabled = true;
    try {
      const tersimpan = await kirim('PUT', `api/nota/${nota.id}`, isi);
      const semua = await api('api/nota');
      konteks.pesan('Tersimpan.');
      aksi.tersimpan(tersimpan, semua);
    } catch (kesalahan) {
      konteks.galat(kesalahan);
      segarkan();
    }
  };
}

export function formulirPeriksa(data, aksi, konteks) {
  const { nota } = data;
  let bukti = buktiBayar(nota)[0] ?? null;
  const isian = bidangNota(nota);
  const tombol = el('button', { type: 'submit', class: 'tombol utama lebar' });
  const keterangan = el('p', { class: 'keterangan', 'aria-live': 'polite' });
  const tawar = kotakTawar(isian, () => aksi.unggah('bayar', 'periksa'));
  const tanggalAneh = el('p', { class: 'peringatan', 'aria-live': 'polite' });
  const editor = editorRincian(nota.rincian, () => { konteks.kotor = true; segarkan(); });
  const baca = () => ({
    toko: isian.toko.input.value.trim(), tanggal: isian.tanggal.input.value,
    total: uraiRupiah(isian.total.input.value), ...editor.baca(),
  });
  function segarkan() {
    const isi = baca();
    const alasan = alasanBelumBisa(isi);
    tombol.disabled = Boolean(alasan);
    tombol.textContent = alasan ?? (nota.diperiksa ? 'Simpan perubahan' : 'Simpan nota');
    const aneh = periksaTanggal(isi.tanggal, tanggalLokal());
    tanggalAneh.textContent = aneh ?? '';
    tanggalAneh.hidden = !aneh;
    keterangan.textContent = pesanTotal(isi);
    isian.tanggal.kotak.classList.toggle('kosong-isi', !isi.tanggal);
    tawar.segarkan(bukti);
  }
  const simpul = el('form', { novalidate: true, onsubmit: pengirim({ nota, baca, tombol, segarkan }, aksi, konteks) },
    kepalaPeriksa(data, isian.kosongSemua), isian.tanggal.kotak, tanggalAneh, isian.toko.kotak, tawar.simpul,
    editor.simpul, el('div', { class: 'kotak-total' }, isian.total.kotak, keterangan), tombol,
    sesiKini().admin ? el('button', {
      type: 'button', class: 'tombol polos bahaya', onclick: () => hapusPembelian(nota, konteks),
    }, 'Hapus pembelian') : null);
  simpul.addEventListener('input', () => { konteks.kotor = true; segarkan(); });
  const perbaruiNota = (baru) => {
    bukti = buktiBayar(baru)[0] ?? null;
    segarkan();
  };
  return { simpul, perbaruiNota };
}
