/* copyFlow — interfaz. Habla con Python vía pywebview.api y recibe eventos con copyflow.emit(). */
"use strict";

// ---------------------------------------------------------------- utilidades
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = new Proxy({}, { get: (_, k) => (...a) => window.pywebview.api[k](...a) });

const ICONOS = {
  check: '<path d="M20 6 9 17l-5-5"/>',
  volver: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  config: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  video: '<rect x="2" y="6" width="14" height="12" rx="2"/><path d="m16 10 6-4v12l-6-4"/>',
  imagen: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
  audio: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  alerta: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  cruz: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  carpeta: '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9l-.8-1.2A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',
  expulsar: '<path d="M5 18h14"/><path d="m12 5-7 8h14z"/>',
  tarjeta: '<path d="M7 2h8l5 5v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z"/><path d="M9 6v3M12 6v3M15 6v3"/>',
  mas: '<path d="M12 5v14M5 12h14"/>',
  pausa: '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
  buscar: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  calendario: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  ojo: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  izq: '<path d="m15 18-6-6 6-6"/>',
  der: '<path d="m9 18 6-6-6-6"/>',
};
const MOTIVO_FECHA = {
  fabrica: "fecha de fábrica",
  futuro: "fecha en el futuro",
  antigua: "más de un año de antigüedad",
};
const ic = (n) => `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONOS[n]}</svg>`;

const bytes = (n) => {
  if (!n) return "0 MB";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = Math.min(u.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  return `${(n / 1024 ** i).toLocaleString("es-AR", { maximumFractionDigits: i >= 3 ? 1 : 0 })} ${u[i]}`;
};
const fecha = (iso) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "");
const hora = (iso) => (iso && iso.length > 15 ? iso.slice(11, 16) : "");
const duracion = (s) => {
  if (s == null) return "";
  if (s < 60) return "menos de un minuto";
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
};
const hoy = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const diasEntre = (a, b) => Math.round((new Date(a) - new Date(b)) / 86400000);
const plural = (n, s, p) => `${n.toLocaleString("es-AR")} ${n === 1 ? s : p}`;
const NOMBRE_GRUPO = { video: ["video", "videos"], imagen: ["foto", "fotos"], audio: ["audio", "audios"] };
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

// ---------------------------------------------------------------- eventos desde Python
const manejadores = {};
window.copyflow = {
  emit(nombre, datos) { (manejadores[nombre] || []).forEach((f) => f(datos)); },
};
const on = (nombre, fn) => (manejadores[nombre] ||= []).push(fn);

// ---------------------------------------------------------------- estado
const S = {
  estado: null,
  vista: "principal",
  pantalla: "tarjetas",
  volumenes: [],
  inicializado: false,
  escaneo: null,
  seleccion: new Set(),
  miniaturas: {},
  filtro: "todo",
  ultimoClick: null,
  prodAbierta: null,     // producción "de ahora" (persistida en la PC)
  usarAbierta: true,     // ¿la tarjeta actual se suma a la producción abierta?
  destino: null,         // info de producción existente elegida como destino, o null = nueva
  esperandoSiguiente: false,
  copiadas: new Set(),   // series de tarjetas copiadas completas en esta sesión
  copiando: false,
  form: { cliente: "", fecha: "", titulo: "", descripcion: "", carpeta: "" },
  cliente: { res: null, aliasDe: null, nuevoConfirmado: false },
  ultimosDatos: null,
  ultimoVolumen: null,
  conf: null,
  bien: null,
};

