"""Producciones y el flujo de varias tarjetas por producción.

Una producción es una carpeta con un manifiesto `.copyflow/produccion.json` que registra
cada tarjeta copiada (ingesta). El manifiesto viaja con la carpeta vía Syncthing.

"Producción abierta": la que el camarógrafo está descargando ahora. Queda guardada en la
PC (no en la raíz) hasta que toque "Terminé", aunque cierre el programa o se corte la luz.
Mientras haya una abierta, cada tarjeta nueva se ofrece primero para esa producción.
"""
from __future__ import annotations

import getpass
import json
import socket
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from . import naming
from .config import directorio_config, escribir_json_atomico

DIR_META = ".copyflow"
ARCHIVO_MANIFIESTO = "produccion.json"


@dataclass
class Produccion:
    ruta: Path
    cliente: str
    fecha: date
    titulo: str
    descripcion: str = ""
    ingestas: list[dict] = field(default_factory=list)

    @property
    def nombre(self) -> str:
        return self.ruta.name

    @property
    def ruta_manifiesto(self) -> Path:
        return self.ruta / DIR_META / ARCHIVO_MANIFIESTO

    def guardar(self) -> None:
        self.ruta_manifiesto.parent.mkdir(parents=True, exist_ok=True)
        escribir_json_atomico(self.ruta_manifiesto, {
            "version": 1,
            "cliente": self.cliente,
            "fecha": self.fecha.isoformat(),
            "titulo": self.titulo,
            "descripcion": self.descripcion,
            "ingestas": self.ingestas,
        })

    def agregar_ingesta(self, ingesta: dict) -> None:
        self.ingestas.append(ingesta)
        self.guardar()

    def ingesta_con_huella(self, huella: str) -> dict | None:
        return next((i for i in self.ingestas if i.get("huella") == huella and i.get("completa")), None)

    def resumen_tarjetas(self) -> list[dict]:
        """Lo que se muestra en la pantalla de la producción: 'Sony ✓ 124 archivos'."""
        return [{
            "dispositivo": i.get("dispositivo", {}).get("nombre", "?"),
            "volumen": i.get("volumen", {}).get("etiqueta", ""),
            "archivos": i.get("resumen", {}).get("copiados", 0) + i.get("resumen", {}).get("omitidos", 0),
            "bytes": i.get("resumen", {}).get("bytes", 0),
            "cuando": i.get("fin"),
            "completa": i.get("completa", False),
        } for i in self.ingestas]

    @classmethod
    def abrir(cls, ruta: Path | str) -> "Produccion":
        """Abre una producción. Si no tiene manifiesto (carpetas viejas) lo deduce del nombre."""
        ruta = Path(ruta)
        manifiesto = ruta / DIR_META / ARCHIVO_MANIFIESTO
        if manifiesto.exists():
            d = json.loads(manifiesto.read_text(encoding="utf-8"))
            return cls(ruta, d["cliente"], date.fromisoformat(d["fecha"]), d["titulo"],
                       d.get("descripcion", ""), d.get("ingestas", []))
        leido = naming.leer_nombre_produccion(ruta.name)
        if not leido:
            raise ValueError(f"'{ruta.name}' no es una carpeta de producción (AAAA-MM-DD - Título).")
        fecha, titulo = leido
        cliente = ruta.parents[2].name if len(ruta.parents) >= 3 else ""
        return cls(ruta, cliente, fecha, titulo)


def crear(raiz: Path | str, cliente: str, fecha: date, titulo: str | None,
          descripcion: str = "", subcarpetas: list[str] | None = None) -> Produccion:
    """Crea la producción, o abre la existente si ya hay una con el mismo nombre."""
    ruta = naming.ruta_produccion(raiz, cliente, fecha, titulo)
    if ruta.exists():
        prod = Produccion.abrir(ruta)
        if descripcion and not prod.descripcion:
            prod.descripcion = descripcion
            prod.guardar()
        return prod
    ruta.mkdir(parents=True)
    for sub in subcarpetas or []:
        (ruta / naming.limpiar_nombre(sub)).mkdir(exist_ok=True)
    prod = Produccion(ruta, naming.limpiar_nombre(cliente), fecha,
                      naming.leer_nombre_produccion(ruta.name)[1], descripcion)
    prod.guardar()
    return prod


def listar(raiz: Path | str, cliente: str | None = None) -> list[Path]:
    """Carpetas de producción con el formato estándar: <cliente>/<AAAA>/<MM - Mes>/<AAAA-MM-DD - X>."""
    raiz = Path(raiz)
    clientes = [raiz / cliente] if cliente else _subdirs(raiz)
    resultado = []
    for c in clientes:
        for anio in _subdirs(c):
            if not (anio.name.isdigit() and len(anio.name) == 4):
                continue
            for mes in _subdirs(anio):
                resultado += [p for p in _subdirs(mes) if naming.leer_nombre_produccion(p.name)]
    return sorted(resultado, key=lambda p: p.name, reverse=True)


def _subdirs(ruta: Path) -> list[Path]:
    try:
        return [d for d in ruta.iterdir() if d.is_dir() and not d.name.startswith(".")]
    except OSError:
        return []


def buscar_tarjeta_copiada(raiz: Path | str, huella: str) -> tuple[Produccion, dict] | None:
    """¿Esta tarjeta (mismo contenido) ya se copió completa en alguna producción?"""
    for ruta in listar(raiz):
        if not (ruta / DIR_META / ARCHIVO_MANIFIESTO).exists():
            continue
        try:
            prod = Produccion.abrir(ruta)
        except (OSError, ValueError, KeyError):
            continue
        ingesta = prod.ingesta_con_huella(huella)
        if ingesta:
            return prod, ingesta
    return None


def sugerir_destinos(raiz: Path | str, fecha_material: date | None,
                     abierta: Path | None, margen_dias: int = 1) -> list[Path]:
    """Producciones a las que probablemente pertenece una tarjeta nueva, en orden:
    1) la producción abierta, 2) producciones con fecha cercana a la del material."""
    resultado: list[Path] = []
    if abierta and Path(abierta).is_dir():
        resultado.append(Path(abierta))
    if fecha_material:
        for ruta in listar(raiz):
            fecha, _ = naming.leer_nombre_produccion(ruta.name)
            if abs((fecha - fecha_material).days) <= margen_dias and ruta not in resultado:
                resultado.append(ruta)
    return resultado


# --- Producción abierta (estado local de esta PC) --------------------------------------

def _ruta_estado(directorio: Path | None) -> Path:
    return (directorio or directorio_config()) / "estado.json"


def produccion_abierta(directorio: Path | None = None) -> Path | None:
    ruta = _ruta_estado(directorio)
    if not ruta.exists():
        return None
    try:
        valor = json.loads(ruta.read_text(encoding="utf-8")).get("produccion_abierta")
    except (OSError, ValueError):
        return None
    return Path(valor) if valor and Path(valor).is_dir() else None


def abrir_sesion(prod: Produccion, directorio: Path | None = None) -> None:
    ruta = _ruta_estado(directorio)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_json_atomico(ruta, {"produccion_abierta": str(prod.ruta), "desde": datetime.now().isoformat()})


def cerrar_sesion(directorio: Path | None = None) -> None:
    _ruta_estado(directorio).unlink(missing_ok=True)


def quien() -> dict:
    return {"usuario": getpass.getuser(), "equipo": socket.gethostname()}


def diferencia_fecha(fecha_formulario: date, fecha_material: date | None) -> timedelta | None:
    """Para avisar 'el material es de julio y pusiste agosto'."""
    return None if fecha_material is None else fecha_formulario - fecha_material
