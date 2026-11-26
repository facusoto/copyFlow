/* copyFlow — Producciones (inicio) y Sincronización. Usa las utilidades de app.js ($, esc, api, ic, S, modal, toast…). */
"use strict";

Object.assign(ICONOS, {
  refrescar: '<path d="M21 12a9 9 0 1 1-2.6-6.4"/><path d="M21 3v6h-6"/>',
  nube: '<path d="M17.5 19H7a5 5 0 1 1 1-9.9A6 6 0 0 1 19.5 11 4 4 0 0 1 17.5 19z"/>',
  bajar: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  subir: '<path d="M12 21V9"/><path d="m7 14 5-5 5 5"/><path d="M5 3h14"/>',
  pc: '<rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
  registro: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M9 13h6M9 17h4"/>',
  ordenar: '<path d="M3 6h18M7 12h10M10 18h4"/>',
});

const ESTADOS_SYNC = {
  al_dia: { clase: "ok", corto: "Al día" },
  sincronizando: { clase: "azul", corto: "Sincronizando" },
  verificando: { clase: "azul", corto: "Revisando" },
  esperando: { clase: "azul", corto: "Esperando" },
  solo_aca: { clase: "gris", corto: "Solo acá" },
  solo_alla: { clase: "naranja", corto: "Solo allá" },
  en_ambas: { clase: "gris", corto: "En ambas" },
  distintas: { clase: "alerta", corto: "Distintas" },
  conflictos: { clase: "error", corto: "Conflictos" },
};
const FILTROS_ESTADO = [
  ["", "Todos los estados"], ["sincronizadas", "Se sincronizan"], ["al_dia", "Al día"], ["sincronizando", "Sincronizando"],
  ["solo_alla", "Solo del otro lado"], ["solo_aca", "Solo acá"], ["distintas", "Distintas"], ["conflictos", "Con conflictos"],
  ["sin_registro", "Sin registro de ingesta"],
];

const P = {
  datos: null,
  cargando: false,
  filtro: { texto: "", cliente: "", mes: "", dispositivo: "", estado: "" },
  modo: (() => { try { return localStorage.getItem("cf-modo-prod") || "cliente"; } catch { return "cliente"; } })(),
  sel: null,          // Set de rutas que quedarían sincronizándose (lo que el usuario está eligiendo)
  base: new Set(),    // lo que se sincroniza hoy según el .stignore
  detalle: null,      // rel de la producción abierta en el panel derecho
  det: null,          // datos de detalle_produccion
  cal: null,          // { anio, mes, dia }
};

const otro = () => P.datos?.sync?.otro || "el otro";
const syncOk = () => !!P.datos?.sync?.disponible;
const modoSync = () => P.datos?.sync?.modo || null;
const todoSincroniza = () => syncOk() && P.datos.sync.seleccion?.todo;
const iguales = (a, b) => a.size === b.size && [...a].every((x) => b.has(x));
const hayCambios = () => P.sel && !iguales(P.sel, P.base);
const enVentana = (p) => modoSync() === "ultimos" && diasEntre(hoy(), p.fecha) <= (P.datos.sync.dias || 30);
const mesLargo = (ym) => `${MESES[+ym.slice(5, 7) - 1][0].toUpperCase()}${MESES[+ym.slice(5, 7) - 1].slice(1)} ${ym.slice(0, 4)}`;

// ---------------------------------------------------------------- carga
async function cargarProducciones({ silencioso = false } = {}) {
  if (P.cargando) return;
  P.cargando = true;
  if (!silencioso && !P.datos) $("#pr-lista").innerHTML = `<div class="vacio">Leyendo la carpeta de producciones…</div>`;
  $("#pr-refrescar").classList.add("girando");
  try {
    const r = await api.producciones();
    const habiaCambios = hayCambios();
    P.datos = r;
    P.base = new Set(r.producciones.filter((p) => p.sync?.incluida).map((p) => p.rel));
    if (!habiaCambios) P.sel = new Set(P.base);
    else P.sel = new Set([...P.sel].filter((rel) => r.producciones.some((p) => p.rel === rel)));
    renderProducciones();
    pintarPuntos();
  } catch (e) {
    $("#pr-lista").innerHTML = `<div class="aviso aviso-error">${ic("alerta")}<div>No pude leer las producciones: ${esc(e?.message || e)}</div></div>`;
  } finally {
    P.cargando = false;
    $("#pr-refrescar").classList.remove("girando");
  }
}

function pintarPuntos() {
  const s = P.datos?.sync;
  const prods = P.datos?.producciones || [];
  const malo = s && (!s.disponible || s.borradas?.length || prods.some((p) => p.sync?.estado === "conflictos"));
  const ocupado = prods.some((p) => ["sincronizando", "verificando"].includes(p.sync?.estado));
  const punto = $("#punto-sync");
  punto.hidden = !(malo || ocupado || s?.pausada);
  punto.className = `punto ${malo ? "rojo" : s?.pausada ? "gris" : "azul"}`;
  const tarjetas = (S.volumenes || []).filter((v) => !S.copiadas.has(v.serie)).length;
  $("#punto-ingesta").hidden = !(tarjetas || S.copiando);
  $("#punto-ingesta").className = `punto ${S.copiando ? "azul" : "naranja"}`;
}

