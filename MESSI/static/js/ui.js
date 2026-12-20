/**
 * ui.js - Panel de información de MESSI.
 * Solo MUESTRA los resultados que calcula Python (mcc_core.py); no recalcula nada.
 */
import { REGION_COLORS } from "./brain.js";

export const COLOR_MODELO = { A: "#ffb454", B: "#5ec2ff", C: "#c9d3e0" };

function el(tag, atributos = {}, ...hijos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(atributos)) {
    if (k === "class") e.className = v;
    else if (k === "texto") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) e.setAttribute(k, v);
  }
  for (const h of hijos.flat()) if (h !== null && h !== undefined) e.append(h.nodeType ? h : document.createTextNode(String(h)));
  return e;
}
const f2 = (x, n = 2) => Number(x).toFixed(n);

function tabla(cabecera, filas) {
  return el("table", { class: "tabla" },
    el("thead", {}, el("tr", {}, cabecera.map((c) => el("th", { scope: "col", texto: c })))),
    el("tbody", {}, filas.map((f) => el("tr", {}, f.map((c, i) => el(i === 0 ? "th" : "td", i === 0 ? { scope: "row" } : {}, c))))));
}

// ----------------------------------------------------------------------------- gráfica de curvas
export function dibujarCurvas(canvas, t, series, { marcadores = [], lineaVertical = null, etiquetaY = "" } = {}) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 320, h = canvas.clientHeight || 150;
  canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  const c = canvas.getContext("2d");
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.clearRect(0, 0, w, h);
  const m = { l: 36, r: 10, t: 10, b: 34 };
  const todos = series.flatMap((s) => s.y);
  let ymin = Math.min(0, ...todos), ymax = Math.max(...todos);
  // marcas "bonitas" (1, 2, 5 × 10^k) para que las etiquetas coincidan con los valores reales
  const bruto = (ymax - ymin) / 4;
  const pot = Math.pow(10, Math.floor(Math.log10(bruto || 1)));
  const paso = [1, 2, 2.5, 5, 10].map((k) => k * pot).find((x) => x >= bruto) || pot;
  ymax = Math.ceil(ymax / paso) * paso; ymin = Math.floor(ymin / paso) * paso;
  const X = (x) => m.l + ((x - t[0]) / (t[t.length - 1] - t[0])) * (w - m.l - m.r);
  const Y = (y) => h - m.b - ((y - ymin) / (ymax - ymin)) * (h - m.t - m.b);
  c.font = "10px system-ui, sans-serif"; c.fillStyle = "#8da2c0"; c.strokeStyle = "rgba(141,162,192,0.22)"; c.lineWidth = 1;
  const decimales = paso < 1 ? 1 : 0;
  for (let yv = ymin; yv <= ymax + 1e-9; yv += paso) {      // rejilla y ejes
    c.beginPath(); c.moveTo(m.l, Y(yv)); c.lineTo(w - m.r, Y(yv)); c.stroke();
    c.textAlign = "right"; c.fillText(yv.toFixed(decimales), m.l - 5, Y(yv) + 3);
  }
  c.textAlign = "center";
  for (const xv of [0, 2, 4, 6, 8, 10]) c.fillText(String(xv), X(xv), h - m.b + 13);
  if (ymin < 0) { c.strokeStyle = "rgba(255,255,255,0.45)"; c.beginPath(); c.moveTo(m.l, Y(0)); c.lineTo(w - m.r, Y(0)); c.stroke(); }
  if (lineaVertical !== null) {
    c.setLineDash([3, 3]); c.strokeStyle = "rgba(255,255,255,0.4)";
    c.beginPath(); c.moveTo(X(lineaVertical), m.t); c.lineTo(X(lineaVertical), h - m.b); c.stroke(); c.setLineDash([]);
  }
  for (const s of series) {
    c.strokeStyle = s.color; c.lineWidth = s.destacada ? 2.6 : 1.4; c.globalAlpha = s.destacada ? 1 : 0.65;
    c.setLineDash(s.guiones ? [5, 3] : []);
    c.beginPath();
    s.y.forEach((yv, i) => (i ? c.lineTo(X(t[i]), Y(yv)) : c.moveTo(X(t[i]), Y(yv))));
    c.stroke();
  }
  c.globalAlpha = 1; c.setLineDash([]);
  for (const mk of marcadores) { c.fillStyle = mk.color; c.beginPath(); c.arc(X(mk.x), Y(mk.y), 3.6, 0, 7); c.fill(); c.strokeStyle = "#0a1220"; c.lineWidth = 1; c.stroke(); }
  c.save(); c.translate(10, (m.t + h - m.b) / 2); c.rotate(-Math.PI / 2); c.fillStyle = "#8da2c0"; c.textAlign = "center"; c.fillText(etiquetaY, 0, 0); c.restore();
  c.fillStyle = "#8da2c0"; c.textAlign = "center"; c.fillText("t (tiempo matemático, no segundos biológicos)", (m.l + w - m.r) / 2, h - 4);
}

