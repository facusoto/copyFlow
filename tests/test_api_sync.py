"""API de producciones y sincronización contra un Syncthing falso."""
import json
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest

import copyflow.api_producciones as ap
from copyflow import api as api_mod
from copyflow import config as cfg
from copyflow import production, sync
from conftest import escribir

YO, EZE = "YO-1", "EZE-2"
ALMAGRO = "La Mecca/2026/11 - Noviembre/2026-11-21 - Sucursal Almagro"
FOTOS = "La Mecca/2026/11 - Noviembre/2026-11-17 - Fotos"


def d(nombre, *hijos):
    return {"name": nombre, "type": "FILE_INFO_TYPE_DIRECTORY", "children": list(hijos)}


def f(nombre, tam):
    return {"name": nombre, "type": "FILE_INFO_TYPE_FILE", "size": tam}


class SyncthingFalso:
    def __init__(self, raiz):
        self.carpeta = {"id": "ex5ty", "label": "Artemisa", "path": str(raiz), "paused": False, "type": "sendreceive",
                        "versioning": {"type": "trashcan"}, "devices": [{"deviceID": YO}, {"deviceID": EZE}]}
        self.ignores = ["node_modules", "", "/.copyflow-tmp", "!/" + ALMAGRO, "*"]
        self.arbol = [d("La Mecca", d("2026", d("11 - Noviembre",
                        d("2026-11-21 - Sucursal Almagro", d("Sony", f("C0001.MP4", 1000))),
                        d("2026-11-17 - Fotos", f("a.jpg", 300)))))]
        self.escrituras = []

    def __call__(self, metodo, url, cuerpo, cab):
        u = urlparse(url)
        if metodo != "GET":
            datos = json.loads(cuerpo) if cuerpo else None
            self.escrituras.append((metodo, u.path, parse_qs(u.query), datos))
            if u.path == "/rest/db/ignores":
                self.ignores = datos["ignore"]
            elif u.path.startswith("/rest/config/folders/"):
                self.carpeta.update(datos)
            return 200, b""
        r = {
            "/rest/noauth/health": {"status": "OK"},
            "/rest/system/version": {"version": "v2.1.7"},
            "/rest/system/status": {"myID": YO},
            "/rest/config/folders": [self.carpeta],
            "/rest/config/devices": [{"deviceID": EZE, "name": "Ezequiel"}],
            "/rest/system/connections": {"connections": {EZE: {"connected": True}}},
            "/rest/db/status": {"state": "idle", "needTotalItems": 0, "error": ""},
            "/rest/db/completion": {"completion": 100, "needItems": 0},
            "/rest/db/ignores": {"ignore": self.ignores},
            "/rest/db/browse": self.arbol,
        }.get(u.path)
        return (200, json.dumps(r).encode()) if r is not None else (404, b"?")


@pytest.fixture
def api(tmp_path, raiz):
    dir_conf = tmp_path / "appdata"
    cfg.guardar(cfg.Config(raiz=str(raiz)), dir_conf)
    p = production.crear(raiz, "La Mecca", date(2026, 11, 21), "Sucursal Almagro", "Dron")
    escribir(p.ruta / "Sony" / "C0001.MP4", b"x" * 1000)
    escribir(raiz / "JDM" / "2026" / "03 - Marzo" / "2026-03-28 - Autel" / "Drone" / "a.mp4", b"y" * 50)
    (raiz / "JDM" / "2026" / "03 - Marzo" / "suelta").mkdir()
    a = api_mod.Api(dir_conf)
    falso = SyncthingFalso(raiz)
    a._st = sync.Syncthing(sync.Conexion("http://st", "k", None), falso)
    a._falso = falso
    return a


def una_vuelta(api, monkeypatch):
    """Corre una sola iteración del vigilante de sincronización."""
    api._activo = True
    monkeypatch.setattr(ap.time, "sleep", lambda s: setattr(api, "_activo", False))
    api._vigilar_sync()


def test_producciones_cruza_disco_y_otro_lado(api):
    r = api.producciones()
    por_rel = {p["rel"]: p for p in r["producciones"]}
    assert por_rel[ALMAGRO]["sync"]["estado"] == "al_dia"
    autel = por_rel["JDM/2026/03 - Marzo/2026-03-28 - Autel"]
    assert autel["sync"]["estado"] == "solo_aca" and not autel["con_registro"]
    assert por_rel[FOTOS]["sync"]["texto"] == "Solo en Ezequiel: se puede bajar"
    assert r["sync"]["otro"] == "Ezequiel" and r["sync"]["seleccion"]["ajenas"] == [ALMAGRO]
    assert [s["rel"] for s in r["sin_ordenar"]] == ["JDM/2026/03 - Marzo/suelta"]
    assert api._falso.escrituras == []                       # mirar nunca escribe


def test_preparar_muestra_diff_y_no_escribe(api):
    prep = api.sync_preparar({"modo": "elegidas", "elegidas": [ALMAGRO, FOTOS]})
    assert prep["cambia"] and prep["nuevas"] == [FOTOS] and prep["bajar"] == 300
    assert any(l["tipo"] == "+" and l["texto"] == "!/" + FOTOS for l in prep["diff"])
    assert api._falso.escrituras == []
    r = api.sync_aplicar({"modo": "elegidas", "elegidas": [ALMAGRO, FOTOS], "esperado": prep["despues"]})
    assert r["ok"]
    assert api._falso.ignores == prep["despues"]
    assert api._config.sync_modo == "elegidas" and FOTOS in cfg.cargar(api._dir).sync_elegidas


