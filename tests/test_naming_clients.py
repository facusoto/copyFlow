from datetime import date
from pathlib import Path

import pytest

from copyflow import clients, naming


# --- naming -----------------------------------------------------------------------------

def test_ruta_sigue_el_patron_de_la_mecca(tmp_path):
    ruta = naming.ruta_produccion(tmp_path, "La Mecca", date(2026, 10, 16), "")
    assert ruta.relative_to(tmp_path) == Path("La Mecca/2026/10 - Octubre/2026-10-16 - La Mecca")


def test_ruta_con_titulo(tmp_path):
    ruta = naming.ruta_produccion(tmp_path, "Detail House", date(2026, 11, 6), "Toxic Shine")
    assert ruta.relative_to(tmp_path) == Path("Detail House/2026/11 - Noviembre/2026-11-06 - Toxic Shine")


@pytest.mark.parametrize("entrada,esperado", [
    ("Autel: unboxing / v2 ", "Autel unboxing v2"),
    ("  Diagnotruck, paño para curso  ", "Diagnotruck, paño para curso"),
    ("Final...", "Final"),
    ("CON", "CON_"),
    ("a" * 200, "a" * naming.LARGO_MAXIMO),
])
def test_limpiar_nombre(entrada, esperado):
    assert naming.limpiar_nombre(entrada) == esperado


def test_limpiar_nombre_vacio_falla():
    with pytest.raises(ValueError):
        naming.limpiar_nombre(' :?* ')


def test_leer_nombre_produccion():
    assert naming.leer_nombre_produccion("2026-11-06 - Toxic Shine") == (date(2026, 11, 6), "Toxic Shine")
    assert naming.leer_nombre_produccion("2026-13-40 - Mal") is None
    assert naming.leer_nombre_produccion("Nueva carpeta") is None


# --- clientes -----------------------------------------------------------------------------

def test_listar_clientes_excluye_ocultas_y_configuradas(raiz):
    (raiz / ".copyflow").mkdir()
    (raiz / ".stversions").mkdir()
    assert clients.listar_clientes(raiz, ["Prueba sync"]) == ["Detail House", "DiagnoTruck", "JDM", "La Mecca", "Otros"]


@pytest.mark.parametrize("texto,canonico", [
    ("diagnotruck", "DiagnoTruck"),
    ("Diagno Truck", "DiagnoTruck"),
    ("jdm", "JDM"),
    ("  la mecca ", "La Mecca"),
])
def test_resolver_exacto_devuelve_nombre_canonico(raiz, texto, canonico):
    r = clients.resolver(texto, raiz)
    assert r.exacto == canonico


@pytest.mark.parametrize("texto,sugerido", [
    ("diagno track", "DiagnoTruck"),
    ("Diagnotrak", "DiagnoTruck"),
    ("La Meca", "La Mecca"),
    ("detail", "Detail House"),
    ("Detail Hause", "Detail House"),
    ("DH", "Detail House"),
])
def test_resolver_sugiere_el_existente(raiz, texto, sugerido):
    r = clients.resolver(texto, raiz)
    assert r.exacto is None
    assert r.sugerencias and r.sugerencias[0].cliente == sugerido


@pytest.mark.parametrize("texto", ["Panadería Ñandú", "Inmobiliaria Gonzalez", "Autel"])
def test_resolver_nuevo_sin_falsos_positivos(raiz, texto):
    assert clients.resolver(texto, raiz).nuevo


def test_alias_aprendido_se_resuelve_solo(raiz):
    clients.registrar_alias(raiz, "diagno track", "DiagnoTruck")
    assert clients.resolver("Diagno-Track", raiz).exacto == "DiagnoTruck"
    assert (raiz / ".copyflow" / "clientes.json").exists()
