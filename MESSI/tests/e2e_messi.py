#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pruebas de extremo a extremo de MESSI en un navegador Chromium real (headless, WebGL por software).

Qué comprueban:
  - carga sin errores, escena 3D renderizando, datos del MCC desde Flask
  - rotación y zoom con el ratón, restablecer, vistas predefinidas
  - selección de las cuatro regiones (clic en 3D, etiquetas, lista, Esc)
  - cambio de modelo A/B/C y actualización de las conexiones
  - conexiones, hemisferios, contexto y opacidad
  - cámara: flujo de permiso denegado (el ratón sigue funcionando), cámara simulada +
    carga real de MediaPipe, y gestos inyectados con manos sintéticas

Qué NO pueden comprobar: el reconocimiento de una mano real frente a una cámara real.

Uso:   python tests/e2e_messi.py [URL]      (por defecto http://127.0.0.1:5055)
"""
import json
import os
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5055"
CAPTURAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capturas")
os.makedirs(CAPTURAS, exist_ok=True)
ARGS_GL = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
ARGS_CAMARA = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]

resultados = []


def prueba(nombre, condicion, detalle=""):
    resultados.append((nombre, bool(condicion), detalle))
    print(f"  {'OK   ' if condicion else 'FALLA'} {nombre}" + (f"  [{detalle}]" if detalle else ""), flush=True)


def estado(pg):
    return pg.evaluate("window.__messi.estado()")


def esperar(pg, ms=700):
    pg.wait_for_timeout(ms)


def abrir(p, args, permisos=None, ancho=1440, alto=860):
    nav = p.chromium.launch(args=ARGS_GL + args)
    ctx = nav.new_context(viewport={"width": ancho, "height": alto}, permissions=permisos or [])
    pg = ctx.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.goto(URL)
    pg.wait_for_function("window.__messi", timeout=60000)
    esperar(pg, 1500)
    return nav, pg, errores


def arrastrar(pg, x0, y0, x1, y1, pasos=12):
    pg.mouse.move(x0, y0); pg.mouse.down()
    pg.mouse.move(x1, y1, steps=pasos); pg.mouse.up()


def mano(cx, cy, pinch=0.8, palma=0.18):
    """Mano sintética (21 puntos) con el centro en (cx, cy) y apertura relativa de la pinza."""
    lm = [{"x": cx, "y": cy, "z": 0} for _ in range(21)]
    lm[0] = {"x": cx, "y": cy + palma / 2}
    lm[9] = {"x": cx, "y": cy - palma / 2}
    lm[5] = {"x": cx - 0.04, "y": cy - 0.02}
    lm[13] = {"x": cx + 0.03, "y": cy - 0.06}
    lm[17] = {"x": cx + 0.06, "y": cy - 0.02}
    lm[4] = {"x": cx - 0.05, "y": cy - 0.1}
    lm[8] = {"x": cx - 0.05 + pinch * palma, "y": cy - 0.1}
    return lm


def main():
    with urllib.request.urlopen(URL + "/api/mcc") as r:
        api = json.load(r)

    with sync_playwright() as p:
        # ================================================================ 1. carga
        print("\n[1] Carga y render")
        nav, pg, errores = abrir(p, [])
        e0 = estado(pg)
        prueba("Se carga sin errores de JavaScript", not errores, "; ".join(errores)[:200])
        prueba("WebGL activo", "WebGL" in e0["escena"]["renderer"], e0["escena"]["renderer"])
        c1 = estado(pg)["escena"]["cuadros"]; esperar(pg, 600); c2 = estado(pg)["escena"]["cuadros"]
        prueba("La escena se dibuja de forma continua", c2 > c1, f"{c1} -> {c2} cuadros")
        prueba("Hay 12 tubos de conexión (6 pares x 2 hemisferios)", len(e0["escena"]["tubos"]) == 12)
        prueba("Se muestran los datos del MCC en el panel", "Escenario hipotético A" in pg.inner_text("#panel-contenido"))
        pg.screenshot(path=os.path.join(CAPTURAS, "01_inicio.png"))

        # ================================================================ 2. ratón: rotar y zoom
        print("\n[2] Ratón: rotación y zoom")
        a0 = estado(pg)["escena"]["camara"]
        arrastrar(pg, 600, 420, 760, 420); esperar(pg)
        a1 = estado(pg)["escena"]["camara"]
        prueba("Arrastre horizontal rota el cerebro (acimut)", abs(a1["azimutGrados"] - a0["azimutGrados"]) > 5,
               f"{a0['azimutGrados']} -> {a1['azimutGrados']}")
        arrastrar(pg, 600, 420, 600, 520); esperar(pg)
        a2 = estado(pg)["escena"]["camara"]
        prueba("Arrastre vertical cambia el ángulo de visualización (polar)", abs(a2["polarGrados"] - a1["polarGrados"]) > 3,
               f"{a1['polarGrados']} -> {a2['polarGrados']}")
        pg.mouse.move(600, 420)
        def distancia(): return estado(pg)["escena"]["camara"]["distancia"]
        def rueda(dy):
            antes = distancia(); pg.mouse.wheel(0, dy)
            try: pg.wait_for_function("(a) => window.__messi.estado().escena.camara.distancia !== a", arg=antes, timeout=5000)
            except Exception: pass
            return distancia()
        d0 = distancia(); d1 = rueda(-400); d2 = rueda(900)
        prueba("La rueda hacia adelante acerca", d1 < d0, f"{d0} -> {d1}")
        prueba("La rueda hacia atrás aleja", d2 > d1, f"{d1} -> {d2}")
        for _ in range(12): pg.mouse.wheel(0, -600); pg.wait_for_timeout(60)
        esperar(pg)
        prueba("El zoom tiene un límite mínimo", estado(pg)["escena"]["camara"]["distancia"] >= 89.9,
               str(estado(pg)["escena"]["camara"]["distancia"]))
        pg.screenshot(path=os.path.join(CAPTURAS, "02_rotado_y_zoom.png"))

        # ================================================================ 3. restablecer y vistas
        print("\n[3] Restablecer y vistas")
        pg.click("#btn-reset"); esperar(pg, 1400)
        r = estado(pg)["escena"]["camara"]
        prueba("Restablecer vuelve a la posición inicial", abs(r["distancia"] - 315) < 2 and abs(r["azimutGrados"] - a0["azimutGrados"]) < 1.5,
               f"dist {r['distancia']}, acimut {r['azimutGrados']}")
        pg.select_option("#sel-vista", "superior"); esperar(pg, 1400)
        r = estado(pg)["escena"]["camara"]
        prueba("La vista superior mira desde arriba", r["polarGrados"] < 8, f"polar {r['polarGrados']}")
        pg.select_option("#sel-vista", "frontal"); esperar(pg, 1400)
        r = estado(pg)["escena"]["camara"]
        prueba("La vista frontal mira desde adelante", r["posicion"][1] > 250, f"y {r['posicion'][1]}")
        pg.click("#btn-reset"); esperar(pg, 1400)

        # ================================================================ 4. selección de regiones
        print("\n[4] Selección de regiones")
        pg.select_option("#sel-vista", "izquierda"); esperar(pg, 1400)
        for rid in ["Am", "H", "Cg", "P"]:
            pg.click(f"#lista-regiones [data-region='{rid}']"); esperar(pg, 400)
            s = estado(pg)
            txt = pg.evaluate("document.getElementById('panel-contenido').textContent")
            info = api["regiones"][rid]
            prueba(f"{rid}: se selecciona desde la lista y el panel muestra su nombre y abreviatura",
                   s["escena"]["seleccionada"] == rid and info["nombre"] in txt and f"Abreviatura MCC: {rid}" in txt)
            n_ops = pg.locator("#panel-contenido details.operacion").count()
            prueba(f"{rid}: el panel ofrece sus 6 operaciones matemáticas", n_ops == 6, f"{n_ops}")
            vals = api["modelos"]["A"]["operaciones"][rid]
            prueba(f"{rid}: los números del panel coinciden con los de Python",
                   all(op["sustitucion"] in txt for op in vals), "")
        pg.screenshot(path=os.path.join(CAPTURAS, "03_region_seleccionada.png"))
        pg.keyboard.press("Escape"); esperar(pg, 300)
        prueba("Esc deselecciona", estado(pg)["escena"]["seleccionada"] is None)

        # clic directo sobre el cerebro (selección por rayo en 3D)
        pg.select_option("#sel-vista", "izquierda"); esperar(pg, 1400)
        for rid, hemi in [("Am", "L"), ("H", "L")]:
            pos = pg.evaluate(f"window.__messi.escena.proyectarMarcador('{rid}','{hemi}')")
            pg.mouse.click(pos["x"], pos["y"]); esperar(pg, 400)
            prueba(f"Clic en 3D sobre el marcador de {rid} lo selecciona", estado(pg)["escena"]["seleccionada"] == rid,
                   f"x={pos['x']:.0f}, y={pos['y']:.0f}")
        pg.mouse.click(1000 - 700 + 650, 700 - 640 + 300)   # zona vacía
        esperar(pg, 300)
        # etiqueta HTML del marcador
        pg.keyboard.press("Escape")
        caja = pg.locator(".etiqueta-region:visible").first.bounding_box()
        pg.mouse.click(caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2); esperar(pg, 400)
        prueba("Clic en una etiqueta flotante selecciona su región", estado(pg)["escena"]["seleccionada"] is not None,
               str(estado(pg)["escena"]["seleccionada"]))
        pg.keyboard.press("Escape")

        # ================================================================ 5. modelos y conexiones
        print("\n[5] Modelos A/B/C y red de conectividad")
        def radio_par(par, hemi="L"):
            return next(t["radio"] for t in estado(pg)["escena"]["tubos"] if t["par"] == par and t["hemi"] == hemi)
        esperados = {}
        for m in ["A", "B", "C"]:
            pg.click(f"[data-modelo='{m}']"); esperar(pg, 500)
            s = estado(pg)
            pesos = {"-".join(x["par"]): x["peso"] for x in api["modelos"][m]["pesos_unicos"]}
            tubos = s["escena"]["tubos"]
            coincide = all(abs(t["peso"] - pesos[t["par"]]) < 1e-9 for t in tubos)
            prueba(f"Modelo {m}: la red usa la matriz de conectividad del MCC", s["app"]["modelo"] == m and coincide and len(tubos) == 12)
            esperados[m] = radio_par("P-Am")
            prueba(f"Modelo {m}: el panel muestra '{api['modelos'][m]['etiqueta']}'", api["modelos"][m]["etiqueta"] in pg.inner_text("#panel-contenido"))
        prueba("El grosor del tubo P–Am refleja los pesos (A 0.40 > B 0.35; C 0.50 > A)",
               esperados["C"] > esperados["A"] > esperados["B"], str(esperados))
        pg.click("[data-modelo='B']"); esperar(pg, 400)
        pg.click("#btn-conexiones"); esperar(pg, 300)
        prueba("El botón oculta las conexiones", estado(pg)["escena"]["conexionesVisibles"] is False)
        pg.screenshot(path=os.path.join(CAPTURAS, "04_sin_conexiones.png"))
        pg.keyboard.press("c"); esperar(pg, 300)
        prueba("La tecla C las vuelve a mostrar", estado(pg)["escena"]["conexionesVisibles"] is True)

        # ================================================================ 6. hemisferios, contexto, opacidad
        print("\n[6] Hemisferios, contexto y opacidad")
        pg.click("#btn-hemi-izq"); esperar(pg, 300)
        prueba("Se puede ocultar el hemisferio izquierdo", estado(pg)["escena"]["hemisferios"]["izquierdo"] is False)
        pg.select_option("#sel-vista", "derecha"); esperar(pg, 1400)
        pg.click("#lista-regiones [data-region='Cg']"); esperar(pg, 500)
        pg.screenshot(path=os.path.join(CAPTURAS, "05_vista_medial_cingulada.png"))
        pg.click("#btn-hemi-izq"); pg.click("#btn-hemi-der"); esperar(pg, 300)
        prueba("Se puede ocultar el hemisferio derecho", estado(pg)["escena"]["hemisferios"]["derecho"] is False)
        pg.click("#btn-hemi-der")
        pg.click("#btn-contexto"); esperar(pg, 200)
        prueba("Se puede ocultar el cerebelo y el tronco", estado(pg)["escena"]["contexto"] is False)
        pg.click("#btn-contexto")
        pg.fill("#rng-opacidad", "0.3"); esperar(pg, 200)
        prueba("El control de opacidad actualiza el cerebro", abs(estado(pg)["escena"]["opacidad"] - 0.3) < 1e-6)
        pg.keyboard.press("Escape"); pg.click("#btn-reset"); esperar(pg, 1200)
        nav.close()

        # ================================================================ 7. cámara denegada
        print("\n[7] Cámara: permiso no concedido (la app debe seguir funcionando con ratón)")
        nav, pg, errores = abrir(p, [])
        pg.click("#btn-camara"); esperar(pg, 1500)
        s = estado(pg)["camara"]
        prueba("Sin cámara disponible/permitida se informa el error", s["estado"] in ("denegada", "error", "no-soportada"), f"estado={s['estado']}: {s['mensaje'][:80]}")
        prueba("El indicador de cámara refleja el problema", "error" in pg.get_attribute("#estado-camara", "class"))
        a0 = estado(pg)["escena"]["camara"]["azimutGrados"]
        arrastrar(pg, 600, 420, 760, 420); esperar(pg)
        prueba("El ratón sigue funcionando sin cámara", abs(estado(pg)["escena"]["camara"]["azimutGrados"] - a0) > 5)
        nav.close()

        # ================================================================ 8. cámara simulada + MediaPipe real
        print("\n[8] Cámara simulada: carga real de MediaPipe y gestos con manos sintéticas")
        nav, pg, errores = abrir(p, ARGS_CAMARA, permisos=["camera"])
        pg.click("#btn-camara")
        t0 = time.time(); estado_final = None
        while time.time() - t0 < 150:
            estado_final = estado(pg)["camara"]
            if estado_final["estado"] in ("sin-mano", "mano", "error", "denegada"): break
            pg.wait_for_timeout(500)
        prueba("MediaPipe Hands se carga y la cámara queda activa", estado_final["estado"] in ("sin-mano", "mano"),
               f"estado={estado_final['estado']} {estado_final['mensaje'][:100]} (t={time.time() - t0:.0f}s)")
        esperar(pg, 3000)
        cam = estado(pg)["camara"]
        prueba("El flujo de video se procesa (fps > 0)", cam.get("fps", 0) and cam["fps"] > 0, f"fps={cam.get('fps')}")
        prueba("El indicador muestra cámara activa", "activa" in pg.get_attribute("#estado-camara", "class") or "mano" in pg.get_attribute("#estado-camara", "class"))
        prueba("La vista previa de la cámara es visible", pg.is_visible("#previa-camara"))
        pg.screenshot(path=os.path.join(CAPTURAS, "06_camara_activa.png"))

        # gestos con manos sintéticas inyectadas (misma ruta de código que usa MediaPipe)
        def inyectar(frames):
            pg.evaluate("""(frames) => { let t = performance.now();
                for (const lm of frames) { t += 33; window.__messi.manos.inyectarLandmarks(lm, t); } }""", frames)
            esperar(pg, 200)
        pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")     # reinicia el estado de gestos
        base = estado(pg)["escena"]["camara"]
        inyectar([mano(0.5, 0.5)] + [mano(0.5 - 0.012 * i, 0.5) for i in range(1, 16)])
        g1 = estado(pg)["escena"]["camara"]
        prueba("Gesto: mano a la derecha rota el cerebro en horizontal", abs(g1["azimutGrados"] - base["azimutGrados"]) > 5 and abs(g1["polarGrados"] - base["polarGrados"]) < 0.5,
               f"acimut {base['azimutGrados']} -> {g1['azimutGrados']}")
        pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")
        inyectar([mano(0.5, 0.4)] + [mano(0.5, 0.4 + 0.012 * i) for i in range(1, 16)])
        g2 = estado(pg)["escena"]["camara"]
        prueba("Gesto: mano que baja cambia el ángulo vertical", abs(g2["polarGrados"] - g1["polarGrados"]) > 5, f"polar {g1['polarGrados']} -> {g2['polarGrados']}")
        pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")
        inyectar([mano(0.5, 0.5, 1.0)] + [mano(0.5, 0.5, 1.0 - 0.06 * i) for i in range(1, 13)])
        g3 = estado(pg)["escena"]["camara"]
        prueba("Gesto: pinza que se cierra acerca la cámara", g3["distancia"] < g2["distancia"] * 0.85, f"dist {g2['distancia']} -> {g3['distancia']}")
        pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")
        inyectar([mano(0.5, 0.5, 0.2)] + [mano(0.5, 0.5, 0.2 + 0.06 * i) for i in range(1, 13)])
        g4 = estado(pg)["escena"]["camara"]
        prueba("Gesto: separar los dedos aleja la cámara", g4["distancia"] > g3["distancia"] * 1.15, f"dist {g3['distancia']} -> {g4['distancia']}")
        pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")
        estable = [mano(0.5, 0.5)] + [mano(0.5 + (0.0008 if i % 2 else -0.0008), 0.5, 0.8) for i in range(60)]
        inyectar(estable)
        g5 = estado(pg)["escena"]["camara"]
        prueba("Gesto: mano estable no mueve el cerebro", abs(g5["azimutGrados"] - g4["azimutGrados"]) < 0.05 and abs(g5["distancia"] - g4["distancia"]) < 0.05,
               f"acimut {g4['azimutGrados']} -> {g5['azimutGrados']}")
        # sensibilidad configurable desde la interfaz
        def giro_con(sens):
            pg.evaluate(f"document.getElementById('rng-sens-rot').value = {sens}; document.getElementById('rng-sens-rot').dispatchEvent(new Event('input'))")
            pg.evaluate("window.__messi.manos.inyectarLandmarks(null)")
            a = estado(pg)["escena"]["camara"]["azimutGrados"]
            inyectar([mano(0.5, 0.5)] + [mano(0.5 - 0.006 * i, 0.5) for i in range(1, 11)])
            return abs(estado(pg)["escena"]["camara"]["azimutGrados"] - a)
        peque, grande = giro_con(0.5), giro_con(2.0)
        prueba("La sensibilidad configurable cambia la respuesta", grande > 2 * peque, f"{peque:.2f}° vs {grande:.2f}°")
        # apagar
        pg.click("#btn-camara"); esperar(pg, 800)
        cam = estado(pg)["camara"]
        apagada = pg.evaluate("document.getElementById('video').srcObject === null")
        prueba("Se puede desactivar la cámara (se liberan las pistas de video)", cam["estado"] == "apagada" and apagada, f"estado={cam['estado']}")
        a0 = estado(pg)["escena"]["camara"]["azimutGrados"]
        arrastrar(pg, 600, 420, 700, 420); esperar(pg)
        prueba("Tras apagar la cámara el ratón sigue funcionando", abs(estado(pg)["escena"]["camara"]["azimutGrados"] - a0) > 2)
        prueba("Sin errores de JavaScript en toda la sesión con cámara", not [e for e in errores if "Failed to load resource" not in e], "; ".join(errores)[:200])
        nav.close()

    # resumen
    fallas = [r for r in resultados if not r[1]]
    print(f"\nResumen: {len(resultados) - len(fallas)}/{len(resultados)} pruebas correctas")
    if fallas:
        print("Fallaron:"); [print("  -", f[0], f[2]) for f in fallas]
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
