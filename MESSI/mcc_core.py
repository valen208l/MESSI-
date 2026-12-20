# -*- coding: utf-8 -*-
"""
mcc_core.py - aca esta la matematica
Parámetros simulados y funciones de cálculo del MCC. Es la ÚNICA fuente de los
cálculos: lo usan tanto el análisis por lotes (mcc_analysis.py) como la aplicación
web MESSI (app.py). No genera archivos ni figuras al importarse.
"""
import numpy as np

# =============================================================================
# 1. PARÁMETROS (todo valor simulado se define aquí y solo aquí)
# =============================================================================
REGIONES = ["P", "Am", "H", "Cg"]            # orden fijo de los componentes
MODELOS = ["A", "B", "C"]
IDX = {r: i for i, r in enumerate(REGIONES)}
PARES_REGIONES = [("P", "Am"), ("P", "H"), ("P", "Cg"),
                  ("Am", "H"), ("Am", "Cg"), ("H", "Cg")]
PARES_MODELOS = [("A", "B"), ("A", "C"), ("B", "C")]

# Actividad simulada (escala 0-10)
V = {
    "A": np.array([4.0, 5.0, 5.0, 4.0]),
    "B": np.array([5.0, 5.0, 5.0, 4.0]),
    "C": np.array([5.0, 5.0, 5.0, 5.0]),
}

# Conectividad simulada: todos los pesos valen 0.50 salvo P-Am (peso en [0, 1])
PESO_BASE = 0.50
PESO_P_AM = {"A": 0.40, "B": 0.35, "C": 0.50}

# Parámetro temporal (variable matemática) e intervalo
TAU = {"A": 4.0, "B": 4.0, "C": 5.0}
T_MIN, T_MAX = 0.0, 10.0
T0 = 2.0                                     # instante de comparación puntual

# Sensibilidad (un parámetro a la vez)
N_SENS = 101
P_A_RANGO = (0.0, 10.0)                      # componente P del modelo A
W_PAM_RANGO = (0.0, 1.0)                     # peso P-Am del modelo B
TAU_A_VALORES = [3.0, 4.0, 5.0, 6.0]         # parámetro temporal del modelo A

H_DIF = 1e-6                                 # paso de diferencias finitas
TOL = 1e-6                                   # tolerancia de verificación

# =============================================================================
# 2. FUNCIONES REUTILIZABLES
# =============================================================================
def matriz_adyacencia(p_am, base=PESO_BASE):
    """Matriz simétrica 4x4, diagonal nula, pesos en [0, 1]."""
    W = np.full((4, 4), base)
    np.fill_diagonal(W, 0.0)
    W[IDX["P"], IDX["Am"]] = W[IDX["Am"], IDX["P"]] = p_am
    return W


def pesos_unicos(W):
    """Vector con los seis pesos únicos (triángulo superior), en el orden fijo."""
    return np.array([W[IDX[i], IDX[j]] for i, j in PARES_REGIONES])


def dist_euclidiana(x, y):
    return float(np.linalg.norm(np.asarray(x) - np.asarray(y), ord=2))


def dist_frobenius(W1, W2):
    return float(np.linalg.norm(W1 - W2, ord="fro"))


def fuerza_nodos(W):
    """Fuerza s = W 1 (suma de los pesos de cada nodo)."""
    return W @ np.ones(W.shape[0])


def g(t, tau):
    return (t / tau) * np.exp(1.0 - t / tau)


def g_prima(t, tau):
    return (1.0 / tau) * np.exp(1.0 - t / tau) * (1.0 - t / tau)


def f(t, v, tau):
    """f_i(t) = v_i * g(t)."""
    return v * g(t, tau)


def f_prima(t, v, tau):
    return v * g_prima(t, tau)


def K_analitica(tau, T=T_MAX):
    """Integral de g en [0, T] (integral por unidad de amplitud)."""
    return tau * (np.e - (1.0 + T / tau) * np.exp(1.0 - T / tau))


def integral_analitica(v, tau, T=T_MAX):
    return v * K_analitica(tau, T)


def integral_numerica(v, tau, T=T_MAX):
    from scipy.integrate import quad
    val, err = quad(lambda t: f(t, v, tau), 0.0, T, epsabs=1e-12, epsrel=1e-12)
    return val


def a_vec(modelo, t, tau=None, v=None):
    """Vector de actividad temporal a(t): matriz 4 x len(t)."""
    tau = TAU[modelo] if tau is None else tau
    v = V[modelo] if v is None else v
    t = np.atleast_1d(t)
    return np.outer(v, g(t, tau))


def a_vec_prima(modelo, t, tau=None, v=None):
    tau = TAU[modelo] if tau is None else tau
    v = V[modelo] if v is None else v
    t = np.atleast_1d(t)
    return np.outer(v, g_prima(t, tau))