def test_aplicar_rechaza_si_cambio_mientras_miraba(api):
    prep = api.sync_preparar({"modo": "elegidas", "elegidas": [ALMAGRO]})
    api._falso.ignores = ["*"]
    r = api.sync_aplicar({"modo": "elegidas", "elegidas": [ALMAGRO], "esperado": prep["despues"]})
    assert "cambió" in r["error"] and api._falso.ignores == ["*"]


def test_aplicar_frena_si_no_hay_espacio(api, monkeypatch):
    monkeypatch.setattr(sync, "espacio_libre", lambda raiz: 100)
    prep = api.sync_preparar({"modo": "elegidas", "elegidas": [FOTOS]})
    assert not prep["alcanza"] and prep["avisos"][0]["tipo"] == "error"
    assert "espacio" in api.sync_aplicar({"modo": "elegidas", "elegidas": [FOTOS]})["error"]


def test_ingesta_nueva_se_marca_sola(api, raiz):
    api.sync_aplicar({"modo": "elegidas", "elegidas": [ALMAGRO]})
    nueva = production.crear(raiz, "JDM", date(2026, 11, 22), "Expo")
    api._sync_tras_ingesta(nueva)
    rel = "JDM/2026/11 - Noviembre/2026-11-22 - Expo"
    assert sync.incluida(rel, api._falso.ignores) and rel in api._config.sync_elegidas


def test_ingesta_no_toca_stignore_no_administrado(api, raiz):
    antes = list(api._falso.ignores)
    api._config.sync_modo = "elegidas"
    api._sync_tras_ingesta(production.crear(raiz, "JDM", date(2026, 11, 22), "Expo"))
    assert api._falso.ignores == antes


def test_aviso_si_el_otro_borra_una_sincronizada(api):
    api.producciones()
    mes = api._falso.arbol[0]["children"][0]["children"][0]
    mes["children"] = [x for x in mes["children"] if x["name"] != "2026-11-21 - Sucursal Almagro"]
    r = api.producciones()
    assert [a["rel"] for a in r["sync"]["borradas"]] == [ALMAGRO]
    api.descartar_aviso_borrada(ALMAGRO)
    assert api.producciones()["sync"]["borradas"] == []


def test_sin_aviso_si_la_deje_de_sincronizar_yo(api):
    api.producciones()
    api.sync_aplicar({"modo": "elegidas", "elegidas": []})
    mes = api._falso.arbol[0]["children"][0]["children"][0]
    mes["children"] = [x for x in mes["children"] if x["name"] != "2026-11-21 - Sucursal Almagro"]
    assert api.producciones()["sync"]["borradas"] == []


def test_pausar_no_hace_creer_que_el_otro_borro_todo(api):
    """Caso real: al abrir Resolve se pausa la carpeta, Syncthing deja de dar el índice global y
    aparecían avisos de "Ezequiel borró…" para todas las producciones sincronizadas."""
    api.producciones()
    api._falso.carpeta["paused"] = True
    assert api.producciones()["sync"]["borradas"] == []
    api._falso.carpeta["paused"] = False
    assert api.producciones()["sync"]["borradas"] == []     # al reanudar sigue todo ahí


def test_avisos_viejos_se_van_si_la_produccion_sigue_alla(api):
    api._guardar_estado_sync(avisos_borradas=[{"rel": ALMAGRO, "cuando": "2026-11-23T10:00:00"}])
    api._falso.carpeta["paused"] = True
    aviso = api.producciones()["sync"]["borradas"][0]        # pausada: no se puede saber, queda
    assert aviso["con_historial"] and not aviso["en_papelera"]
    api._falso.carpeta["paused"] = False
    assert api.producciones()["sync"]["borradas"] == []      # está en el índice global: no se borró


def test_pausa_automatica_al_copiar(api, monkeypatch):
    api._config.sync_pausar_al_copiar = True
    api._copiando = True
    una_vuelta(api, monkeypatch)
    assert api._falso.carpeta["paused"] and api._pausa_auto == "copiando"
    api._copiando = False
    una_vuelta(api, monkeypatch)
    assert not api._falso.carpeta["paused"] and api._pausa_auto is None


def test_no_reanuda_lo_que_pauso_el_usuario(api, monkeypatch):
    api._config.sync_pausar_al_copiar = True
    api._falso.carpeta["paused"] = True
    una_vuelta(api, monkeypatch)
    assert api._falso.carpeta["paused"] and api._falso.escrituras == []


def test_sin_ordenar_y_registro(api):
    assert api.mover_sin_ordenar("JDM/2026/03 - Marzo/suelta", "JDM/2026/03 - Marzo/2026-03-01 - Suelta")["ok"]
    assert api.ignorar_sin_ordenar("x")["ok"] and "x" in cfg.cargar(api._dir).sin_ordenar_ignorados
    r = api.crear_registro("JDM/2026/03 - Marzo/2026-03-28 - Autel", "Unboxing")
    assert r["ok"] and r["ficha"]["con_registro"]
    det = api.detalle_produccion(ALMAGRO)
    assert det["existe"] and det["ficha"]["descripcion"] == "Dron"


def test_versionado_y_estado(api):
    e = api.sync_estado()
    assert e["versionado"]["nombre"] == "Papelera" and e["otros"][0]["nombre"] == "Ezequiel"
    assert api.sync_versionado("staggered")["ok"]
    assert api._falso.carpeta["versioning"]["type"] == "staggered"
