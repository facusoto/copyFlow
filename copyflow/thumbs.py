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
RAW_VIDEO = {".braw", ".r3d", ".crm"}                     # sin vista previa posible
RAW_FOTO = {".arw", ".cr2", ".cr3", ".nef", ".raf", ".rw2", ".orf", ".dng", ".srw", ".pef"}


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
        """Devuelve un data URI JPEG, o None si no se puede (audio, RAW de video, sin ffmpeg)."""
        ext = ruta.suffix.lower()
        if grupo == "audio" or ext in RAW_VIDEO or not self.ffmpeg:
            return None
        clave = hashlib.sha1(f"{ruta}|{tamano}|{int(mtime)}".encode()).hexdigest()
        destino = self.cache / f"{clave}.jpg"
        if not destino.exists():
            self.cache.mkdir(parents=True, exist_ok=True)
            fuente = ruta
            if ext in RAW_FOTO:                        # foto RAW: usar el JPEG que trae adentro
                try:
                    datos = jpeg_embebido(ruta)
                except OSError:
                    datos = None
                if not datos:
                    return None
                fuente = self.cache / f"{clave}.raw.jpg"
                fuente.write_bytes(datos)
            intentos = [["-ss", "1"], ["-ss", "0"]] if grupo == "video" else [[]]
            try:
                for previo in intentos:
                    if self._ffmpeg(previo, fuente, destino):
                        break
                else:
                    return None
            finally:
                if fuente != ruta:
                    fuente.unlink(missing_ok=True)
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


# --- JPEG embebido en fotos RAW -------------------------------------------------------------

def _fin_jpeg(datos: bytes, inicio: int) -> int | None:
    """Recorre los segmentos de un JPEG desde su SOI y devuelve dónde termina (después del EOI).
    Respeta los largos de cada segmento, así una miniatura EXIF interna no corta antes de tiempo."""
    i, n = inicio + 2, len(datos)
    while i + 4 <= n:
        if datos[i] != 0xFF:
            return None
        marcador = datos[i + 1]
        if marcador == 0xFF:                 # relleno
            i += 1
            continue
        if marcador == 0xD9:
            return i + 2
        if 0xD0 <= marcador <= 0xD7 or marcador == 0x01:
            i += 2
            continue
        largo = int.from_bytes(datos[i + 2:i + 4], "big")
        if largo < 2:
            return None
        i += 2 + largo
        if marcador == 0xDA:                 # datos comprimidos: buscar el EOI real
            while True:
                j = datos.find(b"\xff", i)
                if j == -1 or j + 1 >= n:
                    return None
                siguiente = datos[j + 1]
                if siguiente == 0x00 or 0xD0 <= siguiente <= 0xD7:
                    i = j + 2
                    continue
                if siguiente == 0xD9:
                    return j + 2
                i = j                        # otro marcador (ej. otra exploración progresiva)
                break
    return None


def jpeg_embebido(ruta: Path, minimo: int = 20_000) -> bytes | None:
    """El JPEG más grande guardado dentro de un RAW (la vista previa de la cámara)."""
    datos = ruta.read_bytes()
    mejor: tuple[int, int] | None = None
    pos = datos.find(b"\xff\xd8\xff")
    while pos != -1:
        fin = _fin_jpeg(datos, pos)
        if fin and fin - pos >= minimo and (mejor is None or fin - pos > mejor[1] - mejor[0]):
            mejor = (pos, fin)
        pos = datos.find(b"\xff\xd8\xff", (fin if fin else pos + 3))
    return datos[mejor[0]:mejor[1]] if mejor else None
