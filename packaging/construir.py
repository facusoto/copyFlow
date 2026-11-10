"""Arma el ejecutable de Windows y el .zip para compartir.

    .venv\\Scripts\\python packaging\\construir.py

1. genera el ícono y los datos de versión,
2. corre los tests,
3. empaqueta con PyInstaller (carpeta con copyFlow.exe y todo adentro),
4. prueba el .exe con --autotest (sin abrir ventanas),
5. arma dist/copyFlow-<versión>-windows.zip con un LEEME para el camarógrafo.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BUILD = RAIZ / "build"
DIST = RAIZ / "dist"
sys.path.insert(0, str(RAIZ))
from copyflow import __version__  # noqa: E402

LEEME = """copyFlow {version}
=================

COMO EMPEZAR
1. Descomprimi esta carpeta donde quieras (por ejemplo en el Escritorio).
   No la abras desde adentro del .zip.
2. Abri la carpeta "copyFlow" y hace doble clic en copyFlow.exe.
   (Podes hacer clic derecho > Enviar a > Escritorio (crear acceso directo).)
3. La primera vez te pide la carpeta de producciones y que marques
   los discos que son de la computadora. Eso se hace una sola vez.

SI WINDOWS MUESTRA "Windows protegio su PC"
   Es porque el programa no esta firmado. Toca "Mas informacion" y
   despues "Ejecutar de todas formas".

PARA COPIAR
   Conecta la tarjeta: se abre sola. Completa cliente y fecha y toca Copiar.
   Cuando dice "Ya podes sacar la tarjeta", esta todo copiado y verificado.
   Si tenes mas tarjetas de la misma grabacion, toca
   "Copiar otra tarjeta de ..." y conecta la siguiente.

SI ALGO FALLA
   Manda este archivo:  %LOCALAPPDATA%\\copyFlow\\copyflow.log
   (pegalo en la barra del Explorador de archivos para encontrarlo).

Incluye ffmpeg (GPL v3, ver _internal\\ffmpeg) y la tipografia Poppins (OFL).
"""


def paso(texto: str) -> None:
    print(f"\n=== {texto}", flush=True)


def icono() -> None:
    """El logo de copyFlow: un cuadrado con marco grueso."""
    from PIL import Image, ImageDraw

    tam = 256
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = 8
    d.rounded_rectangle([m, m, tam - m, tam - m], radius=18, fill=(29, 29, 27, 255))
    borde = round((tam - 2 * m) * 6 / 27.63)
    d.rectangle([m + borde, m + borde, tam - m - borde, tam - m - borde], fill=(255, 175, 32, 255))
    img.save(BUILD / "copyFlow.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


def version_txt() -> None:
    numeros = [int(p) for p in __version__.split("-")[0].split(".")] + [0]
    t = tuple(numeros[:4])
    (BUILD / "version.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}),
  kids=[StringFileInfo([StringTable('040A04B0', [
    StringStruct('CompanyName', 'Artemisa'),
    StringStruct('FileDescription', 'copyFlow - ingesta de tarjetas'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('ProductName', 'copyFlow'),
    StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x040A, 1200])])]
)
""", encoding="utf-8")


def main() -> None:
    if not (RAIZ / "vendor" / "ffmpeg" / "ffmpeg.exe").is_file():
        sys.exit("Falta vendor/ffmpeg/ffmpeg.exe (copiá un build 'essentials' de https://www.gyan.dev/ffmpeg/builds/).")
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)

    paso("Ícono y versión")
    icono()
    version_txt()

    paso("Tests")
    subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=RAIZ, check=True)

    paso("PyInstaller")
    shutil.rmtree(DIST / "copyFlow", ignore_errors=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
                    str(RAIZ / "packaging" / "copyFlow.spec")], cwd=RAIZ, check=True)
    exe = DIST / "copyFlow" / "copyFlow.exe"

    paso("Autotest del ejecutable")
    resultado = BUILD / "autotest.json"
    resultado.unlink(missing_ok=True)
    subprocess.run([str(exe), "--autotest", str(resultado)], timeout=180)
    datos = json.loads(resultado.read_text(encoding="utf-8")) if resultado.exists() else {"ok": False}
    print(json.dumps(datos, ensure_ascii=False, indent=2))
    if not datos.get("ok"):
        sys.exit("El autotest del ejecutable falló: no se arma el zip.")

    paso("Zip")
    (DIST / "copyFlow" / "LEEME.txt").write_text(LEEME.format(version=__version__).replace("\n", "\r\n"), encoding="utf-8")
    destino = DIST / f"copyFlow-{__version__}-windows.zip"
    destino.unlink(missing_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(DIST / "copyFlow" / "LEEME.txt", "LEEME.txt")   # lo primero que se ve al abrir el zip
        for f in sorted((DIST / "copyFlow").rglob("*")):
            z.write(f, Path("copyFlow") / f.relative_to(DIST / "copyFlow"))
    tam = sum(f.stat().st_size for f in (DIST / "copyFlow").rglob("*") if f.is_file())
    print(f"\nListo: {destino}  ({destino.stat().st_size / 1024**2:.0f} MB zip, {tam / 1024**2:.0f} MB descomprimido)")


if __name__ == "__main__":
    main()
