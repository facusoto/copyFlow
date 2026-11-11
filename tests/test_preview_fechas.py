import subprocess
import urllib.error
import urllib.request
from datetime import date, datetime

import pytest

from copyflow import production, scanner
from copyflow.config import Config
from copyflow.preview import ServidorVistaPrevia
from copyflow.thumbs import Miniaturas, buscar_ffmpeg, jpeg_embebido
from conftest import escribir

FFMPEG = buscar_ffmpeg()


# --- fechas de cámaras desconfiguradas ----------------------------------------------------

@pytest.mark.parametrize("fecha,motivo", [
    (date(1980, 1, 1), "fabrica"),
    (date(1999, 12, 31), "fabrica"),
    (date(2055, 3, 1), "futuro"),
    (date(2016, 6, 1), "antigua"),
    (date(2026, 11, 9), None),
    (date(2026, 11, 11), None),          # un día de tolerancia por husos horarios
])
def test_motivo_fecha_dudosa(fecha, motivo):
    assert scanner.motivo_fecha_dudosa(fecha, date(2026, 11, 10), 365) == motivo


def test_camara_desconfigurada_no_sugiere_fecha(tmp_path):
    t = tmp_path / "tarjeta"
    escribir(t / "DCIM/100/A.MP4", b"a", datetime(1980, 1, 1, 12))
    escribir(t / "DCIM/100/B.MP4", b"b", datetime(2055, 5, 5, 12))
    e = scanner.escanear(t, Config())
    e.hoy = date(2026, 11, 10)
    assert e.fecha_sugerida() is None
    assert {d["motivo"] for d in e.fechas_dudosas()} == {"fabrica", "futuro"}


def test_mezcla_sugiere_solo_con_fechas_creibles(tmp_path):
    t = tmp_path / "tarjeta"
    for i in range(3):
        escribir(t / f"DCIM/100/OK{i}.MP4", b"x", datetime(2026, 11, 8, 12))
    for i in range(5):                                    # mayoría, pero de fábrica
        escribir(t / f"DCIM/100/MAL{i}.MP4", b"x", datetime(1980, 1, 1, 12))
    e = scanner.escanear(t, Config())
    e.hoy = date(2026, 11, 10)
    assert e.fecha_sugerida() == date(2026, 11, 8)
    assert e.fechas_dudosas() == [{"fecha": date(1980, 1, 1), "motivo": "fabrica", "cantidad": 5}]


# --- JPEG embebido en RAW ------------------------------------------------------------------

def _jpeg(relleno: int, interno: bytes = b"") -> bytes:
    """JPEG sintético: SOI, APP1 (con otro JPEG adentro, como la miniatura EXIF), SOS con datos
    que incluyen FF00 y un marcador de reinicio, y EOI."""
    app1 = b"Exif\x00\x00" + interno
    sos = b"\xff\xda" + (8).to_bytes(2, "big") + b"\x01\x01\x00\x00\x3f\x00"
    datos = (b"\x12\x34\xff\x00\x56" * relleno) + b"\xff\xd0" + b"\x78" * 10
    return b"\xff\xd8" + b"\xff\xe1" + (len(app1) + 2).to_bytes(2, "big") + app1 + sos + datos + b"\xff\xd9"


def test_jpeg_embebido_elige_la_vista_previa_grande(tmp_path):
    mini = _jpeg(10)
    grande = _jpeg(20_000, interno=_jpeg(5))               # con una miniatura EXIF adentro
    raw = tmp_path / "DSC00001.ARW"
    raw.write_bytes(b"II*\x00" + b"\x00" * 500 + mini + b"\x11" * 3000 + grande + b"\x22" * 800)
    assert jpeg_embebido(raw) == grande


def test_jpeg_embebido_sin_vista_previa(tmp_path):
    raw = tmp_path / "X.ARW"
    raw.write_bytes(b"\x00" * 10_000)
    assert jpeg_embebido(raw) is None


# --- servidor de vista previa -------------------------------------------------------------

@pytest.fixture
def servidor(tarjeta_sony, config, tmp_path):
    e = scanner.escanear(tarjeta_sony, config)
    s = ServidorVistaPrevia(FFMPEG, tmp_path / "cache")
    s.publicar(e.medios)
    yield s, e
    s.cerrar()


def _get(url, rango=None):
    req = urllib.request.Request(url, headers={"Range": rango} if rango else {})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, dict(r.headers), r.read()


