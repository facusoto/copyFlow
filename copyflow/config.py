"""Configuración persistente de copyFlow.

Vive en %APPDATA%\\copyFlow\\config.json (por PC/usuario). Lo que tiene que compartirse
entre camarógrafos (clientes, alias) NO va acá: va dentro de la carpeta raíz, que es la
que sincroniza Syncthing.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "copyFlow"

# Grupos de extensiones editables desde Configuración.
# "acompanante" no se copia solo: viaja junto al medio cuyo nombre comparte
# (C0001.MP4 -> C0001M01.XML, DJI_0001.MP4 -> DJI_0001.SRT, GX010001.MP4 -> GX010001.LRF).
GRUPOS_POR_DEFECTO: dict[str, list[str]] = {
    "video": [".mp4", ".mov", ".mxf", ".avi", ".mkv", ".mts", ".m2ts", ".braw", ".r3d", ".crm", ".insv"],
    "imagen": [".jpg", ".jpeg", ".png", ".heic", ".heif", ".dng", ".arw", ".cr2", ".cr3", ".nef",
               ".raf", ".rw2", ".orf", ".tif", ".tiff", ".webp"],
    "audio": [".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg"],
    "acompanante": [".xml", ".srt", ".lrf", ".thm", ".xmp"],
}

# Perfiles de dispositivo: si TODAS las "firmas" (globs relativos a la raíz de la tarjeta)
# encuentran algo, el dispositivo es ese y su material va a la subcarpeta "carpeta".
PERFILES_POR_DEFECTO: list[dict] = [
    {"nombre": "Sony", "carpeta": "Sony", "firmas": ["PRIVATE/M4ROOT"]},
    {"nombre": "Sony XDCAM", "carpeta": "Sony", "firmas": ["BPAV"]},
    {"nombre": "Sony XDCAM", "carpeta": "Sony", "firmas": ["XDROOT"]},
    {"nombre": "Dron DJI", "carpeta": "Drone", "firmas": ["DCIM/*/DJI_*"]},
    {"nombre": "GoPro", "carpeta": "GoPro", "firmas": ["DCIM/*GOPRO"]},
    {"nombre": "Canon", "carpeta": "Canon", "firmas": ["DCIM/*CANON"]},
]

CARPETA_DISPOSITIVO_DESCONOCIDO = "Material"


@dataclass
class Config:
    raiz: str | None = None                       # carpeta raíz de todas las producciones
    grupos: dict[str, list[str]] = field(default_factory=lambda: copy.deepcopy(GRUPOS_POR_DEFECTO))
    perfiles: list[dict] = field(default_factory=lambda: copy.deepcopy(PERFILES_POR_DEFECTO))
    volumenes_ignorados: list[str] = field(default_factory=list)   # números de serie, no letras
    carpetas_no_cliente: list[str] = field(default_factory=lambda: ["Prueba sync"])
    modo_estructura: str = "aplanar"              # "aplanar" | "preservar"
    subcarpetas_nueva_produccion: list[str] = field(default_factory=list)  # ej. ["Export", "Musica"]
    ffmpeg: str | None = None                     # None = buscar en PATH
    margen_fecha_dias: int = 365                  # material más viejo que esto = fecha dudosa
    # --- sincronización (por PC: cada uno elige qué producciones tiene en su disco) ---
    sync_modo: str | None = None                  # None = CopyFlow todavía no administra el .stignore
    sync_elegidas: list[str] = field(default_factory=list)   # rutas relativas a la raíz, con "/"
    sync_dias: int = 30
    sync_pausar_al_copiar: bool = False
    sync_pausar_con_resolve: bool = False
    syncthing_exe: str | None = None
    sin_ordenar_ignorados: list[str] = field(default_factory=list)

    @property
    def configurada(self) -> bool:
        return bool(self.raiz) and Path(self.raiz).is_dir()

    def extensiones(self, grupo: str) -> set[str]:
        return {normalizar_extension(e) for e in self.grupos.get(grupo, [])}


def normalizar_extension(ext: str) -> str:
    ext = ext.strip().lower()
    return ext if ext.startswith(".") else f".{ext}"


def directorio_config() -> Path:
    base = os.environ.get("APPDATA")
    return (Path(base) if base else Path.home() / ".config") / APP_NAME


def ruta_config(directorio: Path | None = None) -> Path:
    return (directorio or directorio_config()) / "config.json"


def cargar(directorio: Path | None = None) -> Config:
    ruta = ruta_config(directorio)
    if not ruta.exists():
        return Config()
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    base = asdict(Config())
    base.update({k: v for k, v in datos.items() if k in base})
    return Config(**base)


def guardar(config: Config, directorio: Path | None = None) -> Path:
    ruta = ruta_config(directorio)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_json_atomico(ruta, asdict(config))
    return ruta


def escribir_json_atomico(ruta: Path, datos) -> None:
    """Escribe a un temporal y reemplaza: un corte de luz nunca deja un JSON a medias."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, ruta)
