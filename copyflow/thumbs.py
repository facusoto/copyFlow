"""Miniaturas de video e imagen con ffmpeg, cacheadas en %LOCALAPPDATA%\\copyFlow\\miniaturas."""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .config import APP_NAME

SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0     # CREATE_NO_WINDOW
RAW = {".arw", ".cr2", ".cr3", ".nef", ".raf", ".rw2", ".orf", ".braw", ".r3d", ".crm"}


def directorio_cache() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    return (Path(base) if base else Path.home() / ".cache") / APP_NAME / "miniaturas"


def buscar_ffmpeg(configurado: str | None = None) -> str | None:
    """Orden: el que eligió el usuario > el incluido en el ejecutable > el del PATH."""
    if configurado and Path(configurado).is_file():
        return configurado
    incluido = _ffmpeg_incluido()
    return str(incluido) if incluido else shutil.which("ffmpeg")


def _ffmpeg_incluido() -> Path | None:
    if getattr(sys, "frozen", False):                       # dentro del .exe de PyInstaller
        candidatos = [Path(sys._MEIPASS) / "ffmpeg" / "ffmpeg.exe"]
    else:                                                   # desarrollo: vendor/ffmpeg del repo
        candidatos = [Path(__file__).resolve().parent.parent / "vendor" / "ffmpeg" / "ffmpeg.exe"]
    return next((c for c in candidatos if c.is_file()), None)


class Miniaturas:
    def __init__(self, ffmpeg: str | None, cache: Path | None = None):
        self.ffmpeg = ffmpeg
        self.cache = cache or directorio_cache()

    def generar(self, ruta: Path, grupo: str, tamano: int, mtime: float) -> str | None:
        """Devuelve un data URI JPEG, o None si no se puede (audio, RAW, sin ffmpeg)."""
        if grupo == "audio" or ruta.suffix.lower() in RAW or not self.ffmpeg:
            return None
        clave = hashlib.sha1(f"{ruta}|{tamano}|{int(mtime)}".encode()).hexdigest()
        destino = self.cache / f"{clave}.jpg"
        if not destino.exists():
            self.cache.mkdir(parents=True, exist_ok=True)
            intentos = [["-ss", "1"], ["-ss", "0"]] if grupo == "video" else [[]]
            for previo in intentos:
                if self._ffmpeg(previo, ruta, destino):
                    break
            else:
                return None
        return "data:image/jpeg;base64," + base64.b64encode(destino.read_bytes()).decode()

    def _ffmpeg(self, previo: list[str], ruta: Path, destino: Path) -> bool:
        tmp = destino.with_suffix(".tmp.jpg")
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", *previo, "-i", str(ruta),
               "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "5", "-y", str(tmp)]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=30, creationflags=SIN_VENTANA, check=False)
        except (OSError, subprocess.TimeoutExpired):
            tmp.unlink(missing_ok=True)
            return False
        if tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, destino)
            return True
        tmp.unlink(missing_ok=True)
        return False
