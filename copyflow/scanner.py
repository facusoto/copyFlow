"""Escaneo de una tarjeta: encuentra medios válidos y les asocia sus archivos acompañantes."""
from __future__ import annotations

import hashlib
import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import Config

CARPETAS_SALTEADAS = {"$recycle.bin", "system volume information", ".trashes", ".spotlight-v100",
                      ".fseventsd", ".copyflow", ".copyflow-tmp", ".stfolder", ".stversions"}


@dataclass
class Medio:
    ruta: Path                 # absoluta en la tarjeta
    relativa: Path             # relativa a la raíz de la tarjeta
    grupo: str                 # video | imagen | audio
    tamano: int
    mtime: float
    acompanantes: list[Path] = field(default_factory=list)   # absolutas

    @property
    def fecha(self) -> date:
        try:
            return datetime.fromtimestamp(self.mtime).date()
        except (OSError, OverflowError, ValueError):
            # Windows no acepta timestamps negativos: 01/01/1970 en hora argentina lo es.
            return date(1970, 1, 1)

    @property
    def tamano_total(self) -> int:
        return self.tamano + sum(p.stat().st_size for p in self.acompanantes)


def motivo_fecha_dudosa(d: date, hoy: date, margen_dias: int) -> str | None:
    """Cámaras desconfiguradas: 'fabrica' (1970, 1980, <2000), 'futuro' o 'antigua' (> margen)."""
    if d.year < 2000:
        return "fabrica"
    if d > hoy + timedelta(days=1):
        return "futuro"
    if d < hoy - timedelta(days=margen_dias):
        return "antigua"
    return None


@dataclass
class Escaneo:
    origen: Path
    medios: list[Medio]
    ignorados: int             # archivos que no son medios ni acompañantes
    hoy: date = field(default_factory=date.today)
    margen_dias: int = 365

    @property
    def tamano_total(self) -> int:
        return sum(m.tamano_total for m in self.medios)

    def por_grupo(self) -> dict[str, int]:
        return dict(Counter(m.grupo for m in self.medios))

    def motivo_dudoso(self, m: Medio) -> str | None:
        return motivo_fecha_dudosa(m.fecha, self.hoy, self.margen_dias)

    def fechas(self) -> Counter:
        """Fechas creíbles del material (las de cámaras desconfiguradas quedan afuera)."""
        return Counter(m.fecha for m in self.medios if not self.motivo_dudoso(m))

    def fechas_dudosas(self) -> list[dict]:
        c = Counter((m.fecha, self.motivo_dudoso(m)) for m in self.medios if self.motivo_dudoso(m))
        return [{"fecha": f, "motivo": mot, "cantidad": n} for (f, mot), n in sorted(c.items())]

    def fecha_sugerida(self) -> date | None:
        """La fecha en que se grabó la mayor parte del material creíble; None si no hay ninguna."""
        c = self.fechas()
        return c.most_common(1)[0][0] if c else None

    def huella(self) -> str:
        """Identifica el contenido de la tarjeta para detectar 'esta tarjeta ya se copió'."""
        h = hashlib.sha1()
        for m in sorted(self.medios, key=lambda m: str(m.relativa).lower()):
            h.update(f"{m.relativa.as_posix().lower()}|{m.tamano}|{int(m.mtime)}\n".encode())
        return h.hexdigest()


def escanear(origen: Path | str, config: Config) -> Escaneo:
    origen = Path(origen)
    ext_grupo = {e: g for g in ("video", "imagen", "audio") for e in config.extensiones(g)}
    ext_acomp = config.extensiones("acompanante")

    medios: list[Medio] = []
    acompanantes: list[Path] = []
    ignorados = 0
    for carpeta, subcarpetas, archivos in os.walk(origen):
        subcarpetas[:] = sorted(d for d in subcarpetas
                                if d.lower() not in CARPETAS_SALTEADAS and not d.startswith("."))
        for nombre in sorted(archivos):
            if nombre.startswith("."):        # ocultos y basura de macOS (._C0001.MP4)
                continue
            ruta = Path(carpeta) / nombre
            ext = ruta.suffix.lower()
            if ext in ext_grupo:
                try:
                    st = ruta.stat()
                except OSError:
                    continue
                medios.append(Medio(ruta, ruta.relative_to(origen), ext_grupo[ext], st.st_size, st.st_mtime))
            elif ext in ext_acomp:
                acompanantes.append(ruta)
            else:
                ignorados += 1

    _asociar_acompanantes(medios, acompanantes)
    return Escaneo(origen, medios, ignorados, margen_dias=config.margen_fecha_dias)


def _asociar_acompanantes(medios: list[Medio], acompanantes: list[Path]) -> None:
    """Un acompañante va con el medio de su misma carpeta cuyo nombre es prefijo del suyo.

    C0001.MP4 <- C0001M01.XML · DJI_0001.MP4 <- DJI_0001.SRT · GX010001.MP4 <- GX010001.LRF
    Si no tiene dueño (ej. MEDIAPRO.XML de Sony) no se copia.
    """
    por_carpeta: dict[Path, list[Medio]] = {}
    for m in medios:
        por_carpeta.setdefault(m.ruta.parent, []).append(m)
    for a in acompanantes:
        stem = a.stem.lower()
        candidatos = [m for m in por_carpeta.get(a.parent, []) if stem.startswith(m.ruta.stem.lower())]
        if candidatos:
            # el prefijo más largo gana (C0001 vs C00010)
            max(candidatos, key=lambda m: len(m.ruta.stem)).acompanantes.append(a)
