# -*- coding: utf-8 -*-
"""Pruebas del servidor Flask y de los recursos anatómicos.  Ejecutar:  python -m pytest tests -q"""
import base64
import json
import os
import re

import numpy as np
import pytest

import app as messi_app
import mcc_core

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def cliente():
    return messi_app.app.test_client()


def test_salud_y_pagina_principal(cliente):
    assert cliente.get("/api/health").json["estado"] == "ok"
    r = cliente.get("/")
    assert r.status_code == 200 and b"MESSI" in r.data


def test_api_coincide_con_los_resultados_de_referencia_del_mcc(cliente):
    d = cliente.get("/api/mcc").json
    c = d["comparacion_modelos"]
    assert c["A-B"]["distancia_actividad"] == pytest.approx(1.0)
    assert c["A-C"]["distancia_actividad"] == pytest.approx(np.sqrt(2), abs=1e-6)
    assert c["B-C"]["distancia_actividad"] == pytest.approx(1.0)
    assert [c[p]["distancia_seis_pesos"] for p in ("A-B", "A-C", "B-C")] == pytest.approx([0.05, 0.10, 0.15], abs=1e-9)
    assert [c[p]["frobenius"] for p in ("A-B", "A-C", "B-C")] == pytest.approx([0.0707107, 0.1414214, 0.2121320], abs=1e-6)
    assert [c[p]["D_t0"] for p in ("A-B", "A-C", "B-C")] == pytest.approx([0.824361, 0.834668, 0.896924], abs=1e-6)
    assert [c[p]["norma_dif_tasas_t0"] for p in ("A-B", "A-C", "B-C")] == pytest.approx([0.206090, 0.390536, 0.290090], abs=1e-6)
    f = {m: d["modelos"][m]["fuerza"] for m in "ABC"}
    assert f["A"] == {"P": 1.4, "Am": 1.4, "H": 1.5, "Cg": 1.5}
    assert f["B"] == {"P": 1.35, "Am": 1.35, "H": 1.5, "Cg": 1.5}
    assert f["C"] == {"P": 1.5, "Am": 1.5, "H": 1.5, "Cg": 1.5}
    # integrales de referencia
    assert d["modelos"]["A"]["integral"]["P"] == pytest.approx(30.997220, abs=1e-5)
    assert d["modelos"]["C"]["integral"]["Am"] == pytest.approx(40.366088, abs=1e-5)


def test_las_matrices_son_validas_y_corresponden_a_los_modelos(cliente):
    d = cliente.get("/api/mcc").json
    for m in "ABC":
        W = np.array(d["modelos"][m]["matriz_W"])
        assert W.shape == (4, 4) and np.allclose(W, W.T) and np.allclose(np.diag(W), 0) and W.min() >= 0 and W.max() <= 1
    assert d["modelos"]["A"]["matriz_W"][0][1] == 0.40
    assert d["modelos"]["B"]["matriz_W"][0][1] == 0.35
    assert d["modelos"]["C"]["matriz_W"][0][1] == 0.50
    assert d["meta"]["orden_regiones"] == ["P", "Am", "H", "Cg"]
    assert "SIMULADOS" in d["aviso"]


def test_el_servidor_usa_el_mismo_nucleo_que_el_analisis():
    assert messi_app.PAYLOAD == json.loads(json.dumps(mcc_core.construir_payload()))


def test_endpoint_de_region(cliente):
    r = cliente.get("/api/mcc/region/Am/B").json
    assert r["region"]["nombre"] == "Amígdala" and len(r["operaciones"]) == 6
    assert cliente.get("/api/mcc/region/XX/A").status_code == 404
    assert cliente.get("/api/mcc/region/P/Z").status_code == 404


def test_tipos_mime_de_los_archivos_de_mediapipe(cliente):
    base = "/static/vendor/mediapipe/hands/"
    assert cliente.get(base + "hands_solution_simd_wasm_bin.wasm").mimetype == "application/wasm"
    assert cliente.get(base + "hands.binarypb").status_code == 200
    assert cliente.get(base + "hand_landmark_lite.tflite").status_code == 200
    assert cliente.get("/static/js/main.js").mimetype == "text/javascript"


def test_recursos_anatomicos():
    with open(os.path.join(RAIZ, "static", "data", "brain_assets.json"), encoding="utf-8") as fh:
        a = json.load(fh)
    def malla(m):
        v = np.frombuffer(base64.b64decode(m["positions"]), dtype=np.float32).reshape(-1, 3)
        i = np.frombuffer(base64.b64decode(m["indices"]), dtype=np.uint16 if m["index_type"] == "uint16" else np.uint32).reshape(-1, 3)
        assert len(v) == m["n_vertices"] and len(i) == m["n_caras"] and i.max() < len(v)
        return v
    izq, der = malla(a["cortex"]["left"]), malla(a["cortex"]["right"])
    assert izq[:, 0].mean() < 0 < der[:, 0].mean()                      # hemisferio izquierdo a x<0, derecho a x>0
    assert a["control_calidad"]["pial_dentro_mascara_MNI152_pct"] > 95
    cortex_todo = np.vstack([izq, der])
    lo, hi = cortex_todo.min(0) - 5, cortex_todo.max(0) + 5
    for rid in ("P", "Am", "H", "Cg"):
        reg = a["regiones"][rid]
        v = malla(reg["malla"])
        assert len(reg["marcadores"]) == 2
        for mk in reg["marcadores"]:
            p = np.array(mk["mni_mm"])
            assert np.all(p > lo) and np.all(p < hi), f"{rid}: marcador fuera del cerebro"
            assert (mk["hemisferio"] == "L") == (p[0] < 0)
    # ubicaciones coherentes con la anatomía conocida (MNI, mm)
    m = {r: {k["hemisferio"]: np.array(k["mni_mm"]) for k in a["regiones"][r]["marcadores"]} for r in a["regiones"]}
    assert m["Am"]["L"][1] < 0 and -30 < m["Am"]["L"][2] < -8                 # amígdala: posterior al plano 0, ventral
    assert m["H"]["L"][1] < m["Am"]["L"][1]                                   # hipocampo posterior a la amígdala
    assert m["P"]["L"][1] > 30 and m["P"]["L"][2] < 0                         # vmPFC: anterior y ventral
    assert m["Cg"]["L"][1] > 10 and m["Cg"]["L"][2] > 10                      # cingulada anterior: anterior y superior
    assert abs(m["P"]["L"][0]) < 10 and abs(m["Cg"]["L"][0]) < 10             # regiones mediales cerca de la línea media
    for nombre in ("cerebelo", "tronco_encefalico"):
        malla(a["contexto"][nombre])


def test_la_interfaz_no_duplica_los_calculos_del_mcc():
    """El JavaScript de la interfaz solo muestra resultados; no debe recalcular el MCC."""
    patrones = [r"Math\.exp\(\s*1", r"\bnorm\(", r"eigen", r"frobenius", r"sqrt\(\s*sum", r"\*\s*\(\s*t\s*/\s*tau"]
    for archivo in ("main.js", "ui.js", "brain.js", "hands_control.js"):
        src = open(os.path.join(RAIZ, "static", "js", archivo), encoding="utf-8").read().lower()
        for pat in patrones:
            assert not re.search(pat.lower(), src), f"{archivo} contiene un cálculo del MCC ({pat})"
