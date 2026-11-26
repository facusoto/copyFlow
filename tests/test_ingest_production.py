import json
import shutil
import threading
from collections import namedtuple
from datetime import date

import pytest

from copyflow import catalogo, ingest, production, profiles, scanner
from copyflow.config import PERFILES_POR_DEFECTO
from conftest import escribir


def _ingerir(tarjeta, prod, raiz, config, **kw):
    e = scanner.escanear(tarjeta, config)
    d = profiles.identificar(tarjeta, PERFILES_POR_DEFECTO)
    return ingest.ingerir(e, prod, d, raiz, **kw)


@pytest.fixture
def prod(raiz):
    return production.crear(raiz, "Detail House", date(2026, 11, 6), "Toxic Shine", "Evento en Costa Salguero")


def test_crear_produccion_y_reabrir(raiz, prod):
    assert prod.ruta == raiz / "Detail House" / "2026" / "11 - Noviembre" / "2026-11-06 - Toxic Shine"
    again = production.crear(raiz, "Detail House", date(2026, 11, 6), "Toxic Shine")
    assert again.ruta == prod.ruta and again.descripcion == "Evento en Costa Salguero"


def test_abrir_produccion_vieja_sin_manifiesto(raiz):
    vieja = raiz / "JDM" / "2026" / "05 - Mayo" / "2026-05-24 - Gomeria"
    vieja.mkdir(parents=True)
    p = production.Produccion.abrir(vieja)
    assert (p.cliente, p.fecha, p.titulo) == ("JDM", date(2026, 5, 24), "Gomeria")


def test_ingesta_copia_verifica_y_registra(raiz, prod, tarjeta_sony, config):
    avances = []
    ing = _ingerir(tarjeta_sony, prod, raiz, config, progreso=lambda p: avances.append(p.porcentaje))

    sony = prod.ruta / "Sony"
    assert sorted(p.name for p in sony.iterdir()) == [
        "C0001.MP4", "C0001M01.XML", "C0002.MP4", "C0002M01.XML", "C0003.MP4", "DSC00001.ARW"]
    assert (sony / "C0002.MP4").read_bytes() == (tarjeta_sony / "PRIVATE/M4ROOT/CLIP/C0002.MP4").read_bytes()
    assert ing["completa"] and ing["resumen"]["copiados"] == 6 and ing["resumen"]["errores"] == 0
    assert all(a["hash"] for a in ing["archivos"])
    assert avances[-1] == pytest.approx(100.0)
    # mtime original preservado (la fecha de grabación no se pierde)
    assert (sony / "C0001.MP4").stat().st_mtime == pytest.approx(
        (tarjeta_sony / "PRIVATE/M4ROOT/CLIP/C0001.MP4").stat().st_mtime, abs=2)
    # manifiesto en la producción, temporales limpios
    manifiesto = json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8"))
    assert manifiesto["cliente"] == "Detail House" and len(manifiesto["ingestas"]) == 1
    assert not (raiz / ".copyflow-tmp").exists()


def test_misma_tarjeta_dos_veces_no_duplica(raiz, prod, tarjeta_sony, config):
    _ingerir(tarjeta_sony, prod, raiz, config)
    ing2 = _ingerir(tarjeta_sony, prod, raiz, config)
    assert ing2["resumen"]["copiados"] == 0 and ing2["resumen"]["omitidos"] == 6 and ing2["completa"]
    assert len(list((prod.ruta / "Sony").iterdir())) == 6


def test_otra_tarjeta_con_mismos_nombres_no_pisa(raiz, prod, tarjeta_sony, tmp_path, config):
    _ingerir(tarjeta_sony, prod, raiz, config)
    otra = tmp_path / "SONY_B"
    shutil.copytree(tarjeta_sony, otra)
    escribir(otra / "PRIVATE/M4ROOT/CLIP/C0001.MP4", b"OTRO VIDEO distinto")
    escribir(otra / "PRIVATE/M4ROOT/CLIP/C0001M01.XML", b"<xml>otro</xml>")

    ing = _ingerir(otra, prod, raiz, config)
    sony = prod.ruta / "Sony"
    assert (sony / "C0001.MP4").read_bytes() == b"video-uno" * 1000          # el original intacto
    assert (sony / "C0001_2.MP4").read_bytes() == b"OTRO VIDEO distinto"
    assert (sony / "C0001_2M01.XML").read_bytes() == b"<xml>otro</xml>"      # acompañante sigue al video
    assert ing["resumen"]["copiados"] == 2 and ing["completa"]


