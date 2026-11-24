"""Portadas de cada producción: cuadros sacados con ffmpeg de momentos al azar de sus videos.

Se guardan en `<raíz>/.copyflow/portadas/<ruta de la producción>/` como JPEG chicos. La carpeta
`.copyflow` de la raíz siempre se sincroniza (ver sync.COMPARTIDO), así que las portadas que arma
una PC las ve la otra aunque la producción en sí no se sincronice.

Cada archivo tiene un nombre al azar: si las dos PCs arman portadas de la misma producción a la
vez, se suman en vez de chocar (Syncthing no genera conflictos).
"""
from __future__ import annotations

import base64
import os
import random
import re
import secrets
import subprocess
from pathlib import Path

from .thumbs import RAW_FOTO, RAW_VIDEO, SIN_VENTANA, jpeg_embebido

CANTIDAD = 6
LADO = 720                      # lado mayor de la imagen, en píxeles
VIDEO = {".mp4", ".mov", ".mxf", ".mts", ".m2ts", ".avi", ".mkv", ".m4v", ".insv", ".lrv"}
FOTO = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"} | RAW_FOTO
MINIMO_VIDEO = 2 * 1024 ** 2    # los videos más chicos suelen ser pruebas o clips vacíos
_NOMBRE = re.compile(r"^[0-9a-f]{12}\.jpg$")
_IGNORAR = {".copyflow", ".stversions", ".copyflow-tmp"}


def carpeta(raiz: str | Path, rel: str) -> Path:
    return Path(raiz) / ".copyflow" / "portadas" / Path(*rel.split("/"))


def listar(raiz: str | Path, rel: str) -> list[str]:
    """Nombres de las portadas de una producción (puede no haber ninguna)."""
    try:
        return sorted(e.name for e in os.scandir(carpeta(raiz, rel)) if e.is_file() and _NOMBRE.match(e.name))
    except OSError:
        return []


def leer(raiz: str | Path, rel: str, nombre: str) -> str | None:
    """Data URI de una portada. Solo nombres generados por CopyFlow (nada de rutas arbitrarias)."""
    if not _NOMBRE.match(nombre) or ".." in rel.split("/"):
        return None
    try:
        datos = (carpeta(raiz, rel) / nombre).read_bytes()
    except OSError:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(datos).decode()


def medios(ruta: Path) -> tuple[list[Path], list[Path]]:
    """(videos, fotos) de una producción, sin lo interno de CopyFlow/Syncthing."""
    videos, fotos = [], []
    for actual, dirs, archivos in os.walk(ruta):
        dirs[:] = [d for d in dirs if d not in _IGNORAR]
        for a in archivos:
            ext = os.path.splitext(a)[1].lower()
            if a.startswith(("~syncthing~", ".syncthing.")) or ".sync-conflict-" in a:
                continue
            p = Path(actual) / a
            if ext in VIDEO and ext not in RAW_VIDEO:
                try:
                    if p.stat().st_size >= MINIMO_VIDEO:
                        videos.append(p)
                except OSError:
                    pass
            elif ext in FOTO:
                fotos.append(p)
    return videos, fotos


_DURACION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def duracion(ffmpeg: str, video: Path) -> float | None:
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], capture_output=True, timeout=20,
                           creationflags=SIN_VENTANA, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = _DURACION.search(r.stderr.decode("utf-8", "replace"))
    if not m:
        return None
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def elegir_momentos(videos: list[Path], cantidad: int, azar: random.Random) -> list[Path]:
    """Qué video usar para cada portada: distintos videos mientras alcancen; con pocos, se repiten
    (cada uso cae en otro momento al azar). Los más largos tienen un poco más de chance."""
    if not videos:
        return []
    pool = list(videos)
    azar.shuffle(pool)
    if len(pool) > cantidad:
        pesos = [max(1.0, p.stat().st_size ** 0.5) for p in pool]
        elegidos: list[Path] = []
        while len(elegidos) < cantidad:
            p = azar.choices(pool, pesos)[0]
            i = pool.index(p)
            elegidos.append(p)
            del pool[i], pesos[i]
        return elegidos
    return [pool[i % len(pool)] for i in range(cantidad)]