def test_servidor_sirve_con_rangos(servidor):
    s, e = servidor
    i = next(k for k, m in enumerate(e.medios) if m.ruta.name == "C0001.MP4")
    info = s.info(i)
    assert info["tipo"] == "video" and info["url"].startswith("http://127.0.0.1:")
    estado, h, cuerpo = _get(info["url"])
    assert estado == 200 and cuerpo == e.medios[i].ruta.read_bytes() and h["Accept-Ranges"] == "bytes"
    estado, h, cuerpo = _get(info["url"], "bytes=10-19")
    assert estado == 206 and cuerpo == e.medios[i].ruta.read_bytes()[10:20]
    assert h["Content-Range"] == f"bytes 10-19/{e.medios[i].tamano}"
    estado, _, cuerpo = _get(info["url"], "bytes=-5")
    assert cuerpo == e.medios[i].ruta.read_bytes()[-5:]


def test_servidor_rechaza_token_y_ids_invalidos(servidor):
    s, _ = servidor
    falso = s.base.rsplit("/", 1)[0] + "/tokenfalso/m/0"
    for url in (falso, f"{s.base}/m/999", f"{s.base}/m/abc", f"{s.base}/../../etc/0"):
        with pytest.raises(urllib.error.HTTPError) as err:
            _get(url)
        assert err.value.code == 404


@pytest.mark.skipif(not FFMPEG, reason="sin ffmpeg")
def test_fotogramas_y_miniatura_de_video_real(tmp_path):
    t = tmp_path / "tarjeta" / "DCIM" / "100"
    t.mkdir(parents=True)
    video = t / "C0001.MP4"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=3:size=320x180:rate=25", "-pix_fmt", "yuv420p", "-y", str(video)], check=True)
    e = scanner.escanear(tmp_path / "tarjeta", Config())
    s = ServidorVistaPrevia(FFMPEG, tmp_path / "cache")
    s.publicar(e.medios)
    try:
        info = s.info(0)
        assert len(info["fotogramas"]) == 6
        estado, h, cuerpo = _get(info["fotogramas"][3])
        assert estado == 200 and h["Content-Type"] == "image/jpeg" and cuerpo[:2] == b"\xff\xd8"
    finally:
        s.cerrar()


@pytest.mark.skipif(not FFMPEG, reason="sin ffmpeg")
def test_miniatura_de_raw_usa_jpeg_embebido(tmp_path):
    jpg = tmp_path / "vista.jpg"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=1600x1066", "-frames:v", "1", "-y", str(jpg)], check=True)
    raw = tmp_path / "DSC00001.ARW"
    raw.write_bytes(b"II*\x00" + b"\x00" * 4000 + jpg.read_bytes() + b"\x00" * 4000)
    st = raw.stat()
    mini = Miniaturas(FFMPEG, tmp_path / "mini").generar(raw, "imagen", st.st_size, st.st_mtime)
    assert mini and mini.startswith("data:image/jpeg;base64,")


# --- sumar material a una producción existente ---------------------------------------------

def test_buscar_producciones(raiz, tmp_path):
    from copyflow import config as cfg
    from copyflow.api import Api
    production.crear(raiz, "JDM", date(2026, 7, 25), "Barcatelli en JDM")
    production.crear(raiz, "DiagnoTruck", date(2026, 9, 12), "Transmision")
    production.crear(raiz, "JDM", date(2026, 3, 28), "Autel")
    cfg.guardar(cfg.Config(raiz=str(raiz)), tmp_path / "app")
    a = Api(tmp_path / "app")
    assert [p["titulo"] for p in a.buscar_producciones("")] == ["Transmision", "Barcatelli en JDM", "Autel"]
    assert [p["titulo"] for p in a.buscar_producciones("barca")] == ["Barcatelli en JDM"]
    assert [p["titulo"] for p in a.buscar_producciones("jdm")] == ["Barcatelli en JDM", "Autel"]
    assert [p["titulo"] for p in a.buscar_producciones("25/07")] == ["Barcatelli en JDM"]
    assert [p["titulo"] for p in a.buscar_producciones("2026-09")] == ["Transmision"]
    # Calendario: un mes (con días de la semana anterior/siguiente) y orden por fecha
    assert [p["titulo"] for p in a.producciones_entre("2026-06-29", "2026-08-02")] == ["Barcatelli en JDM"]
    assert [p["titulo"] for p in a.producciones_entre("2026-01-01", "2026-12-31")] == ["Autel", "Barcatelli en JDM", "Transmision"]
    assert a.producciones_entre("mal", "2026-12-31") == []
