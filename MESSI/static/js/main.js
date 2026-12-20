/**
 * main.js - Punto de entrada de MESSI.
 * Une: resultados del MCC (Flask /api/mcc) + recursos anatómicos + escena 3D + panel + cámara.
 */
import { crearEscena, REGION_COLORS } from "./brain.js";
import { pintarRegion, pintarResumen } from "./ui.js";
import { crearControlManos } from "./hands_control.js";

const $ = (id) => document.getElementById(id);
const estadoApp = { modelo: "A", region: null, vistaCurva: "f" };
let payload, assets, escena, manos;

function mostrarError(msg) {
  $("cargando").classList.add("oculto");
  const e = $("error-webgl");
  e.hidden = false;
  e.innerHTML = "";
  const h = document.createElement("h2"); h.textContent = "No se pudo iniciar MESSI";
  const p = document.createElement("p"); p.textContent = msg;
  e.append(h, p);
}

async function obtenerJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

function hayWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; }
}

// ------------------------------------------------------------------ panel
function actualizarPanel() {
  const raiz = $("panel-contenido");
  if (estadoApp.region) {
    pintarRegion(raiz, payload, assets, estadoApp.region, estadoApp.modelo, {
      vistaCurva: estadoApp.vistaCurva,
      onVista: (v) => { estadoApp.vistaCurva = v; actualizarPanel(); },
      onCerrar: () => escena.seleccionar(null),
    });
  } else {
    pintarResumen(raiz, payload, estadoApp.modelo);
  }
  for (const b of document.querySelectorAll(".btn-region")) b.classList.toggle("activo", b.dataset.region === estadoApp.region);
}

function construirListaRegiones() {
  const lista = $("lista-regiones");
  for (const rid of payload.meta.orden_regiones) {
    const info = payload.regiones[rid];
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn-region"; b.dataset.region = rid;
    b.style.setProperty("--color-region", REGION_COLORS[rid]);
    const chip = document.createElement("span"); chip.className = "chip"; chip.textContent = rid;
    const nombre = document.createElement("span"); nombre.className = "nombre"; nombre.textContent = `${info.nombre} (${info.nombre_corto})`;
    b.append(chip, nombre);
    b.addEventListener("click", () => escena.seleccionar(estadoApp.region === rid ? null : rid));
    lista.appendChild(b);
  }
}

// ------------------------------------------------------------------ cámara
const TEXTO_ESTADO = {
  apagada: ["apagada", "Cámara desactivada"], solicitando: ["espera", "Solicitando permiso…"], cargando: ["espera", "Cargando modelo de manos…"],
  "sin-mano": ["activa", "Cámara activa · sin mano"], mano: ["mano", "Cámara activa · mano detectada"],
  denegada: ["error", "Permiso de cámara denegado"], "no-soportada": ["error", "Cámara no disponible"], error: ["error", "Error de cámara"],
};
function configurarCamara() {
  manos = crearControlManos({
    video: $("video"), lienzoPrevia: $("vista-previa"),
    onEstado: ({ estado, mensaje, fps }) => {
      const [clase, texto] = TEXTO_ESTADO[estado] || ["apagada", estado];
      const p = $("estado-camara");
      p.className = `pastilla ${clase}`;
      $("texto-camara").textContent = texto + (estado === "mano" || estado === "sin-mano" ? (fps ? ` · ${fps} fps` : "") : "");
      p.title = mensaje || "";
      const encendida = ["solicitando", "cargando", "sin-mano", "mano"].includes(estado);
      $("btn-camara").classList.toggle("activo", encendida);
      $("btn-camara").setAttribute("aria-pressed", String(encendida));
      $("previa-camara").hidden = !(encendida && $("chk-previa").checked);
      if (["denegada", "error", "no-soportada"].includes(estado)) $("texto-camara").textContent = `${texto}: ${mensaje}`;
    },
    onMovimiento: (m) => aplicarGesto(m),
  });
  $("btn-camara").addEventListener("click", () => manos.alternar());
  const sens = () => manos.setConfig({
    sensitivityRotate: +$("rng-sens-rot").value, sensitivityZoom: +$("rng-sens-zoom").value, smoothing: +$("rng-suavizado").value });
  for (const id of ["rng-sens-rot", "rng-sens-zoom", "rng-suavizado"]) $(id).addEventListener("input", sens);
  $("sel-modelo-mano").addEventListener("change", (e) => manos.setModelo(+e.target.value));
  $("chk-previa").addEventListener("change", (e) => { manos.setVistaPrevia(e.target.checked); $("previa-camara").hidden = !(manos.activo && e.target.checked); });
}

function aplicarGesto({ dx, dy, zoom }) {
  if (dx || dy) escena.rotarPantalla(dx, dy);
  if (zoom !== 1) escena.zoomFactor(zoom);
}

// ------------------------------------------------------------------ controles convencionales
function conmutador(id, alCambiar) {
  const b = $(id);
  b.addEventListener("click", () => {
    const v = b.getAttribute("aria-pressed") !== "true";
    b.setAttribute("aria-pressed", String(v)); b.classList.toggle("activo", v);
    alCambiar(v);
  });
}
function configurarControles() {
  for (const b of document.querySelectorAll("[data-modelo]")) {
    b.addEventListener("click", () => {
      estadoApp.modelo = b.dataset.modelo;
      for (const x of document.querySelectorAll("[data-modelo]")) {
        const act = x === b; x.classList.toggle("activo", act); x.setAttribute("aria-checked", String(act));
      }
      escena.setModelo(estadoApp.modelo);
      actualizarPanel();
    });
  }
  $("btn-reset").addEventListener("click", () => { $("sel-vista").value = ""; escena.restablecer(); });
  $("sel-vista").addEventListener("change", (e) => { if (e.target.value) escena.irAVista(e.target.value); });
  conmutador("btn-conexiones", (v) => escena.setConexionesVisibles(v));
  conmutador("btn-hemi-izq", (v) => escena.setHemisferio("left", v));
  conmutador("btn-hemi-der", (v) => escena.setHemisferio("right", v));
  conmutador("btn-contexto", (v) => escena.setContexto(v));
  $("rng-opacidad").addEventListener("input", (e) => escena.setOpacidadCortex(+e.target.value));
  window.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, textarea")) return;
    if (e.key === "Escape") escena.seleccionar(null);
    else if (e.key === "r" || e.key === "R") escena.restablecer();
    else if (e.key === "c" || e.key === "C") $("btn-conexiones").click();
  });
}

// ------------------------------------------------------------------ arranque
async function iniciar() {
  try {
    if (!hayWebGL()) throw new Error("Tu navegador o equipo no tiene WebGL activo, necesario para el cerebro 3D.");
    $("texto-carga").textContent = "Cargando resultados del MCC y el cerebro 3D…";
    [payload, assets] = await Promise.all([obtenerJSON("/api/mcc"), obtenerJSON("/static/data/brain_assets.json")]);
    escena = crearEscena({
      contenedor: $("lienzo"), capaEtiquetas: $("etiquetas"), assets, payload,
      onSeleccion: (rid) => { estadoApp.region = rid; actualizarPanel(); },
    });
    construirListaRegiones();
    configurarControles();
    configurarCamara();
    actualizarPanel();
    $("cargando").classList.add("oculto");

    // ayudas de prueba y depuración (no se usan en el uso normal)
    window.__messi = {
      estado: () => ({ app: { ...estadoApp }, escena: escena.getEstado(), camara: manos.estado }),
      escena, manos, payload, assets,
      aplicarGesto,
    };
  } catch (e) {
    console.error(e);
    mostrarError(e.message || String(e));
  }
}
iniciar();
