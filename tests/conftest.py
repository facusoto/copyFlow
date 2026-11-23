import os
from datetime import datetime
from pathlib import Path

import pytest

from copyflow.config import Config


def escribir(ruta: Path, contenido: bytes, fecha: datetime | None = None) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    if fecha:
        ts = fecha.timestamp()
        os.utime(ruta, (ts, ts))
    return ruta


@pytest.fixture
def config() -> Config:
    # Margen amplio: las tarjetas de prueba tienen fechas fijas de 2026 y los tests no
    # deben empezar a fallar cuando pase un año.
    return Config(margen_fecha_dias=36500)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    r = tmp_path / "Artemisa"
    for cliente in ["Detail House", "DiagnoTruck", "JDM", "La Mecca", "Otros", "Prueba sync"]:
        (r / cliente).mkdir(parents=True)
    return r


@pytest.fixture
def tarjeta_sony(tmp_path: Path) -> Path:
    """Tarjeta tipo Sony (PRIVATE/M4ROOT/CLIP) con XML acompañantes y basura típica."""
    t = tmp_path / "SONY_A"
    clip = t / "PRIVATE" / "M4ROOT" / "CLIP"
    dia = datetime(2026, 11, 6, 15, 0)
    escribir(clip / "C0001.MP4", b"video-uno" * 1000, dia)
    escribir(clip / "C0001M01.XML", b"<xml>uno</xml>", dia)
    escribir(clip / "C0002.MP4", b"video-dos" * 2000, dia)
    escribir(clip / "C0002M01.XML", b"<xml>dos</xml>", dia)
    escribir(clip / "C0003.MP4", b"video-tres", datetime(2026, 11, 7, 1, 0))
    escribir(t / "PRIVATE" / "M4ROOT" / "MEDIAPRO.XML", b"<indice/>")       # sin dueño: no se copia
    escribir(clip / "._C0001.MP4", b"basura mac")
    escribir(t / "System Volume Information" / "IndexerVolumeGuid", b"x")
    escribir(t / "DCIM" / "100MSDCF" / "DSC00001.ARW", b"raw", dia)
    return t


@pytest.fixture
def tarjeta_dji(tmp_path: Path) -> Path:
    t = tmp_path / "DJI"
    dia = datetime(2026, 11, 6, 12, 0)
    escribir(t / "DCIM" / "DJI_001" / "DJI_0001.MP4", b"drone" * 500, dia)
    escribir(t / "DCIM" / "DJI_001" / "DJI_0001.SRT", b"telemetria", dia)
    escribir(t / "DCIM" / "DJI_001" / "DJI_0002.JPG", b"foto", dia)
    return t


@pytest.fixture(autouse=True)
def sin_syncthing_real(monkeypatch):
    """Los tests nunca hablan con el Syncthing de la PC donde corren."""
    from copyflow import sync
    monkeypatch.setattr(sync, "candidatos_config", lambda: [])