// ---------------------------------------------------------------- modal y toast
let modalAbierto = false;
function modal({ titulo, cuerpo, acciones, apiladas = false, cerrable = true, ancha = false }) {
  modalAbierto = true;
  $(".modal-caja").classList.toggle("ancha", ancha);
  $("#modal-titulo").innerHTML = titulo;
  $("#modal-cuerpo").innerHTML = cuerpo;
  const cont = $("#modal-acciones");
  cont.className = "modal-acciones" + (apiladas ? " apiladas" : "");
  cont.innerHTML = "";
  acciones.forEach((a) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn ${a.clase || ""}`;
    b.innerHTML = a.texto;
    b.onclick = () => { cerrarModal(); a.fn && a.fn(); };
    cont.appendChild(b);
  });
  $("#modal").hidden = false;
  $("#modal").dataset.cerrable = cerrable ? "1" : "";
  setTimeout(() => cont.querySelector("button")?.focus(), 30);
}
function cerrarModal() { $("#modal").hidden = true; modalAbierto = false; }
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && modalAbierto && $("#modal").dataset.cerrable) cerrarModal();
});

let toastTimer;
function toast(texto, error = false) {
  const t = $("#toast");
  t.innerHTML = texto;
  t.className = "toast" + (error ? " error" : "");
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), error ? 6000 : 3500);
}

// ---------------------------------------------------------------- navegación
function mostrarVista(v) {
  S.vista = v;
  $("#vista-principal").hidden = v !== "principal";
  $("#vista-producciones").hidden = v !== "producciones";
  $("#vista-sync").hidden = v !== "sync";
  $("#vista-bienvenida").hidden = v !== "bienvenida";
  $("#vista-config").hidden = v !== "config";
  $("#stepper").hidden = v !== "principal";
  $("#pestanas").hidden = v === "bienvenida";
  $$("#pestanas button").forEach((b) => b.classList.toggle("activa", b.dataset.vista === v));
  const b = $("#btn-config");
  b.hidden = v === "bienvenida";
  b.innerHTML = v === "config" ? `${ic("volver")} Volver` : `${ic("config")} Configuración`;
  renderBanda();
  window.alMostrarVista?.(v);
}

const PASO = { tarjetas: 1, medios: 2, copia: 3, listo: 4 };
function pantalla(p) {
  S.pantalla = p;
  for (const id of ["tarjetas", "medios", "copia", "listo"]) $(`#p-${id}`).hidden = id !== p;
  $$("#stepper li").forEach((li) => {
    const n = +li.dataset.paso;
    li.classList.toggle("activo", n === PASO[p]);
    li.classList.toggle("hecho", n < PASO[p]);
  });
  $("#mascara").classList.toggle("oculta", p !== "tarjetas");
  renderBanda();
  renderForm();
  if (p === "tarjetas") renderTarjetas();
}

function renderBanda() {
  const p = S.prodAbierta;
  const ver = !!p && S.vista === "principal";
  $("#banda").hidden = !ver;
  if (!ver) return;
  $("#banda-nombre").textContent = `${p.cliente} · ${p.titulo}`;
  const n = p.tarjetas.filter((t) => t.completa).length;
  $("#banda-tarjetas").textContent = `${fecha(p.fecha)} · ${plural(n, "tarjeta copiada", "tarjetas copiadas")}`;
  $("#btn-terminar-banda").hidden = S.copiando;
}

// ---------------------------------------------------------------- 1. tarjetas
function renderTarjetas() {
  const cont = $("#lista-tarjetas");
  const p = S.prodAbierta;
  const esp = $("#esperando");
  esp.hidden = !p;
  if (p) {
    $("#esperando-titulo").innerHTML = S.esperandoSiguiente
      ? `Conectá la siguiente tarjeta de <b>${esc(p.titulo)}</b>`
      : `Producción abierta: <b>${esc(p.titulo)}</b>`;
    esp.querySelector("p").innerHTML = S.esperandoSiguiente
      ? "Apenas la conectes, se abre sola. Si ya terminaste, tocá <b>Terminé con esta producción</b>."
      : "Cuando conectes una tarjeta te voy a preguntar si es de esta producción.";
  }
  $("#mascara-icono").innerHTML = ic("tarjeta");
  $(".mascara h2").innerHTML = p && S.esperandoSiguiente
    ? "Conectá la siguiente tarjeta"
    : "¡Elegí una tarjeta para comenzar a copiar!";
  $("#tarjetas-titulo").textContent = S.volumenes.length ? "Tarjetas conectadas" : "Esperando una tarjeta…";

  if (!S.volumenes.length) {
    cont.innerHTML = `<div class="vacio">${ic("tarjeta")}<br>No hay ninguna tarjeta conectada.<br>Conectala y aparece acá sola.</div>`;
    return;
  }
  cont.innerHTML = S.volumenes.map((v) => `
    <button type="button" class="tarjeta" data-raiz="${esc(v.raiz)}">
      ${S.copiadas.has(v.serie) ? `<span class="tarjeta-sello">${ic("check")} Copiada</span>` : ""}
      <img src="img/external-hard-drive.png" alt="">
      <span class="tarjeta-nombre">${esc(v.nombre)}</span>
      <span class="tarjeta-detalle">${bytes(v.total - v.libre)} usados de ${bytes(v.total)}</span>
    </button>`).join("");
}

$("#lista-tarjetas").addEventListener("click", (e) => {
  const t = e.target.closest(".tarjeta");
  if (!t) return;
  const v = S.volumenes.find((x) => x.raiz === t.dataset.raiz);
  if (!v) return;
  if (S.prodAbierta && !S.esperandoSiguiente) preguntarSiEsDeLaAbierta(v);
  else abrirTarjeta(v);
});

on("volumenes", (lista) => {
  const antes = new Set(S.volumenes.map((v) => v.serie + v.raiz));
  const nuevas = lista.filter((v) => !antes.has(v.serie + v.raiz));
  S.volumenes = lista;
  if (S.escaneo && S.pantalla === "medios" && !lista.some((v) => v.raiz === S.escaneo.volumen.raiz)) {
    toast("Se desconectó la tarjeta.", true);
    volverATarjetas();
  }
  if (S.pantalla === "tarjetas") renderTarjetas();
  if (S.inicializado) manejarNuevas(nuevas);
});

function manejarNuevas(nuevas) {
  if (!nuevas.length || S.copiando || modalAbierto) return;
  if ((S.vista === "producciones" || S.vista === "sync") && ["tarjetas", "listo"].includes(S.pantalla)) {
    // Conectaron una tarjeta mientras miraban producciones: ir a la ingesta.
    mostrarVista("principal");
    pantalla(S.pantalla);
  }
  if (S.vista !== "principal") return;
  if (!["tarjetas", "listo"].includes(S.pantalla)) return;
  const v = nuevas[0];
  if (S.prodAbierta && S.esperandoSiguiente) abrirTarjeta(v);
  else if (S.prodAbierta) preguntarSiEsDeLaAbierta(v);
  else if (S.pantalla === "tarjetas") abrirTarjeta(v);
}

function preguntarSiEsDeLaAbierta(v) {
  const p = S.prodAbierta;
  modal({
    titulo: "¿De qué producción es esta tarjeta?",
    cuerpo: `Conectaste <b>${esc(v.nombre)}</b>.<br>¿Es material de <b>${esc(p.titulo)}</b> (${esc(p.cliente)}, ${fecha(p.fecha)})?`,
    apiladas: true,
    acciones: [
      { texto: `${ic("check")} Sí, es de ${esc(p.titulo)}`, clase: "btn-primario btn-gigante", fn: () => { S.usarAbierta = true; abrirTarjeta(v); } },
      { texto: "No, es de otra producción", fn: () => { S.usarAbierta = false; abrirTarjeta(v); } },
      { texto: "Ahora no", clase: "btn-ghost" },
    ],
  });
}

async function abrirTarjeta(v) {
  $$(".tarjeta").forEach((t) => t.classList.toggle("cargando", t.dataset.raiz === v.raiz));
  const res = await api.escanear(v.raiz);
  $$(".tarjeta").forEach((t) => t.classList.remove("cargando"));
  if (res.error) { toast(res.error, true); return; }

  S.escaneo = res;
  S.ql.cache = {};
  S.ultimoVolumen = res.volumen;
  S.seleccion = new Set(res.medios.map((m) => m.id));
  S.miniaturas = {};
  S.filtro = "todo";
  S.ultimoClick = null;
  S.esperandoSiguiente = false;
  S.destino = S.destinoPendiente || (S.prodAbierta && S.usarAbierta ? S.prodAbierta : null);
  S.destinoPendiente = null;
  // Si la cámara tiene la fecha mal configurada no se adivina: el usuario la tiene que escribir.
  const fechaInicial = res.fecha_sugerida || (res.fechas_dudosas.length ? "" : hoy());
  S.form = { cliente: "", fecha: fechaInicial, titulo: "", descripcion: "", carpeta: res.dispositivo.carpeta };
  S.cliente = { res: null, aliasDe: null, nuevoConfirmado: false };
  pantalla("medios");
  renderMedios();
}

function volverATarjetas() {
  cerrarQL();
  S.escaneo = null;
  pantalla("tarjetas");
}
$("#btn-volver").addEventListener("click", volverATarjetas);

// ---------------------------------------------------------------- 2. material
function mediosVisibles() {
  const ms = S.escaneo?.medios || [];
  return S.filtro === "todo" ? ms : ms.filter((m) => m.grupo === S.filtro);
}

function renderMedios() {
  const e = S.escaneo;
  $("#btn-volver").innerHTML = ic("volver");
  $("#medios-titulo").textContent = e.volumen.nombre;
  const disp = e.dispositivo.reconocido ? e.dispositivo.nombre : "Dispositivo no reconocido";
  $("#medios-sub").textContent = `${disp} · ${plural(e.medios.length, "archivo", "archivos")} · ${bytes(e.tamano_total)}`;

  const avisos = [];
  if (e.ya_copiada) {
    const y = e.ya_copiada;
    avisos.push(`<div class="aviso aviso-ok">${ic("check")}<div><b>Esta tarjeta ya se copió completa</b> en “${esc(y.titulo)}” (${esc(y.cliente)}) el ${fecha(y.cuando)} a las ${hora(y.cuando)}.<br>Si la copiás de nuevo no se duplica nada.</div></div>`);
  }
  if (e.fechas_dudosas.length) {
    const n = e.fechas_dudosas.reduce((a, d) => a + d.cantidad, 0);
    const todas = n === e.medios.length;
    const lista = e.fechas_dudosas.slice(0, 3).map((d) => `<b>${fecha(d.fecha)}</b> (${MOTIVO_FECHA[d.motivo]})`).join(", ");
    avisos.push(`<div class="aviso aviso-alerta">${ic("alerta")}<div><b>${todas
      ? "La cámara parece tener la fecha mal configurada."
      : `${plural(n, "archivo tiene", "archivos tienen")} una fecha que no parece real.`}</b>
      La cámara dice: ${lista}${e.fechas_dudosas.length > 3 ? "…" : ""}.<br>
      ${todas ? "Escribí la fecha real de grabación en el formulario." : "Para sugerir la fecha uso solo el resto del material."}</div></div>`);
  }
  if (!e.medios.length) {
    avisos.push(`<div class="aviso aviso-alerta">${ic("alerta")}<div><b>No encontré fotos, videos ni audios en esta tarjeta.</b><br>¿Es la tarjeta correcta? Podés revisar los tipos de archivo en Configuración.</div></div>`);
  }
  $("#medios-avisos").innerHTML = avisos.join("");

  const grupos = e.por_grupo;
  const chips = [["todo", `Todo (${e.medios.length})`]];
  for (const g of ["video", "imagen", "audio"]) if (grupos[g]) chips.push([g, `${NOMBRE_GRUPO[g][1][0].toUpperCase()}${NOMBRE_GRUPO[g][1].slice(1)} (${grupos[g]})`]);
  $("#filtros").innerHTML = chips.length > 2
    ? chips.map(([k, t]) => `<button type="button" class="filtro${S.filtro === k ? " activo" : ""}" data-filtro="${k}">${t}</button>`).join("")
    : "";

  $("#grilla-medios").innerHTML = mediosVisibles().map((m) => {
    const ext = m.nombre.split(".").pop();
    const mini = S.miniaturas[m.id];
    return `<div class="medio${S.seleccion.has(m.id) ? " sel" : ""}" data-id="${m.id}" tabindex="0" role="checkbox" aria-checked="${S.seleccion.has(m.id)}" title="${esc(m.relativa)}">
      <div class="medio-mini${mini ? " con-imagen" : ""}"${mini ? ` style="background-image:url('${mini}')"` : ""}>${ic(m.grupo)}</div>
      <span class="medio-tipo">${esc(ext)}</span>
      <span class="medio-check">${ic("check")}</span>
      <div class="medio-nombre">${esc(m.nombre)}</div>
      <div class="medio-meta">${bytes(m.tamano)} · ${m.fecha_dudosa
        ? `<span class="fecha-dudosa" title="Fecha dudosa: ${MOTIVO_FECHA[m.fecha_dudosa]}">${ic("alerta")} ${fecha(m.fecha)}</span>`
        : fecha(m.fecha)}</div>
    </div>`;
  }).join("");
  actualizarContador();
}

on("miniatura", ({ id, src }) => {
  S.miniaturas[id] = src;
  const el = $(`#grilla-medios .medio[data-id="${id}"] .medio-mini`);
  if (el) { el.style.backgroundImage = `url('${src}')`; el.classList.add("con-imagen"); }
});

$("#filtros").addEventListener("click", (e) => {
  const b = e.target.closest(".filtro");
  if (!b) return;
  S.filtro = b.dataset.filtro;
  S.ultimoClick = null;
  renderMedios();
});

function alternarMedio(el, shift) {
  const id = +el.dataset.id;
  const visibles = mediosVisibles().map((m) => m.id);
  if (shift && S.ultimoClick != null && visibles.includes(S.ultimoClick)) {
    const marcar = S.seleccion.has(S.ultimoClick);
    const [a, b] = [visibles.indexOf(S.ultimoClick), visibles.indexOf(id)].sort((x, y) => x - y);
    visibles.slice(a, b + 1).forEach((i) => (marcar ? S.seleccion.add(i) : S.seleccion.delete(i)));
  } else {
    S.seleccion.has(id) ? S.seleccion.delete(id) : S.seleccion.add(id);
  }
  S.ultimoClick = id;
  pintarSeleccion();
}
$("#grilla-medios").addEventListener("click", (e) => {
  const el = e.target.closest(".medio");
  if (el) alternarMedio(el, e.shiftKey);
});
$("#grilla-medios").addEventListener("keydown", (e) => {
  const el = e.target.closest(".medio");
  if (!el) return;
  if (e.key === "Enter") { e.preventDefault(); alternarMedio(el, e.shiftKey); return; }
  const destino = vecino(el, e.key);
  if (destino) { e.preventDefault(); destino.focus(); destino.scrollIntoView({ block: "nearest" }); }
});
$("#grilla-medios").addEventListener("dblclick", (e) => {
  const el = e.target.closest(".medio");
  if (el) abrirQL(+el.dataset.id);
});
$("#grilla-medios").addEventListener("mouseover", (e) => {
  const el = e.target.closest(".medio");
  S.hoverId = el ? +el.dataset.id : null;
});
$("#grilla-medios").addEventListener("mouseleave", () => (S.hoverId = null));

/** Navegación con flechas en la grilla: izquierda/derecha por orden, arriba/abajo por columna. */
function vecino(el, tecla) {
  const todos = $$("#grilla-medios .medio");
  const i = todos.indexOf(el);
  if (tecla === "ArrowLeft") return todos[i - 1];
  if (tecla === "ArrowRight") return todos[i + 1];
  if (tecla !== "ArrowUp" && tecla !== "ArrowDown") return null;
  const x = el.offsetLeft;
  const filaDestino = tecla === "ArrowDown"
    ? todos.slice(i + 1).find((o) => o.offsetTop > el.offsetTop)?.offsetTop
    : todos.slice(0, i).reverse().find((o) => o.offsetTop < el.offsetTop)?.offsetTop;
  if (filaDestino == null) return null;
  const fila = todos.filter((o) => o.offsetTop === filaDestino);
  return fila.reduce((a, b) => (Math.abs(b.offsetLeft - x) < Math.abs(a.offsetLeft - x) ? b : a));
}

// ---------------------------------------------------------------- vista rápida (barra espaciadora)
S.hoverId = null;
S.ql = { abierto: false, id: null, cache: {} };

function idParaVistaRapida() {
  const foco = document.activeElement?.closest?.(".medio");
  if (foco) return +foco.dataset.id;
  if (S.hoverId != null) return S.hoverId;
  if (S.ultimoClick != null) return S.ultimoClick;
  return mediosVisibles()[0]?.id ?? null;
}

async function abrirQL(id) {
  if (id == null || !S.escaneo) return;
  S.ql.abierto = true;
  $("#ql").hidden = false;
  $("#ql-cerrar").innerHTML = ic("cruz");
  $("#ql-ant").innerHTML = ic("izq");
  $("#ql-sig").innerHTML = ic("der");
  await mostrarQL(id);
}

function cerrarQL() {
  if (!S.ql.abierto) return;
  S.ql.abierto = false;
  detenerQL();
  $("#ql").hidden = true;
  // Dejar el foco en el archivo que se estaba viendo, para seguir con el teclado.
  const el = $(`#grilla-medios .medio[data-id="${S.ql.id}"]`);
  if (el) { el.focus({ preventScroll: true }); el.scrollIntoView({ block: "nearest" }); }
}

function detenerQL() {
  $$("#ql-contenido video, #ql-contenido audio").forEach((m) => { m.pause(); m.removeAttribute("src"); m.load(); });
  $("#ql-contenido").innerHTML = "";
}

function moverQL(paso) {
  const ids = mediosVisibles().map((m) => m.id);
  const i = ids.indexOf(S.ql.id) + paso;
  if (i >= 0 && i < ids.length) mostrarQL(ids[i]);
}

function pintarIncluirQL() {
  const b = $("#ql-incluir");
  const sel = S.seleccion.has(S.ql.id);
  b.className = `btn ${sel ? "incluido" : "excluido"}`;
  b.innerHTML = sel ? `${ic("check")} Se va a copiar` : "No se va a copiar (Enter para incluir)";
}

async function mostrarQL(id) {
  const m = S.escaneo.medios.find((x) => x.id === id);
  if (!m) return;
  S.ql.id = id;
  detenerQL();
  const ids = mediosVisibles().map((x) => x.id);
  const pos = ids.indexOf(id);
  $("#ql-nombre").textContent = m.nombre;
  $("#ql-meta").textContent = `${pos + 1} de ${ids.length} · ${bytes(m.tamano)} · ${fecha(m.fecha)}${m.fecha_dudosa ? " (fecha dudosa)" : ""} · ${m.relativa}`;
  $("#ql-ant").disabled = pos <= 0;
  $("#ql-sig").disabled = pos >= ids.length - 1;
  pintarIncluirQL();
  const cont = $("#ql-contenido");
  cont.innerHTML = `<div class="ql-cargando">Cargando…</div>`;

  const info = S.ql.cache[id] || (S.ql.cache[id] = await api.vista_rapida(id));
  if (S.ql.id !== id || !S.ql.abierto) return;          // ya se movió a otro
  if (info.error) { cont.innerHTML = mensajeQL("alerta", esc(info.error)); return; }

  if (info.tipo === "imagen") {
    const img = new Image();
    img.alt = m.nombre;
    img.onerror = () => {
      cont.innerHTML = S.miniaturas[id]
        ? `<img src="${S.miniaturas[id]}" alt=""><p class="ql-mensaje">Solo tengo la miniatura de esta foto.</p>`
        : mensajeQL("imagen", "No se puede mostrar esta foto acá, pero se va a copiar igual.");
    };
    img.src = info.url;
    cont.innerHTML = "";
    cont.appendChild(img);
  } else if (info.tipo === "audio") {
    cont.innerHTML = `<div class="ql-audio">${ic("audio")}<audio controls autoplay src="${info.url}"></audio></div>`;
    $("audio", cont).onerror = () => { cont.innerHTML = mensajeQL("audio", "Este formato de audio no se puede escuchar acá, pero se va a copiar igual."); };
  } else {
    const v = document.createElement("video");
    v.controls = true;
    v.autoplay = true;
    v.playsInline = true;
    const plan_b = () => { if (S.ql.id === id) mostrarFotogramas(info, m); };
    v.onerror = plan_b;
    // Algunos códecs (ej. HEVC sin la extensión de Windows) cargan pero sin imagen.
    v.onloadedmetadata = () => { if (!v.videoWidth) plan_b(); };
    v.src = info.url;
    cont.innerHTML = "";
    cont.appendChild(v);
  }
}

function mostrarFotogramas(info, m) {
  detenerQL();
  const cont = $("#ql-contenido");
  if (!info.fotogramas?.length) {
    cont.innerHTML = mensajeQL("video", "Este formato de video no se puede reproducir acá, pero se va a copiar igual.");
    return;
  }
  cont.innerHTML = `<div class="ql-fotogramas">
    <p>Este formato (${esc(m.nombre.split(".").pop().toUpperCase())}) no se puede reproducir acá. Te muestro ${info.fotogramas.length} fotogramas del video.</p>
    <div class="ql-grilla">${info.fotogramas.map((u) => `<img src="${u}" alt="" loading="eager">`).join("")}</div>
  </div>`;
}

const mensajeQL = (icono, texto) => `<div class="ql-mensaje">${ic(icono)}<p>${texto}</p></div>`;

$("#ql-cerrar").addEventListener("click", cerrarQL);
$("#ql-ant").addEventListener("click", () => moverQL(-1));
$("#ql-sig").addEventListener("click", () => moverQL(1));
$("#ql-incluir").addEventListener("click", () => {
  S.seleccion.has(S.ql.id) ? S.seleccion.delete(S.ql.id) : S.seleccion.add(S.ql.id);
  pintarSeleccion();
  pintarIncluirQL();
});

// En fase de captura: así Espacio cierra la vista rápida aunque el foco esté en el reproductor.
document.addEventListener("keydown", (e) => {
  if (S.ql.abierto) {
    const acciones = {
      " ": cerrarQL, Escape: cerrarQL,
      ArrowLeft: () => moverQL(-1), ArrowRight: () => moverQL(1),
      Enter: () => $("#ql-incluir").click(),
    };
    if (acciones[e.key]) { e.preventDefault(); e.stopPropagation(); acciones[e.key](); }
    return;
  }
  if (e.key !== " " || S.vista !== "principal" || S.pantalla !== "medios" || modalAbierto) return;
  if (e.target.closest?.("input, textarea, select, button, [contenteditable]")) return;
  e.preventDefault();
  abrirQL(idParaVistaRapida());
}, true);
$("#btn-todo").addEventListener("click", () => { mediosVisibles().forEach((m) => S.seleccion.add(m.id)); pintarSeleccion(); });
$("#btn-nada").addEventListener("click", () => { mediosVisibles().forEach((m) => S.seleccion.delete(m.id)); pintarSeleccion(); });

function pintarSeleccion() {
  $$("#grilla-medios .medio").forEach((el) => {
    const s = S.seleccion.has(+el.dataset.id);
    el.classList.toggle("sel", s);
    el.setAttribute("aria-checked", s);
  });
  actualizarContador();
}

function bytesSeleccion() {
  return (S.escaneo?.medios || []).filter((m) => S.seleccion.has(m.id)).reduce((a, m) => a + m.tamano, 0);
}
function actualizarContador() {
  const total = S.escaneo?.medios.length || 0;
  $("#contador").textContent = `${S.seleccion.size} de ${total} seleccionados · ${bytes(bytesSeleccion())}`;
  actualizarBotonCopiar();
}

// ---------------------------------------------------------------- formulario (panel naranja)
function renderForm() {
  const f = $("#form-contenido");
  if (S.pantalla === "copia" || S.pantalla === "listo") {
    const p = S.prodAbierta;
    f.innerHTML = p ? destinoHTML(p, false) : "";
    return;
  }
  if (!S.escaneo) {          // detrás de la máscara
    f.innerHTML = camposHTML(true);
    return;
  }
  if (S.destino) {
    f.innerHTML = destinoHTML(S.destino, true) + campoDispositivoHTML() + previaHTML() + botonCopiarHTML();
  } else {
    f.innerHTML = sugerenciasHTML() + camposHTML(false) + previaHTML() + botonCopiarHTML();
  }
  enlazarForm();
  pintarPistaCliente();
  pintarPistaFecha();
  actualizarPrevia();
  actualizarBotonCopiar();
}

function destinoHTML(p, editable) {
  const tarjetas = p.tarjetas.filter((t) => t.completa);
  return `<div class="destino-bloqueado">
    <div class="etiqueta">${editable ? "Esta tarjeta se suma a" : "Producción"}</div>
    <div class="nombre">${esc(p.titulo)}</div>
    <div class="sub">${esc(p.cliente)} · ${fecha(p.fecha)}</div>
    ${p.descripcion ? `<p class="sub">${esc(p.descripcion)}</p>` : ""}
    ${tarjetas.length ? `<ul>${tarjetas.map((t) => `<li>${ic("check")} ${esc(t.dispositivo)} · ${plural(t.archivos, "archivo", "archivos")}</li>`).join("")}</ul>` : ""}
    ${editable && S.escaneo?.fecha_sugerida && Math.abs(diasEntre(S.escaneo.fecha_sugerida, p.fecha)) > 1
      ? `<div class="pista">${ic("info")} Este material es del <b>${fecha(S.escaneo.fecha_sugerida)}</b> y la producción del ${fecha(p.fecha)}. Se suma igual a esta carpeta (producción de varios días).</div>` : ""}
    ${editable ? `<div class="destino-acciones">
      <p>¿No es de esta producción?</p>
      <button type="button" class="btn btn-chico" id="btn-cambiar-prod">${ic("calendario")} Elegir otra producción</button>
      <button type="button" class="btn btn-chico" id="btn-otra-prod">${ic("mas")} Es una producción nueva</button>
    </div>` : ""}
  </div>`;
}

function sugerenciasHTML() {
  const sug = (S.escaneo.sugerencias || []).filter((p) => p.ruta !== S.prodAbierta?.ruta || !S.usarAbierta);
  return `<div class="otras-producciones">
    <p>¿Es parte de una producción que ya existe?</p>
    ${sug.slice(0, 3).map((p, i) => `<button type="button" class="otra-prod" data-i="${i}"><b>${esc(p.titulo)}</b><small>${esc(p.cliente)} · ${fecha(p.fecha)}</small></button>`).join("")}
    <button type="button" class="btn btn-chico btn-buscar-prod" id="btn-buscar-prod">${ic("calendario")} ${sug.length ? "Elegir otra en el calendario…" : "Elegir una producción en el calendario…"}</button>
  </div>`;
}

// ---------------------------------------------------------------- calendario de producciones
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const DIAS_SEMANA = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"];
const DIAS_LARGOS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const isoLocal = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fechaLarga = (iso) => {
  const d = new Date(`${iso}T12:00`);
  return `${DIAS_LARGOS[d.getDay()]} ${d.getDate()} de ${MESES[d.getMonth()]}`;
};

/** Días que muestra la grilla de un mes: siempre 6 semanas desde el lunes, así el calendario
 *  tiene el mismo alto todos los meses y las flechas no se mueven al navegar. */
function diasDeLaGrilla(anio, mes) {
  const primero = new Date(anio, mes - 1, 1);
  const d = new Date(primero);
  d.setDate(1 - ((primero.getDay() + 6) % 7));
  const dias = [];
  for (let i = 0; i < 42; i++, d.setDate(d.getDate() + 1)) dias.push(isoLocal(d));
  return dias;
}

function elegirProduccionEnCalendario() {
  const material = S.escaneo?.fecha_sugerida || null;
  const base = material || hoy();
  const st = { anio: +base.slice(0, 4), mes: +base.slice(5, 7), dia: null, prods: [] };

  modal({
    titulo: "¿De qué producción es este material?",
    cuerpo: `<p>Tocá el día de la producción. <span class="cal-ley"><span class="cal-muestra naranja"></span> tiene producciones</span>
      ${material ? `<span class="cal-ley"><span class="cal-muestra azul"></span> día de este material</span>` : ""}</p>
      <div id="cal"></div><div id="cal-dia" class="cal-panel-dia"></div>`,
    acciones: [{ texto: "Cancelar", clase: "btn-secundario" }],
    ancha: true,
  });

  const elegir = (p) => { S.destino = p; cerrarModal(); renderForm(); };

  async function cargar() {
    const dias = diasDeLaGrilla(st.anio, st.mes);
    $("#cal").innerHTML = `<div class="cal-cargando">Cargando ${MESES[st.mes - 1]}…</div>`;
    st.prods = await api.producciones_entre(dias[0], dias[dias.length - 1]);
    const delMes = (iso) => +iso.slice(5, 7) === st.mes;
    const conProd = new Set(st.prods.map((p) => p.fecha));
    if (!st.dia || !conProd.has(st.dia)) {
      // Elegir solo: el día del material si tiene producciones; si no, el último del mes con producciones.
      st.dia = material && conProd.has(material) ? material
        : [...conProd].filter(delMes).sort().pop() || null;
    }
    pintar();
  }

  function pintar() {
    const dias = diasDeLaGrilla(st.anio, st.mes);
    const porDia = {};
    st.prods.forEach((p) => (porDia[p.fecha] ||= []).push(p));
    const enMesMaterial = material && +material.slice(0, 4) === st.anio && +material.slice(5, 7) === st.mes;
    const hayEnMes = dias.some((d) => +d.slice(5, 7) === st.mes && porDia[d]);
    $("#cal").innerHTML = `
      <div class="cal-cab">
        <button type="button" class="btn-icono" id="cal-ant" title="Mes anterior">${ic("izq")}</button>
        <div class="cal-mes">${MESES[st.mes - 1][0].toUpperCase()}${MESES[st.mes - 1].slice(1)} ${st.anio}
          ${material && !enMesMaterial ? `<button type="button" class="btn btn-chico" id="cal-volver">Ir al mes del material</button>` : ""}</div>
        <button type="button" class="btn-icono" id="cal-sig" title="Mes siguiente">${ic("der")}</button>
      </div>
      <div class="cal-grilla">
        ${DIAS_SEMANA.map((d) => `<div class="cal-sem">${d}</div>`).join("")}
        ${dias.map((d) => {
          const ps = porDia[d] || [];
          const clases = ["cal-dia",
            +d.slice(5, 7) !== st.mes && "fuera", ps.length && "con-prod", d === st.dia && "sel",
            d === material && "material", d === hoy() && "hoy"].filter(Boolean).join(" ");
          return `<button type="button" class="${clases}" data-dia="${d}"${ps.length ? "" : " disabled"}
              title="${ps.map((p) => esc(`${p.cliente} · ${p.titulo}`)).join("\n")}">
            <span class="num">${+d.slice(8)}</span>
            ${ps.slice(0, 2).map((p) => `<span class="etq">${esc(p.cliente)}</span>`).join("")}
            ${ps.length > 2 ? `<span class="etq mas">+${ps.length - 2} más</span>` : ""}
          </button>`;
        }).join("")}
      </div>
      ${hayEnMes ? "" : `<p class="sub cal-vacio">No hay producciones en ${MESES[st.mes - 1]}. Usá las flechas para ir a otro mes.</p>`}`;

    const del = st.dia ? porDia[st.dia] || [] : [];
    $("#cal-dia").innerHTML = del.length
      ? `<h4>${fechaLarga(st.dia)}</h4>${del.map((p, i) => {
          const n = p.tarjetas.filter((t) => t.completa).length;
          return `<button type="button" class="otra-prod grande" data-i="${i}"><b>${esc(p.titulo)}</b>
            <small>${esc(p.cliente)}${n ? ` · ${plural(n, "tarjeta copiada", "tarjetas copiadas")}` : ""}</small></button>`;
        }).join("")}`
      : "";

    $("#cal-ant").onclick = () => mover(-1);
    $("#cal-sig").onclick = () => mover(1);
    $("#cal-volver")?.addEventListener("click", () => { st.anio = +material.slice(0, 4); st.mes = +material.slice(5, 7); st.dia = null; cargar(); });
    $$("#cal .cal-dia.con-prod").forEach((b) => (b.onclick = () => { st.dia = b.dataset.dia; pintar(); }));
    $$("#cal-dia .otra-prod").forEach((b) => (b.onclick = () => elegir(del[+b.dataset.i])));
  }

  function mover(paso) {
    st.mes += paso;
    if (st.mes < 1) { st.mes = 12; st.anio--; }
    if (st.mes > 12) { st.mes = 1; st.anio++; }
    st.dia = null;
    cargar();
  }

  cargar();
}

function camposHTML(deshabilitado) {
  const d = deshabilitado ? " disabled" : "";
  const clientes = (S.estado?.clientes || []).map((c) => `<option value="${esc(c)}">`).join("");
  return `
    <div class="campo">
      <label for="f-cliente">Cliente</label>
      <input class="entrada" id="f-cliente" list="dl-clientes" autocomplete="off" placeholder="Escribí para buscar…" value="${esc(S.form.cliente)}"${d}>
      <datalist id="dl-clientes">${clientes}</datalist>
      <div id="pista-cliente"></div>
    </div>
    <div class="campo">
      <label for="f-fecha">Fecha de grabación</label>
      <input class="entrada" id="f-fecha" type="date" value="${esc(S.form.fecha)}"${d}>
      <div id="pista-fecha"></div>
    </div>
    <div class="campo">
      <label for="f-titulo">Título <span class="opcional">(opcional)</span></label>
      <input class="entrada" id="f-titulo" placeholder="Ej: Toxic Shine. Vacío = nombre del cliente" value="${esc(S.form.titulo)}"${d}>
    </div>
    <div class="campo">
      <label for="f-descripcion">Descripción <span class="opcional">(opcional)</span></label>
      <textarea class="entrada" id="f-descripcion" rows="3" placeholder="¿Qué se grabó? ¿Dónde?"${d}>${esc(S.form.descripcion)}</textarea>
    </div>
    ${deshabilitado ? "" : campoDispositivoHTML()}`;
}

function campoDispositivoHTML() {
  const opciones = (S.estado?.carpetas_dispositivo || []).map((c) => `<option value="${esc(c)}">`).join("");
  const rec = S.escaneo?.dispositivo.reconocido;
  return `<div class="campo">
    <label for="f-carpeta">Dispositivo</label>
    <input class="entrada" id="f-carpeta" list="dl-carpetas" autocomplete="off" value="${esc(S.form.carpeta)}">
    <datalist id="dl-carpetas">${opciones}</datalist>
    ${rec ? "" : `<div class="pista">No reconocí la cámara. Escribí qué dispositivo es (Sony, Drone, Celular…).</div>`}
  </div>`;
}

const previaHTML = () => `<div class="ruta-previa" id="ruta-previa"></div>`;
const botonCopiarHTML = () => `<button type="button" class="btn btn-primario btn-gigante" id="btn-copiar">Copiar</button>`;

function enlazarForm() {
  const bind = (id, campo, extra) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("input", () => { S.form[campo] = el.value; extra && extra(); actualizarPrevia(); actualizarBotonCopiar(); });
  };
  bind("#f-cliente", "cliente", () => { S.cliente = { res: null, aliasDe: null, nuevoConfirmado: false }; pintarPistaCliente(); resolverCliente(); });
  bind("#f-fecha", "fecha");
  $("#f-fecha")?.addEventListener("change", pintarPistaFecha);   // no re-pintar mientras tipea
  bind("#f-titulo", "titulo");
  bind("#f-descripcion", "descripcion");
  bind("#f-carpeta", "carpeta");
  $("#btn-otra-prod")?.addEventListener("click", () => { S.destino = null; S.usarAbierta = false; renderForm(); $("#f-cliente")?.focus(); });
  $$(".otra-prod").forEach((b) => b.addEventListener("click", () => {
    const sug = (S.escaneo.sugerencias || []).filter((p) => p.ruta !== S.prodAbierta?.ruta || !S.usarAbierta);
    S.destino = sug[+b.dataset.i];
    renderForm();
  }));
  $("#btn-buscar-prod")?.addEventListener("click", elegirProduccionEnCalendario);
  $("#btn-cambiar-prod")?.addEventListener("click", elegirProduccionEnCalendario);
  $("#btn-copiar")?.addEventListener("click", iniciarCopia);
  if (S.form.cliente && !S.cliente.res) resolverCliente();
}

