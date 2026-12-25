"""Jalankan di VPS (root) setelah /api/sehat lolos; hanya mengubah /shelly/reimburse.

    python3 pasang-nginx.py

Konfigurasi dicadangkan, diuji dengan `nginx -t`, dan dipulihkan bila gagal.
"""

import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

CONFIG = Path("/etc/nginx/sites-available/suryakita.biz.id.conf")
PENANDA = "    # BEGIN SURYAKITA REIMBURSE"
JANGKAR = "    location /_next/static/ {"
# Port harus sama dengan REIMBURSE_PORT di compose.yaml.
BLOK = """    # BEGIN SURYAKITA REIMBURSE — kontainer kedua di samping Shelly
    location = /shelly/reimburse {
        return 308 /shelly/reimburse/;
    }

    location ^~ /shelly/reimburse/ {
        client_max_body_size 16m;
        proxy_pass http://127.0.0.1:8094/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection "";
        proxy_connect_timeout 5s;
        proxy_read_timeout 120s;
    }
    # END SURYAKITA REIMBURSE

"""


def pasang(config: Path, jalankan: Callable = subprocess.run) -> Path:
    """Sisipkan blok dan muat ulang nginx. Mengembalikan letak cadangannya."""
    teks = config.read_text()
    if PENANDA in teks:
        raise SystemExit("Blok nginx Reimburse sudah terpasang; tidak ada yang diubah.")
    if teks.count(JANGKAR) != 1:
        raise SystemExit("Susunan nginx tidak dikenal; tidak diubah.")
    cadangan = config.with_name(
        f"{config.name}.before-reimburse-{time.strftime('%Y%m%d%H%M%S')}")
    shutil.copy2(config, cadangan)
    config.write_text(teks.replace(JANGKAR, BLOK + JANGKAR))
    uji = jalankan(["nginx", "-t"], capture_output=True, text=True)
    if uji.returncode:
        shutil.copy2(cadangan, config)
        raise SystemExit(f"nginx -t gagal; asli dipulihkan. {uji.stderr}")
    muat = jalankan(["systemctl", "reload", "nginx"], capture_output=True, text=True)
    if muat.returncode:
        shutil.copy2(cadangan, config)
        jalankan(["systemctl", "reload", "nginx"], check=False)
        raise SystemExit(f"Muat ulang nginx gagal; asli dipulihkan. {muat.stderr}")
    return cadangan


if __name__ == "__main__":
    print("Rute Reimburse terpasang. Cadangan:", pasang(CONFIG))