def test_varias_tarjetas_una_produccion(raiz, prod, tarjeta_sony, tarjeta_dji, config):
    _ingerir(tarjeta_sony, prod, raiz, config)
    _ingerir(tarjeta_dji, prod, raiz, config)
    assert sorted(p.name for p in (prod.ruta / "Drone").iterdir()) == ["DJI_0001.MP4", "DJI_0001.SRT", "DJI_0002.JPG"]
    resumen = production.Produccion.abrir(prod.ruta).resumen_tarjetas()
    assert [r["dispositivo"] for r in resumen] == ["Sony", "Dron DJI"]


def test_modo_preservar_estructura(raiz, prod, tarjeta_sony, config):
    _ingerir(tarjeta_sony, prod, raiz, config, modo="preservar")
    assert (prod.ruta / "Sony" / "PRIVATE" / "M4ROOT" / "CLIP" / "C0001M01.XML").exists()


def test_seleccion_parcial(raiz, prod, tarjeta_sony, config):
    e = scanner.escanear(tarjeta_sony, config)
    elegido = [m for m in e.medios if m.ruta.name == "C0002.MP4"]
    ing = ingest.ingerir(e, prod, profiles.identificar(tarjeta_sony, PERFILES_POR_DEFECTO), raiz, seleccion=elegido)
    assert sorted(p.name for p in (prod.ruta / "Sony").iterdir()) == ["C0002.MP4", "C0002M01.XML"]
    assert ing["huella"] is None          # una copia parcial no marca la tarjeta como "ya copiada"


def test_cancelar_no_deja_archivos_a_medias(raiz, prod, tarjeta_sony, config):
    cancelar = threading.Event()
    ing = _ingerir(tarjeta_sony, prod, raiz, config, cancelar=cancelar,
                   progreso=lambda p: cancelar.set() if p.indice == 2 else None)
    assert ing["cancelada"] and not ing["completa"]
    sony = prod.ruta / "Sony"
    for f in sony.iterdir():                        # lo que quedó, quedó entero
        assert not f.name.endswith(".part")
    assert not (raiz / ".copyflow-tmp").exists()


def test_espacio_insuficiente(raiz, prod, tarjeta_sony, config, monkeypatch):
    Uso = namedtuple("Uso", "total used free")
    monkeypatch.setattr(ingest.shutil, "disk_usage", lambda p: Uso(10, 10, 0))
    with pytest.raises(ingest.EspacioInsuficiente):
        _ingerir(tarjeta_sony, prod, raiz, config)


def test_detecta_tarjeta_ya_copiada(raiz, prod, tarjeta_sony, config):
    _ingerir(tarjeta_sony, prod, raiz, config)
    huella = scanner.escanear(tarjeta_sony, config).huella()
    encontrada = production.buscar_tarjeta_copiada(raiz, huella)
    assert encontrada and encontrada[0].ruta == prod.ruta


def test_sesion_abierta_y_sugerencias(raiz, prod, tmp_path):
    estado = tmp_path / "appdata"
    assert production.produccion_abierta(estado) is None
    production.abrir_sesion(prod, estado)
    assert production.produccion_abierta(estado) == prod.ruta

    otra = production.crear(raiz, "JDM", date(2026, 11, 7), "Autel")
    lejana = production.crear(raiz, "JDM", date(2026, 3, 1), "Vieja")
    sugeridas = production.sugerir_destinos(raiz, date(2026, 11, 6), production.produccion_abierta(estado))
    assert sugeridas[0] == prod.ruta and otra.ruta in sugeridas and lejana.ruta not in sugeridas

    production.cerrar_sesion(estado)
    assert production.produccion_abierta(estado) is None


