import json
from datetime import date

import pytest

from copyflow import sync

REAL = [
    "// Archivos que Syncthing NO sincroniza en esta PC (este archivo no se sincroniza).",
    "// node_modules se regenera con \"npm install\"; sincronizarlo son cientos de MB inutiles.",
    "node_modules",
    "",
    "// TEMPORAL: solo se sincroniza esta carpeta. Para volver a sincronizar todo,",
    "// borrar las dos lineas de abajo (la que empieza con ! y la del *).",
    "/.copyflow-tmp",
    "!/La Mecca/2026/11 - Noviembre/2026-11-21 - Sucursal Almagro",
    "*",
]
ALMAGRO = "La Mecca/2026/11 - Noviembre/2026-11-21 - Sucursal Almagro"
BOX = "La Mecca/2026/10 - Octubre/2026-10-16 - La Mecca, box"


def test_adopta_whitelist_manual_y_conserva_lineas_del_usuario():
    sel = sync.leer_seleccion(REAL)
    assert sel == {"administrado": False, "todo": False, "rutas": [], "ajenas": [ALMAGRO]}
    nuevo = sync.componer(REAL, [ALMAGRO, BOX], "elegidas")
    assert nuevo[:6] == REAL[:3] + ["", "/.copyflow-tmp", ""]
    assert nuevo[6] == sync.INICIO_BLOQUE and nuevo[-1] == sync.FIN_BLOQUE
    assert "!/.copyflow" in nuevo and nuevo[-2] == "*"
    assert nuevo.index("node_modules") < nuevo.index("*")       # el ignore propio sigue mandando
    assert "!/" + BOX in nuevo and "!/" + ALMAGRO in nuevo
    assert not any("TEMPORAL" in l for l in nuevo)
    sel = sync.leer_seleccion(nuevo)
    assert sel["administrado"] and set(sel["rutas"]) == {ALMAGRO, BOX} and not sel["ajenas"]
    # Recomponer es idempotente y no duplica nada
    assert sync.componer(nuevo, [ALMAGRO, BOX], "elegidas") == nuevo


def test_modo_todo_quita_el_asterisco():
    nuevo = sync.componer(REAL, None, "todo")
    assert "*" not in nuevo and "node_modules" in nuevo
    assert sync.leer_seleccion(nuevo)["todo"]
    assert sync.incluida(BOX, nuevo)


def test_incluida_y_patron_con_caracteres_especiales():
    lineas = sync.componer([], [ALMAGRO, "X/2026/01 - Enero/2026-01-01 - Fiesta [B]"], "elegidas")
    assert "!/X/2026/01 - Enero/2026-01-01 - Fiesta ?B?" in lineas
    assert sync.incluida(ALMAGRO, lineas)
    assert sync.incluida(ALMAGRO.upper(), lineas)
    assert sync.incluida("X/2026/01 - Enero/2026-01-01 - Fiesta [B]", lineas)
    assert not sync.incluida(BOX, lineas)
    assert sync.incluida(BOX, ["node_modules"])                  # sin whitelist: todo


def test_diferencias():
    d = sync.diferencias(["a", "b"], ["a", "c"])
    assert {"tipo": "-", "texto": "b"} in d and {"tipo": "+", "texto": "c"} in d and d[0]["tipo"] == " "


def test_rutas_para_modo():
    prods = [{"rel": "a", "fecha": "2026-11-20"}, {"rel": "b", "fecha": "2026-09-01"}]
    assert sync.rutas_para_modo("todo", ["b"], prods, 30) is None
    assert sync.rutas_para_modo("elegidas", ["b"], prods, 30) == ["b"]
    assert sync.rutas_para_modo("ultimos", [], prods, 30, hoy=date(2026, 11, 22)) == ["a"]
    assert sync.rutas_para_modo("ultimos", ["b"], prods, 30, hoy=date(2026, 11, 22)) == ["a", "b"]


ARBOL = [{"name": "La Mecca", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
    {"name": "2026", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
        {"name": "11 - Noviembre", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
            {"name": "2026-11-21 - Sucursal Almagro", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
                {"name": "Sony", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
                    {"name": "C0001.MP4", "type": "FILE_INFO_TYPE_FILE", "size": 1000}]}]},
            {"name": "2026-11-17 - Fotos", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
                {"name": "a.jpg", "type": "FILE_INFO_TYPE_FILE", "size": 300},
                {"name": "a.sync-conflict-20261117-1-X.jpg", "type": "FILE_INFO_TYPE_FILE", "size": 5}]},
            {"name": "insert", "type": "FILE_INFO_TYPE_DIRECTORY", "children": []}]},
        {"name": "10 - Octubre", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
            {"name": "2026-10-16 - La Mecca, box", "type": "FILE_INFO_TYPE_DIRECTORY", "children": [
                {"name": "x.mp4", "type": "FILE_INFO_TYPE_FILE", "size": 700}]}]}]}]}]