def _escala() -> str:
    # Lado mayor = LADO, respetando proporción (y la rotación del celular, que ffmpeg aplica solo).
    return f"scale='if(gt(iw,ih),{LADO},-2)':'if(gt(iw,ih),-2,{LADO})'"


def _ffmpeg_cuadro(ffmpeg: str, previo: list[str], fuente: Path, filtros: str, destino: Path, tmpdir: Path) -> bool:
    # Se arma fuera de .copyflow (en .copyflow-tmp, que no se sincroniza) y se mueve al final:
    # Syncthing nunca ve un JPEG a medio escribir.
    tmp = tmpdir / f"{destino.stem}.jpg"
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", *previo, "-i", str(fuente),
           "-frames:v", "1", "-vf", filtros, "-q:v", "4", "-y", str(tmp)]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90,
                       creationflags=SIN_VENTANA | _PRIORIDAD_BAJA, check=False)
    except (OSError, subprocess.TimeoutExpired):
        tmp.unlink(missing_ok=True)
        return False
    if tmp.exists() and tmp.stat().st_size > 0:
        os.replace(tmp, destino)
        return True
    tmp.unlink(missing_ok=True)
    return False


_PRIORIDAD_BAJA = 0x00004000 if os.name == "nt" else 0       # BELOW_NORMAL_PRIORITY_CLASS


def generar(ffmpeg: str, raiz: str | Path, rel: str, cantidad: int = CANTIDAD,
            azar: random.Random | None = None, reemplazar: bool = False) -> int:
    """Arma hasta `cantidad` portadas nuevas de la producción y devuelve cuántas salieron.

    Con `reemplazar`, las anteriores se borran recién después de tener las nuevas (nunca queda
    la producción sin portada por un error a mitad de camino)."""
    azar = azar or random.Random()
    ruta = Path(raiz) / Path(*rel.split("/"))
    videos, fotos = medios(ruta)
    destino = carpeta(raiz, rel)
    anteriores = listar(raiz, rel)
    hechas = 0
    destino.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(raiz) / ".copyflow-tmp" / "portadas"
    tmpdir.mkdir(parents=True, exist_ok=True)
    duraciones: dict[Path, float | None] = {}
    for video in elegir_momentos(videos, cantidad, azar):
        if video not in duraciones:
            duraciones[video] = duracion(ffmpeg, video)
        d = duraciones[video]
        if not d or d < 1:
            continue
        t = azar.uniform(d * 0.1, d * 0.9)
        # `thumbnail` elige el cuadro más representativo de unos cuantos seguidos: evita negros y barridos.
        if _ffmpeg_cuadro(ffmpeg, ["-ss", f"{t:.2f}"], video, f"thumbnail=20,{_escala()}",
                          destino / f"{secrets.token_hex(6)}.jpg", tmpdir):
            hechas += 1
    if hechas < cantidad and fotos:
        for foto in azar.sample(fotos, min(len(fotos), cantidad - hechas)):
            fuente, temporal = foto, None
            if foto.suffix.lower() in RAW_FOTO:
                try:
                    datos = jpeg_embebido(foto)
                except OSError:
                    datos = None
                if not datos:
                    continue
                temporal = tmpdir / f"{secrets.token_hex(6)}.raw.jpg"
                temporal.write_bytes(datos)
                fuente = temporal
            try:
                if _ffmpeg_cuadro(ffmpeg, [], fuente, _escala(), destino / f"{secrets.token_hex(6)}.jpg", tmpdir):
                    hechas += 1
            finally:
                if temporal:
                    temporal.unlink(missing_ok=True)
    if hechas and reemplazar:
        for nombre in anteriores:
            (destino / nombre).unlink(missing_ok=True)
    if not hechas and not anteriores:
        try:
            destino.rmdir()
        except OSError:
            pass
    return hechas


def tiene_medios(ruta: Path) -> bool:
    videos, fotos = medios(ruta)
    return bool(videos or fotos)
