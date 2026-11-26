# copyFlow

Ingesta de tarjetas de memoria y sincronización de producciones (con Syncthing) sobre una
carpeta raíz con estructura fija:

```
<Raíz>\<Cliente>\<AAAA>\<MM - Mes>\<AAAA-MM-DD - Título>\<Dispositivo>\...
```

## Cómo abrirlo

| Para… | Abrí |
|---|---|
| Usar copyFlow en esta PC (desde el código) | **`Abrir copyFlow.bat`** (doble clic) |
| Usarlo en otra PC, sin instalar Python | `dist\copyFlow\copyFlow.exe`, o el `.zip` más nuevo de `dist\` (se arma con `packaging\construir.py`) |
| Probar la ingesta sin tarjeta | arrastrar una carpeta sobre `herramientas\Simular tarjeta.bat` |

La app tiene tres pestañas: **Producciones** (inicio: todo lo que hay en la raíz y en qué PC está),
**Ingesta** (copiar tarjetas) y **Sincronización** (qué producciones tiene esta PC, historial,
pausas). Si algo falla, el registro queda en `%LOCALAPPDATA%\copyFlow\copyflow.log`.

Qué entra al proyecto y qué no, y lo que viene después: [ALCANCE.md](ALCANCE.md).

## Qué hay en cada carpeta

```
Abrir copyFlow.bat     abre la app (usa el Python de .venv)
copyflow/              el programa
  __main__.py            arranque de la ventana (pywebview)
  api.py                 puente entre la interfaz y el núcleo (ingesta, configuración)
  api_producciones.py    puente para Producciones y Sincronización
  catalogo.py            índice de producciones, bandeja "Sin ordenar"
  sync.py                Syncthing: API, .stignore administrado, estado en ambos lados
  portadas.py            cuadros de los videos de cada producción (en .copyflow/portadas, se sincroniza)
  ingest.py              copia verificada (xxh3-128) de una tarjeta
  production.py          producción y su registro .copyflow/produccion.json
  scanner.py, devices.py, profiles.py, thumbs.py, preview.py   tarjetas, cámaras, miniaturas
  clients.py, naming.py, config.py                             clientes, nombres, configuración
  ui/                    interfaz (HTML, CSS, JS, tipografías)
tests/                 pruebas automáticas (pytest)
packaging/             armado del .exe y del .zip para compartir
herramientas/          utilidades para probar sin hardware
```

Fuera de git (se generan solos): `.venv/` (Python), `build/` y `dist/` (ejecutable), `vendor/` (ffmpeg).

La versión anterior (Flask, carpeta `productora_audiovisual/`) se sacó de la rama: sigue en el
historial de git, en la rama `main`.

## Cómo funciona

Cada archivo se copia a un temporal, se verifica con xxh3-128 y recién después se mueve a su
lugar. Nunca se pisa nada. Cada producción guarda un registro en `.copyflow/produccion.json`
con las tarjetas copiadas; las producciones viejas (sin registro) se leen de la ruta.

La sincronización usa el Syncthing ya instalado: CopyFlow escribe un bloque propio al final del
`.stignore` de la raíz con las producciones elegidas y siempre muestra el cambio antes de aplicarlo.

## Desarrollo

```bash
py -3.14 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m pytest
.venv/Scripts/python -m copyflow --debug      # con herramientas de desarrollo
```

Interfaz sin hardware: servir `copyflow/ui` y abrir `index.html?mock` (`&nuevo` = asistente de
primer uso, `&borrada` = aviso de producción borrada del otro lado; en la consola,
`mock.conectar("SONY_B")`, `mock.apagarSyncthing()`).

### Ejecutable para Windows

```bash
.venv/Scripts/python -m pip install pyinstaller pillow
.venv/Scripts/python packaging/construir.py
```

Necesita `vendor/ffmpeg/ffmpeg.exe` (build "essentials" de gyan.dev, no está en git). Corre los
tests, empaqueta con PyInstaller, prueba el `.exe` con `--autotest` y deja
`dist/copyFlow-<versión>-windows.zip`. El equipo de destino necesita WebView2 (viene con Windows 11).
