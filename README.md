# copyFlow

Ingesta de tarjetas de memoria hacia una carpeta raíz de producciones con estructura fija:

```
<Raíz>\<Cliente>\<AAAA>\<MM - Mes>\<AAAA-MM-DD - Título>\<Dispositivo>\...
```

Cada archivo se copia a un temporal, se verifica con xxh3-128 y recién después se mueve a su
lugar. Nunca se pisa nada. Cada producción guarda un manifiesto en `.copyflow/produccion.json`
con las tarjetas copiadas.

## Estado (rama `v2`)

- [x] Núcleo (`copyflow/`): configuración, nombres, clientes con detección de duplicados,
      volúmenes, perfiles de cámara, escaneo, producciones con varias tarjetas, copia verificada.
- [x] Interfaz de escritorio (pywebview), con el diseño de `productora_audiovisual/`.
- [x] Configuración y asistente de primer uso.
- [ ] Empaquetado `.exe`.

## Uso

```bash
.venv/Scripts/python -m copyflow          # --debug abre las herramientas de desarrollo
```

## Desarrollo

```bash
py -3.14 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m pytest
```

### Ejecutable para Windows

```bash
.venv/Scripts/python -m pip install pyinstaller pillow
.venv/Scripts/python packaging/construir.py
```

Necesita `vendor/ffmpeg/ffmpeg.exe` (build "essentials" de gyan.dev, no está en git). Corre los tests,
empaqueta con PyInstaller, prueba el `.exe` con `--autotest` y deja `dist/copyFlow-<versión>-windows.zip`.
El equipo de destino necesita WebView2, que ya viene con Windows 11 y Windows 10 actualizado.
Si algo falla, el registro queda en `%LOCALAPPDATA%\copyFlow\copyflow.log`.

Para revisar la interfaz sin hardware: servir `copyflow/ui` y abrir `index.html?mock`
(`&nuevo` muestra el asistente de primer uso; en la consola, `mock.conectar("SONY_B")`).

Syncthing: agregá `/.copyflow-tmp` al `.stignore` de la raíz (`ingest.asegurar_stignore`).
