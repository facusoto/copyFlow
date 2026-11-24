import random
from datetime import date
from pathlib import Path

import pytest

from copyflow import api as api_mod, config as cfg, portadas, production
from conftest import escribir

REL = "La Mecca/2026/11 - Noviembre/2026-11-21 - Sucursal Almagro"


@pytest.fixture
def falso_ffmpeg(monkeypatch):
    """ffmpeg de mentira: cada video dura 60 s y cada cuadro es un JPEG de 3 bytes."""
    llamadas = []
    monkeypatch.setattr(portadas, "duracion", lambda ff, v: 60.0)

    def cuadro(ff, previo, fuente, filtros, destino, tmpdir):
        llamadas.append((Path(fuente).name, previo))
        tmp = tmpdir / destino.name
        tmp.write_bytes(b"jpg")
        tmp.replace(destino)
        return True
    monkeypatch.setattr(portadas, "_ffmpeg_cuadro", cuadro)
    return llamadas


def _prod(raiz, n_videos=3, fotos=0):
    ruta = raiz / Path(*REL.split("/"))
    for i in range(n_videos):
        escribir(ruta / "Sony" / f"C{i:04d}.MP4", b"v" * (portadas.MINIMO_VIDEO + i))
    for i in range(fotos):
        escribir(ruta / "Foto" / f"IMG{i}.JPG", b"f" * 100)
    escribir(ruta / "Sony" / "chico.MP4", b"x" * 10)                 # muy chico: no se usa
    escribir(ruta / ".copyflow" / "otro.mp4", b"v" * portadas.MINIMO_VIDEO)   # interno: no se usa
    return ruta


def test_portadas_van_a_copyflow_compartido(raiz, falso_ffmpeg):
    _prod(raiz)
    assert portadas.generar("ff", raiz, REL, cantidad=6, azar=random.Random(1)) == 6
    nombres = portadas.listar(raiz, REL)
    assert len(nombres) == 6
    assert portadas.carpeta(raiz, REL) == raiz / ".copyflow" / "portadas" / "La Mecca" / "2026" / "11 - Noviembre" / "2026-11-21 - Sucursal Almagro"
    usados = {n for n, _ in falso_ffmpeg}
    assert usados == {"C0000.MP4", "C0001.MP4", "C0002.MP4"}        # 3 videos para 6 cuadros: se repiten
    assert all(p[0] == "-ss" and 6 <= float(p[1]) <= 54 for _, p in falso_ffmpeg)   # entre 10% y 90%
    assert not any((raiz / ".copyflow-tmp" / "portadas").iterdir())  # no quedan temporales
    assert portadas.leer(raiz, REL, nombres[0]).startswith("data:image/jpeg;base64,")


def test_leer_no_sirve_cualquier_archivo(raiz):
    assert portadas.leer(raiz, REL, "../../secreto.jpg") is None
    assert portadas.leer(raiz, "../afuera/2026/x/y", "0123456789ab.jpg") is None


def test_regenerar_reemplaza_recien_al_final(raiz, falso_ffmpeg, monkeypatch):
    _prod(raiz)
    portadas.generar("ff", raiz, REL, cantidad=2)
    viejas = set(portadas.listar(raiz, REL))
    # Si falla todo, las anteriores quedan.
    monkeypatch.setattr(portadas, "_ffmpeg_cuadro", lambda *a: False)
    assert portadas.generar("ff", raiz, REL, cantidad=2, reemplazar=True) == 0
    assert set(portadas.listar(raiz, REL)) == viejas


def test_sin_videos_usa_fotos_y_sin_nada_no_deja_carpeta(raiz, falso_ffmpeg):
    _prod(raiz, n_videos=0, fotos=2)
    assert portadas.generar("ff", raiz, REL, cantidad=4) == 2
    otra = "JDM/2026/03 - Marzo/2026-03-28 - Vacia"
    (raiz / Path(*otra.split("/"))).mkdir(parents=True)
    assert portadas.generar("ff", raiz, otra) == 0
    assert not portadas.carpeta(raiz, otra).exists()


def test_elegir_momentos_prefiere_videos_distintos():
    class V:
        def __init__(self, n): self.n = n
        def stat(self): return type("s", (), {"st_size": 10 ** 6})()
    videos = [V(i) for i in range(20)]
    elegidos = portadas.elegir_momentos(videos, 6, random.Random(3))
    assert len(elegidos) == 6 and len(set(elegidos)) == 6


def test_api_lista_portadas_y_arma_la_mas_nueva_sin_portada(tmp_path, raiz, falso_ffmpeg, monkeypatch):
    dir_conf = tmp_path / "appdata"
    cfg.guardar(cfg.Config(raiz=str(raiz)), dir_conf)
    vieja = production.crear(raiz, "JDM", date(2026, 3, 28), "Autel")
    escribir(vieja.ruta / "Drone" / "a.mp4", b"v" * portadas.MINIMO_VIDEO)
    _prod(raiz, n_videos=1)
    a = api_mod.Api(dir_conf)
    assert a._siguiente_portada() == (REL, False)                    # la más nueva primero
    portadas.generar("ff", raiz, REL)
    assert a._siguiente_portada()[0] == "JDM/2026/03 - Marzo/2026-03-28 - Autel"
    a._pedir_portadas(REL, reemplazar=True)                          # pedido explícito: va antes
    assert a._siguiente_portada() == (REL, True)
    por_rel = {p["rel"]: p for p in a.producciones()["producciones"]}
    assert len(por_rel[REL]["portadas"]) == portadas.CANTIDAD and por_rel[vieja.ruta.relative_to(raiz).as_posix()]["portadas"] == []
    assert a.portada(REL, por_rel[REL]["portadas"][0]).startswith("data:image/jpeg")
    assert "no está en esta PC" in a.regenerar_portadas("Otro/2026/01 - Enero/2026-01-01 - Nada")["error"]