// ----------------------------------------------------------------------------- resumen general
export function pintarResumen(raiz, payload, modelo) {
  const md = payload.modelos[modelo];
  raiz.replaceChildren(
    el("h2", { texto: md.etiqueta }),
    el("p", { class: "nota", texto: "Selecciona una región en el cerebro (o en la lista de la izquierda) para ver sus datos simulados y sus operaciones matemáticas." }),
    el("h3", { texto: "Regiones del MCC en este modelo" }),
    tabla(["Región", "Actividad v", "Fuerza s"],
      payload.meta.orden_regiones.map((r) => [`${r} · ${payload.regiones[r].nombre}`, f2(md.actividad[r], 1), f2(md.fuerza[r])])),
    el("h3", { texto: "Comparación entre modelos" }),
    tabla(["Par", "d actividad", "d conectividad*", `D(t=${payload.meta.t0})`],
      Object.entries(payload.comparacion_modelos).map(([par, d]) => [par, f2(d.distancia_actividad, 3), f2(d.distancia_seis_pesos, 3), f2(d.D_t0, 3)])),
    el("p", { class: "nota", texto: "*Distancia euclidiana entre los seis pesos únicos de las matrices de conectividad. Las distancias de actividad y de conectividad tienen escalas distintas y no se suman." }),
    el("p", { class: "nota", texto: "Controles: arrastra para rotar, rueda para acercar o alejar, clic en una región para seleccionarla. También puedes activar la cámara para usar gestos de mano." }));
}