const resolverCliente = debounce(async () => {
  const texto = S.form.cliente;
  const res = await api.resolver_cliente(texto);
  if (texto !== S.form.cliente) return;     // ya cambió
  S.cliente.res = res;
  pintarPistaCliente();
  actualizarPrevia();
  actualizarBotonCopiar();
}, 250);

function pintarPistaCliente() {
  const el = $("#pista-cliente");
  if (!el) return;
  const { res, aliasDe, nuevoConfirmado } = S.cliente;
  const texto = S.form.cliente.trim();
  if (!texto) { el.innerHTML = ""; return; }
  if (!res) { el.innerHTML = `<div class="pista">Buscando…</div>`; return; }
  if (res.exacto) {
    el.innerHTML = `<div class="pista ok">${ic("check")} Cliente existente: <b>${esc(res.exacto)}</b>${aliasDe ? "" : ""}</div>`;
    return;
  }
  if (res.sugerencias.length && !nuevoConfirmado) {
    el.innerHTML = `<div class="pista alerta">¿Quisiste decir <b>${esc(res.sugerencias[0].cliente)}</b>?
      <div class="acciones">
        ${res.sugerencias.map((s, i) => `<button type="button" class="btn btn-chico btn-primario" data-sug="${i}">Sí, es ${esc(s.cliente)}</button>`).join("")}
        <button type="button" class="btn btn-chico" data-sug="nuevo">No, es un cliente nuevo</button>
      </div></div>`;
    el.querySelectorAll("[data-sug]").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.sug === "nuevo") {
        S.cliente.nuevoConfirmado = true;
      } else {
        const elegido = res.sugerencias[+b.dataset.sug].cliente;
        S.cliente = { res: { exacto: elegido, sugerencias: [], nuevo: false }, aliasDe: texto, nuevoConfirmado: false };
        S.form.cliente = elegido;
        $("#f-cliente").value = elegido;
      }
      pintarPistaCliente();
      actualizarPrevia();
      actualizarBotonCopiar();
    }));
    return;
  }
  el.innerHTML = `<div class="pista">${ic("mas")} Cliente nuevo: se va a crear la carpeta <b>${esc(texto)}</b>.</div>`;
}

