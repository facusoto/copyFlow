"""Vista rápida: sirve los medios de la tarjeta a la interfaz.

La interfaz no puede abrir archivos locales directamente (file:// está bloqueado desde la
página), así que un mini servidor HTTP en 127.0.0.1, con un token aleatorio en la ruta,
sirve SOLO los medios del escaneo actual:

    /<token>/m/<id>          el archivo original, con soporte de Range (para adelantar videos)
    /<token>/raw/<id>        el JPEG embebido de una foto RAW (ARW, CR3, NEF, DNG...)
    /<token>/conv/<id>       HEIC/TIFF convertido a JPEG con ffmpeg
    /<token>/frame/<id>/<k>  fotograma k de 6, para videos que el navegador no reproduce
"""
from __future__ import annotations

import hashlib
import re
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .scanner import Medio
from .thumbs import RAW_FOTO, SIN_VENTANA, directorio_cache, jpeg_embebido

FOTOGRAMAS = 6
IMAGEN_NAVEGADOR = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}
TIPOS = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".mkv": "video/x-matroska",
    ".webm": "video/webm", ".avi": "video/x-msvideo", ".mxf": "application/mxf", ".mts": "video/mp2t",
    ".m2ts": "video/mp2t", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
    ".aac": "audio/aac", ".flac": "audio/flac", ".ogg": "audio/ogg", ".aif": "audio/aiff", ".aiff": "audio/aiff",
    **IMAGEN_NAVEGADOR,
}


# --- ffmpeg ----------------------------------------------------------------------------------

def duracion(ffmpeg: str, ruta: Path) -> float | None:
    p = subprocess.run([ffmpeg, "-hide_banner", "-i", str(ruta)], capture_output=True, text=True,
                       errors="replace", timeout=30, creationflags=SIN_VENTANA)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def _ffmpeg_a_jpeg(ffmpeg: str, entrada: Path, salida: Path, previo: list[str], ancho: int) -> bool:
    tmp = salida.with_suffix(".tmp.jpg")
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", *previo, "-i", str(entrada), "-frames:v", "1",
                    "-vf", f"scale='min({ancho},iw)':-2", "-q:v", "4", "-y", str(tmp)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, creationflags=SIN_VENTANA)
    if tmp.exists() and tmp.stat().st_size:
        tmp.replace(salida)
        return True
    tmp.unlink(missing_ok=True)
    return False


# --- servidor --------------------------------------------------------------------------------