// ----------------------------------------------------------------------------- panel de una región
export function pintarRegion(raiz, payload, assets, rid, modelo, { vistaCurva = "f", onVista, onCerrar } = {}) {
  const info = payload.regiones[rid];
  const md = payload.modelos[modelo];
  const ubic = assets.regiones[rid];
  const color = REGION_COLORS[rid];
  const t0 = payload.meta.t0;

  const cabecera = el("div", { class: "cabecera-region" },
    el("span", { class: "chip", style: `background:${color}`, texto: rid }),
    el("div", {}, el("h2", { texto: info.nombre }), el("p", { class: "abrev", texto: `Abreviatura MCC: ${rid} · ${info.nombre_corto}` })),
    el("button", { type: "button", class: "cerrar", "aria-label": "Cerrar región (Esc)", texto: "✕", onclick: onCerrar }));

  const coords = ubic.marcadores.map((m) => `${m.hemisferio === "L" ? "Izq." : "Der."} (${m.mni_mm.map((x) => f2(x, 1)).join(", ")})`).join("  ·  ");
  const localizacion = el("section", {},
    el("h3", { texto: "Localización anatómica" }),
    el("p", { texto: info.funcion }),
    el("p", { class: "nota", texto: `Etiqueta del atlas: ${ubic.atlas}, probabilidad ≥ ${ubic.umbral_prob_pct} %.` }),
    el("p", { class: "nota", texto: `Centroides en coordenadas MNI152 (mm): ${coords}.` }));

  const datos = el("section", {},
    el("h3", {}, "Datos simulados · ", el("span", { style: `color:${COLOR_MODELO[modelo]}`, texto: `modelo ${modelo}` })),
    el("dl", { class: "datos" },
      el("div", {}, el("dt", { texto: "Actividad v (0–10)" }), el("dd", { texto: f2(md.actividad[rid], 1) })),
      el("div", {}, el("dt", { texto: "Fuerza del nodo s" }), el("dd", { texto: f2(md.fuerza[rid]) })),
      el("div", {}, el("dt", { texto: "τ (instante del máximo)" }), el("dd", { texto: String(md.tau) })),
      el("div", {}, el("dt", { texto: `f′(t=${t0})` }), el("dd", { texto: f2(md.razon_cambio_t0[rid], 3) })),
      el("div", {}, el("dt", { texto: "Integral en [0, 10]" }), el("dd", { texto: f2(md.integral[rid], 2) }))));

  const barras = el("section", {}, el("h3", { texto: "Actividad simulada en los tres modelos" }),
    el("div", { class: "barras" }, ["A", "B", "C"].map((m) =>
      el("div", { class: "fila-barra" + (m === modelo ? " actual" : "") },
        el("span", { class: "etq", texto: m }),
        el("span", { class: "pista" }, el("span", { class: "relleno", style: `width:${(payload.modelos[m].actividad[rid] / 10) * 100}%;background:${COLOR_MODELO[m]}` })),
        el("span", { class: "val", texto: f2(payload.modelos[m].actividad[rid], 1) })))));

  const canvas = el("canvas", { class: "grafica", "aria-label": `Gráfica de la función temporal simulada de ${info.nombre}`, role: "img" });
  const selector = el("div", { class: "segmentos", role: "group", "aria-label": "Tipo de curva" },
    el("button", { type: "button", class: vistaCurva === "f" ? "activo" : "", texto: "f(t)", onclick: () => onVista && onVista("f") }),
    el("button", { type: "button", class: vistaCurva === "fp" ? "activo" : "", texto: "f′(t)", onclick: () => onVista && onVista("fp") }));
  const leyenda = el("div", { class: "leyenda-curvas" }, ["A", "B", "C"].map((m) =>
    el("span", {}, el("i", { style: `background:${COLOR_MODELO[m]}` }), `${m} (τ=${payload.modelos[m].tau})`)));
  const curvas = el("section", {}, el("div", { class: "titulo-con-control" }, el("h3", { texto: "Función temporal simulada" }), selector), canvas, leyenda,
    el("p", { class: "nota", texto: "El tiempo es una variable matemática, no segundos biológicos. Los puntos marcan el máximo (t = τ)." }));

  const conexiones = el("section", {}, el("h3", {}, "Conexiones de ", rid, " (matriz simulada, modelo ", modelo, ")"),
    el("div", { class: "barras" }, md.pesos_unicos.filter((p) => p.par.includes(rid)).map((p) => {
      const otra = p.par[0] === rid ? p.par[1] : p.par[0];
      return el("div", { class: "fila-barra" },
        el("span", { class: "etq largo", texto: `${rid}–${otra}` }),
        el("span", { class: "pista" }, el("span", { class: "relleno", style: `width:${p.peso * 100}%;background:${REGION_COLORS[otra]}` })),
        el("span", { class: "val", texto: f2(p.peso) }));
    })));

  const operaciones = el("section", {}, el("h3", { texto: "Operaciones matemáticas" }),
    md.operaciones[rid].map((op, i) => el("details", { class: "operacion", open: i === 2 ? "" : null },
      el("summary", {}, el("span", { texto: op.titulo }), el("b", { texto: op.resultado })),
      el("div", { class: "cuerpo-op" },
        el("p", { class: "formula", texto: op.formula }),
        el("p", { class: "sustitucion", texto: op.sustitucion }),
        el("p", { class: "nota", texto: op.explicacion })))));

  raiz.replaceChildren(cabecera, localizacion, datos, barras, curvas, conexiones, operaciones);

  const series = ["A", "B", "C"].map((m) => ({
    y: payload.modelos[m].curvas[rid][vistaCurva], color: COLOR_MODELO[m], destacada: m === modelo, guiones: m === "B" }));
  const marcadores = vistaCurva === "f"
    ? ["A", "B", "C"].map((m) => ({ x: payload.modelos[m].tau, y: payload.modelos[m].actividad[rid], color: COLOR_MODELO[m] }))
    : ["A", "B", "C"].map((m) => ({ x: payload.modelos[m].tau, y: 0, color: COLOR_MODELO[m] }));
  requestAnimationFrame(() => dibujarCurvas(canvas, payload.t, series, { marcadores, lineaVertical: t0, etiquetaY: vistaCurva === "f" ? "f(t)" : "f′(t)" }));
}
