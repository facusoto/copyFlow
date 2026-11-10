"""Identificación del dispositivo (cámara, dron...) a partir de la estructura de la tarjeta."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import CARPETA_DISPOSITIVO_DESCONOCIDO


@dataclass(frozen=True)
class Dispositivo:
    nombre: str          # lo que ve el usuario: "Dron DJI"
    carpeta: str         # subcarpeta dentro de la producción: "Drone"
    reconocido: bool


DESCONOCIDO = Dispositivo("Desconocido", CARPETA_DISPOSITIVO_DESCONOCIDO, False)


def identificar(origen: Path | str, perfiles: list[dict]) -> Dispositivo:
    origen = Path(origen)
    for perfil in perfiles:
        firmas = perfil.get("firmas") or []
        if firmas and all(_existe(origen, f) for f in firmas):
            return Dispositivo(perfil["nombre"], perfil.get("carpeta") or perfil["nombre"], True)
    return DESCONOCIDO


def _existe(origen: Path, patron: str) -> bool:
    try:
        return next(origen.glob(patron, case_sensitive=False), None) is not None
    except OSError:
        return False
