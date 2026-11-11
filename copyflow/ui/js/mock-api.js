/* API simulada para revisar la interfaz en un navegador común: abrir index.html?mock
   (agregar &nuevo para ver el asistente de primer uso). En la consola:
   mock.conectar("SONY_B") / mock.desconectar("F:\\") / mock.fallar = true */
"use strict";
(() => {
  const params = new URLSearchParams(location.search);
  const clientes = ["Detail House", "DiagnoTruck", "JDM", "La Mecca", "Otros"];
  const norm = (s) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
  const GB = 1024 ** 3;
  let configurada = !params.has("nuevo");
  let abierta = null;
  const producciones = {};

  const TARJETAS = {
    SONY_A: { raiz: "F:\\", nombre: "SONY (F:)", etiqueta: "SONY", serie: "1A2B-3C4D", tipo: "extraible", total: 128 * GB, libre: 61 * GB,
      disp: { nombre: "Sony", carpeta: "Sony", reconocido: true }, prefijo: "C00", n: 23, ext: "MP4", grupo: "video" },
    DJI: { raiz: "H:\\", nombre: "Disco (H:)", etiqueta: "", serie: "5E6F-7A8B", tipo: "extraible", total: 64 * GB, libre: 50 * GB,
      disp: { nombre: "Dron DJI", carpeta: "Drone", reconocido: true }, prefijo: "DJI_00", n: 9, ext: "MP4", grupo: "video", fotos: 4 },
    SONY_B: { raiz: "I:\\", nombre: "SONY (I:)", etiqueta: "SONY", serie: "9C0D-1E2F", tipo: "extraible", total: 128 * GB, libre: 100 * GB,
      disp: { nombre: "Sony", carpeta: "Sony", reconocido: true }, prefijo: "C01", n: 12, ext: "MP4", grupo: "video" },
    // Cámara con la fecha desconfigurada (todo dice 01/01/1980)
    GOPRO_MAL: { raiz: "J:\\", nombre: "GOPRO (J:)", etiqueta: "GOPRO", serie: "7777-1980", tipo: "extraible", total: 64 * GB, libre: 40 * GB,
      disp: { nombre: "GoPro", carpeta: "GoPro", reconocido: true }, prefijo: "GX0100", n: 6, ext: "MP4", grupo: "video", fecha: "1980-01-01" },
  };
  let conectadas = ["SONY_A", "DJI"];
  const internos = [
    { raiz: "D:\\", nombre: "Nuevo vol (D:)", etiqueta: "Nuevo vol", serie: "C3E9-5DB0", tipo: "fijo", total: 931 * GB, libre: 400 * GB },
    { raiz: "G:\\", nombre: "Disco (G:)", etiqueta: "", serie: "3869-7554", tipo: "fijo", total: 465 * GB, libre: 22 * GB },
  ];
  let ignorados = configurada ? internos.map((d) => d.serie) : [];
  const vol = (k) => { const t = TARJETAS[k]; return { raiz: t.raiz, nombre: t.nombre, etiqueta: t.etiqueta, serie: t.serie, tipo: t.tipo, total: t.total, libre: t.libre }; };
  const volumenes = () => [...internos.filter((d) => !ignorados.includes(d.serie)), ...conectadas.map(vol)];
  const emitir = (n, d) => setTimeout(() => window.copyflow.emit(n, d), 0);
  const espera = (ms) => new Promise((r) => setTimeout(r, ms));
  let actual = null;
  let cancelar = false;
  const copiadas = {};

  const miniatura = (i, grupo, ancho = 320, alto = 180) => {
    const h = (i * 47) % 360;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${ancho}" height="${alto}" viewBox="0 0 320 180"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="hsl(${h},55%,55%)"/><stop offset="1" stop-color="hsl(${(h + 60) % 360},60%,30%)"/></linearGradient></defs><rect width="320" height="180" fill="url(#g)"/><circle cx="${60 + (i * 37) % 200}" cy="${50 + (i * 23) % 80}" r="${20 + (i % 4) * 8}" fill="rgba(255,255,255,.25)"/></svg>`;
    return grupo === "audio" ? null : "data:image/svg+xml;base64," + btoa(svg);
  };

  const info = (p) => ({ ...p, partes: [p.cliente, p.fecha.slice(0, 4), `${p.fecha.slice(5, 7)} - ${["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"][+p.fecha.slice(5, 7) - 1]}`, `${p.fecha} - ${p.titulo}`] });

  const api = {
    async estado() {
      return { version: "2.0.0-dev", configurada, raiz: configurada ? "E:\\Artemisa" : null, clientes,
        produccion_abierta: abierta && info(abierta), carpetas_dispositivo: ["Canon", "Drone", "GoPro", "Material", "Sony"], ffmpeg: true };
    },
    async elegir_carpeta() { await espera(300); return "E:\\Artemisa"; },
    async analizar_raiz(r) { return { ruta: r, clientes, syncthing: true, stignore_ok: false }; },
    async discos() { return [...internos, ...conectadas.map(vol)].map((d) => ({ ...d, ignorado: ignorados.includes(d.serie), conectado: true })); },
    async completar_bienvenida(d) { configurada = true; ignorados = d.ignorados; return api.estado(); },
    async volumenes() { return volumenes(); },
    async escanear(raiz) {
      await espera(500);
      const k = conectadas.find((c) => TARJETAS[c].raiz === raiz);
      if (!k) {
        const d = internos.find((x) => x.raiz === raiz);
        if (!d) return { error: "La tarjeta ya no está conectada." };
        actual = { k: null, medios: [] };
        return { volumen: d, dispositivo: { nombre: "Desconocido", carpeta: "Material", reconocido: false }, medios: [], tamano_total: 0,
          por_grupo: {}, fecha_sugerida: null, fechas: {}, ignorados: 1204, ya_copiada: null, sugerencias: [] };
      }
      const t = TARJETAS[k];
      const medios = [];
      for (let i = 0; i < t.n; i++) medios.push({ id: i, nombre: `${t.prefijo}${String(i + 1).padStart(2, "0")}.${t.ext}`, relativa: `PRIVATE\\M4ROOT\\CLIP\\${t.prefijo}${i + 1}.${t.ext}`, grupo: t.grupo, tamano: (0.3 + (i % 7) * 0.4) * GB, fecha: t.fecha || (i < t.n - 2 ? "2026-11-06" : "2026-11-07"), acompanantes: 1, fecha_dudosa: t.fecha ? "fabrica" : null });
      for (let j = 0; j < (t.fotos || 0); j++) medios.push({ id: medios.length, nombre: `DJI_01${j}.JPG`, relativa: `DCIM\\DJI_001\\DJI_01${j}.JPG`, grupo: "imagen", tamano: 8e6, fecha: "2026-11-06", acompanantes: 0, fecha_dudosa: null });
      actual = { k, medios };
      const total = medios.reduce((a, m) => a + m.tamano, 0);
      medios.forEach((m) => setTimeout(() => { const src = miniatura(m.id + t.n, m.grupo); src && actual?.k === k && emitir("miniatura", { id: m.id, src }); }, 300 + m.id * 120));
      const porGrupo = {};
      medios.forEach((m) => (porGrupo[m.grupo] = (porGrupo[m.grupo] || 0) + 1));
      const fechas = {};
      medios.filter((m) => !m.fecha_dudosa).forEach((m) => (fechas[m.fecha] = (fechas[m.fecha] || 0) + 1));
      const sug = Object.values(producciones).filter((p) => p.fecha === "2026-11-06").map(info);
      return { volumen: vol(k), dispositivo: t.disp, medios, tamano_total: total, por_grupo: porGrupo,
        fecha_sugerida: t.fecha ? null : "2026-11-06", fechas, margen_fecha_dias: 365,
        fechas_dudosas: t.fecha ? [{ fecha: t.fecha, motivo: "fabrica", cantidad: t.n }] : [],
        ignorados: 2, ya_copiada: copiadas[k] ? info(copiadas[k]) : null, sugerencias: sug };
    },
    async vista_rapida(id) {
      const m = actual?.medios.find((x) => x.id === id);
      if (!m) return { error: "Ese archivo ya no está disponible." };
      const grande = (i) => miniatura(i + 7, "video", 1280, 720);
      if (m.grupo === "imagen") return { tipo: "imagen", url: grande(id) };
      // El navegador no puede reproducir un video inventado: así se prueba el plan B de fotogramas.
      return { tipo: "video", url: "no-existe.mp4", fotogramas: [0, 1, 2, 3, 4, 5].map((k) => grande(id * 6 + k)) };
    },
    async producciones_entre(desde, hasta) {
      await espera(150);
      const ejemplo = [
        ["JDM", "2026-07-25", "Barcatelli en JDM", 1], ["JDM", "2026-07-03", "JDM y Diagnotruck, animacion", 0],
        ["Otros", "2026-07-17", "Inmobiliaria Gabriel Gonzalez", 2], ["DiagnoTruck", "2026-09-12", "Transmision capacitacion diesel", 3],
        ["Detail House", "2026-10-19", "Detail House", 2], ["Detail House", "2026-10-23", "Halloween", 1],
        ["La Mecca", "2026-10-16", "La Mecca", 3], ["Otros", "2026-10-26", "Pruebas texto", 0],
        ["La Mecca", "2026-11-03", "La Mecca", 1], ["La Mecca", "2026-11-03", "Muestra de espacios", 2],
        ["DiagnoTruck", "2026-11-04", "Diagnotruck, paño para curso", 1], ["Detail House", "2026-11-06", "Toxic Shine", 2],
        ["JDM", "2026-11-06", "Autel alineadora", 0], ["Otros", "2026-11-06", "Prueba de luces", 0],
      ].map(([cliente, fecha, titulo, n]) => {
        const p = { cliente, fecha, titulo, descripcion: "", tarjetas: Array.from({ length: n }, () => ({ dispositivo: "Sony", archivos: 40, completa: true })) };
        p.ruta = info(p).partes.join("\\");
        return producciones[p.ruta] ||= p;
      });
      return [...new Set([...Object.values(producciones), ...ejemplo])]
        .filter((p) => p.fecha >= desde && p.fecha <= hasta).sort((a, b) => a.fecha.localeCompare(b.fecha)).map(info);
    },
    async buscar_producciones(texto) {
      const n = norm(texto || "");
      const viejas = [
        { cliente: "JDM", fecha: "2026-07-25", titulo: "Barcatelli en JDM", descripcion: "", tarjetas: [{ dispositivo: "Sony", archivos: 77, completa: true }] },
        { cliente: "DiagnoTruck", fecha: "2026-09-12", titulo: "Transmision capacitacion diesel", descripcion: "", tarjetas: [] },
      ].map((p) => { p.ruta = info(p).partes.join("\\"); producciones[p.ruta] ||= p; return producciones[p.ruta]; });
      const todas = [...new Set([...Object.values(producciones), ...viejas])].sort((a, b) => b.fecha.localeCompare(a.fecha));
      return todas.filter((p) => !n || norm(`${p.cliente} ${p.titulo} ${p.fecha} ${p.fecha.split("-").reverse().join("/")}`).includes(n)).map(info);
    },
    async resolver_cliente(texto) {
      const n = norm(texto);
      if (!n) return { exacto: null, sugerencias: [], nuevo: false };
      const ex = clientes.find((c) => norm(c) === n);
      if (ex) return { exacto: ex, sugerencias: [], nuevo: false };
      const big = (s) => new Set([...s].slice(0, -1).map((_, i) => s.slice(i, i + 2)));
      const dice = (a, b) => { const A = big(a), B = big(b); let x = 0; A.forEach((g) => B.has(g) && x++); return (2 * x) / (A.size + B.size || 1); };
      const sug = clientes.map((c) => ({ cliente: c, p: Math.max(dice(n, norm(c)), n.length >= 4 && norm(c).includes(n) ? 0.9 : 0) }))
        .filter((s) => s.p >= 0.6).sort((a, b) => b.p - a.p).map((s) => ({ cliente: s.cliente, motivo: "nombre parecido" }));
      return { exacto: null, sugerencias: sug, nuevo: !sug.length };
    },
    async vista_previa(d) {
      if (d.produccion) return { partes: [...info(producciones[d.produccion]).partes, d.carpeta_dispositivo || "Material"], existe: true };
      if (!d.cliente.trim()) return { error: "Falta el cliente." };
      const r = await api.resolver_cliente(d.cliente);
      const c = r.exacto || d.cliente.trim();
      const p = info({ cliente: c, fecha: d.fecha, titulo: d.titulo.trim() || c });
      return { partes: [...p.partes, d.carpeta_dispositivo || "Material"], existe: !!producciones[p.partes.join("\\")] };
    },
    async iniciar_copia(d) {
      if (!actual) return { error: "Primero elegí una tarjeta." };
      let p;
      if (d.produccion) p = producciones[d.produccion];
      else {
        const r = await api.resolver_cliente(d.cliente);
        const cliente = r.exacto || d.cliente;
        if (!clientes.includes(cliente)) clientes.push(cliente);
        p = { cliente, fecha: d.fecha, titulo: d.titulo || cliente, descripcion: d.descripcion, tarjetas: [] };
        p.ruta = info(p).partes.join("\\");
        p.nombre = `${p.fecha} - ${p.titulo}`;
        producciones[p.ruta] = producciones[p.ruta] || p;
        p = producciones[p.ruta];
      }
      abierta = p;
      cancelar = false;
      const sel = actual.medios.filter((m) => d.seleccion.includes(m.id));
      const total = sel.reduce((a, m) => a + m.tamano, 0) * 2;
      const k = actual.k;
      (async () => {
        let hecho = 0;
        for (let i = 0; i < sel.length; i++) {
          for (const fase of ["copiando", "verificando"]) {
            for (let paso = 0; paso < 4; paso++) {
              await espera(70);
              if (cancelar) { fin(false, true); return; }
              hecho += sel[i].tamano / 4;
              emitir("progreso", { porcentaje: Math.round((hecho / total) * 1000) / 10, archivo: sel[i].nombre, indice: i + 1, total_medios: sel.length, fase, hecho, total, restante_s: Math.round(((total - hecho) / total) * 420) });
            }
          }
        }
        fin(!window.mock.fallar, false);
        function fin(ok, cancelada) {
          const copiados = cancelada ? 3 : ok ? sel.length : sel.length - 2;
          if (ok) { p.tarjetas.push({ dispositivo: TARJETAS[k].disp.nombre, volumen: TARJETAS[k].nombre, archivos: sel.length, bytes: total / 2, cuando: new Date().toISOString(), completa: true }); copiadas[k] = p; }
          emitir("copia_fin", { completa: ok && !cancelada, cancelada, error: null, duracion_s: 412,
            resumen: { copiados, omitidos: 0, errores: ok || cancelada ? 0 : 2, bytes: total / 2 },
            errores: ok || cancelada ? [] : [{ archivo: "PRIVATE\\M4ROOT\\CLIP\\C0007.MP4", error: "Error de lectura en la tarjeta" }, { archivo: "PRIVATE\\M4ROOT\\CLIP\\C0008.MP4", error: "Error de lectura en la tarjeta" }],
            produccion: info(p), volumen: vol(k) });
        }
      })();
      return { ok: true, produccion: info(p) };
    },
    async cancelar_copia() { cancelar = true; return true; },
    async terminar_produccion() { abierta = null; return api.estado(); },
    async produccion(r) { return info(producciones[r]); },
    async expulsar(raiz) { await espera(600); conectadas = conectadas.filter((k) => TARJETAS[k].raiz !== raiz); emitir("volumenes", volumenes()); return { ok: true }; },
    async abrir_carpeta() { return true; },
    async obtener_config() {
      return { raiz: "E:\\Artemisa", grupos: { video: [".mp4", ".mov", ".mxf"], imagen: [".jpg", ".arw", ".dng"], audio: [".wav", ".mp3"], acompanante: [".xml", ".srt", ".lrf"] },
        perfiles: [{ nombre: "Sony", carpeta: "Sony", firmas: ["PRIVATE/M4ROOT"] }, { nombre: "Dron DJI", carpeta: "Drone", firmas: ["DCIM/*/DJI_*"] }],
        volumenes_ignorados: ignorados, carpetas_no_cliente: ["Prueba sync"], modo_estructura: "aplanar", subcarpetas_nueva_produccion: ["Export"], ffmpeg: null, margen_fecha_dias: 365,
        discos: await api.discos(), syncthing: { syncthing: true, stignore_ok: false, clientes }, grupos_por_defecto: { video: [".mp4"], imagen: [".jpg"], audio: [".wav"], acompanante: [".xml"] },
        ffmpeg_encontrado: "C:\\Ejecutables_entorno\\ffmpeg.exe" };
    },
    async guardar_config(d) { ignorados = d.volumenes_ignorados; emitir("volumenes", volumenes()); return { ok: true, estado: await api.estado() }; },
    async agregar_stignore() { return { syncthing: true, stignore_ok: true, clientes }; },
  };

  window.mock = {
    fallar: false,
    conectar(k) { if (!conectadas.includes(k)) conectadas.push(k); emitir("volumenes", volumenes()); },
    desconectar(raiz) { conectadas = conectadas.filter((k) => TARJETAS[k].raiz !== raiz); emitir("volumenes", volumenes()); },
  };
  window.pywebview = { api };
})();