function pintarPistaFecha() {
  const el = $("#pista-fecha");
  if (!el || !S.escaneo) return;
  const sug = S.escaneo.fecha_sugerida;
  const dias = Object.keys(S.escaneo.fechas || {});
  const dudosas = S.escaneo.fechas_dudosas || [];
  let html = "";
  if (!sug && dudosas.length) {
    // Material viejo de verdad (no de fábrica ni del futuro): ofrecer usar esa fecha igual.
    const antigua = dudosas.filter((d) => d.motivo === "antigua").sort((a, b) => b.cantidad - a.cantidad)[0];
    html = S.form.fecha ? "" : `<div class="pista alerta">${ic("alerta")} No sé cuándo se grabó: la cámara tiene la fecha mal. <b>Escribí la fecha real.</b>
      ${antigua ? `<div class="acciones"><button type="button" class="btn btn-chico" id="btn-usar-fecha" data-fecha="${antigua.fecha}">Es material viejo: usar ${fecha(antigua.fecha)}</button></div>` : ""}</div>`;
  } else if (sug && S.form.fecha && Math.abs(diasEntre(S.form.fecha, sug)) > 1) {
    html = `<div class="pista alerta">${ic("alerta")} El material de esta tarjeta se grabó el <b>${fecha(sug)}</b>.
      <div class="acciones"><button type="button" class="btn btn-chico btn-primario" id="btn-usar-fecha">Usar ${fecha(sug)}</button></div></div>`;
  } else if (dias.length > 1) {
    html = `<div class="pista">Hay material de ${dias.length} días distintos (${dias.slice(0, 3).map(fecha).join(", ")}${dias.length > 3 ? "…" : ""}).</div>`;
  }
  el.innerHTML = html;
  $("#btn-usar-fecha")?.addEventListener("click", (ev) => {
    const elegida = ev.currentTarget.dataset.fecha || sug;
    S.form.fecha = elegida;
    $("#f-fecha").value = elegida;
    pintarPistaFecha();
    actualizarPrevia();
    actualizarBotonCopiar();
  });
}

