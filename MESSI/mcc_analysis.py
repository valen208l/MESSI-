
import itertools
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy.integrate import quad
from scipy.optimize import minimize_scalar

BASE = os.path.dirname(os.path.abspath(__file__))
DIR_TABLAS = os.path.join(BASE, "tablas")
DIR_FIGS = os.path.join(BASE, "figuras")
os.makedirs(DIR_TABLAS, exist_ok=True)
os.makedirs(DIR_FIGS, exist_ok=True)


# 1-2. PARÁMETROS Y FUNCIONES: se importan del núcleo mcc_core.py (única fuente de los cálculos; importante es que MESSI usa exactamente el mismo módulo)

from mcc_core import (  # noqa: E402,F401
    REGIONES, MODELOS, IDX, PARES_REGIONES, PARES_MODELOS, V, PESO_BASE, PESO_P_AM,
    TAU, T_MIN, T_MAX, T0, N_SENS, P_A_RANGO, W_PAM_RANGO, TAU_A_VALORES, H_DIF, TOL,
    matriz_adyacencia, pesos_unicos, dist_euclidiana, dist_frobenius, fuerza_nodos,
    g, g_prima, f, f_prima, K_analitica, integral_analitica, integral_numerica,
    a_vec, a_vec_prima, D_tiempo, D_tasas, maximo_funcion, integral_funcion,
)

# 3. MATRICES Y CÁLCULOS BASE
W = {m: matriz_adyacencia(PESO_P_AM[m]) for m in MODELOS}
for m in MODELOS:  # comprobaciones estructurales
    assert np.allclose(W[m], W[m].T), f"W_{m} no es simétrica"
    assert np.allclose(np.diag(W[m]), 0.0), f"W_{m}: diagonal no nula"
    assert np.all((W[m] >= 0) & (W[m] <= 1)), f"W_{m}: pesos fuera de [0, 1]"

VERIFICACIONES = []  # (sección, concepto, referencia, calculado, |dif|, estado)


def verificar(seccion, concepto, referencia, calculado, tol=TOL):
    dif = abs(float(referencia) - float(calculado))
    VERIFICACIONES.append((seccion, concepto, float(referencia),
                           float(calculado), dif, "OK" if dif <= tol else "REVISAR"))


# actividad
tab_act = []
for X, Y in PARES_MODELOS:
    tab_act.append({"Comparación": f"{X}-{Y}",
                    "Vector diferencia (P,Am,H,Cg)": str(tuple(float(z) for z in (V[X] - V[Y]))),
                    "Distancia euclidiana": dist_euclidiana(V[X], V[Y]),
                    "Máximo posible": float(np.sqrt(4 * 10.0 ** 2))})
tab_act = pd.DataFrame(tab_act)
verificar("Actividad", "d(A,B)", 1.0, dist_euclidiana(V["A"], V["B"]))
verificar("Actividad", "d(A,C)", np.sqrt(2.0), dist_euclidiana(V["A"], V["C"]))
verificar("Actividad", "d(B,C)", 1.0, dist_euclidiana(V["B"], V["C"]))
# comprobación independiente: fórmula explícita con lo de sumatoria
for X, Y in PARES_MODELOS:
    manual = float(np.sqrt(sum((V[X][i] - V[Y][i]) ** 2 for i in range(4))))
    verificar("Actividad", f"d({X},{Y}) por sumatoria", manual, dist_euclidiana(V[X], V[Y]))

# Conectividad aca
tab_con = []
ref_6 = {"A-B": 0.05, "A-C": 0.10, "B-C": 0.15}
ref_F = {"A-B": 0.0707107, "A-C": 0.1414214, "B-C": 0.2121320}
for X, Y in PARES_MODELOS:
    d6 = dist_euclidiana(pesos_unicos(W[X]), pesos_unicos(W[Y]))
    dF = dist_frobenius(W[X], W[Y])
    tab_con.append({"Comparación": f"{X}-{Y}",
                    "Distancia de seis pesos": d6,
                    "Norma de Frobenius": dF,
                    "Cociente Frobenius / seis pesos": dF / d6})
    verificar("Conectividad", f"Distancia seis pesos {X}-{Y}", ref_6[f"{X}-{Y}"], d6)
    verificar("Conectividad", f"Frobenius {X}-{Y}", ref_F[f"{X}-{Y}"], dF, tol=1e-6)
tab_con = pd.DataFrame(tab_con)

tab_fuerza = pd.DataFrame({m: fuerza_nodos(W[m]) for m in MODELOS}, index=REGIONES)
tab_fuerza.index.name = "Región"
ref_s = {"A": [1.40, 1.40, 1.50, 1.50], "B": [1.35, 1.35, 1.50, 1.50],
         "C": [1.50, 1.50, 1.50, 1.50]}
