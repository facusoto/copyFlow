import sys
from datetime import date

import pytest

from copyflow import devices, profiles, scanner
from copyflow.config import PERFILES_POR_DEFECTO


def test_identifica_sony(tarjeta_sony):
    d = profiles.identificar(tarjeta_sony, PERFILES_POR_DEFECTO)
    assert (d.nombre, d.carpeta, d.reconocido) == ("Sony", "Sony", True)


def test_identifica_dron(tarjeta_dji):
    assert profiles.identificar(tarjeta_dji, PERFILES_POR_DEFECTO).carpeta == "Drone"


def test_desconocido(tmp_path):
    d = profiles.identificar(tmp_path, PERFILES_POR_DEFECTO)
    assert not d.reconocido and d.carpeta == "Material"


def test_escaneo_sony(tarjeta_sony, config):
    e = scanner.escanear(tarjeta_sony, config)
    nombres = sorted(m.ruta.name for m in e.medios)
    assert nombres == ["C0001.MP4", "C0002.MP4", "C0003.MP4", "DSC00001.ARW"]
    c1 = next(m for m in e.medios if m.ruta.name == "C0001.MP4")
    assert [a.name for a in c1.acompanantes] == ["C0001M01.XML"]
    assert e.por_grupo() == {"video": 3, "imagen": 1}
    assert e.fecha_sugerida() == date(2026, 11, 6)


def test_escaneo_dji_asocia_srt(tarjeta_dji, config):
    e = scanner.escanear(tarjeta_dji, config)
    video = next(m for m in e.medios if m.grupo == "video")
    assert [a.name for a in video.acompanantes] == ["DJI_0001.SRT"]


def test_extensiones_configurables(tarjeta_sony, config):
    config.grupos["imagen"] = [".jpg"]                 # sin RAW
    e = scanner.escanear(tarjeta_sony, config)
    assert "DSC00001.ARW" not in [m.ruta.name for m in e.medios]


def test_huella_estable(tarjeta_sony, config):
    assert scanner.escanear(tarjeta_sony, config).huella() == scanner.escanear(tarjeta_sony, config).huella()


def _vol(raiz, serie, tipo="extraible"):
    return devices.Volumen(raiz, "X", serie, tipo, 100, 50)


def test_candidatos_excluye_sistema_destino_ignorados_y_red(monkeypatch):
    monkeypatch.setenv("SystemDrive", "C:")
    vols = [_vol("C:\\", "1"), _vol("E:\\", "2", "fijo"), _vol("F:\\", "3"), _vol("G:\\", "4"),
            _vol("Z:\\", "5", "red")]
    res = devices.candidatos(vols, ignorados=["4"], raiz_producciones="E:\\Artemisa")
    assert [v.raiz for v in res] == ["F:\\"]


def test_candidatos_incluye_tarjeta_simulada_aunque_su_disco_este_ignorado(monkeypatch):
    monkeypatch.setenv("SystemDrive", "C:")
    vols = [_vol("E:\\", "F465-AEC1", "fijo"), _vol("T:\\", "SUBST-T", "simulada")]
    res = devices.candidatos(vols, ignorados=["F465-AEC1"], raiz_producciones="E:\\Artemisa")
    assert [v.raiz for v in res] == ["T:\\"]


@pytest.mark.skipif(sys.platform != "win32", reason="API de Windows")
def test_subst_real_se_detecta_como_simulada(tmp_path):
    import string
    import subprocess
    usadas = {v.raiz[0] for v in devices.listar_volumenes()}
    letra = next(l for l in reversed(string.ascii_uppercase[:25]) if l not in usadas)
    (tmp_path / "Mi tarjeta").mkdir()
    subprocess.run(["subst", f"{letra}:", str(tmp_path / "Mi tarjeta")], check=True)
    try:
        v = next(v for v in devices.listar_volumenes() if v.raiz.startswith(letra))
        assert (v.tipo, v.serie, v.nombre_visible) == ("simulada", f"SUBST-{letra}", f"Mi tarjeta ({letra}:)")
    finally:
        subprocess.run(["subst", f"{letra}:", "/d"], check=True)


@pytest.mark.skipif(sys.platform != "win32", reason="API de Windows")
def test_listar_volumenes_windows_real():
    vols = devices.listar_volumenes()
    assert any(v.raiz.upper().startswith("C:") for v in vols)
    assert all(len(v.serie) == 9 for v in vols if v.tipo != "simulada")