const actualizarPrevia = debounce(async () => {
  const el = $("#ruta-previa");
  if (!el || !S.escaneo) return;
  const c = S.cliente.res;
  if (!S.destino && c && !c.exacto && c.sugerencias.length && !S.cliente.nuevoConfirmado) {
    el.innerHTML = `<span class="etiqueta">Se va a guardar en:</span><span class="sub">Primero confirmá el cliente.</span>`;
    return;
  }
  const res = await api.vista_previa({
    produccion: S.destino?.ruta || null, cliente: S.form.cliente, fecha: S.form.fecha,
    titulo: S.form.titulo, carpeta_dispositivo: S.form.carpeta,
  });
  if (!$("#ruta-previa")) return;
  if (res.error) { el.innerHTML = `<span class="etiqueta">Se va a guardar en:</span><span class="sub">${esc(res.error)}</span>`; return; }
  el.innerHTML = `<span class="etiqueta">Se va a guardar en:</span>` +
    res.partes.map((p) => `<span class="seg">${esc(p)}</span>`).join(`<span class="sep">›</span>`) +
    (res.existe && !S.destino ? `<div class="sub">Esa producción ya existe: el material se suma a lo que ya tiene.</div>` : "");
}, 200);

function faltante() {
  if (!S.escaneo) return "Elegí una tarjeta";
  if (!S.seleccion.size) return "Elegí al menos un archivo";
  if (!S.form.carpeta.trim()) return "Falta el dispositivo";
  if (S.destino) return null;
  if (!S.form.cliente.trim()) return "Falta el cliente";
  if (!S.cliente.res) return "Revisando el cliente…";
  if (!S.cliente.res.exacto && S.cliente.res.sugerencias.length && !S.cliente.nuevoConfirmado) return "Confirmá el cliente";
  if (!S.form.fecha) return "Falta la fecha";
  return null;
}
function actualizarBotonCopiar() {
  const b = $("#btn-copiar");
  if (!b) return;
  const f = faltante();
  b.disabled = !!f;
  b.innerHTML = f ? esc(f) : `${ic("check")} Copiar ${plural(S.seleccion.size, "archivo", "archivos")} (${bytes(bytesSeleccion())})`;
}

