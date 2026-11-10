# -*- mode: python ; coding: utf-8 -*-
# Construir con:  .venv\Scripts\python packaging\construir.py
from pathlib import Path

RAIZ = Path(SPECPATH).parent

a = Analysis(
    [str(RAIZ / "packaging" / "lanzador.py")],
    pathex=[str(RAIZ)],
    datas=[
        (str(RAIZ / "copyflow" / "ui"), "copyflow/ui"),       # HTML, CSS, JS, tipografías
        (str(RAIZ / "vendor" / "ffmpeg"), "ffmpeg"),          # ffmpeg.exe + licencia
    ],
    excludes=["tkinter", "pytest", "PIL", "numpy", "pandas", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="copyFlow",
    console=False,                                          # app de ventana, sin consola negra
    icon=str(RAIZ / "build" / "copyFlow.ico"),
    version=str(RAIZ / "build" / "version.txt"),
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="copyFlow", upx=False)
