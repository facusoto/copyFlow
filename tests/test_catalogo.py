from datetime import date
from pathlib import Path

import pytest

from copyflow import catalogo, production
from conftest import escribir

PROD = "La Mecca/2026/11 - Noviembre/2026-11-21 - Sucursal Almagro"


@pytest.fixture
def raiz_llena(raiz: Path) -> Path:
    # Con registro de CopyFlow
    p = production.crear(raiz, "La Mecca", date(2026, 11, 21), "Sucursal Almagro", "Dron y Sony")
    escribir(p.ruta / "Sony" / "C0001.MP4", b"x" * 1000)
    p.agregar_ingesta({"completa": True, "dispositivo": {"nombre": "Sony", "carpeta": "Sony"}})
    # Vieja, sin registro
    vieja = raiz / "JDM" / "2026" / "03 - Marzo" / "2026-03-28 - Autel"
    escribir(vieja / "Drone" / "DJI_0001.MP4", b"d" * 500)
    escribir(vieja / "Sony" / "C0001.MP4", b"s" * 300)
    escribir(vieja / "Sony" / "C0001.sync-conflict-20260401-120000-ABCDEFG.MP4", b"s" * 10)
    # Sin ordenar
    (raiz / "La Mecca" / "2026" / "11 - Noviembre" / "insert").mkdir(parents=True)
    (raiz / "JDM" / "2026" / "04 - Abril" / "2026_04_10 Expo").mkdir(parents=True)
    (raiz / "JDM" / "2026" / "04 - Abril" / "2026-05-02 - Mal ubicada").mkdir(parents=True)
    (raiz / "Otros" / "2026" / "abril").mkdir(parents=True)
    escribir(raiz / "Otros" / "suelto.txt", b"hola")
    return raiz


def test_indexa_con_y_sin_registro(raiz_llena):
    cat = catalogo.indexar(raiz_llena, ["Prueba sync"])
    por_rel = {f.rel: f for f in cat.producciones}
    nueva = por_rel[PROD]
    assert nueva.con_registro and nueva.descripcion == "Dron y Sony" and nueva.ingestas == 1
    assert nueva.dispositivos == ["Sony"] and nueva.tamano == 1000

    vieja = por_rel["JDM/2026/03 - Marzo/2026-03-28 - Autel"]
    assert not vieja.con_registro
    assert (vieja.cliente, vieja.fecha, vieja.titulo) == ("JDM", "2026-03-28", "Autel")
    assert vieja.dispositivos == ["Drone", "Sony"]
    assert vieja.tamano == 810 and vieja.archivos == 3
    assert vieja.conflictos == ["Sony/C0001.sync-conflict-20260401-120000-ABCDEFG.MP4"]
    # más nuevas primero
    assert cat.producciones[0].rel == PROD


def test_sin_ordenar_con_propuestas(raiz_llena):
    cat = catalogo.indexar(raiz_llena, ["Prueba sync"])
    s = {x.rel: x for x in cat.sin_ordenar}
    assert s["La Mecca/2026/11 - Noviembre/insert"].propuesta is None
    assert s["JDM/2026/04 - Abril/2026_04_10 Expo"].propuesta == "JDM/2026/04 - Abril/2026-04-10 - Expo"
    assert s["JDM/2026/04 - Abril/2026-05-02 - Mal ubicada"].propuesta == "JDM/2026/05 - Mayo/2026-05-02 - Mal ubicada"
    assert s["Otros/2026/abril"].propuesta == "Otros/2026/04 - Abril"
    assert s["Otros/suelto.txt"].tipo == "archivo"
    # los ignorados no aparecen
    cat2 = catalogo.indexar(raiz_llena, [], ignorados=["La Mecca/2026/11 - Noviembre/insert"])
    assert "La Mecca/2026/11 - Noviembre/insert" not in {x.rel for x in cat2.sin_ordenar}


def test_interpretar_nombres():
    assert catalogo.interpretar_nombre("21-11-2026 - Expo") == (date(2026, 11, 21), "Expo")
    assert catalogo.interpretar_nombre("20261121 Toma") == (date(2026, 11, 21), "Toma")
    assert catalogo.interpretar_nombre("insert") is None


def test_mover_y_crear_registro(raiz_llena):
    origen = "JDM/2026/04 - Abril/2026_04_10 Expo"
    destino = "JDM/2026/04 - Abril/2026-04-10 - Expo"
    catalogo.mover(raiz_llena, origen, destino)
    assert (raiz_llena / destino).is_dir()
    with pytest.raises(FileExistsError):
        (raiz_llena / origen).mkdir()
        catalogo.mover(raiz_llena, origen, destino)
    with pytest.raises(ValueError):
        catalogo.mover(raiz_llena, destino, "../afuera")

    f = catalogo.crear_registro(raiz_llena, "JDM/2026/03 - Marzo/2026-03-28 - Autel", "Unboxing")
    assert f.con_registro and f.descripcion == "Unboxing"
    assert catalogo.guardar_descripcion(raiz_llena, f.rel, "Otra").descripcion == "Otra"


def test_buscar():
    prods = [{"rel": "a", "cliente": "JDM", "titulo": "Autel", "fecha": "2026-03-28", "descripcion": "boroscopio", "dispositivos": ["Sony"]},
             {"rel": "b", "cliente": "La Mecca", "titulo": "Box", "fecha": "2026-10-16", "descripcion": "", "dispositivos": ["Drone"]}]
    assert [p["rel"] for p in catalogo.buscar(prods, "borosc")] == ["a"]
    assert [p["rel"] for p in catalogo.buscar(prods, "16/10/2026")] == ["b"]
    assert [p["rel"] for p in catalogo.buscar(prods, dispositivo="Drone")] == ["b"]
    assert [p["rel"] for p in catalogo.buscar(prods, mes="2026-03")] == ["a"]
    assert [p["rel"] for p in catalogo.buscar(prods, cliente="La Mecca")] == ["b"]
