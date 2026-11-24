"""Puente entre la interfaz (HTML/JS dentro de pywebview) y el núcleo.

Todo método público se puede llamar desde JS como `pywebview.api.metodo(...)` y devuelve
datos JSON. Los procesos largos (copia, miniaturas, detección de tarjetas) corren en hilos
y avisan a la interfaz con eventos: `copyflow.emit(nombre, datos)`.

Ojo: pywebview expone también los atributos públicos, por eso todo el estado empieza con "_".
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path

from . import __version__, catalogo, clients, devices, ingest, naming, production, profiles, scanner
from . import config as cfg
from .api_producciones import ProduccionesSync
from .preview import ServidorVistaPrevia
from .thumbs import SIN_VENTANA, Miniaturas, buscar_ffmpeg

INTERVALO_TARJETAS = 1.5
INTERVALO_PROGRESO = 0.15


class Api(ProduccionesSync):
    def __init__(self, directorio_config: Path | None = None):
        self._dir = directorio_config
        self._config = cfg.cargar(directorio_config)
        self._ventana = None
        self._escaneo: scanner.Escaneo | None = None
        self._volumen: devices.Volumen | None = None
        self._dispositivo: profiles.Dispositivo | None = None
        self._cancelar: threading.Event | None = None
        self._copiando = False
        self._tanda_miniaturas = 0
        self._pool = ThreadPoolExecutor(max_workers=3)
        self._firma_volumenes = None
        self._activo = True
        self._servidor: ServidorVistaPrevia | None = None
        self._iniciar_sync()

    # --- ciclo de vida (no expuesto) ------------------------------------------------------

    def _enlazar(self, ventana) -> None:
        self._ventana = ventana

    def _al_iniciar(self) -> None:
        threading.Thread(target=self._vigilar_tarjetas, daemon=True).start()
        threading.Thread(target=self._vigilar_sync, daemon=True).start()
        threading.Thread(target=self._vigilar_portadas, daemon=True).start()

    def _emitir(self, evento: str, datos) -> None:
        if self._ventana is None:
            return
        carga = json.dumps(datos, default=str, ensure_ascii=False)
        try:
            self._ventana.evaluate_js(f"window.copyflow && copyflow.emit({json.dumps(evento)}, {carga})")
        except Exception:
            pass

    def _vigilar_tarjetas(self) -> None:
        while self._activo:
            try:
                lista = self.volumenes()
                firma = tuple((v["raiz"], v["serie"]) for v in lista)
                if firma != self._firma_volumenes:
                    self._firma_volumenes = firma
                    self._emitir("volumenes", lista)
            except Exception:
                pass
            time.sleep(INTERVALO_TARJETAS)

    # --- estado general ---------------------------------------------------------------------

    def estado(self) -> dict:
        abierta = production.produccion_abierta(self._dir)
        return {
            "version": __version__,
            "configurada": self._config.configurada,
            "raiz": self._config.raiz,
            "clientes": self._clientes(),
            "produccion_abierta": self._info_produccion(production.Produccion.abrir(abierta)) if abierta else None,
            "carpetas_dispositivo": self._carpetas_dispositivo(),
            "ffmpeg": bool(buscar_ffmpeg(self._config.ffmpeg)),
        }

    def _clientes(self) -> list[str]:
        if not self._config.configurada:
            return []
        return clients.listar_clientes(self._config.raiz, self._config.carpetas_no_cliente)

    def _carpetas_dispositivo(self) -> list[str]:
        carpetas = {p.get("carpeta") or p["nombre"] for p in self._config.perfiles}
        return sorted(carpetas | {cfg.CARPETA_DISPOSITIVO_DESCONOCIDO}, key=str.lower)

    def _info_produccion(self, prod: production.Produccion) -> dict:
        raiz = Path(self._config.raiz) if self._config.raiz else prod.ruta.parents[3]
        try:
            partes = list(prod.ruta.relative_to(raiz).parts)
        except ValueError:
            partes = [prod.ruta.name]
        return {
            "ruta": str(prod.ruta), "nombre": prod.nombre, "cliente": prod.cliente,
            "fecha": prod.fecha.isoformat(), "titulo": prod.titulo, "descripcion": prod.descripcion,
            "partes": partes, "tarjetas": prod.resumen_tarjetas(),
        }

    # --- primer uso -------------------------------------------------------------------------

    def elegir_carpeta(self) -> str | None:
        if self._ventana is None:
            return None
        import webview
        tipo = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
        inicial = self._config.raiz or ""
        res = self._ventana.create_file_dialog(tipo, directory=inicial)
        return res[0] if res else None

    def analizar_raiz(self, ruta: str) -> dict:
        p = Path(ruta)
        if not p.is_dir():
            return {"error": "Esa carpeta no existe."}
        stignore = p / ".stignore"
        return {
            "ruta": str(p),
            "clientes": clients.listar_clientes(p, self._config.carpetas_no_cliente),
            "syncthing": (p / ".stfolder").exists(),
            "stignore_ok": stignore.exists() and f"/{ingest.DIR_TEMPORAL}" in stignore.read_text(encoding="utf-8").splitlines(),
        }

    def discos(self, raiz: str | None = None) -> list[dict]:
        """Todos los discos que podrían confundirse con tarjetas (para marcarlos como ignorados)."""
        raiz = raiz or self._config.raiz
        vols = devices.candidatos(devices.listar_volumenes(), [], raiz)
        ignorados = {s.upper() for s in self._config.volumenes_ignorados}
        resultado = [self._volumen_dict(v) | {"ignorado": v.serie.upper() in ignorados, "conectado": True} for v in vols]
        conectados = {v.serie.upper() for v in vols}
        resultado += [{"serie": s, "nombre": f"Disco {s}", "conectado": False, "ignorado": True}
                      for s in self._config.volumenes_ignorados if s.upper() not in conectados]
        return resultado

    def completar_bienvenida(self, datos: dict) -> dict:
        raiz = Path(datos.get("raiz") or "")
        if not raiz.is_dir():
            return {"error": "Elegí una carpeta que exista."}
        self._config.raiz = str(raiz)
        self._config.volumenes_ignorados = self._sin_disco_raiz(datos.get("ignorados") or [], raiz)
        cfg.guardar(self._config, self._dir)
        if datos.get("stignore"):
            ingest.asegurar_stignore(raiz)
        self._firma_volumenes = None
        return self.estado()

    @staticmethod
    def _sin_disco_raiz(ignorados: list[str], raiz: Path) -> list[str]:
        """El disco de la raíz ya se excluye por letra; ignorar también su serial solo sirve para
        esconder por error las unidades que comparten ese serial."""
        unidad = os.path.splitdrive(str(raiz))[0].upper()
        seriales = {v.serie.upper() for v in devices.listar_volumenes()
                    if os.path.splitdrive(v.raiz)[0].upper() == unidad}
        return [s for s in dict.fromkeys(ignorados) if s.upper() not in seriales]

    # --- tarjetas y material ----------------------------------------------------------------

    def volumenes(self) -> list[dict]:
        vols = devices.candidatos(devices.listar_volumenes(), self._config.volumenes_ignorados, self._config.raiz)
        return [self._volumen_dict(v) for v in vols]

    @staticmethod
    def _volumen_dict(v: devices.Volumen) -> dict:
        return {"raiz": v.raiz, "nombre": v.nombre_visible, "etiqueta": v.etiqueta, "serie": v.serie,
                "tipo": v.tipo, "total": v.total, "libre": v.libre}

    def escanear(self, raiz_volumen: str) -> dict:
        if self._copiando:
            return {"error": "Hay una copia en curso."}
        vol = next((v for v in devices.listar_volumenes() if v.raiz == raiz_volumen), None)
        if vol is None:
            return {"error": "La tarjeta ya no está conectada."}
        self._tanda_miniaturas += 1
        e = scanner.escanear(vol.raiz, self._config)
        disp = profiles.identificar(vol.raiz, self._config.perfiles)
        self._escaneo, self._volumen, self._dispositivo = e, vol, disp
        if self._servidor:
            self._servidor.publicar(e.medios)

        ya = None
        sugerencias = []
        if self._config.configurada and e.medios:
            encontrada = production.buscar_tarjeta_copiada(self._config.raiz, e.huella())
            if encontrada:
                prod, ingesta = encontrada
                ya = self._info_produccion(prod) | {"cuando": ingesta.get("fin")}
            abierta = production.produccion_abierta(self._dir)
            for ruta in production.sugerir_destinos(self._config.raiz, e.fecha_sugerida(), abierta)[:6]:
                try:
                    sugerencias.append(self._info_produccion(production.Produccion.abrir(ruta)))
                except (OSError, ValueError, KeyError):
                    pass

        resultado = {
            "volumen": self._volumen_dict(vol),
            "dispositivo": {"nombre": disp.nombre, "carpeta": disp.carpeta, "reconocido": disp.reconocido},
            "medios": [{
                "id": i, "nombre": m.ruta.name, "relativa": str(m.relativa), "grupo": m.grupo,
                "tamano": m.tamano_total, "fecha": m.fecha.isoformat(), "acompanantes": len(m.acompanantes),
                "fecha_dudosa": e.motivo_dudoso(m),
            } for i, m in enumerate(e.medios)],
            "tamano_total": e.tamano_total,
            "por_grupo": e.por_grupo(),
            "fecha_sugerida": e.fecha_sugerida().isoformat() if e.fecha_sugerida() else None,
            "fechas": {d.isoformat(): n for d, n in sorted(e.fechas().items())},
            "fechas_dudosas": [d | {"fecha": d["fecha"].isoformat()} for d in e.fechas_dudosas()],
            "margen_fecha_dias": e.margen_dias,
            "ignorados": e.ignorados,
            "ya_copiada": ya,
            "sugerencias": sugerencias,
        }
        self._generar_miniaturas(self._tanda_miniaturas)
        return resultado

    def _generar_miniaturas(self, tanda: int) -> None:
        mini = Miniaturas(buscar_ffmpeg(self._config.ffmpeg))
        escaneo = self._escaneo

        def tarea(i: int, m: scanner.Medio) -> None:
            if tanda != self._tanda_miniaturas:
                return
            src = mini.generar(m.ruta, m.grupo, m.tamano, m.mtime)
            if src and tanda == self._tanda_miniaturas:
                self._emitir("miniatura", {"id": i, "src": src})

        for i, m in enumerate(escaneo.medios):
            self._pool.submit(tarea, i, m)

    def vista_rapida(self, i: int) -> dict:
        """Lo necesario para mostrar el medio i en la vista rápida (barra espaciadora)."""
        if self._escaneo is None or not 0 <= i < len(self._escaneo.medios):
            return {"error": "Ese archivo ya no está disponible."}
        if self._servidor is None:
            self._servidor = ServidorVistaPrevia(buscar_ffmpeg(self._config.ffmpeg))
            self._servidor.publicar(self._escaneo.medios)
        return self._servidor.info(i)

    # --- clientes y destino -----------------------------------------------------------------

    def resolver_cliente(self, texto: str) -> dict:
        if not texto.strip() or not self._config.configurada:
            return {"exacto": None, "sugerencias": [], "nuevo": False}
        r = clients.resolver(texto, self._config.raiz, self._config.carpetas_no_cliente)
        return {"exacto": r.exacto, "nuevo": r.nuevo,
                "sugerencias": [{"cliente": s.cliente, "motivo": s.motivo} for s in r.sugerencias[:3]]}

    def vista_previa(self, datos: dict) -> dict:
        carpeta = (datos.get("carpeta_dispositivo") or "").strip()
        try:
            carpeta = naming.limpiar_nombre(carpeta) if carpeta else cfg.CARPETA_DISPOSITIVO_DESCONOCIDO
            if datos.get("produccion"):
                prod = production.Produccion.abrir(datos["produccion"])
                return {"partes": self._info_produccion(prod)["partes"] + [carpeta], "existe": True}
            cliente = (datos.get("cliente") or "").strip()
            if not cliente:
                return {"error": "Falta el cliente."}
            cliente = clients.resolver(cliente, self._config.raiz, self._config.carpetas_no_cliente).exacto or cliente
            fecha = date.fromisoformat(datos.get("fecha") or "")
            ruta = naming.ruta_produccion(self._config.raiz, cliente, fecha, datos.get("titulo"))
            return {"partes": list(ruta.relative_to(self._config.raiz).parts) + [carpeta], "existe": ruta.exists()}
        except ValueError as e:
            return {"error": str(e) if "vacío" in str(e) else "Revisá la fecha y los nombres."}

    # --- copia --------------------------------------------------------------------------------

    def iniciar_copia(self, datos: dict) -> dict:
        if self._copiando:
            return {"error": "Ya hay una copia en curso."}
        if self._escaneo is None:
            return {"error": "Primero elegí una tarjeta."}
        ids = set(datos.get("seleccion") or [])
        seleccion = [m for i, m in enumerate(self._escaneo.medios) if i in ids]
        if not seleccion:
            return {"error": "No hay archivos seleccionados."}
        try:
            if datos.get("produccion"):
                prod = production.Produccion.abrir(datos["produccion"])
            else:
                cliente = (datos.get("cliente") or "").strip()
                if not cliente:
                    return {"error": "Falta el cliente."}
                r = clients.resolver(cliente, self._config.raiz, self._config.carpetas_no_cliente)
                cliente = r.exacto or naming.limpiar_nombre(cliente)
                if datos.get("alias_de"):
                    clients.registrar_alias(self._config.raiz, datos["alias_de"], cliente)
                prod = production.crear(self._config.raiz, cliente, date.fromisoformat(datos["fecha"]),
                                        datos.get("titulo"), (datos.get("descripcion") or "").strip(),
                                        self._config.subcarpetas_nueva_produccion)
            carpeta = naming.limpiar_nombre(datos.get("carpeta_dispositivo") or self._dispositivo.carpeta)
        except (ValueError, KeyError, OSError) as e:
            return {"error": f"No se pudo preparar la producción: {e}"}

        disp = self._dispositivo
        dispositivo = profiles.Dispositivo(disp.nombre if disp.carpeta == carpeta else carpeta, carpeta, disp.reconocido)
        production.abrir_sesion(prod, self._dir)
        self._tanda_miniaturas += 1                       # no competir con la copia por la tarjeta
        self._cancelar = threading.Event()
        self._copiando = True
        completa = len(seleccion) == len(self._escaneo.medios)
        threading.Thread(target=self._copiar, daemon=True,
                         args=(prod, dispositivo, None if completa else seleccion)).start()
        return {"ok": True, "produccion": self._info_produccion(prod)}

    def _copiar(self, prod, dispositivo, seleccion) -> None:
        inicio = time.monotonic()
        ultimo = [0.0]

        def progreso(p: ingest.Progreso) -> None:
            ahora = time.monotonic()
            if ahora - ultimo[0] < INTERVALO_PROGRESO and p.hecho < p.total:
                return
            ultimo[0] = ahora
            velocidad = p.hecho / max(ahora - inicio, 0.001)
            self._emitir("progreso", {
                "porcentaje": round(p.porcentaje, 1), "archivo": p.archivo, "indice": p.indice,
                "total_medios": p.total_medios, "fase": p.fase, "hecho": p.hecho, "total": p.total,
                "restante_s": int((p.total - p.hecho) / velocidad) if velocidad > 0 else None,
            })

        try:
            ing = ingest.ingerir(self._escaneo, prod, dispositivo, self._config.raiz, seleccion=seleccion,
                                 volumen=self._volumen, modo=self._config.modo_estructura,
                                 progreso=progreso, cancelar=self._cancelar)
            errores = [{"archivo": a["origen"], "error": a.get("error", "")} for a in ing["archivos"] if a["estado"] == "error"]
            fin = {"completa": ing["completa"], "cancelada": ing["cancelada"], "error": ing["error"],
                   "resumen": ing["resumen"], "errores": errores[:20]}
        except Exception as e:                            # espacio insuficiente, disco lleno, etc.
            logging.exception("La copia falló")
            fin = {"completa": False, "cancelada": False, "error": str(e), "resumen": {}, "errores": []}
        finally:
            self._copiando = False
        if fin["completa"]:
            self._sync_tras_ingesta(prod)
            # Material nuevo: portadas nuevas que lo incluyan (se arman en segundo plano).
            self._pedir_portadas(catalogo.rel_de(self._config.raiz, prod.ruta), reemplazar=True)
        fin["produccion"] = self._info_produccion(production.Produccion.abrir(prod.ruta))
        fin["volumen"] = self._volumen_dict(self._volumen) if self._volumen else None
        fin["duracion_s"] = int(time.monotonic() - inicio)
        self._emitir("copia_fin", fin)

    def cancelar_copia(self) -> bool:
        if self._cancelar:
            self._cancelar.set()
        return True

    def terminar_produccion(self) -> dict:
        production.cerrar_sesion(self._dir)
        self._escaneo = None
        return self.estado()

    def produccion(self, ruta: str) -> dict:
        return self._info_produccion(production.Produccion.abrir(ruta))

    def producciones_entre(self, desde: str, hasta: str) -> list[dict]:
        """Producciones con fecha entre desde y hasta (ISO, inclusive), para el calendario."""
        if not self._config.configurada:
            return []
        try:
            d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)
        except ValueError:
            return []
        resultado = []
        for ruta in production.listar(self._config.raiz):
            fecha, _ = naming.leer_nombre_produccion(ruta.name)
            if d0 <= fecha <= d1:
                try:
                    resultado.append(self._info_produccion(production.Produccion.abrir(ruta)))
                except (OSError, ValueError, KeyError):
                    continue
        return sorted(resultado, key=lambda p: (p["fecha"], p["cliente"].lower(), p["titulo"].lower()))

    def buscar_producciones(self, texto: str = "", limite: int = 40) -> list[dict]:
        """Producciones existentes (más nuevas primero) que coinciden con cliente, título o fecha.
        Sirve para sumar material a una producción de varios días aunque ya se haya cerrado."""
        if not self._config.configurada:
            return []
        n = clients.normalizar(texto)
        resultado = []
        for ruta in production.listar(self._config.raiz):
            fecha, titulo = naming.leer_nombre_produccion(ruta.name)
            pajar = clients.normalizar(f"{ruta.parents[2].name} {titulo} {fecha.isoformat()} {fecha:%d/%m/%Y}")
            if n and n not in pajar:
                continue
            try:
                resultado.append(self._info_produccion(production.Produccion.abrir(ruta)))
            except (OSError, ValueError, KeyError):
                continue
            if len(resultado) >= limite:
                break
        return resultado

    # --- utilidades -------------------------------------------------------------------------

    def expulsar(self, raiz_volumen: str) -> dict:
        letra = raiz_volumen.rstrip("\\/")
        if not re.fullmatch(r"[A-Za-z]:", letra) or os.name != "nt":
            return {"error": "No se puede expulsar esa unidad."}
        comando = f"(New-Object -ComObject Shell.Application).Namespace(17).ParseName('{letra}').InvokeVerb('Eject')"
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", comando], timeout=20,
                           creationflags=SIN_VENTANA, capture_output=True)
        except (OSError, subprocess.TimeoutExpired):
            return {"error": "Windows no respondió al pedido de expulsión."}
        time.sleep(1.0)
        sigue = any(v.raiz.rstrip("\\") == letra for v in devices.listar_volumenes())
        return {"ok": not sigue, "error": "Windows no pudo expulsarla (¿hay algo abierto?)." if sigue else None}

    def abrir_carpeta(self, ruta: str) -> bool:
        p = Path(ruta)
        if os.name == "nt" and p.is_dir() and self._config.raiz and Path(self._config.raiz) in [p, *p.parents]:
            os.startfile(p)
            return True
        return False

    # --- configuración ------------------------------------------------------------------------

    def obtener_config(self) -> dict:
        datos = asdict(self._config)
        datos["discos"] = self.discos()
        datos["syncthing"] = self.analizar_raiz(self._config.raiz) if self._config.configurada else None
        datos["grupos_por_defecto"] = cfg.GRUPOS_POR_DEFECTO
        datos["ffmpeg_encontrado"] = buscar_ffmpeg(self._config.ffmpeg)
        return datos

    def guardar_config(self, datos: dict) -> dict:
        raiz = Path(datos.get("raiz") or "")
        if not raiz.is_dir():
            return {"error": "La carpeta raíz no existe."}
        grupos = {}
        for nombre in ("video", "imagen", "audio", "acompanante"):
            grupos[nombre] = sorted({cfg.normalizar_extension(e) for e in datos.get("grupos", {}).get(nombre, [])
                                     if e.strip().strip(".")})
        perfiles = []
        for p in datos.get("perfiles", []):
            nombre, carpeta = (p.get("nombre") or "").strip(), (p.get("carpeta") or "").strip()
            firmas = [f.strip().replace("\\", "/") for f in p.get("firmas", []) if f.strip()]
            if not (nombre and firmas):
                return {"error": f"El dispositivo “{nombre or '(sin nombre)'}” necesita nombre y al menos una carpeta que lo identifique."}
            try:
                carpeta = naming.limpiar_nombre(carpeta or nombre)
            except ValueError:
                return {"error": f"La carpeta del dispositivo “{nombre}” no es válida."}
            perfiles.append({"nombre": nombre, "carpeta": carpeta, "firmas": firmas})
        modo = datos.get("modo_estructura")
        if modo not in ("aplanar", "preservar"):
            return {"error": "Modo de estructura inválido."}
        try:
            subcarpetas = [naming.limpiar_nombre(s) for s in datos.get("subcarpetas_nueva_produccion", []) if s.strip()]
        except ValueError:
            return {"error": "Hay una subcarpeta con un nombre inválido."}

        self._config.raiz = str(raiz)
        self._config.grupos = grupos
        self._config.perfiles = perfiles
        self._config.modo_estructura = modo
        self._config.subcarpetas_nueva_produccion = subcarpetas
        self._config.volumenes_ignorados = self._sin_disco_raiz(datos.get("volumenes_ignorados", []), raiz)
        self._config.ffmpeg = (datos.get("ffmpeg") or "").strip() or None
        try:
            self._config.margen_fecha_dias = max(7, min(3650, int(datos.get("margen_fecha_dias", 365))))
        except (TypeError, ValueError):
            return {"error": "El margen de fechas tiene que ser un número de días."}
        cfg.guardar(self._config, self._dir)
        self._firma_volumenes = None                      # forzar refresco de tarjetas
        return {"ok": True, "estado": self.estado()}

    def agregar_stignore(self) -> dict:
        if not self._config.configurada:
            return {"error": "No hay carpeta raíz."}
        ingest.asegurar_stignore(self._config.raiz)
        return self.analizar_raiz(self._config.raiz)
