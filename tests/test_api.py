"""La API que usa la interfaz, de punta a punta, con una ventana falsa que captura los eventos."""
import json
import re
import time
from pathlib import Path

import pytest

from copyflow import api as api_mod
from copyflow import config as cfg
from copyflow.devices import Volumen


class VentanaFalsa:
    def __init__(self):
        self.eventos = []

    def evaluate_js(self, codigo: str):
        m = re.match(r'window\.copyflow && copyflow\.emit\(("[^"]+"), (.*)\)$', codigo, re.S)
        assert m, codigo
        self.eventos.append((json.loads(m[1]), json.loads(m[2])))

    def esperar(self, nombre, timeout=10):
        fin = time.time() + timeout
        while time.time() < fin:
            for n, d in self.eventos:
                if n == nombre:
                    return d
            time.sleep(0.05)
        raise TimeoutError(nombre)


@pytest.fixture
def entorno(tmp_path, raiz, tarjeta_sony, monkeypatch):
    dir_conf = tmp_path / "appdata"
    c = cfg.Config(raiz=str(raiz), margen_fecha_dias=36500)
    cfg.guardar(c, dir_conf)
    vol = Volumen(str(tarjeta_sony), "SONY", "1A2B-3C4D", "extraible", 10**11, 10**10)
    monkeypatch.setattr(api_mod.devices, "listar_volumenes", lambda: [vol])
    monkeypatch.setattr(api_mod.devices, "candidatos", lambda vols, ign, r: vols)
    monkeypatch.setattr(api_mod, "buscar_ffmpeg", lambda _=None: None)     # sin miniaturas en tests
    a = api_mod.Api(dir_conf)
    v = VentanaFalsa()
    a._enlazar(v)
    return a, v, vol, raiz


def test_estado_y_clientes(entorno):
    a, _, _, _ = entorno
    e = a.estado()
    assert e["configurada"] and "DiagnoTruck" in e["clientes"] and "Prueba sync" not in e["clientes"]
    assert e["produccion_abierta"] is None
    assert a.resolver_cliente("diagno track")["sugerencias"][0]["cliente"] == "DiagnoTruck"


def test_flujo_dos_tarjetas_misma_produccion(entorno):
    a, v, vol, raiz = entorno
    esc = a.escanear(vol.raiz)
    assert esc["dispositivo"]["carpeta"] == "Sony" and esc["fecha_sugerida"] == "2026-11-06"
    assert len(esc["medios"]) == 4 and esc["ya_copiada"] is None

    previa = a.vista_previa({"cliente": "diagnotruck", "fecha": "2026-11-06", "titulo": "", "carpeta_dispositivo": "Sony"})
    assert previa["partes"] == ["DiagnoTruck", "2026", "11 - Noviembre", "2026-11-06 - DiagnoTruck", "Sony"]

    # Así lo manda la UI cuando el usuario tipeó "diagno track" y eligió "Sí, es DiagnoTruck"
    r = a.iniciar_copia({"seleccion": [m["id"] for m in esc["medios"]], "cliente": "DiagnoTruck",
                         "alias_de": "diagno track", "fecha": "2026-11-06", "titulo": "Curso",
                         "descripcion": "", "carpeta_dispositivo": "Sony"})
    assert r.get("ok"), r
    fin = v.esperar("copia_fin")
    assert fin["completa"] and fin["resumen"]["copiados"] == 6
    assert any(n == "progreso" for n, _ in v.eventos)
    prod = Path(fin["produccion"]["ruta"])
    assert prod == raiz / "DiagnoTruck" / "2026" / "11 - Noviembre" / "2026-11-06 - Curso"

    # La producción queda abierta y la tarjeta se reconoce como ya copiada
    assert a.estado()["produccion_abierta"]["ruta"] == str(prod)
    esc2 = a.escanear(vol.raiz)
    assert esc2["ya_copiada"]["ruta"] == str(prod)
    assert esc2["sugerencias"][0]["ruta"] == str(prod)

    # Segunda "tarjeta" a la misma producción: no duplica
    v.eventos.clear()
    r2 = a.iniciar_copia({"seleccion": [0, 1], "produccion": str(prod), "carpeta_dispositivo": "Sony"})
    assert r2.get("ok")
    fin2 = v.esperar("copia_fin")
    assert fin2["resumen"]["omitidos"] == 3 and fin2["resumen"]["copiados"] == 0   # ARW + C0001.MP4 + su XML

    # alias aprendido
    assert a.resolver_cliente("Diagno-Track")["exacto"] == "DiagnoTruck"

    a.terminar_produccion()
    assert a.estado()["produccion_abierta"] is None


def test_guardar_config_valida(entorno):
    a, _, _, raiz = entorno
    c = a.obtener_config()
    c["grupos"]["video"].append("MTS")
    c["subcarpetas_nueva_produccion"] = ["Export", "Musica"]
    assert a.guardar_config(c)["ok"]
    assert ".mts" in cfg.cargar(a._dir).grupos["video"]

    malo = a.obtener_config()
    malo["perfiles"].append({"nombre": "Sin firmas", "carpeta": "X", "firmas": []})
    assert "error" in a.guardar_config(malo)


def test_errores_amigables(entorno):
    a, _, _, _ = entorno
    assert "error" in a.iniciar_copia({"seleccion": [0]})          # sin escanear
    assert "error" in a.escanear("Q:\\")
    assert "error" in a.expulsar("F:\\; rm -rf /")
