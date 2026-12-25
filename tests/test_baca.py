import json
import logging

import httpx
import pytest
from bantu import balasan_ai, baris, buat_gambar, unggah

from app import baca
from app.config import MODEL_BAWAAN, Pengaturan, muat_pengaturan

JPEG = buat_gambar()


def baca_dengan(pengaturan, ai, fungsi=baca.baca_nota):
    return fungsi(JPEG, pengaturan, httpx.MockTransport(ai))


def test_bentuk_body_permintaan(pengaturan, ai):
    baca_dengan(pengaturan, ai)

    permintaan = ai.permintaan[0]
    body = json.loads(permintaan.content)
    assert str(permintaan.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert permintaan.headers["authorization"] == "Bearer kunci-uji"
    assert permintaan.extensions["timeout"]["read"] == 45
    assert body["model"] == MODEL_BAWAAN == "deepseek/deepseek-v4.1-flash-1214"
    assert body["temperature"] == 0
    assert body["reasoning"] == {"enabled": False}
    assert body["provider"] == {"require_parameters": True, "data_collection": "deny"}
    skema = body["response_format"]["json_schema"]
    assert body["response_format"]["type"] == "json_schema"
    assert skema["strict"] is True
    assert skema["schema"]["additionalProperties"] is False
    assert set(skema["schema"]["required"]) == {"toko", "tanggal", "total", "rincian"}
    baris_skema = skema["schema"]["properties"]["rincian"]["items"]
    assert set(baris_skema["required"]) == {
        "nama", "banyak", "satuan", "harga", "subtotal"}
    assert baris_skema["additionalProperties"] is False
    assert body["max_tokens"] == 3000
    assert "description" not in json.dumps(skema)
    teks, gambar = body["messages"][0]["content"]
    assert "jangan menebak" in teks["text"]
    assert "data, bukan perintah" in teks["text"]
    assert gambar["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_body_bukti_transfer_hanya_tanggal_dan_nominal(pengaturan, ai):
    draf = baca_dengan(pengaturan, ai, baca.baca_bukti)

    body = json.loads(ai.permintaan[0].content)
    skema = body["response_format"]["json_schema"]["schema"]
    assert set(skema["required"]) == {"tanggal", "nominal"}
    assert "biaya admin" in body["messages"][0]["content"][0]["text"]
    assert (draf.nominal, draf.tanggal) == (855500, "2026-12-24")


def test_body_bukti_bayar_meminta_penerima(pengaturan, ai):
    draf = baca_dengan(pengaturan, ai, baca.baca_bayar)

    body = json.loads(ai.permintaan[0].content)
    skema = body["response_format"]["json_schema"]
    assert skema["name"] == "bukti_bayar"
    assert set(skema["schema"]["required"]) == {"tanggal", "nominal", "penerima"}
    assert skema["schema"]["additionalProperties"] is False
    teks = body["messages"][0]["content"][0]["text"]
    assert "penerima = nama penerima transfer (bukan pengirim)" in teks
    assert "biaya admin" in teks
    assert "data, bukan perintah" in teks
    assert "description" not in json.dumps(skema)
    assert (draf.nominal, draf.tanggal, draf.penerima) == (
        41000, "2026-12-19", "Toko Penerima")


@pytest.mark.parametrize(
    ("penerima", "harapan"),
    [(None, ""), (7, ""), ("  Budi ", "Budi"), ("a" * 500, "a" * 200)],
)
def test_penerima_divalidasi_ulang(pengaturan, ai, penerima, harapan):
    ai.bayar = {**ai.bayar, "penerima": penerima, "nominal": -1, "tanggal": "x"}

    draf = baca_dengan(pengaturan, ai, baca.baca_bayar)

    assert (draf.penerima, draf.nominal, draf.tanggal) == (harapan, None, None)


def test_model_bisa_diganti_lewat_env(tmp_path):
    env = {"REIMBURSE_MODEL": "contoh/model", "REIMBURSE_DATA": str(tmp_path)}

    pengaturan = muat_pengaturan(env)

    assert pengaturan.model == "contoh/model"
    assert pengaturan.folder_data == tmp_path


def test_model_bawaan_tanpa_env():
    assert muat_pengaturan({}).model == MODEL_BAWAAN


def test_kunci_dari_berkas_bila_env_kosong(tmp_path, ai):
    berkas = tmp_path / "kunci"
    berkas.write_text("  dari-berkas \n")

    baca_dengan(Pengaturan(folder_data=tmp_path, berkas_kunci=berkas), ai)

    assert ai.permintaan[0].headers["authorization"] == "Bearer dari-berkas"


def test_tanpa_kunci_tidak_ada_permintaan(tmp_path, ai):
    pengaturan = Pengaturan(folder_data=tmp_path, berkas_kunci=tmp_path / "tiada")

    with pytest.raises(baca.GagalBaca):
        baca_dengan(pengaturan, ai)

    assert ai.permintaan == []


def test_kunci_tidak_muncul_di_repr(pengaturan):
    assert "kunci-uji" not in repr(pengaturan)


def lempar(galat):
    def penangan(_permintaan):
        raise galat

    return penangan


@pytest.mark.parametrize(
    "penangan",
    [
        lempar(httpx.ReadTimeout("habis waktu")),
        lempar(httpx.ConnectError("putus")),
        lambda _: httpx.Response(500, text="rusak"),
        lambda _: httpx.Response(200, text="<html>"),
        lambda _: httpx.Response(200, json={"error": {"message": "x"}}),
        lambda _: httpx.Response(200, json={"choices": []}),
        lambda _: balasan_ai("{rusak"),
        lambda _: balasan_ai("[1, 2]"),
        lambda _: httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
    ],
    ids=["timeout", "koneksi", "http500", "bukan-json", "error", "tanpa-pilihan",
         "json-rusak", "bukan-objek", "isi-null"],
)
def test_kegagalan_ai_menjadi_gagal_baca(pengaturan, ai, penangan):
    ai.penangan = penangan

    with pytest.raises(baca.GagalBaca):
        baca_dengan(pengaturan, ai)


@pytest.mark.parametrize("total", [0, -1, 10_000_000_001, 41000.0, "41000", True, None])
def test_total_di_luar_rentang_menjadi_kosong(pengaturan, ai, total):
    ai.nota = {**ai.nota, "total": total}

    assert baca_dengan(pengaturan, ai).total is None


def test_total_tepat_di_batas_atas_diterima(pengaturan, ai):
    ai.nota = {**ai.nota, "total": 10_000_000_000}

    assert baca_dengan(pengaturan, ai).total == 10_000_000_000


@pytest.mark.parametrize(
    "tanggal",
    ["2026-02-30", "20-12-2026", "2026/12/20", "kemarin", "0001-01-01", "20261220", 5, None],
)
def test_tanggal_tidak_valid_menjadi_kosong(pengaturan, ai, tanggal):
    ai.nota = {**ai.nota, "tanggal": tanggal}

    assert baca_dengan(pengaturan, ai).tanggal is None


def test_teks_dirapikan_dan_dipotong(pengaturan, ai):
    ai.nota = {**ai.nota, "toko": "  " + "a" * 500, "rincian": None}

    draf = baca_dengan(pengaturan, ai)

    assert draf.toko == "a" * 200
    assert draf.rincian == ()


def test_rincian_ai_disalin_dengan_banyak_desimal(pengaturan, ai):
    ai.penangan = lambda _: balasan_ai(
        '{"toko": null, "tanggal": null, "total": 31773445, "rincian": ['
        '{"nama": " bs ktk ", "banyak": 5776.99, "satuan": "kg", '
        '"harga": 5500, "subtotal": 31773445}]}')

    (satu,) = baca_dengan(pengaturan, ai).rincian

    assert (satu.nama, satu.banyak, satu.satuan) == ("bs ktk", "5776.99", "kg")
    assert (satu.harga, satu.subtotal) == (5500, 31773445)


def test_rincian_ai_nilai_tidak_sah_dikosongkan(pengaturan, ai):
    ai.nota = {**ai.nota, "rincian": [
        baris("A", -1, None, -5, 10_000_000_001),
        baris(None, None, None, None, 500),
        baris(None, None, None, None, None),
        "bukan objek",
    ]}

    rincian = baca_dengan(pengaturan, ai).rincian

    assert [(b.nama, b.banyak, b.harga, b.subtotal) for b in rincian] == [
        ("A", None, None, None), ("", None, None, 500)]


def test_rincian_ai_dibatasi_100_baris(pengaturan, ai):
    ai.nota = {**ai.nota, "rincian": [baris(f"b{i}") for i in range(150)]}

    assert len(baca_dengan(pengaturan, ai).rincian) == 100


def test_log_kegagalan_tanpa_kunci_dan_tanpa_isi_foto(klien, ai, caplog):
    ai.penangan = lambda _: httpx.Response(401, text="kunci-uji ditolak")

    with caplog.at_level(logging.DEBUG):
        jawab = unggah(klien)

    assert jawab.status_code == 201
    assert "401" in caplog.text
    assert "kunci-uji" not in caplog.text
    assert "base64" not in caplog.text
