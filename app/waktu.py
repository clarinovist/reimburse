"""Jam dan tanggal server."""

from datetime import datetime


def sekarang() -> str:
    return datetime.now().isoformat(timespec="seconds")
