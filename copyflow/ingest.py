"""Motor de copia verificada.

Por cada archivo:
  1. se copia a `<raíz>/.copyflow-tmp/<ingesta>/xxxx.part` calculando xxh3-128 mientras se lee,
  2. se relee el temporal y se compara el hash,
  3. recién ahí se renombra a su nombre final (mismo disco => instantáneo).

Así Syncthing nunca ve archivos a medio copiar en la producción (agregar `/.copyflow-tmp`
al .stignore de la raíz) y nunca se pisa nada: si el destino existe y es idéntico se omite,
si es distinto se renombra con sufijo (C0001_2.MP4) junto con sus acompañantes.
"""
from __future__ import annotations

import os
import shutil
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import xxhash

from .devices import Volumen
from .production import Produccion, quien
from .profiles import Dispositivo
from .scanner import Escaneo, Medio

BLOQUE = 8 * 1024 * 1024
DIR_TEMPORAL = ".copyflow-tmp"
MARGEN_ESPACIO = 512 * 1024 * 1024


class Cancelado(Exception):
    pass


class EspacioInsuficiente(Exception):
    pass


class ErrorVerificacion(Exception):
    pass


@dataclass
class Progreso:
    archivo: str
    indice: int              # medio actual (1..total_medios)
    total_medios: int
    hecho: int               # bytes procesados (copia + verificación)
    total: int               # 2 x bytes a copiar
    fase: str                # "copiando" | "verificando" | "comparando"

    @property
    def porcentaje(self) -> float:
        return 100.0 if self.total == 0 else min(100.0, self.hecho * 100 / self.total)


def hash_archivo(ruta: Path, avance: Callable[[int], None] | None = None,
                 cancelar: threading.Event | None = None) -> str:
    h = xxhash.xxh3_128()
    with open(ruta, "rb") as f:
        while bloque := f.read(BLOQUE):
            _chequear(cancelar)
            h.update(bloque)
            if avance:
                avance(len(bloque))
    return h.hexdigest()


def copiar_verificado(origen: Path, destino: Path, dir_tmp: Path,
                      avance: Callable[[int, str], None] | None = None,
                      cancelar: threading.Event | None = None) -> str:
    avance = avance or (lambda n, fase: None)
    dir_tmp.mkdir(parents=True, exist_ok=True)
    tmp = dir_tmp / f"{uuid.uuid4().hex}.part"
    try:
        h = xxhash.xxh3_128()
        with open(origen, "rb") as fi, open(tmp, "wb") as fo:
            while bloque := fi.read(BLOQUE):
                _chequear(cancelar)
                h.update(bloque)
                fo.write(bloque)
                avance(len(bloque), "copiando")
            fo.flush()
            os.fsync(fo.fileno())
        hash_origen = h.hexdigest()
        if hash_archivo(tmp, lambda n: avance(n, "verificando"), cancelar) != hash_origen:
            raise ErrorVerificacion(f"La copia de {origen.name} no coincide con el original.")
        shutil.copystat(origen, tmp)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            raise FileExistsError(destino)
        os.rename(tmp, destino)
        return hash_origen
    finally:
        tmp.unlink(missing_ok=True)


def ingerir(escaneo: Escaneo, produccion: Produccion, dispositivo: Dispositivo, raiz: Path | str,
            seleccion: list[Medio] | None = None, volumen: Volumen | None = None,
            modo: str = "aplanar", progreso: Callable[[Progreso], None] | None = None,
            cancelar: threading.Event | None = None) -> dict:
    """Copia los medios (y sus acompañantes) a <producción>/<dispositivo.carpeta>/ y
    registra la ingesta en el manifiesto de la producción. Devuelve la ingesta."""
    medios = list(seleccion if seleccion is not None else escaneo.medios)
    destino_base = produccion.ruta / dispositivo.carpeta
    bytes_totales = sum(m.tamano_total for m in medios)
    _verificar_espacio(produccion.ruta, bytes_totales)

    ingesta_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    dir_tmp = Path(raiz) / DIR_TEMPORAL / ingesta_id
    estado = Progreso("", 0, len(medios), 0, 2 * bytes_totales, "copiando")

    def avance(n: int, fase: str) -> None:
        estado.hecho += n
        estado.fase = fase
        if progreso:
            progreso(estado)

    archivos: list[dict] = []
    reservados: set[Path] = set()
    inicio = datetime.now()
    cancelada = False
    error_general = None
    try:
        for i, medio in enumerate(medios, 1):
            estado.indice, estado.archivo = i, medio.relativa.name
            if not escaneo.origen.exists():
                raise OSError("La tarjeta se desconectó durante la copia.")
            archivos += _copiar_grupo(medio, escaneo.origen, destino_base, produccion.ruta, modo,
                                      reservados, dir_tmp, avance, cancelar)
    except Cancelado:
        cancelada = True
    except OSError as e:
        error_general = str(e)
    finally:
        shutil.rmtree(dir_tmp, ignore_errors=True)
        _borrar_si_vacio(dir_tmp.parent)

    errores = [a for a in archivos if a["estado"] == "error"]
    ingesta = {
        "id": ingesta_id,
        "inicio": inicio.isoformat(timespec="seconds"),
        "fin": datetime.now().isoformat(timespec="seconds"),
        "completa": not cancelada and not errores and error_general is None
                    and len({a["medio"] for a in archivos}) == len(medios),
        "cancelada": cancelada,
        "error": error_general,
        "quien": quien(),
        "dispositivo": {"nombre": dispositivo.nombre, "carpeta": dispositivo.carpeta},
        "volumen": {"etiqueta": volumen.etiqueta, "serie": volumen.serie} if volumen else {},
        "origen": str(escaneo.origen),
        "huella": escaneo.huella() if seleccion is None else None,
        "modo": modo,
        "resumen": {
            "copiados": sum(a["estado"] == "copiado" for a in archivos),
            "omitidos": sum(a["estado"] == "omitido" for a in archivos),
            "errores": len(errores),
            "bytes": sum(a["tamano"] for a in archivos if a["estado"] == "copiado"),
        },
        "archivos": archivos,
    }
    produccion.agregar_ingesta(ingesta)
    return ingesta


