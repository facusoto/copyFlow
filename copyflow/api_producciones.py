"""Parte de la API para la vista de Producciones y la pestaña de Sincronización.

Se mezcla en `Api` (ver api.py). Todo lo que modifica Syncthing o el disco pasa por un paso de
"preparar" que devuelve qué va a cambiar, y solo se aplica con la llamada explícita siguiente.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from . import catalogo, naming, portadas, sync
from . import config as cfg
from .config import directorio_config, escribir_json_atomico
from .thumbs import buscar_ffmpeg

INTERVALO_VIGILANCIA_SYNC = 5.0
INTERVALO_PORTADAS = 60.0


class ProduccionesSync:
    # Estado propio (lo inicializa Api.__init__ llamando a _iniciar_sync).
    def _iniciar_sync(self) -> None:
        self._st = sync.Syncthing()
        self._sync_lock = threading.Lock()
        self._pausa_auto: str | None = self._leer_estado_sync().get("pausada_por_copyflow")
        # Portadas: pedidos explícitos (rel -> reemplazar) y producciones donde no salió ninguna.
        self._cola_portadas: dict[str, bool] = {}
        self._portadas_fallidas: set[str] = set()
        self._portadas_lock = threading.Lock()
        self._portadas_despertar = threading.Event()
        self._portada_en_curso: str | None = None

    # --- estado persistente de esta PC ---------------------------------------------------------
    def _ruta_estado_sync(self) -> Path:
        return (self._dir or directorio_config()) / "sync.json"

    def _leer_estado_sync(self) -> dict:
        try:
            return json.loads(self._ruta_estado_sync().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _guardar_estado_sync(self, **cambios) -> dict:
        datos = self._leer_estado_sync() | cambios
        ruta = self._ruta_estado_sync()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        escribir_json_atomico(ruta, datos)
        return datos

    # --- producciones --------------------------------------------------------------------------
    def producciones(self) -> dict:
        """Todo lo de la vista de producciones: catálogo + estado de sincronización por producción."""
        if not self._config.configurada:
            return {"producciones": [], "sin_ordenar": [], "sync": {"disponible": False, "error": "Falta configurar la raíz."}}
        raiz = Path(self._config.raiz)
        cat = catalogo.indexar(raiz, self._config.carpetas_no_cliente, self._config.sin_ordenar_ignorados)
        datos = cat.como_dict()
        inst = sync.tomar_instantanea(self._st, raiz)
        otro = inst.otros[0]["nombre"] if inst.otros else "el otro"
        resumen = {"disponible": inst.disponible and not inst.error, "error": inst.error, "otro": otro,
                   "conectado": bool(inst.otros and inst.otros[0]["conectado"]),
                   "explicacion": inst.explicacion, "pausada": bool((inst.carpeta or {}).get("paused")),
                   "seleccion": sync.leer_seleccion(inst.ignores) if inst.carpeta else None,
                   "modo": self._config.sync_modo, "dias": self._config.sync_dias}
        if resumen["disponible"]:
            locales = {p["rel"]: p for p in datos["producciones"]}
            # Se listan del disco las que están en los dos lados sin sincronizarse (para compararlas)
            # y las que se están bajando (para medir el avance con lo que ya llegó).
            bajando = set(sync._por_produccion(inst.falta_aca))
            comparar = {rel for rel in locales if rel in inst.globales
                        and (rel in bajando or not sync.incluida(rel, inst.ignores))}
            listas = {rel: catalogo.listar_archivos(raiz / rel) for rel in comparar}
            est = sync.estados(datos["producciones"], inst.globales, inst.ignores, inst.falta_aca,
                               inst.falta_alla, otro, listas)
            for p in datos["producciones"]:
                p["sync"] = est.get(p["rel"])
            # Las que solo existen del otro lado también son producciones (se pueden bajar).
            for rel, g in inst.globales.items():
                if rel in locales:
                    continue
                cliente, _, _, nombre = rel.split("/")
                leido = naming.leer_nombre_produccion(nombre)
                if not leido:
                    continue
                datos["producciones"].append({
                    "rel": rel, "nombre": nombre, "cliente": cliente, "fecha": leido[0].isoformat(),
                    "titulo": leido[1], "descripcion": "", "dispositivos": sorted({k.split("/")[0] for k in g["lista"] if "/" in k and not k.startswith(".")}),
                    "tamano": 0, "archivos": 0, "con_registro": ".copyflow/produccion.json" in g["lista"],
                    "ingestas": 0, "ingestas_incompletas": 0, "conflictos": g["conflictos"], "sync": est.get(rel),
                })
            datos["producciones"].sort(key=lambda f: (f["fecha"], f["cliente"].lower(), f["titulo"].lower()), reverse=True)
        for p in datos["producciones"]:
            p["portadas"] = portadas.listar(raiz, p["rel"])
        datos["portada_en_curso"] = self._portada_en_curso
        if resumen["disponible"]:
            resumen["borradas"] = self._revisar_borradas(inst, est)
            self._mantener_ventana(inst, datos["producciones"])
            resumen["libre"] = sync.espacio_libre(raiz)
        datos["sync"] = resumen
        datos["raiz"] = str(raiz)
        return datos

    def _revisar_borradas(self, inst: sync.Instantanea, est: dict) -> list[dict]:
        """Avisa si una producción que se sincronizaba desapareció del otro lado."""
        previo = self._leer_estado_sync()
        avisos = previo.get("avisos_borradas", [])
        if inst.con_global:
            # Si volvió a aparecer en el índice global, nadie la borró (por ejemplo, avisos viejos
            # que salieron con la carpeta pausada): el aviso se va solo.
            avisos = [a for a in avisos if a["rel"] not in inst.globales]
            # Solo cuenta si se sincronizaba antes y se sigue sincronizando: si la dejaste de
            # sincronizar vos, desaparece del índice global sin que nadie la haya borrado.
            incluidas = {rel for rel in previo.get("incluidas", []) if sync.incluida(rel, inst.ignores)}
            nuevas = sync.borradas_del_otro_lado(previo.get("visto_global", []), inst.globales, incluidas)
            for rel in nuevas:
                if not any(a["rel"] == rel for a in avisos):
                    avisos.append({"rel": rel, "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
            self._guardar_estado_sync(visto_global=sorted(inst.globales), avisos_borradas=avisos,
                                      incluidas=sorted(rel for rel, e in est.items() if e["incluida"]))
        # Sin índice global (carpeta pausada) no se puede saber qué hay del otro lado: no se
        # compara ni se pisa lo último que se vio.
        con_historial = bool(((inst.carpeta or {}).get("versioning") or {}).get("type"))
        for a in avisos:
            a["papelera"] = str(Path(self._config.raiz) / ".stversions" / a["rel"])
            a["en_papelera"] = Path(a["papelera"]).exists()
            a["con_historial"] = con_historial
        return avisos

    def _mantener_ventana(self, inst: sync.Instantanea, prods: list[dict]) -> None:
        """Modo "Últimos N días": a medida que pasan los días la lista cambia sola."""
        # Sin índice global faltan las producciones que solo están del otro lado: no se toca nada.
        if self._config.sync_modo != "ultimos" or not inst.carpeta or not inst.con_global:
            return
        sel = sync.leer_seleccion(inst.ignores)
        if not sel["administrado"]:
            return
        rutas = sync.rutas_para_modo("ultimos", self._config.sync_elegidas, prods, self._config.sync_dias)
        nuevo = sync.componer(inst.ignores, rutas, "ultimos", self._config.sync_dias)
        if nuevo != inst.ignores:
            try:
                with self._sync_lock:
                    self._st.escribir_ignores(inst.carpeta["id"], nuevo)
                inst.ignores = nuevo
                logging.info("Ventana de últimos %d días actualizada", self._config.sync_dias)
            except sync.ErrorSyncthing:
                logging.exception("No se pudo actualizar la ventana de días")

    def descartar_aviso_borrada(self, rel: str) -> bool:
        avisos = [a for a in self._leer_estado_sync().get("avisos_borradas", []) if a["rel"] != rel]
        self._guardar_estado_sync(avisos_borradas=avisos)
        return True

    def detalle_produccion(self, rel: str) -> dict:
        """Ficha completa: ruta, ingestas, dispositivos."""
        raiz = Path(self._config.raiz)
        ruta = raiz / rel
        if not ruta.is_dir():
            return {"rel": rel, "existe": False, "partes": rel.split("/")}
        from . import production
        prod = production.Produccion.abrir(ruta)
        f = catalogo.ficha(raiz, ruta)
        return {"rel": rel, "existe": True, "ruta": str(ruta), "partes": rel.split("/"),
                "ficha": f.__dict__ | {"nombre": f.nombre},
                "tarjetas": prod.resumen_tarjetas(), "info": self._info_produccion(prod)}

    def crear_registro(self, rel: str, descripcion: str = "") -> dict:
        try:
            return {"ok": True, "ficha": catalogo.crear_registro(self._config.raiz, rel, descripcion).__dict__}
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo crear el registro: {e}"}

    def guardar_descripcion(self, rel: str, descripcion: str) -> dict:
        try:
            return {"ok": True, "ficha": catalogo.guardar_descripcion(self._config.raiz, rel, descripcion).__dict__}
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo guardar: {e}"}

    def mover_sin_ordenar(self, rel: str, nueva: str) -> dict:
        nueva = "/".join(p.strip() for p in (nueva or "").replace("\\", "/").split("/") if p.strip())
        if not nueva:
            return {"error": "Escribí el nombre nuevo."}
        try:
            partes = [naming.limpiar_nombre(p) for p in nueva.split("/")]
            catalogo.mover(self._config.raiz, rel, "/".join(partes))
            return {"ok": True, "rel": "/".join(partes)}
        except (OSError, ValueError) as e:
            return {"error": str(e)}

    def ignorar_sin_ordenar(self, rel: str) -> dict:
        if rel not in self._config.sin_ordenar_ignorados:
            self._config.sin_ordenar_ignorados.append(rel)
            cfg.guardar(self._config, self._dir)
        return {"ok": True}

    def abrir_rel(self, rel: str) -> bool:
        return self.abrir_carpeta(str(Path(self._config.raiz) / rel))

    # --- sincronización ------------------------------------------------------------------------
    def sync_estado(self) -> dict:
        """Lo que muestra la pestaña Sincronización."""
        if not self._config.configurada:
            return {"disponible": False, "error": "Primero elegí la carpeta de producciones."}
        inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
        c = inst.carpeta or {}
        versionado = (c.get("versioning") or {}).get("type", "")
        return {
            "disponible": inst.disponible, "error": inst.error, "version": inst.version,
            "carpeta": {"id": c.get("id"), "nombre": c.get("label") or c.get("id"), "ruta": c.get("path"),
                        "tipo": c.get("type"), "pausada": bool(c.get("paused"))} if c else None,
            "explicacion": inst.explicacion,
            "estado": inst.estado_carpeta,
            "otros": inst.otros,
            "versionado": {"tipo": versionado, "nombre": sync.VERSIONADOS.get(versionado, (versionado,))[0],
                           "ayuda": sync.VERSIONADOS.get(versionado, ("", ""))[1]},
            "seleccion": sync.leer_seleccion(inst.ignores) if c else None,
            "ignores": inst.ignores,
            "modo": self._config.sync_modo, "elegidas": self._config.sync_elegidas, "dias": self._config.sync_dias,
            "pausar_al_copiar": self._config.sync_pausar_al_copiar,
            "pausar_con_resolve": self._config.sync_pausar_con_resolve,
            "pausa_auto": self._pausa_auto,
            "libre": sync.espacio_libre(self._config.raiz),
        }

    def sync_iniciar(self) -> dict:
        exe = sync.buscar_ejecutable(self._config.syncthing_exe)
        if exe and exe != self._config.syncthing_exe:
            self._config.syncthing_exe = exe
            cfg.guardar(self._config, self._dir)
        self._st = sync.Syncthing()        # releer la apikey por si cambió
        return sync.arrancar(self._st, exe)

    def _rutas_deseadas(self, modo: str, elegidas: list[str], dias: int, prods: list[dict]) -> list[str] | None:
        return sync.rutas_para_modo(modo, elegidas, prods, dias)

    def sync_preparar(self, datos: dict) -> dict:
        """Calcula el .stignore nuevo y lo que implica (bajar, subir, espacio). No escribe nada."""
        modo = datos.get("modo") or "elegidas"
        if modo not in sync.MODOS:
            return {"error": "Modo inválido."}
        dias = max(1, min(3650, int(datos.get("dias") or self._config.sync_dias)))
        elegidas = sorted(set(datos.get("elegidas") or []), key=str.lower)
        prods = self.producciones()
        if not prods["sync"].get("disponible"):
            return {"error": prods["sync"].get("error") or "Syncthing no está disponible."}
        inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
        rutas = self._rutas_deseadas(modo, elegidas, dias, prods["producciones"])
        despues = sync.componer(inst.ignores, rutas, modo, dias)
        bajar = subir = 0
        nuevas, quitadas, choques = [], [], []
        por_rel = {p["rel"]: p for p in prods["producciones"]}
        for rel, p in por_rel.items():
            e = p.get("sync") or {}
            antes_inc = e.get("incluida", False)
            ahora_inc = sync.incluida(rel, despues)
            if ahora_inc and not antes_inc:
                nuevas.append(rel)
                d = e.get("diferencia")
                if d:
                    bajar += d["falta_aca_bytes"]
                    subir += d["falta_alla_bytes"]
                    if d["choques"]:
                        choques.append({"rel": rel, "cantidad": d["choques"], "ejemplos": d["ejemplos_choques"]})
                elif e.get("alla") and not e.get("aca"):
                    bajar += e.get("tamano_alla", 0)
                elif e.get("aca") and not e.get("alla"):
                    subir += e.get("tamano_aca", 0)
                elif e.get("aca") and e.get("alla"):
                    bajar += max(0, e.get("tamano_alla", 0) - e.get("tamano_aca", 0))
            elif antes_inc and not ahora_inc:
                quitadas.append(rel)
        libre = sync.espacio_libre(self._config.raiz)
        reserva = int(0.01 * (libre + 1))                    # Syncthing frena con <1% libre
        avisos = []
        if bajar and bajar > libre - reserva:
            avisos.append({"tipo": "error", "texto": f"No entra: hay que bajar {bajar} bytes y quedan {libre} libres."})
        if choques:
            avisos.append({"tipo": "alerta", "texto": "Hay archivos con el mismo nombre y distinto contenido en los dos lados: "
                           "Syncthing se queda con el más nuevo y guarda el otro como .sync-conflict.", "choques": choques})
        if quitadas:
            avisos.append({"tipo": "info", "texto": "Las que dejás de sincronizar NO se borran de esta PC: "
                           "quedan en el disco, pero los cambios ya no se envían ni se reciben."})
        return {"modo": modo, "dias": dias, "elegidas": elegidas, "antes": inst.ignores, "despues": despues,
                "diff": sync.diferencias(inst.ignores, despues), "cambia": inst.ignores != despues,
                "nuevas": nuevas, "quitadas": quitadas, "bajar": bajar, "subir": subir, "libre": libre,
                "alcanza": not bajar or bajar <= libre - reserva, "avisos": avisos}

    def sync_aplicar(self, datos: dict) -> dict:
        """Escribe el .stignore preparado (vía la API de Syncthing) y guarda el modo en esta PC."""
        prep = self.sync_preparar(datos)
        if prep.get("error"):
            return prep
        if not prep["alcanza"] and not datos.get("forzar"):
            return {"error": "No hay espacio suficiente en el disco para bajar eso."}
        if datos.get("esperado") is not None and datos["esperado"] != prep["despues"]:
            return {"error": "Algo cambió mientras mirabas (otra PC o vos a mano). Revisá de nuevo los cambios."}
        inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
        try:
            with self._sync_lock:
                if prep["cambia"]:
                    self._st.escribir_ignores(inst.carpeta["id"], prep["despues"])
                self._config.sync_modo = prep["modo"]
                self._config.sync_elegidas = prep["elegidas"]
                self._config.sync_dias = prep["dias"]
                cfg.guardar(self._config, self._dir)
        except sync.ErrorSyncthing as e:
            return {"error": f"Syncthing no aceptó el cambio: {e}"}
        logging.info("stignore actualizado: modo=%s, %d nuevas, %d quitadas", prep["modo"], len(prep["nuevas"]), len(prep["quitadas"]))
        return {"ok": True, "nuevas": prep["nuevas"], "quitadas": prep["quitadas"]}

    def sync_pausar(self, pausada: bool) -> dict:
        inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
        if not inst.carpeta:
            return {"error": inst.error or "Syncthing no está disponible."}
        try:
            self._st.pausar(inst.carpeta["id"], bool(pausada))
        except sync.ErrorSyncthing as e:
            return {"error": str(e)}
        self._pausa_auto = None
        self._guardar_estado_sync(pausada_por_copyflow=None)
        return {"ok": True}

    def sync_versionado(self, tipo: str) -> dict:
        params = {"trashcan": {"cleanoutDays": "0"},
                  "staggered": {"maxAge": str(365 * 86400), "cleanInterval": "3600"},
                  "simple": {"keep": "5"}}.get(tipo)
        if params is None:
            return {"error": "Tipo de historial no soportado."}
        inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
        if not inst.carpeta:
            return {"error": inst.error or "Syncthing no está disponible."}
        try:
            self._st.versionado(inst.carpeta["id"], tipo, params)
        except sync.ErrorSyncthing as e:
            return {"error": str(e)}
        return {"ok": True}

    def sync_crear_marca(self) -> dict:
        raiz = Path(self._config.raiz)
        if not raiz.is_dir():
            return {"error": f"{raiz} no existe: ¿está conectado el disco?"}
        sync.crear_marca(raiz)
        inst = sync.tomar_instantanea(self._st, raiz, con_arbol=False)
        if inst.carpeta:
            try:
                self._st.escanear(inst.carpeta["id"])
            except sync.ErrorSyncthing:
                pass
        return {"ok": True}

    def sync_opciones(self, datos: dict) -> dict:
        if "pausar_al_copiar" in datos:
            self._config.sync_pausar_al_copiar = bool(datos["pausar_al_copiar"])
        if "pausar_con_resolve" in datos:
            self._config.sync_pausar_con_resolve = bool(datos["pausar_con_resolve"])
        cfg.guardar(self._config, self._dir)
        return {"ok": True}

    # --- portadas -------------------------------------------------------------------------------
    def portada(self, rel: str, nombre: str) -> str | None:
        """Data URI de una portada (la interfaz las pide de a una y las guarda)."""
        if not self._config.configurada:
            return None
        return portadas.leer(self._config.raiz, rel, nombre)

    def regenerar_portadas(self, rel: str) -> dict:
        """Pide portadas nuevas para una producción (reemplazan a las actuales cuando estén)."""
        if not self._config.configurada or not (Path(self._config.raiz) / rel).is_dir():
            return {"error": "Esta producción no está en esta PC: las portadas las arma la PC que tiene los videos."}
        if not buscar_ffmpeg(self._config.ffmpeg):
            return {"error": "No encontré ffmpeg para sacar los cuadros de los videos."}
        self._pedir_portadas(rel, reemplazar=True)
        return {"ok": True}

    def _pedir_portadas(self, rel: str, reemplazar: bool) -> None:
        with self._portadas_lock:
            self._cola_portadas[rel] = self._cola_portadas.get(rel, False) or reemplazar
            self._portadas_fallidas.discard(rel)
        self._portadas_despertar.set()

    def _ocupado_para_portadas(self) -> bool:
        """No se compite por el disco ni la CPU mientras se copia una tarjeta o se edita en Resolve."""
        return self._copiando or sync.proceso_abierto()

    def _siguiente_portada(self) -> tuple[str, bool] | None:
        with self._portadas_lock:
            if self._cola_portadas:
                rel = next(iter(self._cola_portadas))
                return rel, self._cola_portadas.pop(rel)
        raiz = Path(self._config.raiz)
        # Automático: la producción más nueva de esta PC que todavía no tenga ninguna portada
        # (ni hecha acá ni llegada de la otra PC).
        for f in sorted(catalogo.indexar(raiz, self._config.carpetas_no_cliente, medir_disco=False).producciones,
                        key=lambda f: f.fecha, reverse=True):
            if f.rel not in self._portadas_fallidas and not portadas.listar(raiz, f.rel):
                return f.rel, False
        return None

    def _vigilar_portadas(self) -> None:
        while self._activo:
            hubo = False
            try:
                ffmpeg = buscar_ffmpeg(self._config.ffmpeg)
                if self._config.configurada and ffmpeg and not self._ocupado_para_portadas():
                    sig = self._siguiente_portada()
                    if sig:
                        rel, reemplazar = sig
                        self._portada_en_curso = rel
                        try:
                            n = portadas.generar(ffmpeg, self._config.raiz, rel, reemplazar=reemplazar)
                        finally:
                            self._portada_en_curso = None
                        if n:
                            self._emitir("portadas", {"rel": rel, "nombres": portadas.listar(self._config.raiz, rel)})
                        else:
                            self._portadas_fallidas.add(rel)
                        hubo = True
            except Exception:
                logging.exception("portadas")
            if not hubo:
                self._portadas_despertar.wait(INTERVALO_PORTADAS)
                self._portadas_despertar.clear()
            else:
                time.sleep(1)

    # --- automatismos ----------------------------------------------------------------------------
    def _sync_tras_ingesta(self, prod) -> None:
        """Cada ingesta nueva se marca sola para sincronizar (si CopyFlow administra el .stignore)."""
        modo = self._config.sync_modo
        if modo not in ("elegidas", "ultimos"):
            return
        rel = catalogo.rel_de(self._config.raiz, prod.ruta)
        try:
            inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False)
            if not inst.carpeta or not sync.leer_seleccion(inst.ignores)["administrado"] or sync.incluida(rel, inst.ignores):
                return
            if rel not in self._config.sync_elegidas:
                self._config.sync_elegidas.append(rel)
                cfg.guardar(self._config, self._dir)
            prods = [{"rel": p.rel, "fecha": p.fecha} for p in catalogo.indexar(self._config.raiz, medir_disco=False).producciones]
            rutas = sync.rutas_para_modo(modo, self._config.sync_elegidas, prods, self._config.sync_dias)
            with self._sync_lock:
                self._st.escribir_ignores(inst.carpeta["id"], sync.componer(inst.ignores, rutas, modo, self._config.sync_dias))
            self._emitir("sync_aviso", {"texto": f"“{prod.titulo}” quedó marcada para sincronizar."})
        except (sync.ErrorSyncthing, OSError, ValueError):
            logging.exception("No se pudo marcar la producción nueva para sincronizar")

    def _vigilar_sync(self) -> None:
        """Pausa automática (opcional): mientras se copia una tarjeta o con DaVinci Resolve abierto.
        Solo reanuda lo que pausó CopyFlow."""
        while self._activo:
            try:
                motivo = None
                if self._config.sync_pausar_al_copiar and self._copiando:
                    motivo = "copiando"
                elif self._config.sync_pausar_con_resolve and sync.proceso_abierto():
                    motivo = "resolve"
                if motivo or self._pausa_auto:
                    inst = sync.tomar_instantanea(self._st, self._config.raiz, con_arbol=False) if self._config.configurada else None
                    carpeta = inst.carpeta if inst else None
                    if carpeta and motivo and not carpeta.get("paused"):
                        self._st.pausar(carpeta["id"], True)
                        self._pausa_auto = motivo
                        self._guardar_estado_sync(pausada_por_copyflow=motivo)
                        self._emitir("sync_pausa", {"pausada": True, "motivo": motivo})
                    elif carpeta and not motivo and self._pausa_auto and carpeta.get("paused"):
                        self._st.pausar(carpeta["id"], False)
                        self._pausa_auto = None
                        self._guardar_estado_sync(pausada_por_copyflow=None)
                        self._emitir("sync_pausa", {"pausada": False, "motivo": None})
                    elif carpeta and not motivo:
                        self._pausa_auto = None
                        self._guardar_estado_sync(pausada_por_copyflow=None)
            except Exception:
                logging.exception("vigilancia de sincronización")
            time.sleep(INTERVALO_VIGILANCIA_SYNC)