for m in MODELOS:
    for i, r in enumerate(REGIONES):
        verificar("Fuerza de nodos", f"s_{r} modelo {m}", ref_s[m][i], tab_fuerza.loc[r, m])
    assert np.allclose(fuerza_nodos(W[m]), W[m].sum(axis=1))

# grafos
GRAFOS = {}
for m in MODELOS:
    G = nx.Graph()
    G.add_nodes_from(REGIONES)
    for i, j in PARES_REGIONES:
        G.add_edge(i, j, weight=W[m][IDX[i], IDX[j]])
    GRAFOS[m] = G
    verificar("Grafos", f"Aristas modelo {m}", 6, G.number_of_edges(), tol=0)
    verificar("Grafos", f"Grado de cada nodo modelo {m}", 3,
              np.mean([d for _, d in G.degree()]), tol=0)
    assert all(d == 3 for _, d in G.degree())

# Funciones temporales aca estan las derivdas
t_fino = np.linspace(T_MIN, T_MAX, 2001)
t_int = np.linspace(0.05, T_MAX - 0.05, 400)
tab_deriv_check = []
tab_max = []
for m in MODELOS:
    for i, r in enumerate(REGIONES):
        v, tau = V[m][i], TAU[m]
        # derivadas: analítica vs diferencias finitas centrales
        num = (f(t_int + H_DIF, v, tau) - f(t_int - H_DIF, v, tau)) / (2 * H_DIF)
        err = float(np.max(np.abs(num - f_prima(t_int, v, tau))))
        tab_deriv_check.append({"Modelo": m, "Región": r, "Amplitud": v, "tau": tau,
                                "Error máx. |analítica - dif. finitas|": err})
        verificar("Derivadas", f"f'_{r}^({m}) vs dif. finitas (máx |err|)", 0.0, err, tol=1e-6)
        # máximo
        t_star, f_star = maximo_funcion(lambda t, v=v, tau=tau: f(t, v, tau))
        tab_max.append({"Modelo": m, "Región": r, "t del máximo": t_star,
                        "Valor máximo": f_star, "tau": tau, "Amplitud": v})
        verificar("Máximos", f"t* de f_{r}^({m}) = tau", tau, t_star, tol=1e-5)
        verificar("Máximos", f"f_{r}^({m})(tau) = amplitud", v, f_star, tol=1e-9)
        verificar("Derivadas", f"f'_{r}^({m})(tau) = 0", 0.0,
                  float(f_prima(tau, v, tau)), tol=1e-12)
        # signo de la derivada
        assert f_prima(tau * 0.5, v, tau) > 0 and f_prima(tau * 1.5, v, tau) < 0 or v == 0
tab_deriv_check = pd.DataFrame(tab_deriv_check)
tab_max = pd.DataFrame(tab_max)

# aca viene la integral
verificar("Integrales", "K_4 (por unidad de amplitud)", 7.749305, K_analitica(4.0), tol=1e-6)
verificar("Integrales", "K_5 (por unidad de amplitud)", 8.073218, K_analitica(5.0), tol=1e-6)
ref_I = {"A": [30.997220, 38.746525, 38.746525, 30.997220],
         "B": [38.746525, 38.746525, 38.746525, 30.997220],
         "C": [40.366088] * 4}
filas_I = []
for i, r in enumerate(REGIONES):
    fila = {"Región": r}
    for m in MODELOS:
        ia = integral_analitica(V[m][i], TAU[m])
        inum = integral_numerica(V[m][i], TAU[m])
        fila[f"Modelo {m}"] = ia
        verificar("Integrales", f"I_{r}^({m}) analítica vs referencia", ref_I[m][i], ia, tol=1e-5)
        verificar("Integrales", f"I_{r}^({m}) analítica vs quad", inum, ia, tol=1e-8)
    filas_I.append(fila)
tab_int = pd.DataFrame(filas_I)
# primitiva: derivada de F(t) = -v (t+tau) e^{1-t/tau} pues debe coincidir con f(t)
vv, tt = 4.0, 4.0
Fp = lambda t: -vv * (t + tt) * np.exp(1 - t / tt)
tchk = np.linspace(0.1, 9.9, 50)
dF = (Fp(tchk + H_DIF) - Fp(tchk - H_DIF)) / (2 * H_DIF)
verificar("Integrales", "F'(t) = f(t) (máx |err|)", 0.0,
          float(np.max(np.abs(dF - f(tchk, vv, tt)))), tol=1e-6)