// ---------------------------------------------------------------- filtros
function filtradas() {
  const f = P.filtro;
  let ps = P.datos?.producciones || [];
  const n = normalizar(f.texto);
  return ps.filter((p) => {
    if (f.cliente && p.cliente !== f.cliente) return false;
    if (f.mes && !p.fecha.startsWith(f.mes)) return false;
    if (f.dispositivo && !(p.dispositivos || []).includes(f.dispositivo)) return false;
    if (f.estado === "sin_registro" && (p.con_registro || !p.sync?.aca && p.sync)) return false;
    if (f.estado === "sincronizadas" && !P.sel?.has(p.rel)) return false;
    const estado = p.sync?.estado === "verificando" ? "sincronizando" : p.sync?.estado;
    if (f.estado && !["sin_registro", "sincronizadas"].includes(f.estado) && estado !== f.estado) return false;
    if (n) {
      const pajar = normalizar([p.cliente, p.titulo, p.descripcion, ...(p.dispositivos || []), p.fecha, fecha(p.fecha)].join(" "));
      if (!pajar.includes(n)) return false;
    }
    return true;
  });
}
const normalizar = (s) => String(s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");

function renderFiltros() {
  const ps = P.datos.producciones;
  const opciones = (sel, vacio, lista) => {
    const el = $(sel);
    const valor = el.value;
    el.innerHTML = `<option value="">${vacio}</option>` + lista.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("");
    el.value = lista.some(([v]) => v === valor) ? valor : "";
  };
  opciones("#pr-cliente", "Todos los clientes", [...new Set(ps.map((p) => p.cliente))].sort((a, b) => a.localeCompare(b, "es")).map((c) => [c, c]));
  opciones("#pr-mes", "Todos los meses", [...new Set(ps.map((p) => p.fecha.slice(0, 7)))].sort().reverse().map((m) => [m, mesLargo(m)]));
  opciones("#pr-dispositivo", "Todos los dispositivos", [...new Set(ps.flatMap((p) => p.dispositivos || []))].sort().map((d) => [d, d]));
  opciones("#pr-estado", "Todos los estados", FILTROS_ESTADO.slice(1).filter(([v]) => syncOk() || v === "sin_registro"));
  $$("#pr-modo button").forEach((b) => b.classList.toggle("activo", b.dataset.modo === P.modo));
}

// ---------------------------------------------------------------- render principal
function renderProducciones() {
  if (!P.datos) return;
  renderFiltros();
  renderAvisos();
  if (P.modo === "calendario") renderCalendarioProd(); else renderLista();
  renderDetalle();
  renderPie();
  activarPortadas();
}

// ---------------------------------------------------------------- portadas
// Cuadros sacados de los videos de cada producción (los arma el programa en segundo plano y se
// guardan en .copyflow/portadas, que se sincroniza). Se piden de a una y quedan en memoria.
const PORTADAS = new Map();          // "rel|nombre" -> data URI (o Promise mientras llega)
const PORT_IDX = new Map();          // rel -> índice de la que se está mostrando

function portadaURI(rel, nombre) {
  const k = `${rel}|${nombre}`;
  if (!PORTADAS.has(k)) PORTADAS.set(k, api.portada(rel, nombre).then((u) => (PORTADAS.set(k, u), u)).catch(() => null));
  return Promise.resolve(PORTADAS.get(k));
}

const PORT_VERTICAL = new Set();     // data URIs de portadas verticales

function portadaHTML(p, clase = "") {
  const nombres = p.portadas || [];
  const hay = nombres.length;
  const armando = P.datos?.portada_en_curso === p.rel;
  // Si la que toca ya está en memoria se dibuja directo (sin fundido): así el refresco de la
  // lista cada 15 s no hace parpadear las imágenes.
  const actual = hay ? PORTADAS.get(`${p.rel}|${nombres[(PORT_IDX.get(p.rel) || 0) % hay]}`) : null;
  const ya = typeof actual === "string" ? actual : null;
  return `<div class="portada ${clase}${hay ? "" : " vacia"}" data-portada="${esc(p.rel)}">
    <img alt="" class="capa${ya ? ` ver${PORT_VERTICAL.has(ya) ? " vertical" : ""}` : ""}"${ya ? ` src="${ya}" data-uri="${ya}"` : ""}><img alt="" class="capa">
    ${hay ? "" : `<span class="portada-vacia">${armando ? `${ic("refrescar")} Armando portadas…` : p.sync && !p.sync.aca ? "Sin portada todavía" : ic("video")}</span>`}
  </div>`;
}

// Muestra en `el` la portada número `i` de la producción, con fundido.
async function mostrarPortada(el, i) {
  const p = P.datos?.producciones.find((x) => x.rel === el.dataset.portada);
  const nombres = p?.portadas || [];
  if (!nombres.length) return;
  i = ((i % nombres.length) + nombres.length) % nombres.length;
  const uri = await portadaURI(p.rel, nombres[i]);
  if (!uri || !el.isConnected) return;
  const [a, b] = el.querySelectorAll("img.capa");
  const visible = a.classList.contains("ver") ? a : b.classList.contains("ver") ? b : null;
  const siguiente = visible === a ? b : a;
  if (visible && visible.dataset.uri === uri) return;
  siguiente.onload = () => {
    const vertical = siguiente.naturalHeight > siguiente.naturalWidth;
    if (vertical) PORT_VERTICAL.add(uri);
    siguiente.classList.toggle("vertical", vertical);
    siguiente.classList.add("ver");
    visible?.classList.remove("ver");
  };
  siguiente.dataset.uri = uri;
  siguiente.src = uri;
}

function activarPortadas() {
  $$("#vista-producciones .portada:not(.vacia)").forEach((el) => mostrarPortada(el, PORT_IDX.get(el.dataset.portada) || 0));
}

// Cada pocos segundos cambian algunas de las que están a la vista (no todas a la vez); la del
// detalle cambia a ritmo fijo.
let vueltaPortadas = 0;
setInterval(() => {
  if (document.hidden || S.vista !== "producciones") return;
  vueltaPortadas++;
  const alto = window.innerHeight;
  const conVarias = (rel) => (P.datos?.producciones.find((x) => x.rel === rel)?.portadas || []).length > 1;
  const visibles = $$("#pr-lista .portada:not(.vacia)").filter((el) => {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < alto && r.width && conVarias(el.dataset.portada);
  });
  const cambiar = new Set();
  for (let n = Math.min(visibles.length, Math.max(1, Math.ceil(visibles.length / 4))); n > 0; n--) {
    cambiar.add(visibles.splice(Math.floor(Math.random() * visibles.length), 1)[0].dataset.portada);
  }
  if (P.detalle && vueltaPortadas % 2 === 0 && conVarias(P.detalle)) cambiar.add(P.detalle);
  for (const rel of cambiar) {
    PORT_IDX.set(rel, (PORT_IDX.get(rel) || 0) + 1);
    // la misma producción puede estar en la grilla y en el detalle: se cambian juntas
    $$("#vista-producciones .portada").filter((x) => x.dataset.portada === rel).forEach((x) => mostrarPortada(x, PORT_IDX.get(rel)));
  }
}, 3500);

on("portadas", ({ rel, nombres }) => {
  const p = P.datos?.producciones.find((x) => x.rel === rel);
  if (!p) return;
  p.portadas = nombres;
  if (P.datos.portada_en_curso === rel) P.datos.portada_en_curso = null;
  PORT_IDX.set(rel, 0);
  renderProducciones();
});

function renderAvisos() {
  const s = P.datos.sync;
  const av = [];
  if (!s.disponible) {
    av.push(`<div class="aviso aviso-alerta">${ic("nube")}<div><b>No hay datos de sincronización.</b> ${esc(s.error || "")}
      <div class="acciones"><button type="button" class="btn btn-chico" data-ir="sync">Ver Sincronización</button></div></div></div>`);
  } else if (s.pausada) {
    av.push(`<div class="aviso aviso-info">${ic("pausa")}<div><b>La sincronización está en pausa.</b> No se baja ni se envía nada hasta que la reanudes.
      <div class="acciones"><button type="button" class="btn btn-chico" data-ir="sync">Ir a Sincronización</button></div></div></div>`);
  }
  for (const b of s.borradas || []) {
    av.push(`<div class="aviso aviso-error">${ic("alerta")}<div><b>${esc(otro())} borró “${esc(b.rel.split("/").pop())}”.</b>
      Como se sincronizaba, Syncthing la borra también acá.
      ${b.en_papelera ? `Lo que se borró acá queda guardado en el historial de versiones: <code>${esc(b.papelera)}</code>.`
        : b.con_historial ? "El historial de versiones está activado, pero todavía no hay nada guardado de esta producción."
        : "No hay historial de versiones activado: activalo en Sincronización para la próxima."}
      <div class="acciones">${b.en_papelera ? `<button type="button" class="btn btn-chico" data-abrir-ruta="${esc(b.papelera)}">${ic("carpeta")} Abrir la copia guardada</button>` : ""}
      <button type="button" class="btn btn-chico" data-descartar="${esc(b.rel)}">Entendido</button></div></div></div>`);
  }
  const so = P.datos.sin_ordenar || [];
  if (so.length) {
    av.push(`<div class="aviso aviso-alerta">${ic("ordenar")}<div><b>${plural(so.length, "carpeta no sigue", "carpetas no siguen")} el formato de producciones.</b>
      No aparecen en la lista hasta ordenarlas. <button type="button" class="btn btn-chico" id="pr-ver-sin-ordenar">Revisar “Sin ordenar”</button></div></div>`);
  }
  if (syncOk() && s.seleccion?.ajenas?.length && !s.seleccion.administrado) {
    av.push(`<div class="aviso aviso-info">${ic("info")}<div>Tu <code>.stignore</code> tiene una lista de producciones escrita a mano
      (${plural(s.seleccion.ajenas.length, "producción", "producciones")}). La primera vez que apliques cambios, CopyFlow la pasa a su propio bloque y te muestra exactamente qué cambia antes de guardar.</div></div>`);
  }
  $("#pr-avisos").innerHTML = av.join("");
}

function ladoHTML(p) {
  const s = p.sync;
  if (!s) return "";
  const e = ESTADOS_SYNC[s.estado] || { clase: "gris", corto: s.estado };
  const lado = (tiene, nombre, icono) => `<span class="lado${tiene ? " si" : ""}" title="${tiene ? "Está" : "No está"} en ${esc(nombre)}">${ic(icono)} ${tiene ? ic("check") : "—"}</span>`;
  return `<span class="lados">${lado(s.aca, "esta PC", "pc")}${lado(s.alla, otro(), "nube")}</span>
    <span class="estado-sync ${e.clase}" title="${esc(s.texto)}${s.total ? ` · ${bytes(s.listo)} de ${bytes(s.total)}` : ""}">${esc(e.corto)}${s.estado === "sincronizando" && s.progreso != null ? ` ${s.progreso}%` : ""}</span>`;
}

// Texto del avance: "8,2 GB de 23 GB (35%)".
function avanceTexto(s) {
  return s.total ? `${bytes(s.listo)} de ${bytes(s.total)} (${s.progreso}%)` : `${s.progreso}%`;
}

function tamanoDe(p) {
  return p.sync?.aca || !p.sync ? p.tamano : p.sync.tamano_alla;
}

function filaHTML(p, conCliente) {
  const marcada = P.sel?.has(p.rel);
  const bloqueo = !syncOk() ? "Syncthing no está disponible"
    : todoSincroniza() && !P.datos.sync.seleccion.administrado ? "Hoy se sincroniza todo"
    : modoSync() === "todo" ? "Modo Todo: se sincroniza todo"
    : enVentana(p) ? `Entra sola por los últimos ${P.datos.sync.dias} días` : "";
  const sinc = p.sync?.estado === "sincronizando" && p.sync.progreso != null;
  return `<div class="pfila${P.detalle === p.rel ? " abierta" : ""}${marcada !== P.base.has(p.rel) ? " cambiada" : ""}" data-rel="${esc(p.rel)}" tabindex="0">
    <label class="pfila-check" title="${esc(bloqueo || (marcada ? "Se sincroniza. Destildá para dejar de sincronizarla." : "No se sincroniza. Tildá para sincronizarla."))}">
      <input type="checkbox"${marcada ? " checked" : ""}${bloqueo ? " disabled" : ""} aria-label="Sincronizar ${esc(p.titulo)}">
    </label>
    <span class="pfila-fecha">${fecha(p.fecha)}</span>
    <span class="pfila-titulo"><b>${esc(p.titulo)}</b>${conCliente ? `<small>${esc(p.cliente)}</small>` : ""}</span>
    <span class="pfila-disp">${(p.dispositivos || []).slice(0, 4).map((d) => `<span class="mini-chip">${esc(d)}</span>`).join("")}</span>
    <span class="pfila-tam">${tamanoDe(p) ? bytes(tamanoDe(p)) : ""}</span>
    <span class="pfila-reg">${p.sync && !p.sync.aca ? "" : p.con_registro ? "" : `<span class="sin-registro" title="Producción anterior a CopyFlow: no tiene registro de ingestas">sin registro</span>`}</span>
    <span class="pfila-sync">${ladoHTML(p)}</span>
    ${sinc ? `<span class="pfila-barra"><i style="width:${p.sync.progreso}%"></i></span>` : ""}
  </div>`;
}

function renderLista() {
  const ps = filtradas();
  const cont = $("#pr-lista");
  if (!P.datos.producciones.length) {
    cont.innerHTML = `<div class="vacio">${ic("carpeta")}<br>Todavía no hay producciones en <b>${esc(P.datos.raiz || "")}</b>.<br>Se crean solas al copiar la primera tarjeta.</div>`;
    return;
  }
  if (!ps.length) { cont.innerHTML = `<div class="vacio">Ninguna producción coincide con la búsqueda.</div>`; return; }
  const grupos = new Map();
  for (const p of ps) {
    const k = P.modo === "mes" ? p.fecha.slice(0, 7) : p.cliente;
    (grupos.get(k) || grupos.set(k, []).get(k)).push(p);
  }
  const claves = [...grupos.keys()].sort((a, b) => (P.modo === "mes" ? b.localeCompare(a) : a.localeCompare(b, "es")));
  cont.innerHTML = claves.map((k) => {
    const lista = grupos.get(k);
    const total = lista.reduce((a, p) => a + (tamanoDe(p) || 0), 0);
    return `<div class="pgrupo"><h3>${esc(P.modo === "mes" ? mesLargo(k) : k)} <small>${plural(lista.length, "producción", "producciones")} · ${bytes(total)}</small></h3>
      ${P.modo === "portadas" ? `<div class="ptarjetas">${lista.map(tarjetaHTML).join("")}</div>` : lista.map((p) => filaHTML(p, P.modo === "mes")).join("")}</div>`;
  }).join("");
}

// Vista "Portadas": la imagen arriba y el nombre abajo. Mismos datos y mismo tilde que la fila.
function tarjetaHTML(p) {
  const marcada = P.sel?.has(p.rel);
  const bloqueo = !syncOk() || modoSync() === "todo" || (todoSincroniza() && !P.datos.sync.seleccion.administrado) || enVentana(p);
  const s = p.sync;
  const e = s ? ESTADOS_SYNC[s.estado] || { clase: "gris", corto: s.estado } : null;
  return `<div class="ptarjeta${P.detalle === p.rel ? " abierta" : ""}${marcada !== P.base.has(p.rel) ? " cambiada" : ""}" data-rel="${esc(p.rel)}" tabindex="0">
    ${portadaHTML(p)}
    ${s?.estado === "sincronizando" && s.progreso != null ? `<span class="pfila-barra"><i style="width:${s.progreso}%"></i></span>` : ""}
    <div class="ptarjeta-pie">
      <label class="pfila-check" title="${marcada ? "Se sincroniza" : "No se sincroniza"}"><input type="checkbox"${marcada ? " checked" : ""}${bloqueo ? " disabled" : ""} aria-label="Sincronizar ${esc(p.titulo)}"></label>
      <div class="ptarjeta-texto"><b title="${esc(p.titulo)}">${esc(p.titulo)}</b>
        <small>${fecha(p.fecha)}${tamanoDe(p) ? ` · ${bytes(tamanoDe(p))}` : ""}</small></div>
      ${e ? `<span class="estado-sync ${e.clase}" title="${esc(s.texto)}">${esc(e.corto)}${s.estado === "sincronizando" && s.progreso != null ? ` ${s.progreso}%` : ""}</span>` : ""}
    </div>
  </div>`;
}

// ---------------------------------------------------------------- calendario (mismo diseño que el de la ingesta)
function renderCalendarioProd() {
  const ps = filtradas();
  if (!P.cal) {
    const base = ps[0]?.fecha || hoy();
    P.cal = { anio: +base.slice(0, 4), mes: +base.slice(5, 7), dia: null };
  }
  const { anio, mes } = P.cal;
  const dias = diasDeLaGrilla(anio, mes);
  const porDia = {};
  ps.forEach((p) => (porDia[p.fecha] ||= []).push(p));
  const del = P.cal.dia ? porDia[P.cal.dia] || [] : [];
  $("#pr-lista").innerHTML = `<div class="cal-prod">
    <div class="cal-cab">
      <button type="button" class="btn-icono" id="pc-ant" title="Mes anterior">${ic("izq")}</button>
      <div class="cal-mes">${MESES[mes - 1][0].toUpperCase()}${MESES[mes - 1].slice(1)} ${anio}
        <button type="button" class="btn btn-chico" id="pc-hoy">Hoy</button></div>
      <button type="button" class="btn-icono" id="pc-sig" title="Mes siguiente">${ic("der")}</button>
    </div>
    <div class="cal-grilla">
      ${DIAS_SEMANA.map((d) => `<div class="cal-sem">${d}</div>`).join("")}
      ${dias.map((d) => {
        const lista = porDia[d] || [];
        const clases = ["cal-dia", +d.slice(5, 7) !== mes && "fuera", lista.length && "con-prod", d === P.cal.dia && "sel", d === hoy() && "hoy"].filter(Boolean).join(" ");
        return `<button type="button" class="${clases}" data-dia="${d}"${lista.length ? "" : " disabled"} title="${lista.map((p) => esc(`${p.cliente} · ${p.titulo}`)).join("\n")}">
          <span class="num">${+d.slice(8)}</span>
          ${lista.slice(0, 2).map((p) => `<span class="etq"><i class="bolita ${(ESTADOS_SYNC[p.sync?.estado] || {}).clase || ""}"></i>${esc(p.cliente)}</span>`).join("")}
          ${lista.length > 2 ? `<span class="etq mas">+${lista.length - 2} más</span>` : ""}
        </button>`;
      }).join("")}
    </div>
    ${del.length ? `<div class="cal-panel-dia"><h4>${fechaLarga(P.cal.dia)}</h4>${del.map((p) => filaHTML(p, true)).join("")}</div>`
      : `<p class="sub cal-vacio">${dias.some((d) => +d.slice(5, 7) === mes && porDia[d]) ? "Tocá un día naranja para ver sus producciones." : `No hay producciones en ${MESES[mes - 1]}.`}</p>`}
  </div>`;
  const mover = (paso) => {
    P.cal.mes += paso;
    if (P.cal.mes < 1) { P.cal.mes = 12; P.cal.anio--; }
    if (P.cal.mes > 12) { P.cal.mes = 1; P.cal.anio++; }
    P.cal.dia = null;
    renderCalendarioProd();
  };
  $("#pc-ant").onclick = () => mover(-1);
  $("#pc-sig").onclick = () => mover(1);
  $("#pc-hoy").onclick = () => { const h = hoy(); P.cal = { anio: +h.slice(0, 4), mes: +h.slice(5, 7), dia: null }; renderCalendarioProd(); };
  $$("#pr-lista .cal-dia.con-prod").forEach((b) => (b.onclick = () => { P.cal.dia = b.dataset.dia; renderCalendarioProd(); }));
}

// ---------------------------------------------------------------- detalle
async function abrirDetalle(rel) {
  P.detalle = rel;
  P.det = null;
  $$("#pr-lista .pfila, #pr-lista .ptarjeta").forEach((f) => f.classList.toggle("abierta", f.dataset.rel === rel));
  renderDetalle();
  const p = P.datos.producciones.find((x) => x.rel === rel);
  if (p && (!p.sync || p.sync.aca)) {
    const det = await api.detalle_produccion(rel);
    if (P.detalle === rel) { P.det = det; renderDetalle(); }
  }
}

// La lista se refresca cada 15 s y redibuja el detalle: lo que el usuario está escribiendo en la
// descripción (y dónde está el cursor) tiene que sobrevivir a eso.
function guardarBorrador() {
  const t = $("#det-desc");
  if (!t) return;
  const rel = t.dataset.rel;
  const p = P.datos?.producciones.find((x) => x.rel === rel);
  const guardado = (P.det?.rel === rel ? P.det?.ficha?.descripcion : null) ?? p?.descripcion ?? "";
  P.borrador = t.value !== guardado || document.activeElement === t
    ? { rel, valor: t.value, foco: document.activeElement === t, ini: t.selectionStart, fin: t.selectionEnd, scroll: t.scrollTop }
    : null;
}

function restaurarBorrador() {
  const b = P.borrador;
  const t = $("#det-desc");
  if (!b || !t || b.rel !== P.detalle) return;
  t.value = b.valor;
  t.dispatchEvent(new Event("input"));
  if (b.foco) { t.focus(); t.setSelectionRange(b.ini, b.fin); }
  t.scrollTop = b.scroll;
}

function renderDetalle() {
  guardarBorrador();
  pintarDetalle();
  restaurarBorrador();
  $$("#pr-detalle .portada:not(.vacia)").forEach((el) => mostrarPortada(el, PORT_IDX.get(el.dataset.portada) || 0));
}

function pintarDetalle() {
  const cont = $("#pr-detalle");
  const p = P.datos?.producciones.find((x) => x.rel === P.detalle);
  if (!p) {
    const ps = P.datos?.producciones || [];
    const tot = ps.reduce((a, x) => a + (tamanoDe(x) || 0), 0);
    const s = P.datos?.sync;
    const cuenta = (k) => ps.filter((x) => x.sync?.estado === k).length;
    cont.innerHTML = `<div class="det-vacio">
      <h3>${plural(ps.length, "producción", "producciones")}</h3>
      <p class="sub">${bytes(tot)} en total · raíz <code>${esc(P.datos?.raiz || "")}</code></p>
      ${s?.disponible ? `<ul class="det-resumen">
        <li><span class="estado-sync ok">Al día</span> ${cuenta("al_dia")} se sincronizan y están iguales en las dos PCs</li>
        <li><span class="estado-sync naranja">Solo allá</span> ${cuenta("solo_alla")} están solo en ${esc(otro())}: se pueden bajar</li>
        <li><span class="estado-sync gris">Solo acá</span> ${cuenta("solo_aca")} están solo en esta PC</li>
        <li><span class="estado-sync alerta">Distintas</span> ${cuenta("distintas")} están en las dos con archivos distintos</li>
        ${cuenta("conflictos") ? `<li><span class="estado-sync error">Conflictos</span> ${cuenta("conflictos") === 1 ? "1 tiene" : `${cuenta("conflictos")} tienen`} archivos en conflicto</li>` : ""}
      </ul>
      <p class="sub">Tildá las producciones que querés tener sincronizadas en esta PC. Antes de aplicar te muestro qué se baja, qué se sube y cuánto espacio queda.</p>` : ""}
      <p class="sub">Tocá una producción para ver su detalle.</p></div>`;
    return;
  }
  const s = p.sync;
  const d = P.det;
  const partes = (d?.partes || p.rel.split("/"));
  const dif = s?.diferencia;
  const tarjetas = (d?.tarjetas || []).filter((t) => t.completa);
  const incompletas = (d?.tarjetas || []).filter((t) => !t.completa).length;
  cont.innerHTML = `
    ${(p.portadas || []).length || !s || s.aca ? `<div class="det-portada">${portadaHTML(p, "grande")}
      ${!s || s.aca ? `<button type="button" class="btn-icono det-otras" id="det-portadas" title="Sacar otros cuadros de los videos">${ic("refrescar")}</button>` : ""}</div>` : ""}
    <div class="det-cab">
      <div><div class="det-cliente">${esc(p.cliente)} · ${fechaLarga(p.fecha)} de ${p.fecha.slice(0, 4)}</div><h2>${esc(p.titulo)}</h2></div>
      <button type="button" class="btn-icono" id="det-cerrar" title="Cerrar">${ic("cruz")}</button>
    </div>
    <div class="ruta-previa det-ruta"><span class="etiqueta">Carpeta:</span>${[P.datos.raiz, ...partes].map((x) => `<span class="seg">${esc(x)}</span>`).join(`<span class="sep">›</span>`)}</div>
    ${s ? `<div class="det-bloque det-sync ${(ESTADOS_SYNC[s.estado] || {}).clase}">
      <div class="det-lados">
        <div class="${s.aca ? "si" : ""}">${ic("pc")}<b>Esta PC</b><span>${s.aca ? bytes(s.tamano_aca) : "No está"}</span></div>
        <div class="${s.alla ? "si" : ""}">${ic("nube")}<b>${esc(otro())}</b><span>${s.alla ? bytes(s.tamano_alla) : "No está"}</span></div>
      </div>
      <p><b>${esc(s.texto)}.</b> ${explicarEstado(p)}</p>
      ${s.estado === "sincronizando" && s.progreso != null ? `<div class="progreso chico"><div class="progreso-barra" style="width:${s.progreso}%"></div><span>${avanceTexto(s)}</span></div>` : ""}
      ${dif ? `<ul class="det-dif">
        ${dif.falta_aca ? `<li>${ic("bajar")}<span>Acá faltan ${plural(dif.falta_aca, "archivo", "archivos")} (${bytes(dif.falta_aca_bytes)}) que tiene ${esc(otro())}.</span></li>` : ""}
        ${dif.falta_alla ? `<li>${ic("subir")}<span>A ${esc(otro())} le faltan ${plural(dif.falta_alla, "archivo", "archivos")} (${bytes(dif.falta_alla_bytes)}) que hay acá.</span></li>` : ""}
        ${dif.choques ? `<li class="rojo">${ic("alerta")}<span>${plural(dif.choques, "archivo tiene", "archivos tienen")} el mismo nombre y distinto tamaño en cada lado (ej. <code>${esc(dif.ejemplos_choques[0])}</code>). Si la sincronizás, Syncthing se queda con el más nuevo y guarda el otro como <code>.sync-conflict</code>.</span></li>` : ""}
      </ul>` : ""}
      ${s.conflictos?.length ? `<div class="aviso aviso-error">${ic("alerta")}<div><b>${plural(s.conflictos.length, "archivo en conflicto", "archivos en conflicto")}.</b> Los dos lados lo cambiaron a la vez; Syncthing guardó las dos versiones. Abrí la carpeta, quedate con la buena y borrá la otra.
        <ul class="lista-errores">${s.conflictos.slice(0, 6).map((c) => `<li>${c.startsWith(".copyflow/") ? `La descripción se cambió en las dos PCs: quedó esta; la otra está en <code>${esc(c)}</code>` : esc(c)}</li>`).join("")}</ul></div></div>` : ""}
    </div>` : ""}
    ${!s || s.aca ? `<div class="det-bloque">
      <h4>Descripción</h4>
      <textarea class="entrada" id="det-desc" data-rel="${esc(p.rel)}" rows="3" placeholder="¿Qué se grabó? ¿Dónde?">${esc(d?.ficha?.descripcion ?? p.descripcion)}</textarea>
      <div class="det-acciones-chicas"><button type="button" class="btn btn-chico" id="det-guardar-desc" hidden>Guardar descripción</button></div>
      ${(p.dispositivos || []).length ? `<h4>Dispositivos</h4><div class="chips">${p.dispositivos.map((x) => `<span class="mini-chip grande">${esc(x)}</span>`).join("")}</div>` : ""}
      <h4>Ingestas</h4>
      ${p.con_registro ? (tarjetas.length
        ? `<ul class="det-tarjetas">${tarjetas.map((t) => `<li>${ic("check")} <b>${esc(t.dispositivo)}</b>${t.volumen ? ` · ${esc(t.volumen)}` : ""} · ${plural(t.archivos, "archivo", "archivos")} · ${bytes(t.bytes)}${t.cuando ? ` · ${fecha(t.cuando)} ${hora(t.cuando)}` : ""}</li>`).join("")}</ul>`
        : `<p class="sub">Tiene registro de CopyFlow pero ninguna tarjeta copiada completa.</p>`)
        : `<p class="sub">${ic("registro")} Esta producción es anterior a CopyFlow: no hay registro de qué tarjetas se copiaron. Lo que ves sale de las carpetas.</p>
           <button type="button" class="btn btn-chico" id="det-registro">Crear registro con estos datos</button>`}
      ${incompletas ? `<p class="sub rojo">${plural(incompletas, "copia quedó incompleta", "copias quedaron incompletas")}.</p>` : ""}
    </div>` : `<div class="det-bloque"><p class="sub">Esta producción todavía no está en esta PC. ${p.dispositivos?.length ? `Allá tiene: ${p.dispositivos.map(esc).join(", ")}.` : ""}</p></div>`}
    <div class="det-acciones">
      ${syncOk() && !(modoSync() === "todo") ? botonSincronizar(p) : ""}
      ${!s || s.aca ? `<button type="button" class="btn" id="det-abrir">${ic("carpeta")} Abrir carpeta</button>
        <button type="button" class="btn" id="det-sumar">${ic("tarjeta")} Sumar una tarjeta</button>` : ""}
    </div>`;
  $("#det-cerrar").onclick = () => { P.detalle = null; P.det = null; renderProducciones(); };
  $("#det-abrir")?.addEventListener("click", () => api.abrir_rel(p.rel));
  $("#det-sumar")?.addEventListener("click", () => sumarTarjeta(p));
  $("#det-sync")?.addEventListener("click", () => { alternarSel(p.rel); renderProducciones(); });
  $("#det-registro")?.addEventListener("click", () => crearRegistro(p));
  $("#det-portadas")?.addEventListener("click", async () => {
    const r = await api.regenerar_portadas(p.rel);
    if (r.error) { toast(r.error, true); return; }
    toast(`${ic("check")} Sacando otros cuadros de los videos. Aparecen en unos segundos.`);
  });
  const desc = $("#det-desc");
  desc?.addEventListener("input", () => ($("#det-guardar-desc").hidden = desc.value === (d?.ficha?.descripcion ?? p.descripcion)));
  $("#det-guardar-desc")?.addEventListener("click", async () => {
    const r = await api.guardar_descripcion(p.rel, desc.value);
    if (r.error) { toast(r.error, true); return; }
    toast(`${ic("check")} Descripción guardada${p.con_registro ? "" : " (se creó el registro de la producción)"}.`);
    await cargarProducciones({ silencioso: true });
    abrirDetalle(p.rel);
  });
}

function botonSincronizar(p) {
  if (enVentana(p)) return `<p class="sub">Se sincroniza sola: entra en los últimos ${P.datos.sync.dias} días.</p>`;
  const marcada = P.sel.has(p.rel);
  if (marcada) return `<button type="button" class="btn" id="det-sync">Dejar de sincronizarla</button>`;
  const s = p.sync || {};
  const peso = s.diferencia ? s.diferencia.falta_aca_bytes : !s.aca ? s.tamano_alla : 0;
  return `<button type="button" class="btn btn-primario" id="det-sync">${ic(s.aca ? "nube" : "bajar")} ${s.aca ? "Sincronizar" : "Bajar"} esta producción${peso ? ` (${bytes(peso)})` : ""}</button>`;
}

function explicarEstado(p) {
  const s = p.sync;
  const o = esc(otro());
  return {
    al_dia: `Está en las dos PCs y cada cambio viaja solo.`,
    sincronizando: `${s.aca && s.subiendo && !s.bajando ? `Se está enviando a ${o}.` : `Se está bajando desde ${o}.`}
      Syncthing no copia una producción por vez: reparte los archivos de todas las elegidas, así que varias pueden avanzar a la vez o alguna quedar en 0% hasta que le toque.`,
    verificando: `Los archivos de ${o} ya están en esta PC. Syncthing los está leyendo para confirmar que son iguales antes de darla por sincronizada; no baja nada. Con videos grandes puede tardar un rato.`,
    esperando: `Está elegida para sincronizar, pero ${o} todavía no la tiene. Se envía cuando se conecte.`,
    solo_aca: `${o} no la tiene. Si la sincronizás, se le envía.`,
    solo_alla: `Solo existe en ${o}. Si la sincronizás, se baja a esta PC.`,
    en_ambas: `Las dos PCs tienen los mismos archivos, pero no se sincroniza: los cambios no viajan.`,
    distintas: `Las dos PCs la tienen, con archivos distintos. Si la sincronizás, cada lado recibe lo que le falta.`,
    conflictos: `Hay archivos que se cambiaron en los dos lados a la vez.`,
  }[s.estado] || "";
}

function alternarSel(rel) {
  if (P.sel.has(rel)) P.sel.delete(rel); else P.sel.add(rel);
}

function sumarTarjeta(p) {
  const info = P.det?.info;
  if (!info) return;
  S.destinoPendiente = info;
  mostrarVista("principal");
  pantalla(S.pantalla === "medios" && S.escaneo ? "medios" : "tarjetas");
  if (S.escaneo && S.pantalla === "medios") {
    S.destino = info;
    S.destinoPendiente = null;
    renderForm();
    toast(`La tarjeta abierta se va a sumar a “${esc(p.titulo)}”.`);
  } else {
    toast(`Conectá la tarjeta: se va a sumar a “${esc(p.titulo)}”.`);
  }
}

async function crearRegistro(p) {
  modal({
    titulo: "¿Crear el registro de esta producción?",
    cuerpo: `Se crea <code>.copyflow\\produccion.json</code> dentro de <b>${esc(p.nombre || p.rel.split("/").pop())}</b> con:
      <ul><li>Cliente: <b>${esc(p.cliente)}</b></li><li>Fecha: <b>${fecha(p.fecha)}</b></li><li>Título: <b>${esc(p.titulo)}</b></li></ul>
      No se mueve ni se renombra nada. Sirve para guardar la descripción y sumar tarjetas con registro.`,
    acciones: [
      { texto: "Cancelar", clase: "btn-secundario" },
      { texto: `${ic("check")} Crear registro`, clase: "btn-primario", fn: async () => {
        const r = await api.crear_registro(p.rel, $("#det-desc")?.value || "");
        if (r.error) { toast(r.error, true); return; }
        toast(`${ic("check")} Registro creado.`);
        await cargarProducciones({ silencioso: true });
        abrirDetalle(p.rel);
      } },
    ],
  });
}

// ---------------------------------------------------------------- pie: cambios pendientes
function cambiosPendientes() {
  const nuevas = [...P.sel].filter((r) => !P.base.has(r));
  const quitadas = [...P.base].filter((r) => !P.sel.has(r));
  let bajar = 0;
  for (const rel of nuevas) {
    const s = P.datos.producciones.find((p) => p.rel === rel)?.sync || {};
    bajar += s.diferencia ? s.diferencia.falta_aca_bytes : !s.aca ? s.tamano_alla || 0 : 0;
  }
  return { nuevas, quitadas, bajar };
}

function renderPie() {
  const pie = $("#pr-pie");
  if (!syncOk() || !hayCambios()) { pie.hidden = true; return; }
  const { nuevas, quitadas, bajar } = cambiosPendientes();
  const libre = P.datos.sync.libre || 0;
  const noEntra = bajar > libre * 0.99;
  pie.hidden = false;
  pie.innerHTML = `<div class="pie-texto">
      ${nuevas.length ? `<b>+${nuevas.length}</b> para sincronizar` : ""}${nuevas.length && quitadas.length ? " · " : ""}${quitadas.length ? `<b>−${quitadas.length}</b> dejan de sincronizarse` : ""}
      ${bajar ? ` · se bajan ≈ <b>${bytes(bajar)}</b>` : ""} · libres en el disco: <b class="${noEntra ? "rojo" : ""}">${bytes(libre)}</b>
      ${noEntra ? `<span class="rojo">${ic("alerta")} No entra</span>` : ""}
    </div>
    <button type="button" class="btn btn-secundario" id="pie-descartar">Descartar</button>
    <button type="button" class="btn btn-primario" id="pie-aplicar">Ver cambios y aplicar</button>`;
  $("#pie-descartar").onclick = () => { P.sel = new Set(P.base); renderProducciones(); };
  $("#pie-aplicar").onclick = () => {
    const modo = modoSync() === "ultimos" ? "ultimos" : "elegidas";
    const elegidas = [...P.sel].filter((rel) => !(modo === "ultimos" && enVentana(P.datos.producciones.find((p) => p.rel === rel) || { fecha: "1900-01-01" })));
    revisarYAplicar({ modo, elegidas, dias: P.datos.sync.dias });
  };
}

/** Muestra el .stignore antes/después y lo que implica; aplica solo si el usuario confirma. */
async function revisarYAplicar(datos, alTerminar) {
  const prep = await api.sync_preparar(datos);
  if (prep.error) { toast(prep.error, true); return; }
  const nombre = (rel) => esc(rel.split("/").pop());
  const lista = (rels) => `<ul class="lista-cambios">${rels.slice(0, 8).map((r) => `<li>${nombre(r)} <small>${esc(r.split("/")[0])}</small></li>`).join("")}${rels.length > 8 ? `<li>…y ${rels.length - 8} más</li>` : ""}</ul>`;
  const avisos = prep.avisos.map((a) => `<div class="aviso aviso-${a.tipo === "error" ? "error" : a.tipo === "alerta" ? "alerta" : "info"}">${ic(a.tipo === "info" ? "info" : "alerta")}<div>${esc(a.texto.replace(/\d{6,}/g, (n) => bytes(+n)))}
    ${a.choques ? `<ul class="lista-errores">${a.choques.map((c) => `<li>${nombre(c.rel)}: ${plural(c.cantidad, "archivo", "archivos")} (ej. ${esc(c.ejemplos[0])})</li>`).join("")}</ul>` : ""}</div></div>`).join("");
  modal({
    titulo: prep.cambia ? "Revisá los cambios antes de aplicar" : "No hay nada que cambiar",
    ancha: true,
    cuerpo: `
      <div class="cambios-resumen">
        ${prep.nuevas.length ? `<div><h4>${ic("nube")} Empiezan a sincronizarse (${prep.nuevas.length})</h4>${lista(prep.nuevas)}</div>` : ""}
        ${prep.quitadas.length ? `<div><h4>${ic("pausa")} Dejan de sincronizarse (${prep.quitadas.length})</h4>${lista(prep.quitadas)}</div>` : ""}
      </div>
      <p class="cambios-numeros">${ic("bajar")} Se bajan ≈ <b>${bytes(prep.bajar)}</b> · ${ic("subir")} se envían ≈ <b>${bytes(prep.subir)}</b> · libres en <b>${esc(P.datos?.raiz || "el disco")}</b>: <b>${bytes(prep.libre)}</b></p>
      ${avisos}
      <details class="diff"${prep.cambia ? " open" : ""}><summary>Archivo <code>.stignore</code> de la raíz (lo que cambia está marcado)</summary>
        <pre>${prep.diff.map((l) => `<span class="d${l.tipo === "+" ? "mas" : l.tipo === "-" ? "menos" : ""}">${l.tipo === " " ? " " : l.tipo} ${esc(l.texto)}</span>`).join("\n")}</pre>
      </details>`,
    acciones: [
      { texto: "Cancelar", clase: "btn-secundario" },
      ...(prep.cambia ? [{ texto: `${ic("check")} Aplicar`, clase: prep.alcanza ? "btn-primario" : "btn-peligro", fn: async () => {
        if (!prep.alcanza) { toast("No hay espacio suficiente en el disco. Liberá espacio o elegí menos producciones.", true); return; }
        const r = await api.sync_aplicar({ ...datos, esperado: prep.despues });
        if (r.error) { toast(r.error, true); return; }
        toast(`${ic("check")} Listo. Syncthing ya está trabajando con la nueva lista.`);
        P.sel = null;
        await cargarProducciones({ silencioso: true });
        alTerminar && alTerminar();
      } }] : []),
    ],
  });
}

// ---------------------------------------------------------------- sin ordenar
function abrirSinOrdenar() {
  const items = P.datos.sin_ordenar || [];
  modal({
    titulo: "Sin ordenar",
    ancha: true,
    cuerpo: `<p>Estas carpetas o archivos no siguen el formato <code>Cliente\\AAAA\\MM - Mes\\AAAA-MM-DD - Título</code>. Revisá el nombre propuesto (o escribí otro) y tocá <b>Mover</b>. No se borra nada.</p>
      <div class="sin-ordenar">${items.map((s, i) => `<div class="so-item" data-i="${i}">
        <div class="so-origen">${ic(s.tipo === "archivo" ? "registro" : "carpeta")} <code>${esc(s.rel)}</code>${s.tamano ? ` <small>${bytes(s.tamano)}</small>` : ""}</div>
        <div class="sub">${esc(s.motivo)}</div>
        <div class="so-fila"><span class="sub">Nuevo lugar:</span><input class="entrada" value="${esc(s.propuesta || "")}" placeholder="Cliente/AAAA/MM - Mes/AAAA-MM-DD - Título"></div>
        <div class="so-acciones">
          <button type="button" class="btn btn-chico btn-primario" data-mover="${i}">Mover</button>
          <button type="button" class="btn btn-chico" data-abrir-so="${i}">${ic("carpeta")} Abrir</button>
          <button type="button" class="btn btn-chico btn-ghost" data-ignorar="${i}">Ignorar siempre</button>
        </div></div>`).join("") || `<p>No hay nada sin ordenar.</p>`}</div>`,
    acciones: [{ texto: "Cerrar", clase: "btn-secundario" }],
  });
  $$(".so-item").forEach((el) => {
    const s = items[+el.dataset.i];
    $("[data-mover]", el).onclick = async () => {
      const nueva = $("input", el).value.trim();
      if (!nueva) { toast("Escribí dónde va.", true); return; }
      const raiz = P.datos.raiz;
      const ruta = (rel) => [raiz, ...rel.split("/")].map((x) => `<span class="seg">${esc(x)}</span>`).join(`<span class="sep">›</span>`);
      modal({
        titulo: `¿Mover ${s.tipo === "archivo" ? "este archivo" : "esta carpeta"}?`,
        ancha: true,
        cuerpo: `<div class="ruta-previa"><span class="etiqueta">Ahora está en:</span>${ruta(s.rel)}</div>
          <div class="ruta-previa" style="margin-top:10px"><span class="etiqueta">Va a quedar en:</span>${ruta(nueva)}</div>
          <p>Se mueve con todo lo que tiene adentro. No se borra ni se pisa nada: si el destino ya existe, no hago nada y te aviso.</p>`,
        acciones: [
          { texto: "Volver", clase: "btn-secundario", fn: abrirSinOrdenar },
          { texto: `${ic("check")} Mover`, clase: "btn-primario", fn: async () => {
            const r = await api.mover_sin_ordenar(s.rel, nueva);
            if (r.error) { toast(r.error, true); abrirSinOrdenar(); return; }
            toast(`${ic("check")} Movida a ${esc(r.rel)}`);
            await cargarProducciones({ silencioso: true });
            if ((P.datos.sin_ordenar || []).length) abrirSinOrdenar();
          } },
        ],
      });
    };
    $("[data-abrir-so]", el).onclick = () => api.abrir_rel(s.tipo === "archivo" ? s.rel.split("/").slice(0, -1).join("/") : s.rel);
    $("[data-ignorar]", el).onclick = async () => {
      await api.ignorar_sin_ordenar(s.rel);
      await cargarProducciones({ silencioso: true });
      abrirSinOrdenar();
    };
  });
}

// ---------------------------------------------------------------- eventos de la vista
$("#pr-refrescar").innerHTML = ic("refrescar");
$("#pr-buscar").addEventListener("input", debounce((e) => { P.filtro.texto = e.target.value; renderProducciones(); }, 150));
for (const [id, k] of [["#pr-cliente", "cliente"], ["#pr-mes", "mes"], ["#pr-dispositivo", "dispositivo"], ["#pr-estado", "estado"]]) {
  $(id).addEventListener("change", (e) => {
    P.filtro[k] = e.target.value;
    if (k === "mes" && e.target.value) P.cal = { anio: +e.target.value.slice(0, 4), mes: +e.target.value.slice(5, 7), dia: null };
    renderProducciones();
  });
}
$("#pr-modo").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-modo]");
  if (!b) return;
  P.modo = b.dataset.modo;
  try { localStorage.setItem("cf-modo-prod", P.modo); } catch { /* sin almacenamiento */ }
  renderProducciones();
});
$("#pr-refrescar").addEventListener("click", () => cargarProducciones());
$("#vista-producciones").addEventListener("click", (e) => {
  const chk = e.target.closest(".pfila-check input");
  if (chk) {
    alternarSel(chk.closest(".pfila, .ptarjeta").dataset.rel);
    renderProducciones();
    return;
  }
  if (e.target.closest(".pfila-check")) return;
  const fila = e.target.closest("#pr-lista .pfila, #pr-lista .ptarjeta");
  if (fila) { abrirDetalle(fila.dataset.rel); return; }
  const ir = e.target.closest("[data-ir]");
  if (ir) { mostrarVista(ir.dataset.ir); return; }
  const des = e.target.closest("[data-descartar]");
  if (des) { api.descartar_aviso_borrada(des.dataset.descartar).then(() => cargarProducciones({ silencioso: true })); return; }
  const ab = e.target.closest("[data-abrir-ruta]");
  if (ab) { api.abrir_carpeta(ab.dataset.abrirRuta); return; }
  if (e.target.closest("#pr-ver-sin-ordenar")) abrirSinOrdenar();
});
$("#pr-lista").addEventListener("keydown", (e) => {
  const fila = e.target.closest(".pfila, .ptarjeta");
  if (!fila) return;
  if (e.key === "Enter") { e.preventDefault(); abrirDetalle(fila.dataset.rel); }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const filas = $$("#pr-lista .pfila, #pr-lista .ptarjeta");
    filas[filas.indexOf(fila) + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
  }
});