// ---------------------------------------------------------------- 3. copia
async function iniciarCopia() {
  if (faltante()) return;
  const datos = {
    seleccion: [...S.seleccion],
    carpeta_dispositivo: S.form.carpeta.trim(),
    produccion: S.destino?.ruta || null,
    cliente: S.form.cliente.trim(),
    fecha: S.form.fecha,
    titulo: S.form.titulo.trim(),
    descripcion: S.form.descripcion.trim(),
    alias_de: S.cliente.aliasDe,
  };
  await lanzarCopia(datos);
}

async function lanzarCopia(datos) {
  const b = $("#btn-copiar");
  if (b) b.disabled = true;
  const res = await api.iniciar_copia(datos);
  if (res.error) { toast(res.error, true); actualizarBotonCopiar(); return; }
  S.copiando = true;
  S.prodAbierta = res.produccion;
  S.usarAbierta = true;
  S.ultimosDatos = { ...datos, produccion: res.produccion.ruta };
  $("#copia-titulo").textContent = "Copiando…";
  $("#copia-destino").innerHTML = `${esc(S.escaneo.volumen.nombre)} → <b>${esc(res.produccion.titulo)}</b> (${esc(res.produccion.cliente)})`;
  $("#copia-barra").style.width = "0%";
  $("#copia-porcentaje").textContent = "0%";
  $("#copia-archivo").textContent = "Preparando…";
  $("#copia-restante").textContent = "";
  $("#btn-cancelar").disabled = false;
  pantalla("copia");
}

const FASE = { copiando: "Copiando", verificando: "Verificando", comparando: "Comparando con lo ya copiado" };
on("progreso", (p) => {
  $("#copia-barra").style.width = `${p.porcentaje}%`;
  $("#copia-porcentaje").textContent = `${Math.floor(p.porcentaje)}%`;
  $("#copia-archivo").textContent = `${FASE[p.fase] || "Copiando"} ${p.indice} de ${p.total_medios} · ${p.archivo}`;
  $("#copia-restante").textContent = p.restante_s != null && p.porcentaje < 100 ? `Faltan ≈ ${duracion(p.restante_s)}` : "";
});

$("#btn-cancelar").addEventListener("click", () => modal({
  titulo: "¿Cancelar la copia?",
  cuerpo: "Lo que ya se copió queda guardado y verificado. Después podés retomar: lo ya copiado no se repite.",
  acciones: [
    { texto: "Seguir copiando", clase: "btn-primario" },
    { texto: "Sí, cancelar", clase: "btn-peligro", fn: () => { $("#btn-cancelar").disabled = true; $("#copia-titulo").textContent = "Cancelando…"; api.cancelar_copia(); } },
  ],
}));

on("copia_fin", (r) => {
  S.copiando = false;
  S.prodAbierta = r.produccion;
  if (r.completa && r.volumen) S.copiadas.add(r.volumen.serie);
  if (modalAbierto) cerrarModal();
  pantalla("listo");
  renderListo(r);
});

// ---------------------------------------------------------------- 4. listo
function renderListo(r) {
  const p = r.produccion;
  const res = r.resumen || {};
  let icono, titulo, mensaje, acciones;
  if (r.completa) {
    icono = `<div class="listo-icono">${ic("check")}</div>`;
    titulo = "¡Tarjeta copiada!";
    mensaje = `<p class="grande">Todo quedó copiado y verificado. <b>Ya podés sacar la tarjeta.</b></p>`;
    acciones = `
      <button type="button" class="btn btn-primario btn-gigante" id="btn-otra">${ic("tarjeta")} Copiar otra tarjeta de “${esc(p.titulo)}”</button>
      <div class="fila">
        <button type="button" class="btn" id="btn-expulsar">${ic("expulsar")} Expulsar tarjeta</button>
        <button type="button" class="btn" id="btn-abrir">${ic("carpeta")} Abrir carpeta</button>
      </div>
      <button type="button" class="btn btn-secundario" id="btn-terminar">Terminé con esta producción</button>`;
  } else if (r.cancelada) {
    icono = `<div class="listo-icono cancelado">${ic("pausa")}</div>`;
    titulo = "Copia cancelada";
    mensaje = `<p class="grande">Lo que llegó a copiarse quedó guardado y verificado.<br><b>No borres la tarjeta</b>: todavía falta material.</p>`;
    acciones = `
      <button type="button" class="btn btn-primario btn-gigante" id="btn-reintentar">Retomar la copia</button>
      <div class="fila">
        <button type="button" class="btn" id="btn-abrir">${ic("carpeta")} Abrir carpeta</button>
        <button type="button" class="btn" id="btn-a-tarjetas">Volver a las tarjetas</button>
      </div>`;
  } else {
    icono = `<div class="listo-icono error">${ic("alerta")}</div>`;
    titulo = "Hubo problemas con la copia";
    const errores = r.errores || [];
    mensaje = `<div class="aviso aviso-error">${ic("alerta")}<div><b>No formatees ni borres esta tarjeta.</b>
      ${res.errores ? `${plural(res.errores, "archivo no se pudo copiar", "archivos no se pudieron copiar")}.` : ""}
      ${r.error ? `<br>${esc(r.error)}` : ""}
      ${errores.length ? `<ul class="lista-errores">${errores.map((e) => `<li>${esc(e.archivo)}: ${esc(e.error)}</li>`).join("")}</ul>` : ""}
      </div></div>`;
    acciones = `
      <button type="button" class="btn btn-primario btn-gigante" id="btn-reintentar">Reintentar</button>
      <div class="fila">
        <button type="button" class="btn" id="btn-abrir">${ic("carpeta")} Abrir carpeta</button>
        <button type="button" class="btn" id="btn-a-tarjetas">Volver a las tarjetas</button>
      </div>`;
  }
  const tarjetas = p.tarjetas.filter((t) => t.completa);
  $("#listo-caja").innerHTML = `
    ${icono}<h2>${titulo}</h2>${mensaje}
    ${res.copiados != null ? `<div class="resumen">
      <div><b>${(res.copiados || 0).toLocaleString("es-AR")}</b>copiados</div>
      ${res.omitidos ? `<div><b>${res.omitidos.toLocaleString("es-AR")}</b>ya estaban</div>` : ""}
      <div><b>${bytes(res.bytes)}</b>en total</div>
      <div><b>${duracion(r.duracion_s)}</b>tardó</div>
    </div>` : ""}
    ${tarjetas.length ? `<div class="tarjetas-prod"><h4>En “${esc(p.titulo)}” ya hay:</h4><ul>${tarjetas.map((t) =>
      `<li>${esc(t.dispositivo)}${t.volumen ? ` · ${esc(t.volumen)}` : ""} · ${plural(t.archivos, "archivo", "archivos")}</li>`).join("")}</ul></div>` : ""}
    <div class="listo-acciones">${acciones}</div>`;

  $("#btn-otra")?.addEventListener("click", siguienteTarjeta);
  $("#btn-expulsar")?.addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    const x = await api.expulsar(r.volumen.raiz);
    if (x.ok) toast(`${ic("check")} Listo, ya podés sacar la tarjeta.`);
    else { toast(x.error || "No se pudo expulsar.", true); e.currentTarget.disabled = false; }
  });
  $("#btn-abrir")?.addEventListener("click", () => api.abrir_carpeta(p.ruta));
  $("#btn-terminar")?.addEventListener("click", confirmarTerminar);
  $("#btn-reintentar")?.addEventListener("click", reintentar);
  $("#btn-a-tarjetas")?.addEventListener("click", volverATarjetas);
}