# comparación temporal
ref_D2 = {"A-B": 0.824361, "A-C": 0.834668, "B-C": 0.896924}
ref_R2 = {"A-B": 0.206090, "A-C": 0.390536, "B-C": 0.290090}
ref_ID = {"A-B": 7.749305, "A-C": 15.214197, "B-C": 12.732460}
filas_T = []
for X, Y in PARES_MODELOS:
    par = f"{X}-{Y}"
    D2 = float(D_tiempo(X, Y, np.array([T0]))[0])
    R2 = float(D_tasas(X, Y, np.array([T0]))[0])
    tD, DM = maximo_funcion(lambda t: D_tiempo(X, Y, t))
    tR, RM = maximo_funcion(lambda t: D_tasas(X, Y, t))
    ID = integral_funcion(lambda t: D_tiempo(X, Y, t))
    IR = integral_funcion(lambda t: D_tasas(X, Y, t))
    D10 = float(D_tiempo(X, Y, np.array([T_MAX]))[0])
    filas_T.append({"Comparación": par,
                    "D(2)": D2, "Norma dif. tasas (t=2)": R2,
                    "Máx D": DM, "t del máx D": tD,
                    "D(10)": D10,
                    "Integral de D en [0,10]": ID,
                    "Máx norma dif. tasas": RM, "t del máx tasas": tR,
                    "Integral norma dif. tasas": IR})
    verificar("Comparación temporal", f"D({par}) en t=2", ref_D2[par], D2, tol=1e-6)
    verificar("Comparación temporal", f"Norma dif. tasas {par} en t=2", ref_R2[par], R2, tol=1e-6)
    verificar("Comparación temporal", f"Integral de D_{par}", ref_ID[par], ID, tol=1e-5)
tab_temp = pd.DataFrame(filas_T)
# D_AB(t) = g(t) * ||vA - vB|| porque tau_A = tau_B: comprobación independiente
verificar("Comparación temporal", "D_AB(t) = g_A(t) * 1 (máx |err|)", 0.0,
          float(np.max(np.abs(D_tiempo("A", "B", t_fino) - g(t_fino, 4.0)))), tol=1e-12)
# comprobación de que la norma de tasas NO es la derivada de D ojo
dD = (D_tiempo("A", "C", np.array([T0 + H_DIF])) - D_tiempo("A", "C", np.array([T0 - H_DIF]))) / (2 * H_DIF)
DERIV_D_AC_T2 = float(dD[0])
NORMA_TASAS_AC_T2 = float(D_tasas("A", "C", np.array([T0]))[0])

#Sensibilidad 
# Actividad: componente P del modelo A
P_vals = np.linspace(*P_A_RANGO, N_SENS)
filas_S1 = []
for p in P_vals:
    vA = V["A"].copy()
    vA[IDX["P"]] = p
    dAB = dist_euclidiana(vA, V["B"])
    dAC = dist_euclidiana(vA, V["C"])
    filas_S1.append({"P_A": p, "d_AB": dAB, "d_AC": dAC,
                     "d_AB (fórmula |P_A-5|)": abs(p - 5.0),
                     "d_AC (fórmula)": float(np.sqrt((p - 5.0) ** 2 + 1.0))})
