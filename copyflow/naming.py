"""Nombres y rutas estandarizadas.

    <raíz>\\<Cliente>\\<AAAA>\\<MM - Mes>\\<AAAA-MM-DD - Título>\\<Dispositivo>\\...
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

_INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_PRODUCCION = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) - (.+)$")
LARGO_MAXIMO = 80


def limpiar_nombre(texto: str) -> str:
    """Convierte texto libre en un nombre de carpeta válido en Windows.

    'Autel: unboxing / v2 ' -> 'Autel unboxing v2'
    """
    limpio = _INVALIDOS.sub(" ", texto or "")
    limpio = re.sub(r"\s+", " ", limpio).strip().rstrip(". ")
    limpio = limpio[:LARGO_MAXIMO].rstrip(". ")
    if not limpio:
        raise ValueError("El nombre quedó vacío después de limpiar caracteres inválidos.")
    if limpio.upper() in _RESERVADOS:
        limpio += "_"
    return limpio


def carpeta_mes(fecha: date) -> str:
    return f"{fecha.month:02d} - {MESES[fecha.month - 1]}"


def nombre_produccion(fecha: date, titulo: str) -> str:
    return f"{fecha.isoformat()} - {limpiar_nombre(titulo)}"


def ruta_produccion(raiz: Path | str, cliente: str, fecha: date, titulo: str | None) -> Path:
    """Si no hay título se usa el nombre del cliente (como '2026-10-16 - La Mecca')."""
    cliente = limpiar_nombre(cliente)
    titulo = titulo if titulo and titulo.strip() else cliente
    return Path(raiz) / cliente / f"{fecha.year:04d}" / carpeta_mes(fecha) / nombre_produccion(fecha, titulo)


def leer_nombre_produccion(nombre: str) -> tuple[date, str] | None:
    """'2026-11-06 - Toxic Shine' -> (date(2026, 11, 6), 'Toxic Shine'); None si no respeta el formato."""
    m = _PRODUCCION.match(nombre)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3])), m[4]
    except ValueError:
        return None