function siguienteTarjeta() {
  S.esperandoSiguiente = true;
  S.usarAbierta = true;
  S.escaneo = null;
  pantalla("tarjetas");
  // Si ya hay otra tarjeta conectada sin copiar (conectaron varias juntas), abrirla directo.
  const pendiente = S.volumenes.find((v) => !S.copiadas.has(v.serie) && v.raiz !== S.ultimoVolumen?.raiz);
  if (pendiente) abrirTarjeta(pendiente);
}

async function reintentar() {
  const v = S.volumenes.find((x) => x.raiz === S.ultimoVolumen?.raiz);
  if (!v) { toast("Conectá de nuevo la tarjeta para reintentar.", true); volverATarjetas(); return; }
  await lanzarCopia(S.ultimosDatos);
}

function confirmarTerminar() {
  const p = S.prodAbierta;
  if (!p) return;
  const n = p.tarjetas.filter((t) => t.completa).length;
  modal({
    titulo: `¿Terminaste con “${esc(p.titulo)}”?`,
    cuerpo: `Quedaron ${plural(n, "tarjeta copiada", "tarjetas copiadas")}. La próxima tarjeta que conectes va a ser de una producción nueva.`,
    acciones: [
      { texto: "Todavía no", clase: "btn-secundario" },
      { texto: `${ic("check")} Sí, terminé`, clase: "btn-primario", fn: terminar },
    ],
  });
}
async function terminar() {
  S.estado = await api.terminar_produccion();
  S.prodAbierta = null;
  S.escaneo = null;
  S.destino = null;
  S.esperandoSiguiente = false;
  S.usarAbierta = true;
  pantalla("tarjetas");
  toast(`${ic("check")} Producción terminada.`);
}
$("#btn-terminar-banda").addEventListener("click", () => {
  if (S.copiando) return;
  confirmarTerminar();
});

// ---------------------------------------------------------------- primer uso
async function abrirBienvenida() {
  S.bien = { raiz: null, analisis: null, discos: [], ignorados: new Set(), stignore: true };
  mostrarVista("bienvenida");
  S.bien.discos = await api.discos(null);
  S.bien.discos.forEach((d) => d.tipo === "fijo" && S.bien.ignorados.add(d.serie));
  renderBienvenida();
}

function renderBienvenida() {
  const b = S.bien;
  const a = b.analisis;
  $("#vista-bienvenida").innerHTML = `<div class="contenedor">
    <h1>¡Bienvenido a copyFlow!</h1>
    <p class="intro">Se configura una sola vez. Después, solo hay que conectar tarjetas.</p>

    <section class="seccion">
      <h2>1 · Carpeta de producciones</h2>
      <p class="desc">Elegí la carpeta donde viven todas las producciones (la que comparte Syncthing). Ahí se crean las carpetas de cada cliente.</p>
      <div class="fila-ruta">
        <input class="entrada" readonly value="${esc(b.raiz || "")}" placeholder="Todavía no elegiste ninguna carpeta">
        <button type="button" class="btn btn-primario" id="b-elegir">${ic("carpeta")} Elegir carpeta…</button>
      </div>
      ${a ? `
        ${a.clientes.length
          ? `<p class="desc" style="margin-top:14px">Encontré ${plural(a.clientes.length, "cliente", "clientes")}:</p><div class="clientes-detectados">${a.clientes.map((c) => `<span>${esc(c)}</span>`).join("")}</div>`
          : `<p class="desc" style="margin-top:14px">La carpeta está vacía: los clientes se crean a medida que copies.</p>`}
        ${a.syncthing ? `
          <div class="aviso aviso-ok" style="margin-top:16px">${ic("check")}<div>Detecté que esta carpeta está sincronizada con <b>Syncthing</b>.</div></div>
          <label class="opcion"><input type="checkbox" id="b-stignore"${b.stignore ? " checked" : ""}${a.stignore_ok ? " disabled" : ""}>
            <span>Que Syncthing no sincronice archivos a medio copiar <small>${a.stignore_ok ? "Ya está configurado." : "Recomendado. Agrega <code>/.copyflow-tmp</code> al archivo .stignore."}</small></span></label>` : ""}
      ` : ""}
    </section>

    <section class="seccion">
      <h2>2 · Discos de esta computadora</h2>
      <p class="desc">Marcá los discos que son <b>de la PC</b> (no tarjetas), así no aparecen al copiar. Si ahora tenés una tarjeta conectada, dejala sin marcar.</p>
      ${discosHTML(b.discos, b.ignorados)}
    </section>
  </div>
  <div class="barra-guardar">
    <button type="button" class="btn btn-primario" id="b-listo"${b.raiz ? "" : " disabled"}>Empezar a usar copyFlow</button>
  </div>`;

  $("#b-elegir").onclick = async () => {
    const ruta = await api.elegir_carpeta();
    if (!ruta) return;
    const an = await api.analizar_raiz(ruta);
    if (an.error) { toast(an.error, true); return; }
    b.raiz = an.ruta;
    b.analisis = an;
    b.discos = await api.discos(an.ruta);
    // Olvidar marcas de discos que ya no se muestran (ej. el disco de la raíz).
    const visibles = new Set(b.discos.map((d) => d.serie));
    [...b.ignorados].forEach((s) => visibles.has(s) || b.ignorados.delete(s));
    renderBienvenida();
  };
  $("#b-stignore")?.addEventListener("change", (e) => (b.stignore = e.target.checked));
  enlazarDiscos($("#vista-bienvenida"), b.ignorados);
  $("#b-listo").onclick = async () => {
    const est = await api.completar_bienvenida({ raiz: b.raiz, ignorados: [...b.ignorados], stignore: !!(a?.syncthing && b.stignore) });
    if (est.error) { toast(est.error, true); return; }
    S.estado = est;
    entrarPrincipal();
    toast(`${ic("check")} ¡Listo! Ya podés conectar una tarjeta.`);
  };
}

function discosHTML(discos, ignorados) {
  if (!discos.length) return `<p class="sub">No hay otros discos conectados.</p>`;
  return `<div class="lista-discos">${discos.map((d) => `
    <label class="disco${ignorados.has(d.serie) ? " marcado" : ""}">
      <input type="checkbox" data-serie="${esc(d.serie)}"${ignorados.has(d.serie) ? " checked" : ""}>
      <img src="img/external-hard-drive.png" alt="">
      <span><b>${esc(d.nombre)}</b><small>${d.conectado === false ? "Desconectado" : `${bytes(d.total)} · ${{ extraible: "extraíble", simulada: "tarjeta simulada" }[d.tipo] || "interno o USB"}`}</small></span>
    </label>`).join("")}</div>`;
}
function enlazarDiscos(cont, ignorados) {
  cont.querySelectorAll(".disco input").forEach((i) => i.addEventListener("change", () => {
    i.checked ? ignorados.add(i.dataset.serie) : ignorados.delete(i.dataset.serie);
    i.closest(".disco").classList.toggle("marcado", i.checked);
  }));
}

// ---------------------------------------------------------------- configuración
const GRUPOS = [
  ["video", "Videos", ""],
  ["imagen", "Fotos", ""],
  ["audio", "Audio", ""],
  ["acompanante", "Acompañantes", "Se copian solo junto a su video (XML de Sony, SRT del dron, LRF de GoPro)."],
];

async function abrirConfig() {
  if (S.copiando) { toast("Esperá a que termine la copia.", true); return; }
  S.vistaPrevia = S.vista;
  const c = await api.obtener_config();
  S.conf = { ...c, ignorados: new Set(c.volumenes_ignorados) };
  mostrarVista("config");
  renderConfig();
}

