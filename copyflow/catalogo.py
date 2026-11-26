"""Catálogo de producciones: todo lo que hay en la raíz, con o sin registro de CopyFlow.

    <Raíz>\\<Cliente>\\<AAAA>\\<MM - Mes>\\<AAAA-MM-DD - Título>\\<Dispositivo>\\...

- Si la producción tiene `.copyflow/produccion.json` se usa (descripción, ingestas).
- Si no (producciones anteriores a CopyFlow) se deduce cliente/fecha/título de la ruta, los
  dispositivos de las subcarpetas y el tamaño del disco; queda marcada "sin registro".
- Lo que no respeta el formato va a la bandeja "Sin ordenar", con un nombre propuesto cuando
  se puede adivinar (fecha escrita de otra forma, producción en el mes equivocado, etc.).

Las rutas se manejan relativas a la raíz y con "/" (`La Mecca/2026/11 - Noviembre/...`): es
como las nombra Syncthing y como se guardan en la configuración.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from . import clients, naming, production
from .config import escribir_json_atomico

MARCA_CONFLICTO = ".sync-conflict-"
_IGNORAR_RAIZ = {".stfolder", ".stversions", ".stignore", ".copyflow", ".copyflow-tmp"}
_MES = re.compile(r"^(\d{2}) - (.+)$")
_FECHA_SUELTA = [
    # 2026-11-21 Título · 2026_11_21 - Título · 20261121 Título
    re.compile(r"^(?P<a>\d{4})[-_. ]?(?P<m>\d{2})[-_. ]?(?P<d>\d{2})(?:\s*[-_–]\s*|\s+)(?P<t>.+)$"),
    # 21-11-2026 Título · 21/11/2026 - Título · 21.11.26 Título
    re.compile(r"^(?P<d>\d{1,2})[-_./](?P<m>\d{1,2})[-_./](?P<a>\d{2}|\d{4})(?:\s*[-_–]\s*|\s+)(?P<t>.+)$"),
]


@dataclass
class Ficha:
    """Una producción tal como la ve el catálogo (sin estado de sincronización)."""
    rel: str                       # ruta relativa a la raíz, con "/"
    cliente: str
    fecha: str                     # ISO
    titulo: str
    descripcion: str = ""
    dispositivos: list[str] = field(default_factory=list)
    tamano: int = 0
    archivos: int = 0
    con_registro: bool = False
    ingestas: int = 0
    ingestas_incompletas: int = 0
    conflictos: list[str] = field(default_factory=list)

    @property
    def nombre(self) -> str:
        return self.rel.rsplit("/", 1)[-1]


@dataclass
class SinOrdenar:
    rel: str
    tipo: str                      # "carpeta" | "archivo"
    motivo: str                    # explicación en castellano
    propuesta: str | None = None   # ruta relativa sugerida, o None si no se puede adivinar
    tamano: int = 0


@dataclass
class Catalogo:
    producciones: list[Ficha]
    sin_ordenar: list[SinOrdenar]

    def como_dict(self) -> dict:
        return {"producciones": [asdict(f) | {"nombre": f.nombre} for f in self.producciones],
                "sin_ordenar": [asdict(s) for s in self.sin_ordenar]}


def rel_de(raiz: Path | str, ruta: Path | str) -> str:
    return Path(ruta).relative_to(raiz).as_posix()


def medir(ruta: Path) -> tuple[int, int, list[str]]:
    """(bytes, archivos, conflictos) de una carpeta, sin contar `.copyflow`/`.stversions`."""
    total = n = 0
    conflictos: list[str] = []
    pila = [ruta]
    while pila:
        actual = pila.pop()
        try:
            with os.scandir(actual) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if e.name not in (".copyflow", ".stversions", ".copyflow-tmp"):
                                pila.append(Path(e.path))
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                            n += 1
                            if MARCA_CONFLICTO in e.name:
                                conflictos.append(Path(e.path).relative_to(ruta).as_posix())
                    except OSError:
                        continue
        except OSError:
            continue
    return total, n, conflictos


def listar_archivos(ruta: Path) -> dict[str, int]:
    """{ruta relativa con '/': bytes} de todos los archivos de una producción (sin .copyflow)."""
    salida: dict[str, int] = {}
    base = len(str(ruta)) + 1
    for actual, dirs, archivos in os.walk(ruta):
        dirs[:] = [d for d in dirs if d not in (".copyflow", ".stversions", ".copyflow-tmp")]
        for a in archivos:
            completo = os.path.join(actual, a)
            try:
                salida[completo[base:].replace("\\", "/")] = os.stat(completo).st_size
            except OSError:
                continue
    return salida


def _subdirs(ruta: Path) -> list[Path]:
    try:
        return sorted((d for d in ruta.iterdir() if d.is_dir()), key=lambda d: d.name.lower())
    except OSError:
        return []


def _archivos(ruta: Path) -> list[Path]:
    try:
        return [f for f in ruta.iterdir() if f.is_file()]
    except OSError:
        return []


def ficha(raiz: Path | str, ruta: Path, medir_disco: bool = True) -> Ficha:
    """Ficha de una carpeta de producción, con o sin manifiesto."""
    raiz = Path(raiz)
    try:
        sin_unir = production.unir_conflictos(ruta)
    except (OSError, ValueError, KeyError):
        sin_unir = []
    prod = production.Produccion.abrir(ruta)
    rel = rel_de(raiz, ruta)
    dispositivos = [d.name for d in _subdirs(ruta) if not d.name.startswith(".")]
    f = Ficha(rel=rel, cliente=prod.cliente or rel.split("/")[0], fecha=prod.fecha.isoformat(),
              titulo=prod.titulo, descripcion=prod.descripcion, dispositivos=dispositivos,
              con_registro=prod.ruta_manifiesto.exists(),
              ingestas=sum(1 for i in prod.ingestas if i.get("completa")),
              ingestas_incompletas=sum(1 for i in prod.ingestas if not i.get("completa")))
    if medir_disco:
        f.tamano, f.archivos, f.conflictos = medir(ruta)
    f.conflictos += [f"{production.DIR_META}/{n}" for n in sin_unir]
    return f


def indexar(raiz: Path | str, carpetas_no_cliente: list[str] | None = None,
            ignorados: list[str] | None = None, medir_disco: bool = True) -> Catalogo:
    """Recorre la raíz y separa producciones bien formadas de lo que está sin ordenar."""
    raiz = Path(raiz)
    fuera = {clients.normalizar(c) for c in carpetas_no_cliente or []}
    ignorados_set = set(ignorados or [])
    prods: list[Ficha] = []
    sueltos: list[SinOrdenar] = []

    def suelto(ruta: Path, motivo: str, propuesta: str | None = None, tipo: str = "carpeta") -> None:
        rel = rel_de(raiz, ruta)
        if rel in ignorados_set:
            return
        if propuesta == rel:
            propuesta = None
        tam = medir(ruta)[0] if tipo == "carpeta" and medir_disco else (ruta.stat().st_size if tipo == "archivo" else 0)
        sueltos.append(SinOrdenar(rel, tipo, motivo, propuesta, tam))

    for cliente in _subdirs(raiz):
        if cliente.name in _IGNORAR_RAIZ or cliente.name.startswith((".", "_")) \
                or clients.normalizar(cliente.name) in fuera:
            continue
        for f in _archivos(cliente):
            suelto(f, "Archivo suelto en la carpeta del cliente.", tipo="archivo")
        for anio in _subdirs(cliente):
            if anio.name.startswith("."):
                continue
            if not (anio.name.isdigit() and len(anio.name) == 4):
                suelto(anio, "Debería ser una carpeta de año (AAAA).",
                       _propuesta_produccion(raiz, cliente.name, anio.name))
                continue
            for f in _archivos(anio):
                suelto(f, "Archivo suelto en la carpeta del año.", tipo="archivo")
            for mes in _subdirs(anio):
                if mes.name.startswith("."):
                    continue
                n_mes = _numero_mes(mes.name)
                if n_mes is None:
                    suelto(mes, "Debería ser una carpeta de mes (MM - Mes).",
                           _propuesta_produccion(raiz, cliente.name, mes.name, int(anio.name)))
                    continue
                if mes.name != naming.carpeta_mes(date(int(anio.name), n_mes, 1)):
                    suelto(mes, "El nombre del mes no sigue el formato “MM - Mes”.",
                           rel_de(raiz, anio / naming.carpeta_mes(date(int(anio.name), n_mes, 1))))
                    continue
                for f in _archivos(mes):
                    suelto(f, "Archivo suelto en la carpeta del mes.", tipo="archivo")
                for p in _subdirs(mes):
                    if p.name.startswith("."):
                        continue
                    leido = naming.leer_nombre_produccion(p.name)
                    if not leido:
                        suelto(p, "No tiene el formato “AAAA-MM-DD - Título”.",
                               _propuesta_produccion(raiz, cliente.name, p.name, int(anio.name), n_mes))
                        continue
                    fecha, _ = leido
                    if (fecha.year, fecha.month) != (int(anio.name), n_mes):
                        correcta = naming.ruta_produccion(raiz, cliente.name, fecha, leido[1])
                        suelto(p, f"Está en {mes.name} {anio.name} pero la fecha es del {fecha:%d/%m/%Y}.",
                               rel_de(raiz, correcta))
                        continue
                    try:
                        prods.append(ficha(raiz, p, medir_disco))
                    except (OSError, ValueError, KeyError):
                        suelto(p, "Tiene un registro de CopyFlow dañado.")
    prods.sort(key=lambda f: (f.fecha, f.cliente.lower(), f.titulo.lower()), reverse=True)
    return Catalogo(prods, sueltos)


def _numero_mes(nombre: str) -> int | None:
    m = _MES.match(nombre)
    if m and 1 <= int(m[1]) <= 12:
        return int(m[1])
    limpio = clients.normalizar(nombre)
    for i, mes in enumerate(naming.MESES, 1):
        if limpio in (clients.normalizar(mes), f"{i:02d}{clients.normalizar(mes)}", f"{i}{clients.normalizar(mes)}"):
            return i
    if nombre.isdigit() and 1 <= int(nombre) <= 12:
        return int(nombre)
    return None


def interpretar_nombre(nombre: str, anio: int | None = None, mes: int | None = None) -> tuple[date, str] | None:
    """Intenta leer una fecha y un título de un nombre que no sigue el formato.

    '2026_11_21 Sucursal' -> (2026-11-21, 'Sucursal') · '21-11-2026 - Expo' -> (2026-11-21, 'Expo')
    """
    leido = naming.leer_nombre_produccion(nombre)
    if leido:
        return leido
    for patron in _FECHA_SUELTA:
        m = patron.match(nombre.strip())
        if not m:
            continue
        a = int(m["a"])
        a = a + 2000 if a < 100 else a
        try:
            fecha = date(a, int(m["m"]), int(m["d"]))
        except ValueError:
            continue
        titulo = m["t"].strip(" -_–")
        if titulo:
            return fecha, titulo
    return None


def _propuesta_produccion(raiz: Path, cliente: str, nombre: str,
                          anio: int | None = None, mes: int | None = None) -> str | None:
    leido = interpretar_nombre(nombre, anio, mes)
    if not leido:
        return None
    try:
        return rel_de(raiz, naming.ruta_produccion(raiz, cliente, leido[0], leido[1]))
    except ValueError:
        return None


# --- acciones ------------------------------------------------------------------------------

def _dentro(raiz: Path, rel: str) -> Path:
    ruta = (raiz / rel).resolve()
    if raiz.resolve() not in ruta.parents:
        raise ValueError("Esa ruta queda fuera de la carpeta de producciones.")
    return ruta


def mover(raiz: Path | str, rel: str, nueva_rel: str) -> Path:
    """Renombra/mueve algo de la bandeja "Sin ordenar". Nunca pisa: si el destino existe, falla."""
    raiz = Path(raiz)
    origen, destino = _dentro(raiz, rel), _dentro(raiz, nueva_rel)
    if not origen.exists():
        raise FileNotFoundError("Ya no existe esa carpeta.")
    if destino.exists():
        raise FileExistsError(f"Ya existe “{nueva_rel}”. Juntalas a mano o elegí otro nombre.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    os.rename(origen, destino)
    return destino


def crear_registro(raiz: Path | str, rel: str, descripcion: str = "") -> Ficha:
    """Crea el `.copyflow/produccion.json` de una producción vieja con lo que se deduce de la ruta."""
    raiz = Path(raiz)
    ruta = _dentro(raiz, rel)
    prod = production.Produccion.abrir(ruta)
    if prod.ruta_manifiesto.exists():
        return ficha(raiz, ruta)
    prod.descripcion = descripcion.strip()
    prod.guardar()
    # Marcar que el registro se armó después, para no confundirlo con una ingesta real.
    datos = json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8"))
    datos["origen"] = "registro creado a partir de la carpeta existente"
    escribir_json_atomico(prod.ruta_manifiesto, datos)
    return ficha(raiz, ruta)


def guardar_descripcion(raiz: Path | str, rel: str, descripcion: str) -> Ficha:
    raiz = Path(raiz)
    ruta = _dentro(raiz, rel)
    prod = production.Produccion.abrir(ruta)
    if not prod.ruta_manifiesto.exists():
        return crear_registro(raiz, rel, descripcion)
    nueva = descripcion.strip()
    if nueva != prod.descripcion.strip():
        production.recordar_descripcion(prod, prod.descripcion)
    prod.descripcion = nueva
    prod.guardar()
    return ficha(raiz, ruta)


def buscar(producciones: list[dict], texto: str = "", cliente: str | None = None, mes: str | None = None,
           dispositivo: str | None = None) -> list[dict]:
    """Filtro de la vista de producciones. `mes` es 'AAAA-MM'. Busca en cliente, título,
    descripción, dispositivos y fecha (ISO o dd/mm/aaaa)."""
    n = clients.normalizar(texto or "")
    resultado = []
    for p in producciones:
        if cliente and p["cliente"] != cliente:
            continue
        if mes and not p["fecha"].startswith(mes):
            continue
        if dispositivo and dispositivo not in p.get("dispositivos", []):
            continue
        if n:
            f = date.fromisoformat(p["fecha"])
            pajar = clients.normalizar(" ".join([p["cliente"], p["titulo"], p.get("descripcion", ""),
                                                 *p.get("dispositivos", []), p["fecha"], f"{f:%d/%m/%Y}"]))
            if n not in pajar:
                continue
        resultado.append(p)
    return resultado