def test_producciones_globales():
    g = sync.producciones_globales(ARBOL)
    assert g[ALMAGRO]["tamano"] == 1000 and g[BOX]["archivos"] == 1
    assert g["La Mecca/2026/11 - Noviembre/2026-11-17 - Fotos"]["conflictos"] == ["a.sync-conflict-20261117-1-X.jpg"]
    assert "La Mecca/2026/11 - Noviembre/insert" not in g


def test_estados_en_ambos_lados():
    g = sync.producciones_globales(ARBOL)
    ign = sync.componer([], [ALMAGRO, "Otros/2026/05 - Mayo/2026-05-24 - Nueva"], "elegidas")
    locales = [{"rel": ALMAGRO, "tamano": 1000, "conflictos": []},
               {"rel": BOX, "tamano": 650, "conflictos": []},
               {"rel": "JDM/2026/03 - Marzo/2026-03-28 - Autel", "tamano": 5, "conflictos": []},
               {"rel": "Otros/2026/05 - Mayo/2026-05-24 - Nueva", "tamano": 50, "conflictos": []}]
    e = sync.estados(locales, g, ign, [], [{"name": "Otros/2026/05 - Mayo/2026-05-24 - Nueva/a.mp4", "size": 50}], "Ezequiel")
    assert e[ALMAGRO]["estado"] == "al_dia"
    assert e[BOX]["estado"] == "distintas"
    assert e["JDM/2026/03 - Marzo/2026-03-28 - Autel"]["estado"] == "solo_aca"
    assert e["La Mecca/2026/11 - Noviembre/2026-11-17 - Fotos"]["estado"] == "conflictos"
    nueva = e["Otros/2026/05 - Mayo/2026-05-24 - Nueva"]
    assert nueva["estado"] == "sincronizando" and nueva["subiendo"] == 50 and nueva["progreso"] == 0
    # una producción que solo está allá
    g2 = dict(g)
    del g2["La Mecca/2026/11 - Noviembre/2026-11-17 - Fotos"]
    g2["JDM/2026/04 - Abril/2026-04-10 - Expo"] = {"tamano": 10, "archivos": 1, "conflictos": []}
    e2 = sync.estados([], g2, ign, [], [], "Ezequiel")
    assert e2["JDM/2026/04 - Abril/2026-04-10 - Expo"]["texto"] == "Solo en Ezequiel: se puede bajar"
    assert e2[ALMAGRO]["estado"] == "sincronizando"          # elegida, todavía no bajó


def test_avance_sale_del_disco_y_no_de_los_pendientes():
    """Caso real: tras elegir producciones, Syncthing revisa la carpeta y la lista de pendientes
    crece de a poco (el % bajaba de 100 a 0). El avance tiene que salir de lo que ya está en disco."""
    rel = "La Mecca/2026/11 - Noviembre/2026-11-03 - Muestra"
    g = {rel: {"tamano": 300, "archivos": 3, "conflictos": [],
               "lista": {"Sony/A.MP4": 100, "Sony/B.MP4": 100, "Sony/C.MP4": 100}}}
    ign = sync.componer([], [rel], "elegidas")
    loc = [{"rel": rel, "tamano": 100, "conflictos": []}]
    def pend(*nombres):
        return [{"name": f"{rel}/Sony/{n}", "size": 100} for n in nombres]

    # Pendientes parciales o completos: el % es el mismo, porque en disco hay 1 de 3.
    for p in (pend("C.MP4"), pend("A.MP4", "B.MP4", "C.MP4")):
        e = sync.estados(loc, g, ign, p, [], listas_aca={rel: {"Sony/a.mp4": 100, "Sony/B.MP4": 40}})[rel]
        assert (e["estado"], e["progreso"], e["listo"], e["total"]) == ("sincronizando", 33, 100, 300)

    # Todo está en disco pero Syncthing todavía lo lista: está revisando, no bajando.
    todo = {"Sony/A.MP4": 100, "Sony/B.MP4": 100, "Sony/C.MP4": 100}
    e = sync.estados(loc, g, ign, pend("A.MP4", "B.MP4", "C.MP4"), [], listas_aca={rel: todo})[rel]
    assert (e["estado"], e["progreso"]) == ("verificando", 100)

    # Sin lista del disco (no debería pasar), cae a la cuenta con los pendientes.
    e = sync.estados(loc, g, ign, pend("C.MP4"), [])[rel]
    assert (e["estado"], e["progreso"]) == ("sincronizando", 66)