class ServidorVistaPrevia:
    def __init__(self, ffmpeg: str | None, cache: Path | None = None):
        self.ffmpeg = ffmpeg
        self.cache = (cache or directorio_cache().parent / "vista-previa")
        self.token = secrets.token_urlsafe(18)
        self._medios: list[Medio] = []
        self._candados: dict[str, threading.Lock] = {}
        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._srv.daemon_threads = True
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self._srv.server_address[1]}/{self.token}"

    def publicar(self, medios: list[Medio]) -> None:
        self._medios = list(medios)

    def cerrar(self) -> None:
        self._srv.shutdown()

    def info(self, i: int) -> dict:
        """Qué tiene que mostrar la interfaz para el medio i."""
        m = self._medios[i]
        ext = m.ruta.suffix.lower()
        if m.grupo == "imagen":
            ruta = "m" if ext in IMAGEN_NAVEGADOR else "raw" if ext in RAW_FOTO else "conv"
            return {"tipo": "imagen", "url": f"{self.base}/{ruta}/{i}"}
        if m.grupo == "audio":
            return {"tipo": "audio", "url": f"{self.base}/m/{i}"}
        return {"tipo": "video", "url": f"{self.base}/m/{i}",
                "fotogramas": [f"{self.base}/frame/{i}/{k}" for k in range(FOTOGRAMAS)] if self.ffmpeg else []}

    # --- generación cacheada ---

    def _clave(self, m: Medio, extra: str) -> Path:
        st = m.ruta.stat()
        h = hashlib.sha1(f"{m.ruta}|{st.st_size}|{int(st.st_mtime)}|{extra}".encode()).hexdigest()
        return self.cache / f"{h}.jpg"

    def _generar(self, m: Medio, extra: str, fn) -> Path | None:
        destino = self._clave(m, extra)
        with self._candados.setdefault(str(destino), threading.Lock()):
            if destino.exists():
                return destino
            self.cache.mkdir(parents=True, exist_ok=True)
            return destino if fn(destino) else None

    def jpeg_raw(self, m: Medio) -> Path | None:
        def hacer(destino: Path) -> bool:
            datos = jpeg_embebido(m.ruta)
            if datos:
                destino.write_bytes(datos)
            return bool(datos)
        return self._generar(m, "raw", hacer)

    def convertido(self, m: Medio) -> Path | None:
        if not self.ffmpeg:
            return None
        return self._generar(m, "conv", lambda d: _ffmpeg_a_jpeg(self.ffmpeg, m.ruta, d, [], 2400))

    def fotograma(self, m: Medio, k: int) -> Path | None:
        if not self.ffmpeg:
            return None

        def hacer(destino: Path) -> bool:
            dur = duracion(self.ffmpeg, m.ruta) or 0
            t = dur * (k + 0.5) / FOTOGRAMAS
            return _ffmpeg_a_jpeg(self.ffmpeg, m.ruta, destino, ["-ss", f"{t:.2f}"], 960) or \
                _ffmpeg_a_jpeg(self.ffmpeg, m.ruta, destino, [], 960)
        return self._generar(m, f"frame{k}", hacer)

    # --- HTTP ---

    def _handler(self):
        servidor = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):         # silencio
                pass

            def do_GET(self):
                partes = self.path.split("?")[0].strip("/").split("/")
                if len(partes) < 3 or not secrets.compare_digest(partes[0], servidor.token):
                    return self.send_error(404)
                try:
                    i = int(partes[2])
                    m = servidor._medios[i]
                except (ValueError, IndexError):
                    return self.send_error(404)
                try:
                    accion = partes[1]
                    if accion == "m":
                        return self._archivo(m.ruta, TIPOS.get(m.ruta.suffix.lower(), "application/octet-stream"))
                    if accion == "raw":
                        r = servidor.jpeg_raw(m)
                    elif accion == "conv":
                        r = servidor.convertido(m)
                    elif accion == "frame" and len(partes) == 4:
                        r = servidor.fotograma(m, int(partes[3]))
                    else:
                        return self.send_error(404)
                    return self._archivo(r, "image/jpeg") if r else self.send_error(415)
                except (ConnectionError, OSError, subprocess.SubprocessError):
                    try:
                        self.send_error(500)
                    except OSError:
                        pass

            def _archivo(self, ruta: Path, tipo: str) -> None:
                tam = ruta.stat().st_size
                inicio, fin, estado = 0, tam - 1, 200
                rango = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "") or "")
                if rango and (rango[1] or rango[2]):
                    if rango[1]:
                        inicio = int(rango[1])
                        fin = min(int(rango[2]), tam - 1) if rango[2] else tam - 1
                    else:                          # "bytes=-500": los últimos 500
                        inicio = max(0, tam - int(rango[2]))
                    if inicio > fin or inicio >= tam:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{tam}")
                        self.end_headers()
                        return
                    estado = 206
                self.send_response(estado)
                self.send_header("Content-Type", tipo)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(fin - inicio + 1))
                self.send_header("Cache-Control", "no-store")
                if estado == 206:
                    self.send_header("Content-Range", f"bytes {inicio}-{fin}/{tam}")
                self.end_headers()
                restante = fin - inicio + 1
                with open(ruta, "rb") as f:
                    f.seek(inicio)
                    while restante > 0:
                        bloque = f.read(min(1024 * 1024, restante))
                        if not bloque:
                            break
                        try:
                            self.wfile.write(bloque)
                        except (ConnectionError, OSError):   # el reproductor cortó (seek, cerrar)
                            return
                        restante -= len(bloque)

        return Handler
