"""Pembantu mode server: Shelly palsu, R2 palsu, dan klien yang sudah masuk. Tanpa jaringan."""

import io

import httpx
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.config import Pengaturan, PengaturanServer

ASAL = "https://suryakita.biz.id"
URL_SAYA = "http://127.0.0.1:8092/shelly/api/reimburse/me"
AKUN = {
    "admin": {"sesi": "A" * 43, "role": "admin", "csrf": "csrf-admin-" + "a" * 20},
    "budi": {"sesi": "B" * 43, "role": "reimburse", "csrf": "csrf-budi-" + "b" * 20},
}


class ShellyPalsu:
    """Pengganti Shelly untuk httpx.MockTransport. `penangan` mengganti seluruh perilaku."""

    def __init__(self):
        self.permintaan = []
        self.penangan = None
        self.dicabut = set()

    def __call__(self, permintaan: httpx.Request) -> httpx.Response:
        self.permintaan = [*self.permintaan, permintaan]
        if self.penangan:
            return self.penangan(permintaan)
        for nama, akun in AKUN.items():
            if permintaan.headers.get("cookie") == f"shelly_reimburse={akun['sesi']}":
                if nama in self.dicabut:
                    return httpx.Response(403, json={"detail": "tanpa akses"})
                return httpx.Response(200, json={
                    "username": nama, "role": akun["role"], "csrf": akun["csrf"]})
        return httpx.Response(401, json={"detail": "belum masuk"})


def _galat_s3(kode: str, operasi: str) -> ClientError:
    return ClientError({"Error": {"Code": kode, "Message": kode}}, operasi)


class R2Palsu:
    """Klien S3 di memori. `gagal` berisi nama operasi yang harus melempar galat."""

    def __init__(self):
        self.objek = {}
        self.gagal = set()
        self.dihapus = []

    def _periksa(self, operasi):
        if operasi in self.gagal:
            raise _galat_s3("InternalError", operasi)

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self._periksa("put_object")
        self.objek = {**self.objek, Key: bytes(Body)}
        return {}

    def get_object(self, Bucket, Key):
        self._periksa("get_object")
        if Key not in self.objek:
            raise _galat_s3("NoSuchKey", "GetObject")
        return {"Body": io.BytesIO(self.objek[Key])}

    def delete_object(self, Bucket, Key):
        self._periksa("delete_object")
        self.dihapus = [*self.dihapus, Key]
        self.objek = {k: v for k, v in self.objek.items() if k != Key}
        return {}

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):
        self._periksa("list_objects_v2")
        isi = [{"Key": k} for k in sorted(self.objek) if k.startswith(Prefix)]
        return {"Contents": isi, "IsTruncated": False}

    def foto(self) -> list[str]:
        """Nama objek foto saja (tanpa cadangan database)."""
        return sorted(k for k in self.objek if not k.startswith("cadangan/"))


def pengaturan_server(folder) -> Pengaturan:
    return Pengaturan(
        folder_data=folder / "data",
        berkas_kunci=folder / "kunci",
        kunci_env="kunci-uji",
        server=PengaturanServer(
            asal=ASAL, shelly_me_url=URL_SAYA,
            r2_endpoint="https://akun.r2.cloudflarestorage.com",
            r2_bucket="reimburse-uji",
            r2_access_key_id="id-rahasia-uji",
            r2_secret_access_key="sandi-rahasia-uji"),
    )


def masuk(aplikasi, nama="admin", **opsi) -> TestClient:
    """Klien seperti browser yang sudah masuk: cookie, Origin, dan token CSRF."""
    akun = AKUN[nama]
    return TestClient(
        aplikasi, base_url=ASAL, follow_redirects=False,
        headers={"cookie": f"shelly_reimburse={akun['sesi']}", "origin": ASAL,
                 "x-csrf-token": akun["csrf"]}, **opsi)


def tamu(aplikasi, **kepala) -> TestClient:
    return TestClient(aplikasi, base_url=ASAL, follow_redirects=False, headers=kepala)