tab_s1 = pd.DataFrame(filas_S1)
verificar("Sensibilidad actividad", "d_AB = |P_A - 5| (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s1["d_AB"] - tab_s1["d_AB (fórmula |P_A-5|)"]))), tol=1e-12)
verificar("Sensibilidad actividad", "d_AC = sqrt((P_A-5)^2+1) (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s1["d_AC"] - tab_s1["d_AC (fórmula)"]))), tol=1e-12)
i_min_AB = int(tab_s1["d_AB"].idxmin())
i_min_AC = int(tab_s1["d_AC"].idxmin())
S1_MIN = {"AB": (float(tab_s1.loc[i_min_AB, "P_A"]), float(tab_s1.loc[i_min_AB, "d_AB"])),
          "AC": (float(tab_s1.loc[i_min_AC, "P_A"]), float(tab_s1.loc[i_min_AC, "d_AC"]))}

# ahora si conectividad: peso P-Am del modelo B
w_vals = np.linspace(*W_PAM_RANGO, N_SENS)
filas_S2 = []
for w in w_vals:
    WB = matriz_adyacencia(w)
    d6 = dist_euclidiana(pesos_unicos(WB), pesos_unicos(W["C"]))
    dF = dist_frobenius(WB, W["C"])
    s = fuerza_nodos(WB)
    filas_S2.append({"w_P-Am (B)": w, "Distancia seis pesos B-C": d6,
                     "Frobenius B-C": dF,
                     "s_P": s[IDX["P"]], "s_Am": s[IDX["Am"]],
                     "s_H": s[IDX["H"]], "s_Cg": s[IDX["Cg"]]})
tab_s2 = pd.DataFrame(filas_S2)
verificar("Sensibilidad conectividad", "d6(B,C) = |w - 0.5| (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s2["Distancia seis pesos B-C"] - np.abs(w_vals - 0.5)))), tol=1e-12)
verificar("Sensibilidad conectividad", "D_F(B,C) = sqrt2 |w - 0.5| (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s2["Frobenius B-C"] - np.sqrt(2) * np.abs(w_vals - 0.5)))), tol=1e-12)
verificar("Sensibilidad conectividad", "s_P = s_Am = w + 1 (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s2["s_P"] - (w_vals + 1.0)))), tol=1e-12)
verificar("Sensibilidad conectividad", "s_H = s_Cg = 1.5 (máx |err|)", 0.0,
          float(np.max(np.abs(tab_s2["s_H"] - 1.5))), tol=1e-12)

# la temporal: tau del modelo A (región P, amplitud 4)
ref_S3 = {3.0: (3.624376, 27.576840), 4.0: (2.718282, 30.997220),
          5.0: (2.174625, 32.292870), 6.0: (1.812188, 32.380068)}
filas_S3 = []
vP = V["A"][IDX["P"]]
for tau in TAU_A_VALORES:
    t_star, f_star = maximo_funcion(lambda t, tau=tau: f(t, vP, tau))
    d0_analitica = vP * np.e / tau
    d0_num = float((f(H_DIF, vP, tau) - f(0.0, vP, tau)) / H_DIF)
    I_an = integral_analitica(vP, tau)
    I_nu = integral_numerica(vP, tau)
    filas_S3.append({"tau_A": tau, "Tiempo del máximo": t_star,
                     "Amplitud máxima": f_star,
                     "Derivada inicial f_P'(0)": d0_analitica,
                     "Derivada inicial (dif. finitas)": d0_num,
                     "Integral de P en [0,10]": I_an,
                     "Integral numérica (quad)": I_nu})
    verificar("Sensibilidad temporal", f"f_P'(0), tau={tau:g}", ref_S3[tau][0], d0_analitica, tol=1e-6)
    verificar("Sensibilidad temporal", f"Integral P, tau={tau:g}", ref_S3[tau][1], I_an, tol=1e-5)
    verificar("Sensibilidad temporal", f"Integral P analítica vs quad, tau={tau:g}", I_nu, I_an, tol=1e-8)
    verificar("Sensibilidad temporal", f"t del máximo = tau, tau={tau:g}", tau, t_star, tol=1e-5)
    verificar("Sensibilidad temporal", f"Amplitud máxima = 4, tau={tau:g}", 4.0, f_star, tol=1e-9)
tab_s3 = pd.DataFrame(filas_S3)

#resumen ya
resumen = []
for X, Y in PARES_MODELOS:
    par = f"{X}-{Y}"
    ra = tab_act.set_index("Comparación").loc[par]
    rc = tab_con.set_index("Comparación").loc[par]
    rt = tab_temp.set_index("Comparación").loc[par]
    resumen.append({"Comparación": par,
                    "d actividad": ra["Distancia euclidiana"],
                    "d seis pesos": rc["Distancia de seis pesos"],
                    "Frobenius": rc["Norma de Frobenius"],
                    "D(2)": rt["D(2)"],
                    "Norma dif. tasas (t=2)": rt["Norma dif. tasas (t=2)"],
                    "Integral de D": rt["Integral de D en [0,10]"]})
tab_resumen = pd.DataFrame(resumen)

tab_verif = pd.DataFrame(VERIFICACIONES,
                         columns=["Sección", "Concepto", "Referencia/esperado",
                                  "Calculado", "|Diferencia|", "Estado"])

#guardmos en tablas 
TABLAS = {
    "tabla01_distancias_actividad": tab_act,
    "tabla02_distancias_conectividad": tab_con,
    "tabla03_fuerza_nodos": tab_fuerza.reset_index(),
    "tabla04_integrales_por_region": tab_int,
    "tabla05_comparacion_temporal": tab_temp,
    "tabla06_sensibilidad_actividad": tab_s1,
    "tabla07_sensibilidad_conectividad": tab_s2,
    "tabla08_sensibilidad_temporal": tab_s3,
    "tabla09_resumen_metricas": tab_resumen,
    "tabla10_maximos_funciones": tab_max,
    "tabla11_verificacion_derivadas": tab_deriv_check,
}
for nombre, df in TABLAS.items():
    df.to_csv(os.path.join(DIR_TABLAS, nombre + ".csv"), index=False, encoding="utf-8-sig")
tab_verif.to_csv(os.path.join(BASE, "verificaciones.csv"), index=False, encoding="utf-8-sig")

parametros = pd.DataFrame(
    [["Escala de actividad", "0 a 10 (simulada)"],
     ["Regiones (orden)", "P, Am, H, Cg"],
     ["V_A", str(V["A"].tolist())], ["V_B", str(V["B"].tolist())], ["V_C", str(V["C"].tolist())],
     ["Peso base de conectividad", PESO_BASE],
     ["Peso P-Am (A, B, C)", str([PESO_P_AM[m] for m in MODELOS])],
     ["tau (A, B, C)", str([TAU[m] for m in MODELOS])],
     ["Intervalo temporal", f"[{T_MIN}, {T_MAX}] (variable matemática)"],
     ["Instante de comparación t0", T0],
     ["Aviso", "Todos los valores son simulados; no son mediciones reales."]],
    columns=["Parámetro", "Valor"])

with pd.ExcelWriter(os.path.join(BASE, "resultados_MCC.xlsx"), engine="openpyxl") as xw:
    parametros.to_excel(xw, sheet_name="Parametros", index=False)
    hojas = {"Distancias_actividad": tab_act, "Distancias_conectividad": tab_con,
             "Fuerza_nodos": tab_fuerza.reset_index(), "Integrales": tab_int,
             "Comparacion_temporal": tab_temp, "Sens_actividad": tab_s1,
             "Sens_conectividad": tab_s2, "Sens_temporal": tab_s3,
             "Resumen": tab_resumen, "Maximos": tab_max, "Verificaciones": tab_verif}
    for hoja, df in hojas.items():
        df.to_excel(xw, sheet_name=hoja, index=False)
    for ws in xw.book.worksheets:  # ancho de columnas que este legible
        for col in ws.columns:
            largo = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(12, largo + 2), 48)

# vamos con figuras
plt.rcParams.update({
    "savefig.dpi": 300, "figure.dpi": 100, "font.size": 9, "axes.titlesize": 10,
    "axes.labelsize": 9, "legend.fontsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.6,
    "font.family": "DejaVu Sans", "mathtext.default": "regular",
})
COL = {"A": "#D55E00", "B": "#0072B2", "C": "#4D4D4D"}
MARK = {"A": "o", "B": "s", "C": "^"}
LS = {"A": "-", "B": "--", "C": "-"}
COL_PAR = {"A-B": "#CC79A7", "A-C": "#E69F00", "B-C": "#009E73"}
LABEL_MODEL = {"A": "Model A", "B": "Model B", "C": "Model C (reference)"}


def guardar(fig, nombre):
    ruta = os.path.join(DIR_FIGS, nombre)
    fig.savefig(ruta, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --- fig01 actividad estática --------------------------------------------------
fig, ax = plt.subplots(figsize=(5.2, 3.0))
x = np.arange(4)
ancho = 0.26
for k, m in enumerate(MODELOS):
    barras = ax.bar(x + (k - 1) * ancho, V[m], ancho, color=COL[m],
                    label=LABEL_MODEL[m], edgecolor="white", linewidth=0.6, zorder=3)
    for b, val in zip(barras, V[m]):
        ax.text(b.get_x() + b.get_width() / 2, val + 0.1, f"{val:.0f}", ha="center",
                va="bottom", fontsize=7.5)
ax.set_xticks(x, REGIONES)
ax.set_xlabel("Region")
ax.set_ylabel("Simulated activity (0–10 scale)")
ax.set_ylim(0, 6.8)
ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16))
ax.grid(axis="x", visible=False)
guardar(fig, "fig01_actividad_estatica.png")

# --- fig02 matrices de conectividad -------------------------------------------
fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.6), constrained_layout=True)
cmap = plt.get_cmap("Blues").copy()
cmap.set_bad("#E6E6E6")
for ax, m in zip(axes, MODELOS):
    M = np.ma.masked_where(np.eye(4, dtype=bool), W[m])
    im = ax.imshow(M, cmap=cmap, vmin=0.0, vmax=0.6)
    for i in range(4):
        for j in range(4):
            val = W[m][i, j]
            ax.text(j, i, "0" if i == j else f"{val:.2f}", ha="center", va="center",
                    fontsize=7.5, color="white" if (i != j and val > 0.45) else "black")
    ax.set_xticks(range(4), REGIONES)
    ax.set_yticks(range(4), REGIONES)
    ax.set_title(f"Model {m}", color=COL[m], fontweight="bold")
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.02)
cb.set_label("Connectivity weight $w_{ij}$")
cb.outline.set_visible(False)
guardar(fig, "fig02_matrices_conectividad.png")

