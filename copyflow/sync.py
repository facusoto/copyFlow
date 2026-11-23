"""Sincronización de producciones con Syncthing.

Tres piezas:

1. `Syncthing`: cliente mínimo de la API REST local (lee la apikey y la dirección del
   `config.xml` de Syncthing y lo arranca si no está corriendo).
2. `.stignore` administrado: CopyFlow escribe un bloque delimitado al final del `.stignore` de la
   raíz con la lista de producciones a sincronizar (`!/ruta` … `*`). Las líneas propias del usuario
   (`node_modules`, `/.copyflow-tmp`, …) quedan antes del bloque, intactas.
3. `estados(...)`: cruza lo que hay en el disco (catálogo) con el índice global de Syncthing (lo que
   anunció el otro lado, aunque acá esté ignorado) para decir, por producción, dónde está y cómo está.

Nada de este módulo toca la carpeta real por su cuenta: quien llama decide y confirma.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# --- conexión --------------------------------------------------------------------------------


@dataclass
class Conexion:
    base: str
    apikey: str
    archivo: Path


def candidatos_config() -> list[Path]:
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    return [local / "Syncthing" / "config.xml",
            home / ".local" / "state" / "syncthing" / "config.xml",
            home / ".config" / "syncthing" / "config.xml"]


def leer_conexion(archivo: Path | None = None) -> Conexion | None:
    archivo = archivo or next((p for p in candidatos_config() if p.exists()), None)
    if not archivo or not Path(archivo).exists():
        return None
    xml = Path(archivo).read_text(encoding="utf-8", errors="replace")
    gui = re.search(r"<gui\b([^>]*)>(.*?)</gui>", xml, re.S)
    if not gui:
        return None
    tls = 'tls="true"' in gui[1]
    direccion = (re.search(r"<address>([^<]*)</address>", gui[2]) or [None, "127.0.0.1:8384"])[1]
    apikey = (re.search(r"<apikey>([^<]*)</apikey>", gui[2]) or [None, ""])[1]
    direccion = re.sub(r"^(0\.0\.0\.0|\[::\])", "127.0.0.1", direccion)
    return Conexion(f"{'https' if tls else 'http'}://{direccion}", apikey, Path(archivo))


class ErrorSyncthing(Exception):
    pass


Transporte = Callable[[str, str, bytes | None, dict], tuple[int, bytes]]


def _transporte_http(metodo: str, url: str, cuerpo: bytes | None, cabeceras: dict) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers=cabeceras)
    contexto = None
    if url.startswith("https://127.0.0.1") or url.startswith("https://localhost"):
        import ssl
        contexto = ssl._create_unverified_context()   # certificado autofirmado, solo local
    try:
        with urllib.request.urlopen(req, timeout=15, context=contexto) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Syncthing:
    def __init__(self, conexion: Conexion | None = None, transporte: Transporte | None = None):
        self._con = conexion
        self._t = transporte or _transporte_http

    @property
    def conexion(self) -> Conexion | None:
        if self._con is None:
            self._con = leer_conexion()
        return self._con

    def pedir(self, metodo: str, ruta: str, cuerpo=None, **params):
        con = self.conexion
        if con is None:
            raise ErrorSyncthing("No encontré la configuración de Syncthing en esta PC. ¿Está instalado?")
        q = {k: v for k, v in params.items() if v is not None}
        url = con.base + ruta + ("?" + urllib.parse.urlencode(q) if q else "")
        datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
        try:
            estado, texto = self._t(metodo, url, datos, {"X-API-Key": con.apikey, "Content-Type": "application/json"})
        except (OSError, urllib.error.URLError) as e:
            raise ErrorSyncthing("Syncthing no responde.") from e
        if estado >= 400:
            raise ErrorSyncthing(texto.decode("utf-8", "replace").strip() or f"HTTP {estado}")
        if not texto:
            return None
        try:
            return json.loads(texto)
        except ValueError:
            return texto.decode("utf-8", "replace")

    def get(self, ruta: str, **params):
        return self.pedir("GET", ruta, **params)

    # --- consultas ---------------------------------------------------------------------------
    def vivo(self) -> bool:
        try:
            self.pedir("GET", "/rest/noauth/health")
            return True
        except ErrorSyncthing:
            return False

    def version(self) -> str:
        return self.get("/rest/system/version").get("version", "")

    def mi_id(self) -> str:
        return self.get("/rest/system/status")["myID"]

    def carpetas(self) -> list[dict]:
        return self.get("/rest/config/folders")

    def dispositivos(self) -> list[dict]:
        return self.get("/rest/config/devices")

    def conexiones(self) -> dict:
        return self.get("/rest/system/connections").get("connections", {})

    def estado_carpeta(self, carpeta: str) -> dict:
        return self.get("/rest/db/status", folder=carpeta)

    def arbol_global(self, carpeta: str) -> list[dict]:
        """Árbol del índice global: lo que existe en algún dispositivo, aunque acá esté ignorado."""
        return self.get("/rest/db/browse", folder=carpeta, levels=-1) or []

    def _paginado(self, ruta: str, claves: tuple[str, ...], **params) -> list[dict]:
        todo, pagina = [], 1
        while True:
            r = self.get(ruta, page=pagina, perpage=1000, **params) or {}
            lote = [x for k in claves for x in (r.get(k) or [])]
            todo += lote
            if len(lote) < 1000:
                return todo
            pagina += 1

    def falta_aca(self, carpeta: str) -> list[dict]:
        return self._paginado("/rest/db/need", ("progress", "queued", "rest"), folder=carpeta)

    def falta_alla(self, carpeta: str, dispositivo: str) -> list[dict]:
        return self._paginado("/rest/db/remoteneed", ("files",), folder=carpeta, device=dispositivo)

    def completado(self, carpeta: str, dispositivo: str) -> dict:
        return self.get("/rest/db/completion", folder=carpeta, device=dispositivo)

    def ignores(self, carpeta: str) -> list[str]:
        return (self.get("/rest/db/ignores", folder=carpeta) or {}).get("ignore") or []

    # --- cambios (solo con confirmación del usuario) -------------------------------------------
    def escribir_ignores(self, carpeta: str, lineas: list[str]) -> None:
        self.pedir("POST", "/rest/db/ignores", {"ignore": lineas}, folder=carpeta)

    def pausar(self, carpeta: str, pausada: bool) -> None:
        self.pedir("PATCH", f"/rest/config/folders/{urllib.parse.quote(carpeta)}", {"paused": pausada})

    def versionado(self, carpeta: str, tipo: str, params: dict) -> None:
        self.pedir("PATCH", f"/rest/config/folders/{urllib.parse.quote(carpeta)}",
                   {"versioning": {"type": tipo, "params": params, "cleanupIntervalS": 3600}})

    def escanear(self, carpeta: str, sub: str | None = None) -> None:
        self.pedir("POST", "/rest/db/scan", folder=carpeta, sub=sub)


# --- arrancar Syncthing -------------------------------------------------------------------------

def buscar_ejecutable(guardado: str | None = None) -> str | None:
    if guardado and Path(guardado).exists():
        return guardado
    pruebas: list[Path] = []
    if exe := shutil.which("syncthing"):
        pruebas.append(Path(exe))
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    winget = local / "Microsoft" / "WinGet" / "Packages"
    try:
        for pkg in winget.iterdir():
            if pkg.name.lower().startswith("syncthing.syncthing"):
                pruebas += list(pkg.glob("syncthing.exe")) + list(pkg.glob("*/syncthing.exe"))
    except OSError:
        pass
    pruebas += [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Syncthing" / "syncthing.exe",
                local / "Programs" / "Syncthing" / "syncthing.exe"]
    return next((str(p) for p in pruebas if p.exists()), None)


def arrancar(st: Syncthing, exe: str | None, espera_s: float = 30) -> dict:
    """Si Syncthing no corre, lo inicia en segundo plano (sin ventana ni navegador)."""
    if st.vivo():
        return {"ok": True, "lo_inicie": False}
    if not exe:
        return {"ok": False, "error": "No encontré syncthing.exe en esta PC. ¿Está instalado?"}
    subprocess.Popen([exe, "serve", "--no-browser", "--no-console"], creationflags=SIN_VENTANA,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    fin = time.monotonic() + espera_s
    while time.monotonic() < fin:
        time.sleep(0.7)
        if st.vivo():
            return {"ok": True, "lo_inicie": True}
    return {"ok": False, "error": "Inicié Syncthing pero no respondió en 30 segundos."}


def mismo_lugar(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.normpath(str(a))).rstrip("\\/") == os.path.normcase(os.path.normpath(str(b))).rstrip("\\/")


def carpeta_de_raiz(carpetas: list[dict], raiz: str | Path) -> dict | None:
    return next((c for c in carpetas if mismo_lugar(c.get("path", ""), raiz)), None)


# --- explicaciones ---------------------------------------------------------------------------

ESTADOS = {
    "idle": "Al día",
    "scanning": "Revisando archivos en el disco",
    "scan-waiting": "Esperando para revisar archivos",
    "sync-waiting": "Esperando para sincronizar",
    "sync-preparing": "Preparando la sincronización",
    "syncing": "Sincronizando",
    "cleaning": "Limpiando versiones viejas",
    "clean-waiting": "Esperando para limpiar",
    "error": "Error",
}

VERSIONADOS = {
    "": ("Sin historial", "Si el otro borra o reemplaza un archivo, la versión de acá se pierde."),
    "trashcan": ("Papelera", "Lo que el otro borre o reemplace se guarda en .stversions dentro de la raíz."),
    "simple": ("Últimas versiones", "Guarda las últimas N versiones de cada archivo reemplazado o borrado."),
    "staggered": ("Escalonado", "Muchas versiones recientes y pocas viejas (por hora, por día, por semana)."),
    "external": ("Programa externo", "Un programa propio decide qué hacer con lo borrado."),
}


def explicar_carpeta(carpeta: dict, estado: dict | None) -> dict:
    """{'tipo': ok|ocupado|pausada|error, 'texto': ..., 'marca': bool} en castellano."""
    if carpeta.get("paused"):
        return {"tipo": "pausada", "texto": "Pausada: no se sincroniza nada hasta que la reanudes."}
    if estado is None:
        return {"tipo": "ocupado", "texto": "Consultando…"}
    err = estado.get("error") or ""
    if re.search(r"folder marker missing", err, re.I):
        return {"tipo": "error", "marca": True,
                "texto": "Detenida por seguridad: Syncthing no encuentra su marca (.stfolder) en la raíz. "
                         "Lo hace para no borrar nada si, por ejemplo, el disco no está conectado."}
    if re.search(r"folder path missing", err, re.I):
        return {"tipo": "error", "texto": "Detenida: la carpeta no existe. ¿Está conectado el disco, o la moviste?"}
    if err:
        return {"tipo": "error", "texto": f"Error de Syncthing: {err}"}
    texto = ESTADOS.get(estado.get("state", ""), estado.get("state") or "Iniciando")
    if estado.get("state") in ("scanning", "scan-waiting"):
        # Mientras revisa, lo "pendiente" de Syncthing incluye archivos que ya están en disco y
        # todavía no confirmó: no sirve para decir cuánto falta bajar.
        return {"tipo": "ocupado", "texto": f"{texto} · confirma los archivos que ya están en esta PC; "
                                            "lo que falta bajar se sabe cuando termine"}
    if estado.get("needBytes"):
        return {"tipo": "ocupado", "texto": f"{texto} · faltan bajar {estado.get('needTotalItems', 0)} elementos"}
    if estado.get("pullErrors"):
        return {"tipo": "error", "texto": f"{texto} · {estado['pullErrors']} archivos no se pudieron sincronizar"}
    return {"tipo": "ok" if texto == "Al día" else "ocupado", "texto": texto}


def crear_marca(raiz: str | Path) -> Path:
    marca = Path(raiz) / ".stfolder"
    marca.mkdir(exist_ok=True)
    return marca


# --- .stignore administrado ---------------------------------------------------------------------

INICIO_BLOQUE = "// >>> CopyFlow: producciones que se sincronizan en esta PC. No editar entre estas marcas."
FIN_BLOQUE = "// <<< CopyFlow"
COMPARTIDO = "/.copyflow"          # alias de clientes: siempre se sincroniza
_ESPECIALES = re.compile(r"[\[\]{}]")

MODOS = {"todo": "Todo", "elegidas": "Solo las que elijo", "ultimos": "Últimos N días"}


def patron(rel: str) -> str:
    """Ruta relativa -> patrón `!/ruta`. Los caracteres especiales de Syncthing ([]{}) se cambian
    por `?` (cualquier carácter) en vez de escaparlos: el escape cambia según el sistema."""
    return "!/" + _ESPECIALES.sub("?", rel.strip("/"))


def _es_whitelist(linea: str) -> bool:
    l = linea.strip()
    return l.startswith("!/") or l in ("*", "**", "/*", "/**")


def separar(lineas: list[str]) -> tuple[list[str], list[str] | None]:
    """(líneas del usuario, líneas del bloque de CopyFlow o None si todavía no hay bloque)."""
    if INICIO_BLOQUE not in lineas:
        return list(lineas), None
    i = lineas.index(INICIO_BLOQUE)
    j = lineas.index(FIN_BLOQUE, i) if FIN_BLOQUE in lineas[i:] else len(lineas)
    return lineas[:i] + lineas[j + 1:], lineas[i + 1:j]


def adoptar(lineas_usuario: list[str]) -> tuple[list[str], list[str]]:
    """Saca de las líneas del usuario una whitelist armada a mano (`!/ruta` y `*`) para que pase al
    bloque de CopyFlow. Los comentarios del mismo párrafo se van con ella (explicaban esa lista).

    Devuelve (líneas que quedan, rutas relativas adoptadas)."""
    parrafos: list[list[str]] = [[]]
    for l in lineas_usuario:
        if l.strip():
            parrafos[-1].append(l)
        else:
            parrafos.append([l])
    quedan, rutas = [], []
    for p in parrafos:
        if any(_es_whitelist(l) for l in p):
            propias = []
            for l in p:
                s = l.strip()
                if s.startswith("!/"):
                    rel = s[2:].rstrip("/")
                    if rel and "/" + rel != COMPARTIDO:
                        rutas.append(rel)
                elif not (s.startswith("//") or _es_whitelist(s) or not s):
                    propias.append(l)
            if propias:
                quedan += ([""] if not p[0].strip() else []) + propias
        else:
            quedan += p
    while quedan and not quedan[-1].strip():
        quedan.pop()
    return quedan, rutas


def bloque(rutas: list[str] | None, modo: str, dias: int | None = None) -> list[str]:
    """Líneas del bloque. `rutas=None` (modo "todo") = sin whitelist: se sincroniza todo."""
    cab = {"todo": "// Modo: Todo (se sincroniza toda la raíz).",
           "elegidas": "// Modo: Solo las que elijo.",
           "ultimos": f"// Modo: Últimos {dias} días (más las que elijas a mano)."}[modo]
    if rutas is None:
        return [INICIO_BLOQUE, cab, FIN_BLOQUE]
    return [INICIO_BLOQUE, cab, "!" + COMPARTIDO, *[patron(r) for r in sorted(set(rutas), key=str.lower)],
            "*", FIN_BLOQUE]


def componer(actual: list[str], rutas: list[str] | None, modo: str, dias: int | None = None) -> list[str]:
    """Nuevo .stignore: líneas del usuario (sin la whitelist manual) + bloque de CopyFlow al final.
    El bloque va al final porque Syncthing usa la primera regla que coincide: así `node_modules`
    se sigue ignorando dentro de las producciones elegidas."""
    usuario, _ = separar(actual)
    usuario, _ = adoptar(usuario)
    while usuario and not usuario[-1].strip():
        usuario.pop()
    return usuario + ([""] if usuario else []) + bloque(rutas, modo, dias)


def leer_seleccion(actual: list[str]) -> dict:
    """Qué dice hoy el .stignore: {'administrado': bool, 'todo': bool, 'rutas': [...], 'ajenas': [...]}.
    `ajenas` son rutas de una whitelist manual (fuera del bloque) que CopyFlow adoptaría."""
    usuario, blq = separar(actual)
    _, ajenas = adoptar(usuario)
    sin_asterisco = not any(l.strip() in ("*", "**", "/*", "/**") for l in actual)
    rutas = [l.strip()[2:] for l in (blq or []) if l.strip().startswith("!/") and "/" + l.strip()[2:] != COMPARTIDO]
    return {"administrado": blq is not None, "todo": sin_asterisco, "rutas": rutas, "ajenas": ajenas}


def diferencias(antes: list[str], despues: list[str]) -> list[dict]:
    """Diff línea a línea para mostrar: [{'tipo': ' '|'+'|'-', 'texto': ...}]."""
    salida = []
    for l in difflib.ndiff(antes, despues):
        if l.startswith("? "):
            continue
        salida.append({"tipo": l[0] if l[0] in "+-" else " ", "texto": l[2:]})
    return salida


def _coincide(patron_rel: str, rel: str) -> bool:
    """¿El patrón `!/x` (sin el `!/`) cubre la ruta rel? (insensible a mayúsculas, `?` = 1 carácter)."""
    rx = "".join("." if c == "?" else ("[^/]*" if c == "*" else re.escape(c)) for c in patron_rel.lower())
    return re.fullmatch(rx + "(/.*)?", rel.lower()) is not None


def incluida(rel: str, lineas: list[str]) -> bool:
    """¿Esta producción se sincroniza según el .stignore? Versión simplificada de las reglas de
    Syncthing que alcanza para la whitelist: la primera regla `!/x` o `*` que coincide manda."""
    for l in lineas:
        s = l.strip()
        if s.startswith("!/") and _coincide(s[2:].rstrip("/"), rel):
            return True
        if s in ("*", "**", "/*", "/**"):
            return False
    return True


def rutas_para_modo(modo: str, elegidas: list[str], producciones: list[dict], dias: int,
                    hoy: date | None = None) -> list[str] | None:
    """Rutas a sincronizar según el modo. `producciones` son dicts con 'rel' y 'fecha' (de acá y del otro)."""
    if modo == "todo":
        return None
    rutas = set(elegidas)
    if modo == "ultimos":
        limite = (hoy or date.today()) - timedelta(days=dias)
        rutas |= {p["rel"] for p in producciones if date.fromisoformat(p["fecha"]) >= limite}
    return sorted(rutas, key=str.lower)


# --- estado por producción ----------------------------------------------------------------------

MARCA_CONFLICTO = ".sync-conflict-"
_PRODUCCION_REL = re.compile(r"^[^/]+/\d{4}/\d{2} - [^/]+/\d{4}-\d{2}-\d{2} - [^/]+$")


def producciones_globales(arbol: list[dict]) -> dict[str, dict]:
    """{rel: {'tamano', 'archivos', 'conflictos', 'lista': {sub: bytes}}} de cada producción del
    índice global (profundidad 4). Las carpetas sin ningún archivo no cuentan: allá no hay material."""
    salida: dict[str, dict] = {}

    def juntar(ns: list[dict], prefijo: str, lista: dict[str, int]) -> None:
        for nodo in ns or []:
            nombre = prefijo + nodo.get("name", "")
            if nodo.get("type", "").endswith("DIRECTORY"):
                juntar(nodo.get("children") or [], nombre + "/", lista)
            else:
                lista[nombre] = int(nodo.get("size") or 0)

    def bajar(ns: list[dict], partes: list[str]) -> None:
        for nodo in ns or []:
            if not nodo.get("type", "").endswith("DIRECTORY"):
                continue
            ruta = partes + [nodo.get("name", "")]
            if len(ruta) < 4:
                bajar(nodo.get("children") or [], ruta)
                continue
            rel = "/".join(ruta)
            if not _PRODUCCION_REL.match(rel):
                continue
            lista: dict[str, int] = {}
            juntar(nodo.get("children") or [], "", lista)
            if lista:
                salida[rel] = {"tamano": sum(lista.values()), "archivos": len(lista), "lista": lista,
                               "conflictos": sorted(k for k in lista if MARCA_CONFLICTO in k.rsplit("/", 1)[-1])}

    bajar(arbol, [])
    return salida


def comparar_listas(aca: dict[str, int], alla: dict[str, int]) -> dict:
    """Qué le falta a cada lado (por nombre y tamaño, sin distinguir mayúsculas)."""
    a = {k.casefold(): (k, v) for k, v in aca.items() if not k.startswith(".copyflow/")}
    b = {k.casefold(): (k, v) for k, v in alla.items() if not k.startswith(".copyflow/")}
    falta_aca = [b[k] for k in b if k not in a or a[k][1] != b[k][1]]
    falta_alla = [a[k] for k in a if k not in b]
    choques = sorted(a[k][0] for k in a if k in b and a[k][1] != b[k][1])
    return {"choques": len(choques), "ejemplos_choques": choques[:5],
            "falta_aca": len(falta_aca), "falta_aca_bytes": sum(v for _, v in falta_aca),
            "falta_alla": len(falta_alla), "falta_alla_bytes": sum(v for _, v in falta_alla),
            "ejemplos_aca": sorted(k for k, _ in falta_aca)[:5], "ejemplos_alla": sorted(k for k, _ in falta_alla)[:5]}


def _por_produccion(archivos: list[dict]) -> dict[str, list[int]]:
    salida: dict[str, list[int]] = {}
    for a in archivos:
        partes = a.get("name", "").replace("\\", "/").split("/")
        if len(partes) < 4:
            continue
        rel = "/".join(partes[:4])
        x = salida.setdefault(rel, [0, 0])
        x[0] += int(a.get("size") or 0)
        x[1] += 1
    return salida


def _avance(e: dict, g: dict | None, lista_aca: dict[str, int] | None) -> str:
    """Progreso de una producción que se está sincronizando. Completa e['progreso'], e['listo'] y
    e['total'] (bytes) y devuelve el estado: 'sincronizando' o 'verificando'.

    Lo bajado se mide contra el disco (archivos del índice global que ya están acá con el mismo
    tamaño), no con la lista de pendientes de Syncthing: esa lista se arma de a poco mientras
    Syncthing revisa la carpeta (por ejemplo después de cambiar el .stignore) y hace que el
    porcentaje baje en vez de subir. Lo que se envía al otro sí sale de lo que él dice que le falta.
    """
    bajando, subiendo = e["bajando"], e["subiendo"]
    total_g = (g or {}).get("tamano", 0)
    if g and "lista" in g and lista_aca is not None and total_g:
        aca = {k.casefold(): v for k, v in lista_aca.items()}
        listo = sum(v for k, v in g["lista"].items() if aca.get(k.casefold()) == v)
        e["listo"], e["total"] = listo, total_g
        if listo >= total_g and not subiendo:
            # Todo lo que tiene el otro ya está en disco: Syncthing solo lo está confirmando.
            e["progreso"] = 100
            return "verificando" if bajando else "sincronizando"
        if not subiendo or bajando:
            e["progreso"] = int(100 * listo / total_g)
            return "sincronizando"
    if subiendo and e["tamano_aca"]:
        e["listo"], e["total"] = max(0, e["tamano_aca"] - subiendo), e["tamano_aca"]
    elif total_g:
        e["listo"], e["total"] = max(0, total_g - bajando), total_g
    else:
        return "sincronizando"
    e["progreso"] = max(0, min(100, int(100 * e["listo"] / max(1, e["total"]))))
    return "sincronizando"


TEXTOS_ESTADO = {
    "al_dia": "En ambas, al día",
    "sincronizando": "Sincronizando",
    "verificando": "Revisando lo que ya está en esta PC",
    "solo_aca": "Solo en esta PC",
    "solo_alla": "Solo en {otro}: se puede bajar",
    "en_ambas": "En ambas (no se sincroniza)",
    "distintas": "En ambas, pero distintas",
    "conflictos": "Con conflictos",
    "esperando": "Elegida: falta que {otro} se conecte",
}


def estados(locales: list[dict], globales: dict[str, dict], lineas_ignore: list[str],
            falta_aca: list[dict], falta_alla: list[dict], otro: str = "el otro",
            listas_aca: dict[str, dict[str, int]] | None = None) -> dict[str, dict]:
    """Estado de cada producción en ambos lados.

    - locales: fichas del catálogo (dicts con rel, tamano, conflictos).
    - globales: `producciones_globales(arbol)`.
    - falta_aca / falta_alla: archivos de /rest/db/need y /rest/db/remoteneed.
    - listas_aca: {rel: {archivo: bytes}} del disco, para comparar archivo por archivo las que
      están en los dos lados sin sincronizarse (si falta, se compara por tamaño total).
    """
    listas_aca = listas_aca or {}
    loc = {p["rel"]: p for p in locales}
    pend_aca, pend_alla = _por_produccion(falta_aca), _por_produccion(falta_alla)
    resultado: dict[str, dict] = {}
    for rel in set(loc) | set(globales):
        l, g = loc.get(rel), globales.get(rel)
        inc = incluida(rel, lineas_ignore)
        conflictos = sorted(set((l or {}).get("conflictos", [])) | set((g or {}).get("conflictos", [])))
        e = {"rel": rel, "incluida": inc, "aca": bool(l), "alla": bool(g),
             "tamano_aca": (l or {}).get("tamano", 0), "tamano_alla": (g or {}).get("tamano", 0),
             "bajando": pend_aca.get(rel, [0, 0])[0], "subiendo": pend_alla.get(rel, [0, 0])[0],
             "conflictos": conflictos}
        if conflictos:
            estado = "conflictos"
        elif inc and (rel in pend_aca or rel in pend_alla or (g and not l)):
            estado = _avance(e, g, listas_aca.get(rel))
        elif inc and l and g:
            estado = "al_dia"
        elif inc:
            estado = "esperando"
        elif l and g:
            if rel in listas_aca and "lista" in g:
                e["diferencia"] = comparar_listas(listas_aca[rel], g["lista"])
                parecido = not (e["diferencia"]["falta_aca"] or e["diferencia"]["falta_alla"])
            else:
                parecido = abs(e["tamano_aca"] - e["tamano_alla"]) <= max(1, e["tamano_alla"]) * 0.001
            estado = "en_ambas" if parecido else "distintas"
        elif l:
            estado = "solo_aca"
        else:
            estado = "solo_alla"
        e["estado"] = estado
        e["texto"] = TEXTOS_ESTADO[estado].format(otro=otro)
        resultado[rel] = e
    return resultado


def borradas_del_otro_lado(antes: list[str], ahora: dict[str, dict], incluidas: set[str]) -> list[str]:
    """Producciones que estaban en el índice global, se sincronizaban, y ya no están: el otro
    las borró (y Syncthing las va a borrar acá, salvo lo que guarde el historial de versiones)."""
    return sorted(r for r in antes if r not in ahora and r in incluidas)


# --- espacio y procesos ---------------------------------------------------------------------------

def espacio_libre(raiz: str | Path) -> int:
    try:
        return shutil.disk_usage(raiz).free
    except OSError:
        return 0


def proceso_abierto(nombres: tuple[str, ...] = ("Resolve.exe",)) -> bool:
    """¿Hay alguno de estos programas abierto? (DaVinci Resolve traba si el disco está al 100%)."""
    try:
        import psutil
        objetivo = {n.lower() for n in nombres}
        return any((p.info.get("name") or "").lower() in objetivo for p in psutil.process_iter(["name"]))
    except Exception:
        return False


@dataclass
class Instantanea:
    """Todo lo que la interfaz necesita de Syncthing en un momento dado."""
    disponible: bool
    error: str | None = None
    version: str = ""
    carpeta: dict | None = None
    estado_carpeta: dict | None = None
    explicacion: dict | None = None
    otros: list[dict] = field(default_factory=list)
    ignores: list[str] = field(default_factory=list)
    globales: dict[str, dict] = field(default_factory=dict)
    falta_aca: list[dict] = field(default_factory=list)
    falta_alla: list[dict] = field(default_factory=list)
    # True solo si se leyó el índice global. Con la carpeta pausada Syncthing no lo da, y
    # `globales` queda vacío: eso NO quiere decir que el otro haya borrado todo.
    con_global: bool = False


def tomar_instantanea(st: Syncthing, raiz: str | Path, con_arbol: bool = True) -> Instantanea:
    try:
        version = st.version()
        carpeta = carpeta_de_raiz(st.carpetas(), raiz)
        if carpeta is None:
            return Instantanea(True, version=version,
                               error=f"Syncthing está andando, pero no sincroniza {raiz}. Compartila desde Syncthing.")
        cid = carpeta["id"]
        yo = st.mi_id()
        nombres = {d["deviceID"]: d.get("name") or d["deviceID"][:7] for d in st.dispositivos()}
        conexiones = st.conexiones()
        estado = None if carpeta.get("paused") else st.estado_carpeta(cid)
        otros = []
        for d in carpeta.get("devices", []):
            did = d["deviceID"]
            if did == yo:
                continue
            o = {"id": did, "nombre": nombres.get(did, did[:7]), "conectado": bool(conexiones.get(did, {}).get("connected"))}
            try:
                o["completado"] = st.completado(cid, did)
            except ErrorSyncthing:
                o["completado"] = None
            otros.append(o)
        inst = Instantanea(True, version=version, carpeta=carpeta, estado_carpeta=estado,
                           explicacion=explicar_carpeta(carpeta, estado), otros=otros, ignores=st.ignores(cid))
        if con_arbol and not carpeta.get("paused"):
            inst.globales = producciones_globales(st.arbol_global(cid))
            inst.con_global = True
            if estado and estado.get("needTotalItems"):
                inst.falta_aca = st.falta_aca(cid)
            for o in otros:
                if (o.get("completado") or {}).get("needItems"):
                    inst.falta_alla += st.falta_alla(cid, o["id"])
        return inst
    except ErrorSyncthing as e:
        return Instantanea(False, error=str(e))