function renderConfig() {
  const c = S.conf;
  const st = c.syncthing;
  $("#vista-config").innerHTML = `<div class="contenedor">
    <h1>Configuración</h1>
    <p class="intro">Los cambios se aplican a esta computadora.</p>

    <section class="seccion">
      <h2>Carpeta raíz</h2>
      <p class="desc">Donde viven todas las producciones.</p>
      <div class="fila-ruta">
        <input class="entrada" readonly id="c-raiz" value="${esc(c.raiz || "")}">
        <button type="button" class="btn" id="c-cambiar">${ic("carpeta")} Cambiar…</button>
      </div>
      ${st && st.syncthing ? (st.stignore_ok
        ? `<div class="aviso aviso-ok" style="margin-top:14px">${ic("check")}<div>Syncthing no va a sincronizar archivos a medio copiar.</div></div>`
        : `<div class="aviso aviso-alerta" style="margin-top:14px">${ic("alerta")}<div>Syncthing podría sincronizar archivos a medio copiar.<div class="acciones"><button type="button" class="btn btn-chico btn-primario" id="c-stignore">Corregirlo</button></div></div></div>`) : ""}
    </section>

    <section class="seccion">
      <h2>Tipos de archivo</h2>
      <p class="desc">Qué extensiones cuentan como material. Escribí una y apretá Enter para agregarla.</p>
      ${GRUPOS.map(([k, t, d]) => `<div class="grupo-ext">
        <h3>${t}</h3>${d ? `<p class="desc" style="margin:-4px 0 6px;font-size:13px">${d}</p>` : ""}
        <div class="chips" data-grupo="${k}">
          ${(c.grupos[k] || []).map((e) => `<span class="chip">${esc(e)}<button type="button" data-quitar="${esc(e)}" aria-label="Quitar ${esc(e)}">×</button></span>`).join("")}
          <input class="chip-entrada" placeholder="+ .ext" aria-label="Agregar extensión a ${t}">
        </div></div>`).join("")}
      <button type="button" class="btn btn-chico" id="c-restaurar">Restaurar valores originales</button>
    </section>

    <section class="seccion">
      <h2>Dispositivos</h2>
      <p class="desc">Cómo reconocer cada cámara por las carpetas de su tarjeta, y en qué subcarpeta de la producción va su material. Podés usar * como comodín (ej. <code>DCIM/*/DJI_*</code>).</p>
      <table class="perfiles">
        <thead><tr><th>Nombre</th><th>Subcarpeta</th><th>Carpetas que lo identifican (separadas por coma)</th><th></th></tr></thead>
        <tbody>${c.perfiles.map((p, i) => `<tr data-i="${i}">
          <td><input class="entrada" data-k="nombre" value="${esc(p.nombre)}"></td>
          <td><input class="entrada" data-k="carpeta" value="${esc(p.carpeta)}"></td>
          <td><input class="entrada" data-k="firmas" value="${esc(p.firmas.join(", "))}"></td>
          <td><button type="button" class="btn-icono" data-borrar="${i}" title="Quitar">${ic("cruz")}</button></td></tr>`).join("")}</tbody>
      </table>
      <button type="button" class="btn btn-chico" id="c-agregar-perfil" style="margin-top:10px">${ic("mas")} Agregar dispositivo</button>
    </section>

    <section class="seccion">
      <h2>Discos ignorados</h2>
      <p class="desc">Los discos marcados no aparecen como tarjetas.</p>
      ${discosHTML(c.discos, c.ignorados)}
    </section>

    <section class="seccion">
      <h2>Opciones de copia</h2>
      <label class="opcion"><input type="radio" name="modo" value="aplanar"${c.modo_estructura === "aplanar" ? " checked" : ""}>
        <span>Juntar todo en la carpeta del dispositivo <small>Recomendado. Ej: Producción\\Sony\\C0001.MP4</small></span></label>
      <label class="opcion"><input type="radio" name="modo" value="preservar"${c.modo_estructura === "preservar" ? " checked" : ""}>
        <span>Mantener las carpetas de la tarjeta <small>Ej: Producción\\Sony\\PRIVATE\\M4ROOT\\CLIP\\C0001.MP4</small></span></label>
      <h3 style="font-size:15px;margin:16px 0 6px">Fechas dudosas</h3>
      <p class="desc">Avisar que la cámara puede tener la fecha mal si el material dice tener más de
        <input type="number" min="7" max="3650" id="c-margen" class="entrada entrada-numero" value="${esc(c.margen_fecha_dias)}"> días
        (también si dice ser de antes del 2000 o del futuro).</p>
      <h3 style="font-size:15px;margin:16px 0 6px">Subcarpetas para cada producción nueva</h3>
      <div class="chips" data-subcarpetas>
        ${c.subcarpetas_nueva_produccion.map((s) => `<span class="chip">${esc(s)}<button type="button" data-quitar="${esc(s)}" aria-label="Quitar ${esc(s)}">×</button></span>`).join("")}
        <input class="chip-entrada" placeholder="+ carpeta" aria-label="Agregar subcarpeta">
      </div>
    </section>

    <section class="seccion">
      <h2>Miniaturas</h2>
      ${c.ffmpeg_encontrado
        ? `<p class="desc">Usando ffmpeg en <code>${esc(c.ffmpeg_encontrado)}</code>.</p>`
        : `<div class="aviso aviso-alerta">${ic("alerta")}<div>No encontré ffmpeg: las miniaturas no se van a ver. Instalalo o indicá dónde está.</div></div>`}
      <input class="entrada" id="c-ffmpeg" placeholder="Ruta a ffmpeg.exe (opcional)" value="${esc(c.ffmpeg || "")}">
    </section>
  </div>
  <div class="barra-guardar">
    <button type="button" class="btn btn-secundario" id="c-cancelar">Cancelar</button>
    <button type="button" class="btn btn-primario" id="c-guardar">Guardar cambios</button>
  </div>`;
  enlazarConfig();
}

function leerPerfiles() {
  $$("#vista-config tbody tr").forEach((tr) => {
    const p = S.conf.perfiles[+tr.dataset.i];
    p.nombre = $('[data-k="nombre"]', tr).value;
    p.carpeta = $('[data-k="carpeta"]', tr).value;
    p.firmas = $('[data-k="firmas"]', tr).value.split(",").map((s) => s.trim()).filter(Boolean);
  });
  S.conf.ffmpeg = $("#c-ffmpeg").value;
  S.conf.margen_fecha_dias = +$("#c-margen").value || 365;
}

function enlazarConfig() {
  const c = S.conf;
  const v = $("#vista-config");
  $("#c-cambiar").onclick = async () => {
    const r = await api.elegir_carpeta();
    if (!r) return;
    leerPerfiles();
    c.raiz = r;
    c.syncthing = await api.analizar_raiz(r);
    renderConfig();
  };
  $("#c-stignore")?.addEventListener("click", async () => { leerPerfiles(); c.syncthing = await api.agregar_stignore(); renderConfig(); });
  $$(".chips", v).forEach((box) => {
    const lista = box.dataset.grupo ? c.grupos[box.dataset.grupo] : c.subcarpetas_nueva_produccion;
    box.addEventListener("click", (e) => {
      const q = e.target.closest("[data-quitar]");
      if (!q) return;
      leerPerfiles();
      lista.splice(lista.indexOf(q.dataset.quitar), 1);
      renderConfig();
    });
    $(".chip-entrada", box).addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      let val = e.target.value.trim();
      if (!val) return;
      if (box.dataset.grupo) { val = val.toLowerCase(); if (!val.startsWith(".")) val = "." + val; }
      leerPerfiles();
      if (!lista.includes(val)) lista.push(val);
      renderConfig();
      $(`.chips[${box.dataset.grupo ? `data-grupo="${box.dataset.grupo}"` : "data-subcarpetas"}] .chip-entrada`).focus();
    });
  });
  $("#c-restaurar").onclick = () => { leerPerfiles(); c.grupos = JSON.parse(JSON.stringify(c.grupos_por_defecto)); renderConfig(); };
  $("#c-agregar-perfil").onclick = () => { leerPerfiles(); c.perfiles.push({ nombre: "", carpeta: "", firmas: [] }); renderConfig(); $("#vista-config tbody tr:last-child input").focus(); };
  $$("[data-borrar]", v).forEach((b) => (b.onclick = () => { leerPerfiles(); c.perfiles.splice(+b.dataset.borrar, 1); renderConfig(); }));
  $$('input[name="modo"]', v).forEach((r) => r.addEventListener("change", () => (c.modo_estructura = r.value)));
  enlazarDiscos(v, c.ignorados);
  $("#c-cancelar").onclick = entrarPrincipal;
  $("#c-guardar").onclick = async () => {
    leerPerfiles();
    const res = await api.guardar_config({ ...c, volumenes_ignorados: [...c.ignorados], ignorados: undefined, discos: undefined });
    if (res.error) { toast(res.error, true); return; }
    S.estado = res.estado;
    toast(`${ic("check")} Configuración guardada.`);
    entrarPrincipal();
  };
}

$("#btn-config").addEventListener("click", () => (S.vista === "config" ? entrarPrincipal() : abrirConfig()));
$("#pestanas").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-vista]");
  if (!b || S.vista === b.dataset.vista) return;
  if (S.vista === "config") { entrarPrincipal(b.dataset.vista); return; }
  mostrarVista(b.dataset.vista);
  if (b.dataset.vista === "principal") pantalla(S.pantalla);
});

// ---------------------------------------------------------------- arranque
async function entrarPrincipal(vista) {
  // Se arranca por Producciones; si hay una producción abierta o una copia, por la ingesta.
  vista ||= S.vistaPrevia || (S.estado.produccion_abierta || S.escaneo || S.copiando ? "principal" : "producciones");
  S.vistaPrevia = null;
  S.prodAbierta = S.estado.produccion_abierta;
  mostrarVista(vista);
  if (!S.escaneo) pantalla("tarjetas"); else pantalla(S.pantalla);
  S.volumenes = await api.volumenes();
  renderTarjetas();
  if (!S.inicializado) {
    S.inicializado = true;
    manejarNuevas(S.volumenes.length === 1 || S.prodAbierta ? S.volumenes.slice(0, 1) : []);
  }
}

async function iniciar() {
  S.estado = await api.estado();
  if (!S.estado.configurada) abrirBienvenida();
  else entrarPrincipal();
}

// El arranque (iniciar) lo dispara producciones.js, que se carga después y completa la interfaz.