def _copiar_grupo(medio: Medio, origen: Path, destino_base: Path, raiz_prod: Path, modo: str,
                  reservados: set[Path], dir_tmp: Path, avance, cancelar) -> list[dict]:
    """Copia un medio y sus acompañantes con el mismo nombre base final."""
    carpeta = destino_base / medio.relativa.parent if modo == "preservar" else destino_base
    stem, ext = medio.ruta.stem, medio.ruta.suffix
    grupo = [medio.ruta, *medio.acompanantes]

    # Elegir el nombre final: el original, o con sufijo si existe algo distinto.
    k = 1
    hash_existente = None
    while True:
        nuevo_stem = stem if k == 1 else f"{stem}_{k}"
        destino = carpeta / f"{nuevo_stem}{ext}"
        if destino not in reservados:
            if not destino.exists():
                break
            if destino.stat().st_size == medio.tamano:
                hash_existente = _hash_si_iguales(medio.ruta, destino, avance, cancelar)
                if hash_existente:
                    break                   # ya está copiado: se omite (y se completan acompañantes)
        k += 1
    reservados.add(destino)

    resultado = []
    for src in grupo:
        dst = carpeta / f"{nuevo_stem}{src.stem[len(stem):]}{src.suffix}"
        registro = {
            "medio": str(medio.relativa),
            "origen": str(src.relative_to(origen)),
            "destino": str(dst.relative_to(raiz_prod)),
            "tamano": src.stat().st_size,
            "hash": None,
            "estado": "copiado",
        }
        try:
            if dst.exists():
                if src is medio.ruta:
                    h = hash_existente
                elif dst.stat().st_size == registro["tamano"]:
                    h = _hash_si_iguales(src, dst, avance, cancelar)
                else:
                    h = None
                if not h:
                    raise FileExistsError(f"Ya existe un {dst.name} distinto.")
                registro["estado"], registro["hash"] = "omitido", h
            else:
                registro["hash"] = copiar_verificado(src, dst, dir_tmp, avance, cancelar)
        except Cancelado:
            raise
        except (OSError, ErrorVerificacion) as e:
            if not origen.exists():
                raise OSError("La tarjeta se desconectó durante la copia.") from e
            registro["estado"] = "error"
            registro["error"] = str(e)
        resultado.append(registro)
    return resultado


def _hash_si_iguales(a: Path, b: Path, avance, cancelar) -> str | None:
    ha = hash_archivo(a, lambda n: avance(n, "comparando"), cancelar)
    return ha if ha == hash_archivo(b, lambda n: avance(n, "comparando"), cancelar) else None


def _verificar_espacio(destino: Path, necesarios: int) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(destino).free
    if libre < necesarios + MARGEN_ESPACIO:
        raise EspacioInsuficiente(
            f"Faltan {(necesarios + MARGEN_ESPACIO - libre) / 1024**3:.1f} GB libres en el disco de destino.")


def _chequear(cancelar: threading.Event | None) -> None:
    if cancelar is not None and cancelar.is_set():
        raise Cancelado()


def _borrar_si_vacio(ruta: Path) -> None:
    try:
        ruta.rmdir()
    except OSError:
        pass


def asegurar_stignore(raiz: Path | str) -> bool:
    """Agrega `/.copyflow-tmp` al .stignore de la raíz. Devuelve True si lo modificó.
    Llamarlo sólo con el OK del usuario (asistente de primer uso)."""
    ruta = Path(raiz) / ".stignore"
    linea = f"/{DIR_TEMPORAL}"
    actual = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    if linea in actual.splitlines():
        return False
    separador = "" if not actual or actual.endswith("\n") else "\n"
    ruta.write_text(f"{actual}{separador}{linea}\n", encoding="utf-8")
    return True