def D_tiempo(X, Y, t):
    """D_XY(t) = || a^(X)(t) - a^(Y)(t) ||_2."""
    return np.linalg.norm(a_vec(X, t) - a_vec(Y, t), axis=0)


def D_tasas(X, Y, t):
    """Norma de la diferencia entre vectores de tasas de cambio (NO es dD/dt)."""
    return np.linalg.norm(a_vec_prima(X, t) - a_vec_prima(Y, t), axis=0)


def maximo_funcion(fun, a=T_MIN, b=T_MAX, n=200001):
    from scipy.optimize import minimize_scalar
    """Máximo de fun en [a, b] (rejilla fina + refinamiento acotado)."""
    ts = np.linspace(a, b, n)
    vals = fun(ts)
    k = int(np.argmax(vals))
    lo = ts[max(k - 1, 0)]
    hi = ts[min(k + 1, n - 1)]
    res = minimize_scalar(lambda t: -float(fun(np.array([t]))[0]),
                          bounds=(lo, hi), method="bounded",
                          options={"xatol": 1e-12})
    t_star, v_star = float(res.x), float(-res.fun)
    # si el máximo está en un extremo, se reporta el extremo
    for te in (a, b):
        ve = float(fun(np.array([te]))[0])
        if ve > v_star:
            t_star, v_star = te, ve
    return t_star, v_star


def integral_funcion(fun, a=T_MIN, b=T_MAX):
    from scipy.integrate import quad
    val, _ = quad(lambda t: float(fun(np.array([t]))[0]), a, b,
                  epsabs=1e-12, epsrel=1e-12, limit=200)
    return val




# =============================================================================
# 3. CARGA ÚTIL PARA MESSI (todo se calcula aquí; la interfaz solo muestra)
# =============================================================================
REGION_INFO = {
    "P": {"nombre": "Corteza prefrontal ventromedial", "nombre_corto": "vmPFC",
          "funcion": "Participa en procesos como la toma de decisiones y el control de impulsos."},
    "Am": {"nombre": "Amígdala", "nombre_corto": "Am",
           "funcion": "Participa en el procesamiento de las emociones."},
    "H": {"nombre": "Hipocampo", "nombre_corto": "H",
          "funcion": "Interviene en procesos de memoria y aprendizaje."},
    "Cg": {"nombre": "Corteza cingulada anterior", "nombre_corto": "ACC",
           "funcion": "Participa en procesos de atención, seguimiento de errores y detección de conflictos."},
}
MODELO_INFO = {
    "A": "Escenario hipotético A",
    "B": "Escenario hipotético B",
    "C": "Modelo matemático de referencia (C)",
}
AVISO = ("Datos SIMULADOS con fines educativos. No son mediciones reales ni representan a "
         "personas; no sirven para diagnosticar, clasificar ni predecir conductas.")
N_CURVA = 101


def _r(x, nd=4):
    return round(float(x), nd)


def _fmt(x, nd=2):
    return f"{float(x):.{nd}f}"


