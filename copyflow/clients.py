"""Clientes: la lista sale de las carpetas de la raíz (compartidas por Syncthing).

La detección "anti diagno track": antes de crear un cliente nuevo se compara contra los
existentes y contra alias aprendidos, para que "diagno track" proponga "DiagnoTruck".
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from .config import escribir_json_atomico

DIR_COMPARTIDO = ".copyflow"            # dentro de la raíz: se sincroniza
ARCHIVO_ALIAS = "clientes.json"
UMBRAL_SIMILITUD = 0.8


def normalizar(texto: str) -> str:
    """'Diagno Truck!' -> 'diagnotruck'  ·  'Ñandú Café' -> 'nanducafe'"""
    sin_tildes = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return "".join(c for c in sin_tildes.lower() if c.isalnum())


def _palabras(texto: str) -> list[str]:
    return [normalizar(p) for p in texto.replace("_", " ").replace("-", " ").split() if normalizar(p)]


def listar_clientes(raiz: Path | str, excluidas: list[str] | None = None) -> list[str]:
    raiz = Path(raiz)
    if not raiz.is_dir():
        return []
    fuera = {normalizar(e) for e in (excluidas or [])}
    return sorted(
        (d.name for d in raiz.iterdir()
         if d.is_dir() and not d.name.startswith((".", "_")) and normalizar(d.name) not in fuera),
        key=str.lower,
    )


@dataclass(frozen=True)
class Sugerencia:
    cliente: str
    puntaje: float
    motivo: str


@dataclass(frozen=True)
class Resolucion:
    """Resultado de interpretar lo que tipeó el usuario.

    - exacto: ya existe (se devuelve con el nombre canónico, ej. 'jdm' -> 'JDM').
    - sugerencias: no existe, pero se parece a estos (mostrar "¿Quisiste decir...?").
    - nuevo: no se parece a nada, se puede crear sin preguntar.
    """
    texto: str
    exacto: str | None
    sugerencias: list[Sugerencia]

    @property
    def nuevo(self) -> bool:
        return self.exacto is None and not self.sugerencias


def similares(texto: str, existentes: list[str], umbral: float = UMBRAL_SIMILITUD) -> list[Sugerencia]:
    n = normalizar(texto)
    if not n:
        return []
    palabras = set(_palabras(texto))
    resultado: list[Sugerencia] = []
    for cliente in existentes:
        nc = normalizar(cliente)
        if not nc:
            continue
        candidatos = [(SequenceMatcher(None, n, nc).ratio(), "nombre parecido")]
        if min(len(n), len(nc)) >= 4 and (n in nc or nc in n):
            candidatos.append((0.9, "uno contiene al otro"))
        pal_cliente = _palabras(cliente)
        if any(len(p) >= 4 and p in pal_cliente for p in palabras):
            candidatos.append((0.85, "comparten una palabra"))
        siglas = "".join(p[0] for p in pal_cliente)
        if len(pal_cliente) >= 2 and n == siglas:
            candidatos.append((0.85, "son sus siglas"))
        puntaje, motivo = max(candidatos)
        if puntaje >= umbral:
            resultado.append(Sugerencia(cliente, round(puntaje, 3), motivo))
    return sorted(resultado, key=lambda s: -s.puntaje)


def resolver(texto: str, raiz: Path | str, excluidas: list[str] | None = None) -> Resolucion:
    existentes = listar_clientes(raiz, excluidas)
    n = normalizar(texto)
    for cliente in existentes:
        if normalizar(cliente) == n:
            return Resolucion(texto, cliente, [])
    alias = cargar_alias(raiz)
    if n in alias and alias[n] in existentes:
        return Resolucion(texto, alias[n], [])
    return Resolucion(texto, None, similares(texto, existentes))


# --- Alias aprendidos ------------------------------------------------------------------
# Cuando alguien escribe "diagno track" y elige "DiagnoTruck", se guarda el alias para que
# la próxima vez se resuelva solo. Se guarda en la raíz para que todos lo compartan.

def _ruta_alias(raiz: Path | str) -> Path:
    return Path(raiz) / DIR_COMPARTIDO / ARCHIVO_ALIAS


def cargar_alias(raiz: Path | str) -> dict[str, str]:
    ruta = _ruta_alias(raiz)
    if not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8")).get("alias", {})
    except (OSError, ValueError):
        return {}


def registrar_alias(raiz: Path | str, texto: str, cliente: str) -> None:
    n = normalizar(texto)
    if not n or n == normalizar(cliente):
        return
    alias = cargar_alias(raiz)
    alias[n] = cliente
    ruta = _ruta_alias(raiz)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_json_atomico(ruta, {"alias": alias})
