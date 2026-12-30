"""Foto di Cloudflare R2 (API S3).

Unggahan tidak memegang kunci database, jadi R2 yang lambat tidak menggagalkan
transaksi lain. Batas waktu di sini hanya membatasi lama unggahan lain mengantre.
"""

import logging
import re
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import PengaturanServer
from app.penyimpanan import GalatPenyimpanan

log = logging.getLogger("reimburse")

BATAS_SAMBUNG = 3
BATAS_BACA = 10
MAKS_PERCOBAAN = 2
GALAT_R2 = (BotoCoreError, ClientError, OSError)
# Bucket yang sama memuat cadangan database, jadi hanya nama foto yang dilayani.
_NAMA_FOTO = re.compile(r"(pembelian|reimburse|ongkir|jasa|deposit)/[0-9]{4,}/[a-z0-9-]+\.jpg")


def buat_klien(server: PengaturanServer) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=server.r2_endpoint,
        aws_access_key_id=server.r2_access_key_id,
        aws_secret_access_key=server.r2_secret_access_key,
        region_name="auto",
        config=Config(
            connect_timeout=BATAS_SAMBUNG,
            read_timeout=BATAS_BACA,
            retries={"total_max_attempts": MAKS_PERCOBAAN, "mode": "standard"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def sebab(galat: Exception) -> str:
    """Kode galat saja: pesan lengkapnya bisa memuat alamat akun."""
    if isinstance(galat, ClientError):
        return galat.response.get("Error", {}).get("Code", "ClientError")
    return type(galat).__name__


class PenyimpananR2:
    def __init__(self, klien: Any, bucket: str):
        self.klien = klien
        self.bucket = bucket

    def simpan(self, nama: str, isi: bytes) -> None:
        if not _NAMA_FOTO.fullmatch(nama):
            raise GalatPenyimpanan("Nama foto tidak sah.")
        try:
            self.klien.put_object(Bucket=self.bucket, Key=nama, Body=isi,
                                  ContentType="image/jpeg")
        except GALAT_R2 as galat:
            raise GalatPenyimpanan(sebab(galat)) from None

    def ambil(self, nama: str) -> bytes | None:
        if not _NAMA_FOTO.fullmatch(nama):
            return None
        try:
            return self.klien.get_object(Bucket=self.bucket, Key=nama)["Body"].read()
        except GALAT_R2 as galat:
            if sebab(galat) == "NoSuchKey":
                return None
            raise GalatPenyimpanan(sebab(galat)) from None

    def hapus(self, nama: str) -> None:
        """Kegagalan hanya dicatat: penghapusan catatan tidak boleh ikut batal."""
        if not _NAMA_FOTO.fullmatch(nama):
            log.error("Nama foto di luar susunan folder diabaikan.")
            return
        try:
            self.klien.delete_object(Bucket=self.bucket, Key=nama)
        except GALAT_R2 as galat:
            log.error("Foto %s tidak bisa dihapus dari R2: %s", nama, sebab(galat))