// ---------------------------------------------------------------- pestaña Sincronización
const SY = { datos: null };

async function cargarSync() {
  SY.datos = await api.sync_estado();
  renderSync();
}

function renderSync() {
  const d = SY.datos;
  const v = $("#vista-sync");
  if (!d) { v.innerHTML = `<div class="contenedor"><p class="sub">Consultando Syncthing…</p></div>`; return; }
  const ex = d.explicacion || {};
  const c = d.carpeta;
  const sel = d.seleccion || {};
  const modoActual = d.modo || (sel.todo ? "todo" : "elegidas");
  v.innerHTML = `<div class="contenedor">
    <h1>Sincronización</h1>
    <p class="intro">CopyFlow maneja Syncthing por vos: qué producciones están en esta PC, el historial de versiones y las pausas.</p>

    <section class="seccion">
      <h2>Estado</h2>
      ${!d.disponible ? `<div class="aviso aviso-error">${ic("alerta")}<div><b>Syncthing no está andando.</b> ${esc(d.error || "")}
          <div class="acciones"><button type="button" class="btn btn-chico btn-primario" id="sy-iniciar">Iniciar Syncthing</button></div></div></div>`
        : !c ? `<div class="aviso aviso-alerta">${ic("alerta")}<div>${esc(d.error || "")}</div></div>`
        : `<div class="sy-estado ${ex.tipo || ""}"><span class="bolita grande ${ex.tipo === "ok" ? "ok" : ex.tipo === "error" ? "error" : ex.tipo === "pausada" ? "gris" : "azul"}"></span>
            <div><b>${esc(ex.texto || "")}</b>
            <div class="sub">Carpeta “${esc(c.nombre)}” en <code>${esc(c.ruta)}</code> · Syncthing ${esc(d.version)}${d.pausa_auto ? ` · pausada automáticamente (${d.pausa_auto === "resolve" ? "DaVinci Resolve está abierto" : "se está copiando una tarjeta"})` : ""}</div></div>
            <button type="button" class="btn" id="sy-pausa">${c.pausada ? `${ic("der")} Reanudar` : `${ic("pausa")} Pausar`}</button>
          </div>
          ${ex.marca ? `<div class="aviso aviso-alerta">${ic("alerta")}<div>Si <code>${esc(c.ruta)}</code> es la carpeta correcta y el disco está conectado, es seguro crear la marca.
            <div class="acciones"><button type="button" class="btn btn-chico btn-primario" id="sy-marca">Es la correcta: crear la marca</button></div></div></div>` : ""}
          <div class="sy-otros">${d.otros.map((o) => `<div class="sy-otro"><span class="bolita ${o.conectado ? "ok" : "gris"}"></span>
              <b>${esc(o.nombre)}</b> <span class="sub">${o.conectado ? "conectado" : "desconectado"}${o.completado ? ` · tiene el ${Math.floor(o.completado.completion)}% de lo que comparten` : ""}</span></div>`).join("")
            || `<p class="sub">No se comparte con ningún otro dispositivo.</p>`}</div>`}
    </section>

    ${c ? `<section class="seccion">
      <h2>Qué producciones hay en esta PC</h2>
      <p class="desc">Cada PC elige qué tiene en su disco. Lo que no se sincroniza no se borra: queda en el disco, solo deja de viajar.</p>
      ${[["todo", "Todo", "Se sincroniza la raíz completa: todas las producciones en las dos PCs."],
         ["elegidas", "Solo las que elijo", "Elegís en la pestaña Producciones. Cada producción nueva que copies se marca sola."],
         ["ultimos", "Los últimos", "Las producciones de los últimos días se sincronizan solas, más las que elijas a mano."]]
        .map(([k, t, ayuda]) => `<label class="opcion"><input type="radio" name="sy-modo" value="${k}"${modoActual === k ? " checked" : ""}>
          <span>${t}${k === "ultimos" ? ` <input type="number" min="1" max="3650" class="entrada entrada-numero" id="sy-dias" value="${d.dias}"> días` : ""}<small>${ayuda}</small></span></label>`).join("")}
      <p class="sub">${sel.administrado ? `Hoy: ${modoActual === "todo" ? "se sincroniza todo" : plural(sel.rutas.length, "producción elegida", "producciones elegidas")}.`
        : sel.todo ? "Hoy se sincroniza todo (CopyFlow todavía no administra el .stignore)."
        : `Hoy hay una lista escrita a mano en el .stignore con ${plural(sel.ajenas?.length || 0, "producción", "producciones")}: CopyFlow la conserva al pasarla a su bloque.`}</p>
      <div class="acciones-fila"><button type="button" class="btn btn-primario" id="sy-aplicar-modo">Ver cambios y aplicar</button>
        <button type="button" class="btn" data-ir="producciones">Elegir producciones…</button></div>
    </section>

    <section class="seccion">
      <h2>Historial de versiones</h2>
      <p class="desc">Si ${esc(d.otros[0]?.nombre || "el otro")} borra o reemplaza algo que se sincroniza, Syncthing lo borra también acá. Con historial, lo de acá se guarda en <code>${esc(c.ruta)}\\.stversions</code> antes de borrarse.</p>
      <div class="sy-estado ${d.versionado.tipo ? "ok" : "alerta"}"><span class="bolita grande ${d.versionado.tipo ? "ok" : "alerta"}"></span>
        <div><b>${esc(d.versionado.nombre || "Sin historial")}</b><div class="sub">${esc(d.versionado.ayuda || "")}</div></div></div>
      <div class="acciones-fila">
        ${d.versionado.tipo !== "trashcan" ? `<button type="button" class="btn ${d.versionado.tipo ? "" : "btn-primario"}" data-versionado="trashcan">Usar Papelera (recomendado)</button>` : ""}
        ${d.versionado.tipo !== "staggered" ? `<button type="button" class="btn" data-versionado="staggered">Usar Escalonado (1 año)</button>` : ""}
      </div>
    </section>

    <section class="seccion">
      <h2>Pausa automática</h2>
      <p class="desc">Con el disco al 100%, DaVinci Resolve se traba. CopyFlow puede pausar la sincronización y reanudarla sola después (solo reanuda lo que pausó él).</p>
      <label class="opcion"><input type="checkbox" id="sy-p-copiar"${d.pausar_al_copiar ? " checked" : ""}><span>Mientras copio una tarjeta<small>Así la copia va a toda velocidad.</small></span></label>
      <label class="opcion"><input type="checkbox" id="sy-p-resolve"${d.pausar_con_resolve ? " checked" : ""}><span>Mientras DaVinci Resolve está abierto<small>Cuando cerrás Resolve, se reanuda.</small></span></label>
    </section>

    <section class="seccion">
      <h2>Avanzado</h2>
      <details><summary>Ver el <code>.stignore</code> actual</summary><pre class="pre">${esc((d.ignores || []).join("\n"))}</pre></details>
    </section>` : ""}
  </div>`;

  $("#sy-iniciar")?.addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    e.currentTarget.textContent = "Iniciando…";
    const r = await api.sync_iniciar();
    if (!r.ok) toast(r.error, true); else toast(`${ic("check")} Syncthing ${r.lo_inicie ? "iniciado" : "ya estaba andando"}.`);
    cargarSync();
  });
  $("#sy-pausa")?.addEventListener("click", () => {
    const reanudar = c.pausada;
    modal({
      titulo: reanudar ? "¿Reanudar la sincronización?" : "¿Pausar la sincronización?",
      cuerpo: reanudar ? `Syncthing vuelve a bajar y enviar cambios de <code>${esc(c.ruta)}</code>.`
        : `No se baja ni se envía nada hasta que la reanudes. Lo que ya está en el disco no cambia.`,
      acciones: [{ texto: "Cancelar", clase: "btn-secundario" }, { texto: reanudar ? "Reanudar" : "Pausar", clase: "btn-primario", fn: async () => {
        const r = await api.sync_pausar(!reanudar);
        if (r.error) toast(r.error, true);
        cargarSync();
      } }],
    });
  });
  $("#sy-marca")?.addEventListener("click", () => modal({
    titulo: "¿Crear la marca de Syncthing?",
    cuerpo: `Se crea la carpeta vacía <code>${esc(c.ruta)}\\.stfolder</code>. Hacelo solo si <b>${esc(c.ruta)}</b> es la carpeta correcta y el disco está conectado.`,
    acciones: [{ texto: "Cancelar", clase: "btn-secundario" }, { texto: "Crear la marca", clase: "btn-primario", fn: async () => {
      const r = await api.sync_crear_marca();
      if (r.error) toast(r.error, true); else toast(`${ic("check")} Marca creada. Syncthing está revisando la carpeta.`);
      cargarSync();
    } }],
  }));
  $("#sy-aplicar-modo")?.addEventListener("click", async () => {
    const modo = $('input[name="sy-modo"]:checked').value;
    const dias = +$("#sy-dias").value || 30;
    const elegidas = d.modo ? d.elegidas : (sel.administrado ? sel.rutas : sel.ajenas || []);
    revisarYAplicar({ modo, dias, elegidas }, cargarSync);
  });
  $$("[data-versionado]", v).forEach((b) => b.addEventListener("click", () => {
    const tipo = b.dataset.versionado;
    modal({
      titulo: "¿Cambiar el historial de versiones?",
      cuerpo: tipo === "trashcan"
        ? "Papelera: todo lo que se borre o reemplace desde la otra PC se guarda en <code>.stversions</code> y no se borra nunca solo. Ocupa espacio: revisá esa carpeta de vez en cuando."
        : "Escalonado: guarda muchas versiones recientes y pocas viejas, y borra solas las de más de un año.",
      acciones: [{ texto: "Cancelar", clase: "btn-secundario" }, { texto: "Cambiar", clase: "btn-primario", fn: async () => {
        const r = await api.sync_versionado(tipo);
        if (r.error) toast(r.error, true); else toast(`${ic("check")} Historial actualizado.`);
        cargarSync();
      } }],
    });
  }));
  for (const [id, k] of [["#sy-p-copiar", "pausar_al_copiar"], ["#sy-p-resolve", "pausar_con_resolve"]]) {
    $(id)?.addEventListener("change", async (e) => { await api.sync_opciones({ [k]: e.target.checked }); toast(`${ic("check")} Guardado.`); });
  }
  $$("[data-ir]", v).forEach((b) => b.addEventListener("click", () => mostrarVista(b.dataset.ir)));
}

// ---------------------------------------------------------------- integración con app.js
on("sync_aviso", (d) => toast(`${ic("check")} ${esc(d.texto)}`));
on("sync_pausa", (d) => {
  toast(d.pausada ? `${ic("pausa")} Pausé la sincronización: ${d.motivo === "resolve" ? "DaVinci Resolve está abierto" : "se está copiando una tarjeta"}.`
    : `${ic("check")} Reanudé la sincronización.`);
  if (S.vista === "sync") cargarSync();
});
on("volumenes", () => pintarPuntos());
on("copia_fin", () => { P.sel = null; pintarPuntos(); });

window.alMostrarVista = (v) => {
  if (v === "producciones") cargarProducciones({ silencioso: !!P.datos });
  if (v === "sync") { if (!SY.datos) renderSync(); cargarSync(); }
  pintarPuntos();
};

setInterval(() => {
  if (document.hidden || modalAbierto) return;
  if (S.vista === "producciones" && !S.copiando) cargarProducciones({ silencioso: true });
  if (S.vista === "sync") cargarSync();
}, 15000);

// ---------------------------------------------------------------- arranque
if (window.pywebview?.api) iniciar();
else window.addEventListener("pywebviewready", iniciar);