def test_carpeta_revisando_no_dice_cuanto_falta():
    ex = sync.explicar_carpeta({"paused": False}, {"state": "scanning", "needBytes": 10**10, "needTotalItems": 500})
    assert ex["tipo"] == "ocupado" and "faltan bajar" not in ex["texto"]


def test_borradas_del_otro_lado():
    assert sync.borradas_del_otro_lado(["a", "b", "c"], {"a": {}}, {"b"}) == ["b"]


def test_leer_conexion(tmp_path):
    xml = tmp_path / "config.xml"
    xml.write_text('<configuration><gui enabled="true" tls="false"><address>0.0.0.0:8384</address>'
                   '<apikey>CLAVE</apikey></gui></configuration>', encoding="utf-8")
    c = sync.leer_conexion(xml)
    assert c.base == "http://127.0.0.1:8384" and c.apikey == "CLAVE"


def test_explicar_carpeta():
    assert sync.explicar_carpeta({"paused": True}, None)["tipo"] == "pausada"
    e = sync.explicar_carpeta({}, {"error": "folder marker missing (this indicates...)"})
    assert e["marca"] and e["tipo"] == "error"
    assert sync.explicar_carpeta({}, {"state": "idle"})["texto"] == "Al día"


class TransporteFalso:
    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.pedidos = []

    def __call__(self, metodo, url, cuerpo, cab):
        self.pedidos.append((metodo, url, json.loads(cuerpo) if cuerpo else None))
        for clave, valor in self.respuestas.items():
            if clave in url:
                return 200, json.dumps(valor).encode()
        return 404, b"no encontrado"


def test_instantanea_con_api_falsa():
    yo, eze = "YO-1", "EZE-2"
    t = TransporteFalso({
        "/rest/system/version": {"version": "v2.1.7"},
        "/rest/system/status": {"myID": yo},
        "/rest/config/folders": [{"id": "ex5ty", "path": "E:\\Artemisa", "paused": False,
                                  "devices": [{"deviceID": yo}, {"deviceID": eze}]}],
        "/rest/config/devices": [{"deviceID": eze, "name": "Ezequiel"}],
        "/rest/system/connections": {"connections": {eze: {"connected": True}}},
        "/rest/db/status": {"state": "idle", "needTotalItems": 0},
        "/rest/db/completion": {"completion": 100, "needItems": 0},
        "/rest/db/ignores": {"ignore": REAL},
        "/rest/db/browse": ARBOL,
    })
    st = sync.Syncthing(sync.Conexion("http://x", "k", None), t)
    inst = sync.tomar_instantanea(st, "E:\\Artemisa\\")
    assert inst.disponible and inst.error is None
    assert inst.otros[0]["nombre"] == "Ezequiel" and inst.otros[0]["conectado"]
    assert ALMAGRO in inst.globales and inst.ignores == REAL
    assert all(m == "GET" for m, _, _ in t.pedidos)          # una instantánea nunca modifica nada

    st.escribir_ignores("ex5ty", ["a"])
    assert t.pedidos[-1][0] == "POST" and t.pedidos[-1][2] == {"ignore": ["a"]}


def test_instantanea_sin_carpeta():
    t = TransporteFalso({"/rest/system/version": {"version": "v2"}, "/rest/config/folders": []})
    inst = sync.tomar_instantanea(sync.Syncthing(sync.Conexion("http://x", "k", None), t), "E:\\Otra")
    assert inst.disponible and "no sincroniza" in inst.error


def test_compara_archivo_por_archivo():
    g = sync.producciones_globales(ARBOL)
    assert g[BOX]["lista"] == {"x.mp4": 700}
    ign = sync.componer([], [], "elegidas")
    locales = [{"rel": BOX, "tamano": 700, "conflictos": []}, {"rel": ALMAGRO, "tamano": 1000, "conflictos": []}]
    listas = {BOX: {"X.MP4": 700}, ALMAGRO: {"Sony/C0001.MP4": 1000, "Sony/C0002.MP4": 1, ".copyflow/produccion.json": 9}}
    e = sync.estados(locales, g, ign, [], [], "Ezequiel", listas)
    assert e[BOX]["estado"] == "en_ambas"
    d = e[ALMAGRO]["diferencia"]
    assert e[ALMAGRO]["estado"] == "distintas" and d["falta_alla"] == 1 and d["falta_aca"] == 0
    assert d["ejemplos_alla"] == ["Sony/C0002.MP4"]
