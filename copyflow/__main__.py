"""Arranque de la app de escritorio.

    python -m copyflow                 abre la app
    python -m copyflow --debug         abre la app con las herramientas de desarrollo
    copyFlow.exe --autotest salida.json
                                       prueba el ejecutable sin mostrar ventanas y escribe el resultado
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import webview

from . import __version__
from .api import Api
from .thumbs import SIN_VENTANA, Miniaturas, buscar_ffmpeg

UI = Path(__file__).parent / "ui" / "index.html"


def configurar_log() -> Path:
    carpeta = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "copyFlow"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "copyflow.log"
    logging.basicConfig(filename=ruta, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.excepthook = lambda t, v, tb: logging.critical("Error no controlado", exc_info=(t, v, tb))
    threading.excepthook = lambda a: logging.critical("Error en hilo %s", a.thread, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    logging.info("copyFlow %s iniciando (frozen=%s)", __version__, getattr(sys, "frozen", False))
    return ruta


def main() -> None:
    configurar_log()
    if "--autotest" in sys.argv:
        salida = sys.argv[sys.argv.index("--autotest") + 1]
        autotest(Path(salida))
        return
    api = Api()
    ventana = webview.create_window(
        "copyFlow", url=str(UI), js_api=api, width=1320, height=860, min_size=(1040, 700),
        background_color="#F8F9FA", text_select=True,
    )
    api._enlazar(ventana)
    webview.start(api._al_iniciar, debug="--debug" in sys.argv)


def autotest(salida: Path) -> None:
    """Abre la interfaz oculta con una configuración temporal y comprueba que todo lo embebido ande."""
    tmp = Path(tempfile.mkdtemp(prefix="copyflow-autotest-"))
    api = Api(tmp)
    ventana = webview.create_window("copyFlow autotest", url=str(UI), js_api=api, hidden=True)
    api._enlazar(ventana)
    r: dict = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False))}

    def prueba() -> None:
        try:
            for _ in range(80):
                try:
                    if ventana.evaluate_js("typeof S !== 'undefined' && S.estado !== null"):
                        break
                except Exception:
                    pass
                time.sleep(0.25)
            r["ui_cargada"] = bool(ventana.evaluate_js("typeof S !== 'undefined' && S.estado !== null"))
            r["vista"] = ventana.evaluate_js("S.vista")
            time.sleep(0.5)
            r["poppins"] = bool(ventana.evaluate_js("document.fonts.check('600 16px Poppins') && [...document.fonts].some(f => f.family.includes('Poppins') && f.status === 'loaded')"))
            api._emitir("miniatura", {"id": -1, "src": "ok"})
            time.sleep(0.3)
            r["eventos"] = ventana.evaluate_js("S.miniaturas[-1] === 'ok'")
            ff = buscar_ffmpeg()
            r["ffmpeg"] = ff
            if ff:
                video = tmp / "prueba.mp4"
                subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                                "testsrc=duration=2:size=640x360:rate=25", "-pix_fmt", "yuv420p", "-y", str(video)],
                               creationflags=SIN_VENTANA, timeout=60, check=False)
                st = video.stat()
                mini = Miniaturas(ff, tmp / "mini").generar(video, "video", st.st_size, st.st_mtime)
                r["miniatura"] = bool(mini and mini.startswith("data:image/jpeg;base64,"))
        except Exception as e:                      # el resultado se escribe igual
            logging.exception("autotest")
            r["error"] = repr(e)
        finally:
            r["ok"] = all(r.get(k) for k in ("ui_cargada", "poppins", "eventos", "ffmpeg", "miniatura"))
            salida.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
            ventana.destroy()

    webview.start(prueba, private_mode=True)


if __name__ == "__main__":
    main()
