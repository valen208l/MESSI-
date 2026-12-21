
"""
MESSI (la cabraaa)
Este es el servidor Flask de la interfaz 3D. Los cálculos matemáticos viven en mcc_core. junto con mcc_analysis
Para que pueda ejecutar:   inicia ejecutando app.py y abrir   http://127.0.0.1:5000 --> ese enlace lo abres
"""
import mimetypes
import os

from flask import Flask, abort, jsonify, send_from_directory

import mcc_core

# esos son tipos MIME necesarios para los módulos ES y los archivos WebAssembly de MediaPipe
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/octet-stream", ".tflite")
mimetypes.add_type("application/octet-stream", ".binarypb")

RAIZ = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(RAIZ, "static"), static_url_path="/static")
app.config["JSON_AS_ASCII"] = False
app.json.ensure_ascii = False

# El payload se calcula una vez al arrancar (los parámetros del MCC son fijos).
PAYLOAD = mcc_core.construir_payload()


@app.after_request
def cabeceras(resp):
    # Permite usar la cámara solo desde esta página y evita cachés obsoletas en desarrollo.
    resp.headers["Permissions-Policy"] = "camera=(self)"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    if resp.mimetype in ("text/html", "application/json"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/health")
def health():
    return jsonify({"estado": "ok", "aplicacion": "MESSI", "nucleo": "mcc_core"})


@app.get("/api/mcc")
def api_mcc():
    """Todos los resultados del MCC (actividad, conectividad, funciones, integrales)."""
    return jsonify(PAYLOAD)


@app.get("/api/mcc/region/<rid>/<modelo>")
def api_region(rid, modelo):
    """Datos y operaciones de una región en un modelo."""
    if rid not in PAYLOAD["regiones"] or modelo not in PAYLOAD["modelos"]:
        abort(404)
    m = PAYLOAD["modelos"][modelo]
    return jsonify({
        "region": PAYLOAD["regiones"][rid], "modelo": modelo, "etiqueta": m["etiqueta"],
        "actividad": m["actividad"][rid], "fuerza": m["fuerza"][rid], "tau": m["tau"],
        "razon_cambio_t0": m["razon_cambio_t0"][rid], "integral": m["integral"][rid],
        "operaciones": m["operaciones"][rid],
    })


if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", "5000"))
    print(f"MESSI en http://127.0.0.1:{puerto}")
    app.run(host="127.0.0.1", port=puerto, debug=False)
