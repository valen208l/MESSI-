/**
 * hands_control.js - Control opcional del cerebro mediante la cámara y MediaPipe Hands.
 *
 * Privacidad y alcance:
 *   - La cámara se usa EXCLUSIVAMENTE para controlar la interfaz con gestos de la mano.
 *   - Todo se procesa localmente en el navegador (MediaPipe corre en WebAssembly);
 *     no se envía video ni imágenes a ningún servidor.
 *   - No mide actividad cerebral, no analiza personas y no genera información neurocientífica.
 *
 * Estados: apagada | solicitando | cargando | sin-mano | mano | denegada | no-soportada | error
 */
import { GestureController } from "./gestures.js";

const RUTA_MEDIAPIPE = "/static/vendor/mediapipe/hands/";
const CONEXIONES_MANO = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17],
];

function cargarScript(src) {
  return new Promise((resolve, reject) => {
    if (window.Hands) return resolve();
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error(`No se pudo cargar ${src}`));
    document.head.appendChild(s);
  });
}

export function crearControlManos({ video, lienzoPrevia, onEstado, onMovimiento, configGestos = {} }) {
  const gestos = new GestureController(configGestos);
  let estado = "apagada";
  let mensaje = "";
  let activo = false;
  let flujo = null;
  let manos = null;
  let raf = 0;
  let ultimoTiempoVideo = -1;
  let modeloComplejidad = 0;     // 0 = rápido (lite), 1 = preciso (full)
  let vistaPreviaVisible = true;
  let fps = 0, ultimoFps = performance.now(), cuentaFps = 0;
  const ctx = lienzoPrevia.getContext("2d");

  function fijarEstado(nuevo, msg = "") {
    if (nuevo === estado && msg === mensaje) return;
    estado = nuevo; mensaje = msg;
    if (onEstado) onEstado({ estado, mensaje });
  }

  function dibujarPrevia(imagen, lm) {
    const w = lienzoPrevia.width, h = lienzoPrevia.height;
    ctx.save();
    ctx.clearRect(0, 0, w, h);
    if (imagen) {
      ctx.translate(w, 0); ctx.scale(-1, 1);            // espejo, como un espejo real
      ctx.globalAlpha = 0.85;
      ctx.drawImage(imagen, 0, 0, w, h);
      ctx.globalAlpha = 1;
    }
    ctx.restore();
    if (!lm) return;
    ctx.lineWidth = 2; ctx.strokeStyle = "rgba(127,245,255,0.9)"; ctx.fillStyle = "#ffffff";
    for (const [a, b] of CONEXIONES_MANO) {
      ctx.beginPath();
      ctx.moveTo((1 - lm[a].x) * w, lm[a].y * h);
      ctx.lineTo((1 - lm[b].x) * w, lm[b].y * h);
      ctx.stroke();
    }
    for (const p of lm) { ctx.beginPath(); ctx.arc((1 - p.x) * w, p.y * h, 2.2, 0, 7); ctx.fill(); }
  }

  function procesarLandmarks(lm, tMs) {
    const salida = gestos.process(lm, tMs);
    if (lm) fijarEstado("mano"); else if (estado === "mano") fijarEstado("sin-mano");
    if (lm && onMovimiento) onMovimiento(salida);
    return salida;
  }

  function alResultados(res) {
    cuentaFps++;
    const ahora = performance.now();
    if (ahora - ultimoFps > 1000) { fps = cuentaFps; cuentaFps = 0; ultimoFps = ahora; if (onEstado) onEstado({ estado, mensaje, fps }); }
    const lm = res.multiHandLandmarks && res.multiHandLandmarks.length ? res.multiHandLandmarks[0] : null;
    if (vistaPreviaVisible) dibujarPrevia(res.image, lm);
    procesarLandmarks(lm, ahora);
  }

  async function bucle() {
    if (!activo) return;
    if (video.readyState >= 2 && video.currentTime !== ultimoTiempoVideo) {
      ultimoTiempoVideo = video.currentTime;
      try { await manos.send({ image: video }); } catch (e) { fijarEstado("error", "Error al procesar el video: " + e.message); detener(); return; }
    }
    raf = requestAnimationFrame(bucle);
  }

  async function iniciar() {
    if (activo) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      fijarEstado("no-soportada", "Este navegador no permite acceder a la cámara (se requiere HTTPS o localhost).");
      return;
    }
    fijarEstado("solicitando", "Esperando el permiso de la cámara…");
    try {
      flujo = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" }, audio: false });
    } catch (e) {
      const denegado = e && (e.name === "NotAllowedError" || e.name === "SecurityError");
      fijarEstado(denegado ? "denegada" : "error",
        denegado ? "Permiso de cámara denegado. El control con ratón sigue funcionando." : `No se pudo abrir la cámara (${e && e.name}).`);
      return;
    }
    activo = true;
    video.srcObject = flujo;
    try { await video.play(); } catch (_) { /* el navegador reproducirá al tener datos */ }
    fijarEstado("cargando", "Cargando el modelo de reconocimiento de manos…");
    try {
      await cargarScript(RUTA_MEDIAPIPE + "hands.js");
      manos = new window.Hands({ locateFile: (archivo) => RUTA_MEDIAPIPE + archivo });
      manos.setOptions({ maxNumHands: 1, modelComplexity: modeloComplejidad, minDetectionConfidence: 0.6, minTrackingConfidence: 0.5, selfieMode: false });
      manos.onResults(alResultados);
      await manos.initialize();
    } catch (e) {
      fijarEstado("error", "No se pudo cargar MediaPipe: " + e.message);
      detener();
      return;
    }
    if (!activo) return;                                   // se apagó mientras cargaba
    gestos.reset();
    fijarEstado("sin-mano", "Muestra una mano frente a la cámara.");
    raf = requestAnimationFrame(bucle);
  }

  function detener() {
    activo = false;
    cancelAnimationFrame(raf);
    if (flujo) { flujo.getTracks().forEach((t) => t.stop()); flujo = null; }
    video.srcObject = null;
    if (manos) { try { manos.close(); } catch (_) { /* ignorar */ } manos = null; }
    ultimoTiempoVideo = -1;
    gestos.reset();
    ctx.clearRect(0, 0, lienzoPrevia.width, lienzoPrevia.height);
    if (estado !== "denegada" && estado !== "error" && estado !== "no-soportada") fijarEstado("apagada");
  }

  return {
    iniciar, detener,
    alternar() { return activo ? (detener(), Promise.resolve()) : iniciar(); },
    get activo() { return activo; },
    get estado() { return { estado, mensaje, fps }; },
    setConfig(parche) { gestos.setConfig(parche); },
    setVistaPrevia(v) { vistaPreviaVisible = !!v; if (!v) ctx.clearRect(0, 0, lienzoPrevia.width, lienzoPrevia.height); },
    async setModelo(complejidad) {                          // 0 = rápido, 1 = preciso
      modeloComplejidad = complejidad;
      if (activo) { detener(); await iniciar(); }
    },
    /** Para pruebas: procesa puntos de mano sintéticos como si vinieran de la cámara. */
    inyectarLandmarks(lm, tMs = performance.now()) { return procesarLandmarks(lm, tMs); },
  };
}