def test_stignore(raiz):
    assert ingest.asegurar_stignore(raiz)
    assert not ingest.asegurar_stignore(raiz)
    assert (raiz / ".stignore").read_text(encoding="utf-8").splitlines() == ["/.copyflow-tmp"]


def test_campos_desconocidos_se_conservan_al_guardar(raiz, prod):
    """Si una versión más nueva agregó campos al registro, esta no los borra al guardar."""
    d = json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8"))
    d["entregables"] = [{"id": "e1", "nombre": "Reel"}]
    prod.ruta_manifiesto.write_text(json.dumps(d), encoding="utf-8")
    p = production.Produccion.abrir(prod.ruta)
    p.agregar_ingesta({"id": "x", "completa": True})
    assert json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8"))["entregables"] == [{"id": "e1", "nombre": "Reel"}]


def _conflicto(prod, cambios: dict, nombre="produccion.sync-conflict-20261126-101010-ABCDEFG.json"):
    d = json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8")) | cambios
    ruta = prod.ruta_manifiesto.with_name(nombre)
    ruta.write_text(json.dumps(d), encoding="utf-8")
    return ruta


def test_conflicto_del_registro_junta_las_ingestas_de_las_dos_pcs(raiz, prod):
    prod.agregar_ingesta({"id": "aca", "inicio": "2026-11-26T10:00:00", "completa": True})
    # La otra PC agregó otra tarjeta a la vez; Syncthing dejó su versión al lado.
    copia = _conflicto(prod, {"ingestas": [{"id": "alla", "inicio": "2026-11-26T09:00:00", "completa": True}],
                              "entregables": ["de una versión nueva"]})
    assert production.unir_conflictos(prod.ruta) == []
    p = production.Produccion.abrir(prod.ruta)
    assert [i["id"] for i in p.ingestas] == ["alla", "aca"]
    assert p.extra["entregables"] == ["de una versión nueva"]
    assert not copia.exists()


def test_conflicto_con_descripciones_distintas_no_elige_solo(raiz, prod):
    prod.descripcion = "La mía"
    prod.guardar()
    copia = _conflicto(prod, {"descripcion": "La del otro", "ingestas": [{"id": "alla", "completa": True}]})
    assert production.unir_conflictos(prod.ruta) == [copia.name]
    p = production.Produccion.abrir(prod.ruta)
    assert p.descripcion == "La mía" and [i["id"] for i in p.ingestas] == ["alla"]
    assert copia.exists()
    f = catalogo.ficha(raiz, prod.ruta)
    assert f".copyflow/{copia.name}" in f.conflictos


def test_conflicto_sin_cambio_de_descripcion_del_otro_lado_no_avisa(raiz, prod):
    """Yo cambio la descripción mientras la otra PC (versión vieja) agrega una tarjeta: su copia
    trae la descripción de antes, que ya no vale. Se juntan solas, sin aviso."""
    rel = catalogo.rel_de(raiz, prod.ruta)
    catalogo.guardar_descripcion(raiz, rel, "Primera")
    vieja = json.loads(prod.ruta_manifiesto.read_text(encoding="utf-8"))
    catalogo.guardar_descripcion(raiz, rel, "Segunda")
    copia = prod.ruta_manifiesto.with_name("produccion.sync-conflict-20261126-110000-EZE.json")
    # La versión vieja no conoce 'descripciones_anteriores' y lo borra al guardar.
    vieja.pop("descripciones_anteriores", None)
    copia.write_text(json.dumps(vieja | {"ingestas": [{"id": "de-eze", "completa": True}]}), encoding="utf-8")
    assert production.unir_conflictos(prod.ruta) == []
    p = production.Produccion.abrir(prod.ruta)
    assert p.descripcion == "Segunda" and [i["id"] for i in p.ingestas] == ["de-eze"]
    assert not copia.exists()