# --- fig03 fuerza de nodos ------------------------------------------------------
fig, ax = plt.subplots(figsize=(5.2, 3.0))
for k, m in enumerate(MODELOS):
    barras = ax.bar(x + (k - 1) * ancho, tab_fuerza[m].values, ancho, color=COL[m],
                    label=LABEL_MODEL[m], edgecolor="white", linewidth=0.6, zorder=3)
    for b, val in zip(barras, tab_fuerza[m].values):
        ax.text(b.get_x() + b.get_width() / 2, val + 0.015, f"{val:.2f}", ha="center",
                va="bottom", fontsize=6.8)
ax.set_xticks(x, REGIONES)
ax.set_xlabel("Region (node)")
ax.set_ylabel("Node strength $s_i=\\sum_j w_{ij}$")
ax.set_ylim(0, 1.85)
ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16))
ax.grid(axis="x", visible=False)
guardar(fig, "fig03_fuerza_nodos.png")

# --- fig04 funciones temporales -------------------------------------------------
fig, axes = plt.subplots(2, 2, figsize=(7.2, 4.8), sharex=True, sharey=True, constrained_layout=True)
for ax, (i, r) in zip(axes.ravel(), enumerate(REGIONES)):
    for m in MODELOS:
        ax.plot(t_fino, f(t_fino, V[m][i], TAU[m]), LS[m], color=COL[m],
                lw=2.2 if m == "A" else 1.6, label=LABEL_MODEL[m], zorder=3)
        ax.plot(TAU[m], V[m][i], MARK[m], color=COL[m], mec="white", ms=6.5, zorder=4)
    ax.set_title(f"Region {r}")
    ax.set_ylim(0, 5.9)
