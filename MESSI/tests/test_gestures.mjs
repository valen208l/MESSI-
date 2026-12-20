// Pruebas del módulo de gestos con datos sintéticos (sin cámara).  Ejecutar: node tests/test_gestures.mjs
import assert from "node:assert/strict";
import { GestureController, suave, DEFAULTS } from "../static/js/gestures.js";

/** Mano sintética: centro (cx, cy) en coordenadas de imagen sin espejar y apertura relativa de la pinza. */
function mano(cx, cy, pinchRel = 0.8, palma = 0.18) {
  const lm = Array.from({ length: 21 }, () => ({ x: cx, y: cy, z: 0 }));
  lm[0] = { x: cx, y: cy + palma / 2 };
  lm[9] = { x: cx, y: cy - palma / 2 };
  lm[5] = { x: cx - 0.04, y: cy - 0.02 };
  lm[13] = { x: cx + 0.03, y: cy - 0.06 };
  lm[17] = { x: cx + 0.06, y: cy - 0.02 };
  lm[4] = { x: cx - 0.05, y: cy - 0.1 };
  lm[8] = { x: cx - 0.05 + pinchRel * palma, y: cy - 0.1 };
  return lm;
}
const ok = (nombre) => console.log("  ok  -", nombre);
let t = 0;
const paso = (g, lm) => g.process(lm, (t += 33));   // ~30 fotogramas por segundo

// 0. zona muerta suave
assert.equal(suave(0.002, 0.0035), 0);
assert.ok(Math.abs(suave(0.0045, 0.0035) - 0.001) < 1e-12);
assert.ok(Math.abs(suave(-0.0045, 0.0035) + 0.001) < 1e-12);
ok("umbral suave (sin saltos en el borde de la zona muerta)");

// 1. el primer fotograma fija la referencia y no mueve nada
let g = new GestureController();
let r = paso(g, mano(0.5, 0.5));
assert.deepEqual([r.dx, r.dy, r.zoom], [0, 0, 1]);
ok("primer fotograma: sin movimiento");

// 2. movimiento lateral. En la imagen cruda, mover la mano hacia la derecha del usuario baja x (efecto espejo).
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5));
let sumDx = 0, sumDy = 0;
for (let i = 1; i <= 15; i++) { r = paso(g, mano(0.5 - 0.012 * i, 0.5)); sumDx += r.dx; sumDy += r.dy; }
assert.ok(sumDx > 0.2, `dx acumulado esperado > 0.2, fue ${sumDx}`);
assert.ok(Math.abs(sumDy) < 1e-9, "no debe haber rotación vertical");
ok(`mano a la derecha del usuario -> dx>0 (acumulado ${sumDx.toFixed(2)} rad)`);

g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5));
sumDx = 0;
for (let i = 1; i <= 15; i++) { r = paso(g, mano(0.5 + 0.012 * i, 0.5)); sumDx += r.dx; }
assert.ok(sumDx < -0.2);
ok(`mano a la izquierda -> dx<0 (acumulado ${sumDx.toFixed(2)} rad)`);

// 3. movimiento vertical (y de imagen aumenta al bajar la mano)
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.4));
sumDy = 0; sumDx = 0;
for (let i = 1; i <= 15; i++) { r = paso(g, mano(0.5, 0.4 + 0.012 * i)); sumDy += r.dy; sumDx += r.dx; }
assert.ok(sumDy > 0.2 && Math.abs(sumDx) < 1e-9);
ok(`mano hacia abajo -> dy>0 (acumulado ${sumDy.toFixed(2)} rad)`);

// 4. pinza: cerrar acerca (zoom<1), abrir aleja (zoom>1)
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5, 1.0));
let prod = 1;
for (let i = 1; i <= 12; i++) { r = paso(g, mano(0.5, 0.5, 1.0 - 0.06 * i)); prod *= r.zoom; }
assert.ok(prod < 0.8, `cerrar la pinza debe acercar (producto ${prod})`);
ok(`pinza que se cierra -> zoom<1 (factor total ${prod.toFixed(2)})`);
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5, 0.2));
prod = 1;
for (let i = 1; i <= 12; i++) { r = paso(g, mano(0.5, 0.5, 0.2 + 0.06 * i)); prod *= r.zoom; }
assert.ok(prod > 1.2);
ok(`pinza que se abre -> zoom>1 (factor total ${prod.toFixed(2)})`);

