/**
 * gestures.js - Interpretación de gestos de mano para controlar la cámara 3D de MESSI.
 *
 * Es lógica pura (sin DOM, sin cámara): recibe los 21 puntos de la mano que entrega
 * MediaPipe Hands y devuelve movimientos suaves. Así se puede probar con datos
 * sintéticos (tests/test_gestures.mjs).
 *
 * La cámara se usa SOLO para controlar la interfaz: no mide actividad cerebral, no
 * analiza personas y no genera información neurocientífica.
 *
 * Gestos:
 *   - Mano que se mueve lateralmente  -> rotar el cerebro en horizontal.
 *   - Mano que sube o baja            -> cambiar el ángulo de visualización.
 *   - Pinza (acercar pulgar e índice) -> acercar la cámara.  Separarlos -> alejarla.
 *   - Mano estable                    -> sin movimiento (zona muerta + suavizado).
 *
 * Convenciones de la salida de process():
 *   dx   (rad) > 0: la superficie del cerebro se mueve hacia la derecha de la pantalla.
 *   dy   (rad) > 0: la superficie se mueve hacia abajo.
 *   zoom (factor multiplicativo de la distancia de cámara): < 1 acerca, > 1 aleja.
 */

export const DEFAULTS = {
  rotateGain: 4.2,      // rad por unidad de ancho de imagen recorrida por la mano
  zoomGain: 1.4,        // sensibilidad de la pinza (exponente por unidad de apertura relativa)
  smoothing: 0.45,      // 0..1: peso de la muestra nueva (menor = más suave)
  deadzoneMove: 0.0035, // desplazamiento por fotograma ignorado (ruido de la mano)
  deadzonePinch: 0.012, // cambio de apertura por fotograma ignorado
  maxAngle: 0.12,       // límite de rotación por fotograma (evita saltos bruscos)
  maxZoomStep: 0.08,    // límite del cambio relativo de distancia por fotograma
  zoomLockMs: 180,      // tras una pinza, se bloquea la rotación este tiempo
  idleMs: 350,          // tiempo sin movimiento para declarar "mano estable"
  sensitivityRotate: 1, // multiplicadores configurables desde la interfaz
  sensitivityZoom: 1,
};

const PALMA = [0, 5, 9, 13, 17]; // muñeca y base de los dedos
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

/** Umbral suave: ignora |d| <= dz y resta el umbral para que no haya saltos. */
export function suave(d, dz) {
  const a = Math.abs(d);
  return a <= dz ? 0 : Math.sign(d) * (a - dz);
}

export class GestureController {
  constructor(cfg = {}) {
    this.cfg = { ...DEFAULTS, ...cfg };
    this.reset();
  }

  setConfig(parche) {
    Object.assign(this.cfg, parche);
  }

  reset() {
    this.sm = null;          // estado suavizado {cx, cy, pinch}
    this.zoomHasta = -Infinity;
    this.quietoDesde = null;
    this.estado = "sin-mano";
  }

  /**
   * @param {Array<{x:number,y:number,z?:number}>|null} lm  21 puntos normalizados (0..1), imagen sin espejar
   * @param {number} tMs marca de tiempo en milisegundos
   */
  process(lm, tMs) {
    const salida = (dx, dy, zoom, estado) => {
      this.estado = estado;
      return { dx, dy, zoom, estado };
    };
    if (!lm || lm.length < 21) {
      this.reset();
      return salida(0, 0, 1, "sin-mano");
    }
    const c = this.cfg;

    // posición de la palma (con espejo, como se ve en pantalla) y apertura de la pinza
    let cx = 0, cy = 0;
    for (const i of PALMA) { cx += lm[i].x; cy += lm[i].y; }
    cx = 1 - cx / PALMA.length;
    cy = cy / PALMA.length;
    const palma = Math.max(dist(lm[0], lm[9]), 1e-6);   // tamaño de la mano: hace el gesto independiente de la distancia a la cámara
    const pinch = dist(lm[4], lm[8]) / palma;

    if (!this.sm) {                                      // primer fotograma: solo fija la referencia (sin saltos)
      this.sm = { cx, cy, pinch };
      this.quietoDesde = tMs;
      return salida(0, 0, 1, "estable");
    }

    // suavizado exponencial
    const a = clamp(c.smoothing, 0.05, 1);
    const nuevo = {
      cx: this.sm.cx + a * (cx - this.sm.cx),
      cy: this.sm.cy + a * (cy - this.sm.cy),
      pinch: this.sm.pinch + a * (pinch - this.sm.pinch),
    };
    const ddx = nuevo.cx - this.sm.cx;
    const ddy = nuevo.cy - this.sm.cy;
    const ddp = nuevo.pinch - this.sm.pinch;
    this.sm = nuevo;

    // 1) pinza -> zoom
    let zoom = 1;
    const dp = suave(ddp, c.deadzonePinch);
    if (dp !== 0) {
      const paso = clamp(dp * c.zoomGain * c.sensitivityZoom, -c.maxZoomStep, c.maxZoomStep);
      zoom = Math.exp(paso);            // pinza que se cierra (dp<0) -> factor < 1 -> acerca
      this.zoomHasta = tMs + c.zoomLockMs;
    }

    // 2) movimiento de la mano -> rotación (se bloquea durante la pinza)
    let dx = 0, dy = 0;
    if (tMs >= this.zoomHasta) {
      dx = clamp(suave(ddx, c.deadzoneMove) * c.rotateGain * c.sensitivityRotate, -c.maxAngle, c.maxAngle);
      dy = clamp(suave(ddy, c.deadzoneMove) * c.rotateGain * c.sensitivityRotate, -c.maxAngle, c.maxAngle);
    }

    const hayMovimiento = dx !== 0 || dy !== 0 || zoom !== 1;
    if (hayMovimiento) {
      this.quietoDesde = null;
      return salida(dx, dy, zoom, zoom !== 1 ? "zoom" : "rotando");
    }
    if (this.quietoDesde === null) this.quietoDesde = tMs;
    return salida(0, 0, 1, tMs - this.quietoDesde >= c.idleMs ? "estable" : "rotando");
  }
}