for ax in axes[1, :]:
    ax.set_xlabel("Mathematical time $t$ (arbitrary units)")
for ax in axes[:, 0]:
    ax.set_ylabel("$f_i^{(X)}(t)$")
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.07))
guardar(fig, "fig04_funciones_temporales.png")

# --- fig05 derivadas -------------------------------------------------------------
fig, axes = plt.subplots(2, 2, figsize=(7.2, 4.8), sharex=True, sharey=True, constrained_layout=True)
for ax, (i, r) in zip(axes.ravel(), enumerate(REGIONES)):
    ax.axhline(0, color="black", lw=0.8)
    for m in MODELOS:
        ax.plot(t_fino, f_prima(t_fino, V[m][i], TAU[m]), LS[m], color=COL[m],
                lw=2.2 if m == "A" else 1.6, label=LABEL_MODEL[m], zorder=3)
        ax.plot(TAU[m], 0.0, MARK[m], color=COL[m], mec="white", ms=6.5, zorder=4)
    ax.set_title(f"Region {r}")
for ax in axes[1, :]:
    ax.set_xlabel("Mathematical time $t$ (arbitrary units)")
for ax in axes[:, 0]:
    ax.set_ylabel("$f_i^{(X)\\prime}(t)$")
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.07))
guardar(fig, "fig05_derivadas.png")

# --- fig06 distancia temporal -----------------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), constrained_layout=True)
for X, Y in PARES_MODELOS:
    par = f"{X}-{Y}"
    axes[0].plot(t_fino, D_tiempo(X, Y, t_fino), color=COL_PAR[par], lw=1.9, label=par)
    axes[1].plot(t_fino, D_tasas(X, Y, t_fino), color=COL_PAR[par], lw=1.9, label=par)
    axes[0].plot(T0, float(D_tiempo(X, Y, np.array([T0]))[0]), "o", color=COL_PAR[par], mec="white", ms=6, zorder=4)
    axes[1].plot(T0, float(D_tasas(X, Y, np.array([T0]))[0]), "o", color=COL_PAR[par], mec="white", ms=6, zorder=4)
for ax in axes:
    ax.axvline(T0, color="gray", ls=":", lw=1)
    ax.set_xlabel("Mathematical time $t$ (arbitrary units)")
axes[0].set_ylabel("$D_{XY}(t)=\\|\\mathbf{a}^{(X)}(t)-\\mathbf{a}^{(Y)}(t)\\|_2$")
axes[1].set_ylabel("$\\|\\mathbf{a}^{(X)\\prime}(t)-\\mathbf{a}^{(Y)\\prime}(t)\\|_2$")
axes[0].set_title("(a) Distance between activity vectors")
axes[1].set_title("(b) Distance between rate vectors")
axes[0].legend(frameon=False, title="Pair")
guardar(fig, "fig06_distancia_temporal.png")

