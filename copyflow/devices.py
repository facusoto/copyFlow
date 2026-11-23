"""Detección de tarjetas/discos conectados.

Se identifican por número de serie del volumen (no por letra: la letra cambia entre PCs
y entre conexiones). Se excluyen siempre el disco del sistema y el que contiene la raíz.
"""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

TIPOS = {2: "extraible", 3: "fijo", 4: "red", 5: "cdrom", 6: "ram"}


@dataclass(frozen=True)
class Volumen:
    raiz: str            # "F:\\"
    etiqueta: str        # "Untitled", "SONY", ...
    serie: str           # "1A2B-3C4D"
    tipo: str            # extraible | fijo | red | cdrom | ram | desconocido
    total: int
    libre: int

    @property
    def nombre_visible(self) -> str:
        letra = self.raiz.rstrip("\\/")
        return f"{self.etiqueta} ({letra})" if self.etiqueta else f"Disco ({letra})"


def listar_volumenes() -> list[Volumen]:
    return _listar_windows() if sys.platform == "win32" else _listar_generico()


def candidatos(volumenes: list[Volumen], ignorados: list[str], raiz_producciones: str | None) -> list[Volumen]:
    """Volúmenes que tiene sentido ofrecer para copiar."""
    sistema = _unidad(os.environ.get("SystemDrive", "C:"))
    destino = _unidad(raiz_producciones) if raiz_producciones else None
    ignorados_set = {s.upper() for s in ignorados}
    return [
        v for v in volumenes
        if v.tipo in ("extraible", "fijo", "simulada")
        and _unidad(v.raiz) not in (sistema, destino)
        and v.serie.upper() not in ignorados_set
    ]


def _unidad(ruta: str) -> str:
    return os.path.splitdrive(str(ruta))[0].upper().rstrip("\\/") or str(ruta).upper()


def _listar_windows() -> list[Volumen]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.windll.kernel32
    # Evita el cartel "No hay disco en la unidad" con lectores de tarjeta vacíos.
    anterior = k32.SetErrorMode(0x0001 | 0x8000)
    try:
        mascara = k32.GetLogicalDrives()
        resultado = []
        for i in range(26):
            if not mascara & (1 << i):
                continue
            raiz = f"{chr(65 + i)}:\\"
            tipo = TIPOS.get(k32.GetDriveTypeW(raiz), "desconocido")
            etiqueta = ctypes.create_unicode_buffer(261)
            sistema_archivos = ctypes.create_unicode_buffer(261)
            serie = wintypes.DWORD()
            ok = k32.GetVolumeInformationW(raiz, etiqueta, 261, ctypes.byref(serie), None, None,
                                           sistema_archivos, 261)
            if not ok:          # lector sin tarjeta, unidad inaccesible
                continue
            try:
                uso = shutil.disk_usage(raiz)
            except OSError:
                continue
            s = serie.value
            nombre, numero = etiqueta.value, f"{s >> 16:04X}-{s & 0xFFFF:04X}"
            carpeta = _destino_subst(k32, raiz[:2])
            if carpeta:
                # Unidad creada con `subst` (ej. "herramientas\Simular tarjeta.bat"): hereda el serial y la
                # etiqueta del disco real, así que se le da identidad propia para que no quede
                # escondida si ese disco está ignorado.
                tipo, nombre, numero = "simulada", Path(carpeta).name or carpeta, f"SUBST-{raiz[0]}"
            resultado.append(Volumen(raiz, nombre, numero, tipo, uso.total, uso.free))
        return resultado
    finally:
        k32.SetErrorMode(anterior)


def _destino_subst(k32, letra: str) -> str | None:
    """'T:' -> 'E:\\dronitos para probar' si T: es una unidad subst; None si es un disco real."""
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    if not k32.QueryDosDeviceW(letra, buf, 1024):
        return None
    destino = buf.value
    return destino[4:] if destino.startswith("\\??\\") else None


def _listar_generico() -> list[Volumen]:
    import psutil

    resultado = []
    for p in psutil.disk_partitions(all=False):
        try:
            uso = shutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        tipo = "extraible" if "removable" in p.opts else "fijo"
        resultado.append(Volumen(p.mountpoint, Path(p.mountpoint).name, p.device, tipo, uso.total, uso.free))
    return resultado
