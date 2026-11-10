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
- [ ] Interfaz de escritorio (pywebview), basada en el diseño de `productora_audiovisual/`.
- [ ] Configuración y asistente de primer uso.
- [ ] Empaquetado `.exe`.

## Desarrollo

```bash
py -3.14 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m pytest
```

Syncthing: agregá `/.copyflow-tmp` al `.stignore` de la raíz (`ingest.asegurar_stignore`).