# --- fig07 integrales --------------------------------------------------------------
fig, ax = plt.subplots(figsize=(5.2, 3.0))
for k, m in enumerate(MODELOS):
    vals = tab_int[f"Modelo {m}"].values
    barras = ax.bar(x + (k - 1) * ancho, vals, ancho, color=COL[m], label=LABEL_MODEL[m],
                    edgecolor="white", linewidth=0.6, zorder=3)
    for b, val in zip(barras, vals):
        ax.text(b.get_x() + b.get_width() / 2, val + 0.5, f"{val:.1f}", ha="center",
                va="bottom", fontsize=6.5)
ax.set_xticks(x, REGIONES)
ax.set_xlabel("Region")
ax.set_ylabel("$I_i^{(X)}=\\int_0^{10} f_i^{(X)}(t)\\,dt$ (a.u.)")
ax.set_ylim(0, 48)
ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16))
ax.grid(axis="x", visible=False)
guardar(fig, "fig07_integrales.png")

# --- fig08 sensibilidad actividad ---------------------------------------------------
fig, ax = plt.subplots(figsize=(5.2, 3.2))
ax.plot(tab_s1["P_A"], tab_s1["d_AB"], color=COL_PAR["A-B"], lw=2, label="$d_{AB}=|P_A-5|$")
ax.plot(tab_s1["P_A"], tab_s1["d_AC"], color=COL_PAR["A-C"], lw=2, label="$d_{AC}=\\sqrt{(P_A-5)^2+1}$")
p0 = V["A"][IDX["P"]]
ax.axvline(p0, color="gray", ls=":", lw=1)
ax.plot(p0, dist_euclidiana(V["A"], V["B"]), "o", color=COL_PAR["A-B"], mec="white", ms=7, zorder=4)
ax.plot(p0, dist_euclidiana(V["A"], V["C"]), "o", color=COL_PAR["A-C"], mec="white", ms=7, zorder=4)
ax.text(p0 - 0.12, 3.4, "initial $P_A=4$", rotation=90, ha="right", va="top",
        fontsize=8, color="gray")
ax.plot(S1_MIN["AB"][0], S1_MIN["AB"][1], "D", color=COL_PAR["A-B"], mec="black", ms=6, zorder=5)
ax.plot(S1_MIN["AC"][0], S1_MIN["AC"][1], "D", color=COL_PAR["A-C"], mec="black", ms=6, zorder=5)
ax.set_xlabel("Prefrontal component of model A, $P_A$ (0–10 scale)")
ax.set_ylabel("Euclidean distance")
ax.set_xlim(0, 10)
ax.legend(frameon=False, loc="upper center")
guardar(fig, "fig08_sensibilidad_actividad.png")

# --- fig09 sensibilidad conectividad -------------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), constrained_layout=True)
w0 = PESO_P_AM["B"]
axes[0].plot(tab_s2["w_P-Am (B)"], tab_s2["Frobenius B-C"], color="#E69F00", lw=2,
             label="Frobenius $D_F(B,C)$")
axes[0].plot(tab_s2["w_P-Am (B)"], tab_s2["Distancia seis pesos B-C"], color="#009E73", lw=2,
             ls="--", label="Six-weight distance")
axes[1].plot(tab_s2["w_P-Am (B)"], tab_s2["s_P"], color=COL["B"], lw=2, label="$s_P=s_{Am}$")
axes[1].plot(tab_s2["w_P-Am (B)"], tab_s2["s_H"], color="#7F7F7F", lw=2, ls="--", label="$s_H=s_{Cg}$")
for ax in axes:
    ax.axvline(w0, color="gray", ls=":", lw=1)
    ax.set_xlabel("Weight $w_{P\\text{-}Am}^{(B)}$")
    ax.set_xlim(0, 1)
axes[0].plot(w0, dist_frobenius(W["B"], W["C"]), "o", color="#E69F00", mec="white", ms=7, zorder=4)
axes[0].plot(w0, dist_euclidiana(pesos_unicos(W["B"]), pesos_unicos(W["C"])), "o", color="#009E73", mec="white", ms=7, zorder=4)
axes[1].plot(w0, fuerza_nodos(W["B"])[IDX["P"]], "o", color=COL["B"], mec="white", ms=7, zorder=4)
axes[0].set_ylabel("Distance to model C")
axes[1].set_ylabel("Node strength")
axes[0].set_title("(a) Distance")
axes[1].set_title("(b) Node strength")
axes[0].legend(frameon=False, loc="upper center")
axes[1].legend(frameon=False, loc="upper left")
guardar(fig, "fig09_sensibilidad_conectividad.png")