// 5. mano estable con ruido pequeño: ninguna salida y estado "estable"
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5));
let movimientos = 0;
let rng = 12345; const ruido = (a) => { rng = (rng * 1664525 + 1013904223) % 4294967296; return ((rng / 4294967296) - 0.5) * 2 * a; };
for (let i = 0; i < 60; i++) {
  r = paso(g, mano(0.5 + ruido(0.0012), 0.5 + ruido(0.0012), 0.8 + ruido(0.004)));
  if (r.dx !== 0 || r.dy !== 0 || r.zoom !== 1) movimientos++;
}
assert.equal(movimientos, 0, `la mano estable no debe mover nada (hubo ${movimientos} fotogramas con movimiento)`);
assert.equal(r.estado, "estable");
ok("mano estable con ruido: sin movimiento y estado 'estable'");

// 6. pérdida y recuperación de la mano: sin salto
g = new GestureController(); t = 0; paso(g, mano(0.3, 0.5));
for (let i = 0; i < 5; i++) paso(g, mano(0.3 + 0.01 * i, 0.5));
r = paso(g, null);
assert.deepEqual([r.dx, r.dy, r.zoom, r.estado], [0, 0, 1, "sin-mano"]);
r = paso(g, mano(0.8, 0.2));   // reaparece lejos: no debe haber salto
assert.deepEqual([r.dx, r.dy, r.zoom], [0, 0, 1]);
ok("pérdida de la mano: se reinicia y no hay saltos al reaparecer");

// 7. durante la pinza se bloquea la rotación aunque la palma se desplace
g = new GestureController(); t = 0; paso(g, mano(0.5, 0.5, 1.0));
let rotDuranteZoom = 0;
for (let i = 1; i <= 6; i++) {
  r = paso(g, mano(0.5 - 0.01 * i, 0.5, 1.0 - 0.08 * i));
  if (r.estado === "zoom" && (r.dx !== 0 || r.dy !== 0)) rotDuranteZoom++;
}
assert.equal(rotDuranteZoom, 0);
ok("durante el zoom no se rota (sin conflictos entre gestos)");

// 8. límite por fotograma: un salto brusco no produce giros bruscos
g = new GestureController(); t = 0; paso(g, mano(0.9, 0.5));
r = paso(g, mano(0.1, 0.5));
assert.ok(Math.abs(r.dx) <= DEFAULTS.maxAngle + 1e-12);
ok(`salto brusco limitado a ${DEFAULTS.maxAngle} rad por fotograma (dx=${r.dx.toFixed(3)})`);

// 9. la sensibilidad escala la respuesta
const acumulado = (sens) => {
  const gg = new GestureController({ sensitivityRotate: sens }); t = 0; gg.process(mano(0.5, 0.5), 0);
  let s = 0; for (let i = 1; i <= 10; i++) s += gg.process(mano(0.5 - 0.006 * i, 0.5), 33 * i).dx; return s;
};
const s1 = acumulado(1), s2 = acumulado(2);
assert.ok(s2 > 1.6 * s1, `sensibilidad x2 debería casi duplicar (${s1.toFixed(3)} -> ${s2.toFixed(3)})`);
ok(`la sensibilidad escala la respuesta (${s1.toFixed(3)} -> ${s2.toFixed(3)})`);

// 10. suavidad: sin cambios bruscos entre fotogramas consecutivos en un movimiento sostenido
g = new GestureController(); t = 0; paso(g, mano(0.7, 0.5));
let previo = 0, maxSalto = 0;
for (let i = 1; i <= 25; i++) { r = paso(g, mano(0.7 - 0.01 * i, 0.5)); maxSalto = Math.max(maxSalto, Math.abs(r.dx - previo)); previo = r.dx; }
assert.ok(maxSalto < 0.06, `salto máximo entre fotogramas ${maxSalto}`);
ok(`movimiento sostenido suave (cambio máximo entre fotogramas ${maxSalto.toFixed(3)} rad)`);

console.log("\nTodas las pruebas de gestos pasaron.");
