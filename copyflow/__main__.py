"""Arranque de la app de escritorio:  python -m copyflow  [--debug]"""
from __future__ import annotations

import sys
from pathlib import Path

import webview

from .api import Api

UI = Path(__file__).parent / "ui" / "index.html"


def main() -> None:
    api = Api()
    ventana = webview.create_window(
        "copyFlow", url=str(UI), js_api=api, width=1320, height=860, min_size=(1040, 700),
        background_color="#F8F9FA", text_select=True,
    )
    api._enlazar(ventana)
    webview.start(api._al_iniciar, debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()