def _operaciones_region(m, r, W, s):
    #Operaciones matemáticas de la región r en el modelo m, con sus valores sustituidos.
    i = IDX[r]
    v = V[m][i]
    tau = TAU[m]
    otros = [x for x in REGIONES if x != r]
    pesos = [W[i, IDX[o]] for o in otros]
    suma_txt = " + ".join(_fmt(w) for w in pesos)
    nombres_w = " + ".join(f"w({r},{o})" for o in otros)
    gp = g_prima(T0, tau)
    k = K_analitica(tau)
    return [
        {"clave": "actividad", "titulo": "Actividad simulada",
         "formula": f"v({r}) del modelo {m}",
         "sustitucion": f"v({r}) = {_fmt(v, 1)}  (escala simulada 0–10)",
         "resultado": _fmt(v, 1),
         "explicacion": "Componente de la región en el vector de actividad del modelo."},
        {"clave": "diferencia", "titulo": "Diferencia con la referencia C",
         "formula": f"d({r}) = v({r})ᴹᴼᴰᴱᴸᴼ − v({r})ᶜ",
         "sustitucion": f"{_fmt(v, 1)} − {_fmt(V['C'][i], 1)} = {_fmt(v - V['C'][i], 1)}",
         "resultado": _fmt(v - V["C"][i], 1),
         "explicacion": "La resta de vectores indica en qué región difiere el modelo de la referencia."},
        {"clave": "fuerza", "titulo": "Fuerza del nodo",
         "formula": f"s({r}) = Σⱼ w({r},j)   (equivale a la fila de W·1)",
         "sustitucion": f"{nombres_w} = {suma_txt} = {_fmt(s[i])}",
         "resultado": _fmt(s[i]),
         "explicacion": "Suma de los pesos de conectividad simulada que llegan a la región."},
        {"clave": "funcion", "titulo": "Función temporal simulada",
         "formula": f"f({r})(t) = v · (t/τ) · e^(1 − t/τ),  0 ≤ t ≤ 10",
         "sustitucion": f"f(t) = {_fmt(v, 1)} · (t/{_fmt(tau, 0)}) · e^(1 − t/{_fmt(tau, 0)}),  máximo en t = τ = {_fmt(tau, 0)}",
         "resultado": f"máx = {_fmt(v, 1)} en t = {_fmt(tau, 0)}",
         "explicacion": "Parte de 0 y alcanza su amplitud v en t = τ. El tiempo es una variable matemática, no segundos biológicos."},
        {"clave": "derivada", "titulo": f"Razón de cambio en t₀ = {T0:g}",
         "formula": f"f′(t) = (v/τ) · e^(1 − t/τ) · (1 − t/τ)",
         "sustitucion": f"f′({T0:g}) = {_fmt(v, 1)} · {_fmt(gp, 4)} = {_fmt(v * gp, 4)}",
         "resultado": _fmt(v * gp, 4),
         "explicacion": "Positiva antes de τ, cero en τ y negativa después."},
        {"clave": "integral", "titulo": "Acumulación bajo la curva en [0, 10]",
         "formula": "I = v · τ · [ e − (1 + 10/τ) · e^(1 − 10/τ) ]",
         "sustitucion": f"I = {_fmt(v, 1)} · {_fmt(k, 6)} = {_fmt(v * k, 4)}",
         "resultado": _fmt(v * k, 4),
         "explicacion": "Acumulación matemática bajo la curva; no representa energía ni actividad fisiológica acumulada."},
    ]


def construir_payload():
    """Devuelve un diccionario serializable con todos los resultados del MCC."""
    t = np.linspace(T_MIN, T_MAX, N_CURVA)
    W = {m: matriz_adyacencia(PESO_P_AM[m]) for m in MODELOS}
    modelos = {}
    for m in MODELOS:
        s = fuerza_nodos(W[m])
        curvas = {r: {"f": [_r(x, 5) for x in f(t, V[m][IDX[r]], TAU[m])],
                      "fp": [_r(x, 5) for x in f_prima(t, V[m][IDX[r]], TAU[m])]} for r in REGIONES}
        modelos[m] = {
            "etiqueta": MODELO_INFO[m],
            "actividad": {r: _r(V[m][IDX[r]], 4) for r in REGIONES},
            "matriz_W": [[_r(x, 4) for x in fila] for fila in W[m]],
            "pesos_unicos": [{"par": [a, b], "peso": _r(W[m][IDX[a], IDX[b]], 4)} for a, b in PARES_REGIONES],
            "fuerza": {r: _r(s[IDX[r]], 4) for r in REGIONES},
            "tau": TAU[m],
            "instante_maximo": TAU[m],
            "razon_cambio_t0": {r: _r(V[m][IDX[r]] * g_prima(T0, TAU[m]), 6) for r in REGIONES},
            "integral": {r: _r(integral_analitica(V[m][IDX[r]], TAU[m]), 6) for r in REGIONES},
            "curvas": curvas,
            "operaciones": {r: _operaciones_region(m, r, W[m], s) for r in REGIONES},
        }
    pares = {}
    for X, Y in PARES_MODELOS:
        par = f"{X}-{Y}"
        pares[par] = {
            "distancia_actividad": _r(dist_euclidiana(V[X], V[Y]), 6),
            "distancia_seis_pesos": _r(dist_euclidiana(pesos_unicos(W[X]), pesos_unicos(W[Y])), 6),
            "frobenius": _r(dist_frobenius(W[X], W[Y]), 6),
            "D_t0": _r(float(D_tiempo(X, Y, np.array([T0]))[0]), 6),
            "norma_dif_tasas_t0": _r(float(D_tasas(X, Y, np.array([T0]))[0]), 6),
        }
    return {
        "aviso": AVISO,
        "meta": {"escala_actividad": [0, 10], "escala_peso": [0, 1], "tiempo": [T_MIN, T_MAX],
                 "t0": T0, "orden_regiones": REGIONES, "tiempo_nota": "Variable matemática; no son segundos biológicos."},
        "regiones": {r: {"id": r, **REGION_INFO[r]} for r in REGIONES},
        "pares_regiones": [list(p) for p in PARES_REGIONES],
        "t": [_r(x, 4) for x in t],
        "modelos": modelos,
        "comparacion_modelos": pares,
    }