# --- fig10 sensibilidad temporal ------------------------------------------------------
fig, axes = plt.subplots(1, 3, figsize=(7.4, 2.8), constrained_layout=True)
cols = plt.get_cmap("viridis")(np.linspace(0.05, 0.85, len(TAU_A_VALORES)))
for c, tau in zip(cols, TAU_A_VALORES):
    axes[0].plot(t_fino, f(t_fino, vP, tau), color=c, lw=1.8, label=f"$\\tau_A={tau:g}$")
    axes[0].plot(tau, vP, "o", color=c, mec="white", ms=6, zorder=4)
axes[0].set_xlabel("Mathematical time $t$")
axes[0].set_ylabel("$f_P^{(A)}(t)$")
axes[0].set_title("(a) Curves")
axes[0].legend(frameon=False, fontsize=7, loc="lower right")
tt_c = np.linspace(2.6, 6.4, 200)
axes[1].plot(tt_c, vP * np.e / tt_c, color="#444444", lw=1.5)
axes[1].plot(tab_s3["tau_A"], tab_s3["Derivada inicial f_P'(0)"], "o", color="#D55E00", mec="white", ms=7, zorder=4)
axes[1].set_xlabel("$\\tau_A$")
axes[1].set_ylabel("$f_P^{(A)\\prime}(0)=4e/\\tau_A$")
axes[1].set_title("(b) Initial slope")
axes[2].plot(tt_c, [integral_analitica(vP, tt) for tt in tt_c], color="#444444", lw=1.5)
axes[2].plot(tab_s3["tau_A"], tab_s3["Integral de P en [0,10]"], "o", color="#D55E00", mec="white", ms=7, zorder=4)
axes[2].set_xlabel("$\\tau_A$")
axes[2].set_ylabel("$\\int_0^{10} f_P^{(A)}(t)\\,dt$ (a.u.)")
axes[2].set_title("(c) Integral")
guardar(fig, "fig10_sensibilidad_temporal.png")

# --- fig11 (adicional) grafos con posiciones fijas --------------------------------------
POS = {"P": (0.0, 1.0), "Am": (1.0, 1.0), "H": (1.0, 0.0), "Cg": (0.0, 0.0)}
fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.7), constrained_layout=True)
for ax, m in zip(axes, MODELOS):
    G = GRAFOS[m]
    pesos = [G[u][v]["weight"] for u, v in G.edges]
    s = fuerza_nodos(W[m])
    nx.draw_networkx_edges(G, POS, ax=ax, width=[18 * p ** 2 for p in pesos], edge_color="#9AA5B1", alpha=0.9)
    nx.draw_networkx_nodes(G, POS, ax=ax, node_color=COL[m], node_size=[520 * v for v in s],
                           edgecolors="white", linewidths=1.2)
    nx.draw_networkx_labels(G, POS, ax=ax, font_size=8, font_color="white", font_weight="bold")
    lab = {(u, v): f"{G[u][v]['weight']:.2f}" for u, v in G.edges}
    nx.draw_networkx_edge_labels(G, POS, edge_labels=lab, ax=ax, font_size=6.5, label_pos=0.34,
                                 bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))
    ax.set_title(f"Model {m}", color=COL[m], fontweight="bold")
    ax.set_xlim(-0.35, 1.35)
    ax.set_ylim(-0.35, 1.35)
    ax.axis("off")
guardar(fig, "fig11_grafos_conectividad.png")

#pa que salga en pantalla
if __name__ == "__main__":
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)
    print("=" * 78)
    print("MCC - RESULTADOS (datos SIMULADOS; no son mediciones reales OJO)")
    print("=" * 78)
    print("\n[Actividad]\n", tab_act.to_string(index=False))
    print("\n[Conectividad]\n", tab_con.to_string(index=False))
    print("\n[Fuerza de nodos]\n", tab_fuerza.round(4).to_string())
    print("\n[Integrales por región]\n", tab_int.round(6).to_string(index=False))
    print("\n[Comparación temporal]\n", tab_temp.round(6).T.to_string())
    print("\n[Sensibilidad temporal]\n", tab_s3.round(6).to_string(index=False))
    print(f"\nMínimos sensibilidad actividad: d_AB={S1_MIN['AB']}, d_AC={S1_MIN['AC']}")
    print(f"\nNorma de tasas A-C en t=2: {NORMA_TASAS_AC_T2:.6f}   |   dD_AC/dt en t=2: {DERIV_D_AC_T2:.6f}"
          "   (son cantidades distintas)")
    n_ok = int((tab_verif['Estado'] == 'OK').sum())
    print(f"\nVerificaciones: {n_ok}/{len(tab_verif)} OK")
    if n_ok != len(tab_verif):
        print(tab_verif[tab_verif['Estado'] != 'OK'].to_string(index=False))
    print(f"\nTablas -> {DIR_TABLAS}\nFiguras -> {DIR_FIGS}\nExcel -> resultados_MCC.xlsx")
