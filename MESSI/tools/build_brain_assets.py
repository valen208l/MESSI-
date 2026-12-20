#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MESSI - construcción de los recursos anatómicos 3D
==================================================
Genera  static/data/brain_assets.json  a partir de datos neuroanatómicos REALES:

  * Superficie cortical (pial) de ambos hemisferios: plantilla FreeSurfer fsaverage5
    (incluida en el paquete `nilearn`), con la curvatura sulcal (sulc) para sombrear
    giros y surcos.
  * Regiones subcorticales y corticales del MCC: etiquetas probabilísticas del atlas
    Harvard-Oxford (espacio MNI152, 1 mm), umbral >= 50 % de probabilidad.
  * Contexto: cerebelo (atlas AAL) y tronco encefálico (Harvard-Oxford).

Las posiciones de los marcadores NO se inventan: son los centroides de las etiquetas
del atlas en coordenadas MNI (mm).

Este script solo hace falta para regenerar los recursos. MESSI ya incluye el archivo
generado, así que para ejecutar la aplicación no se necesitan nilearn ni nibabel.

Dependencias de este script:  nilearn nibabel scikit-image scipy trimesh numpy atlasreader
Uso:  python tools/build_brain_assets.py
"""
import base64
import importlib.util
import json
import os
import sys

import nibabel as nib
import numpy as np
import pandas as pd
import trimesh
from scipy.ndimage import binary_dilation, gaussian_filter
from skimage.measure import marching_cubes

import nilearn

AQUI = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(AQUI, "..", "static", "data", "brain_assets.json")

# --- ubicación de los datos de origen -------------------------------------------
FSAVG = os.path.join(os.path.dirname(nilearn.__file__), "datasets", "data", "fsaverage5")
_spec = importlib.util.find_spec("atlasreader")
ATLAS_DIR = os.path.join(os.path.dirname(_spec.origin), "data")

# Regiones del MCC -> etiquetas Harvard-Oxford (índice del volumen probabilístico)
#   P  : corteza prefrontal ventromedial   -> Frontal Medial Cortex (L=48, R=49)
#   Am : amígdala                          -> Left/Right Amygdala (L=103, R=111)
#   H  : hipocampo                         -> Left/Right Hippocampus (L=102, R=110)
#   Cg : corteza cingulada anterior        -> Cingulate Gyrus, anterior division (L=56, R=57)
REGIONES_HO = {
    "P": {"L": 48, "R": 49, "etiqueta": "Frontal Medial Cortex (Harvard-Oxford)"},
    "Am": {"L": 103, "R": 111, "etiqueta": "Amygdala (Harvard-Oxford)"},
    "H": {"L": 102, "R": 110, "etiqueta": "Hippocampus (Harvard-Oxford)"},
    "Cg": {"L": 56, "R": 57, "etiqueta": "Cingulate Gyrus, anterior division (Harvard-Oxford)"},
}
UMBRAL_PROB = 50  # % de probabilidad del atlas probabilístico


def b64(arr):
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def malla_a_dict(v, f, extra=None, decimales=2):
    v = np.round(np.asarray(v, dtype=np.float32), decimales)
    f = np.asarray(f)
    ind_tipo = np.uint16 if len(v) < 65535 else np.uint32
    d = {"n_vertices": int(len(v)), "n_caras": int(len(f)),
         "positions": b64(v.astype(np.float32)), "indices": b64(f.astype(ind_tipo)),
         "index_type": "uint16" if ind_tipo is np.uint16 else "uint32"}
    if extra is not None:
        for k, arr in extra.items():
            d[k] = b64(np.asarray(arr, dtype=np.float32))
    return d


# --- 1. Superficie cortical -------------------------------------------------------
def cargar_cortex(hemi, subdividir=1, iter_suavizado=12):
    g = nib.load(os.path.join(FSAVG, f"pial_{hemi}.gii.gz"))
    v = g.agg_data("pointset").astype(np.float64)
    f = g.agg_data("triangle").astype(np.int64)
    sulc = nib.load(os.path.join(FSAVG, f"sulc_{hemi}.gii.gz")).agg_data().astype(np.float64)
    for _ in range(subdividir):  # subdivisión lineal (4 triángulos por triángulo)
        v, f, attr = trimesh.remesh.subdivide(v, f, vertex_attributes={"sulc": sulc})
        sulc = attr["sulc"]
    m = trimesh.Trimesh(vertices=v, faces=f, process=False)
    if iter_suavizado:
        trimesh.smoothing.filter_taubin(m, iterations=iter_suavizado)  # conserva el volumen
    # suavizado leve de la curvatura para un sombreado limpio
    ady = m.vertex_neighbors
    s = sulc.copy()
    for _ in range(2):
        s = np.array([0.5 * s[i] + 0.5 * np.mean(s[ady[i]]) for i in range(len(s))])
    s = np.clip(s / 1.5, -1.0, 1.0)  # sulc FreeSurfer: aprox. [-1.5, 1.5] mm
    return np.asarray(m.vertices), np.asarray(m.faces), s


# --- 2. Mallas desde volúmenes del atlas -----------------------------------------
def malla_desde_volumen(vol, affine, nivel, sigma=1.0, suavizado_taubin=15):
    vol = gaussian_filter(vol.astype(np.float32), sigma=sigma)
    pad = np.pad(vol, 2)  # evita mallas abiertas en el borde
    verts, faces, _, _ = marching_cubes(pad, level=nivel)
    verts = verts - 2
    xyz = nib.affines.apply_affine(affine, verts)
    if np.linalg.det(affine[:3, :3]) < 0:  # la orientación invierte el sentido de las caras
        faces = faces[:, ::-1]
    m = trimesh.Trimesh(vertices=xyz, faces=faces, process=True)
    trimesh.smoothing.filter_taubin(m, iterations=suavizado_taubin)
    m.fix_normals()
    return np.asarray(m.vertices), np.asarray(m.faces)


def main():
    meta_fuentes = []
    # ---------------- cortex
    cortex = {}
    for nombre, hemi in (("left", "left"), ("right", "right")):
        v, f, s = cargar_cortex(hemi)
        cortex[nombre] = malla_a_dict(v, f, {"sulc": s})
        print(f"cortex {nombre}: {len(v)} vértices, {len(f)} caras")
    meta_fuentes.append("Superficie pial: FreeSurfer fsaverage5 (distribuida con nilearn)")

    # ---------------- atlas Harvard-Oxford
    ho = nib.load(os.path.join(ATLAS_DIR, "atlases", "atlas_harvard_oxford.nii.gz"))
    aff = ho.affine

    def vol(k):
        return np.asanyarray(ho.dataobj[..., k]).astype(np.float32)

    regiones = {}
    for rid, cfg in REGIONES_HO.items():
        vL, vR = vol(cfg["L"]), vol(cfg["R"])
        marcadores = []
        for hemi, v in (("L", vL), ("R", vR)):
            ijk = np.argwhere(v >= UMBRAL_PROB)
            xyz = nib.affines.apply_affine(aff, ijk)
            marcadores.append({"hemisferio": hemi,
                               "mni_mm": [round(float(c), 1) for c in xyz.mean(axis=0)],
                               "voxeles": int(len(ijk))})
        union = np.maximum(vL, vR)
        mv, mf = malla_desde_volumen(union, aff, nivel=UMBRAL_PROB)
        regiones[rid] = {"atlas": cfg["etiqueta"], "umbral_prob_pct": UMBRAL_PROB,
                         "marcadores": marcadores, "malla": malla_a_dict(mv, mf)}
        print(f"región {rid}: {len(mv)} vértices; marcadores {[m['mni_mm'] for m in marcadores]}")
    meta_fuentes.append("Regiones del MCC: atlas Harvard-Oxford (MNI152, 1 mm), probabilidad >= 50 %")

    # ---------------- contexto: tronco y cerebelo
    tronco = vol(101)
    mv, mf = malla_desde_volumen(tronco, aff, nivel=UMBRAL_PROB)
    contexto = {"tronco_encefalico": malla_a_dict(mv, mf)}
    aal = nib.load(os.path.join(ATLAS_DIR, "atlases", "atlas_aal.nii.gz"))
    lab = pd.read_csv(os.path.join(ATLAS_DIR, "atlases", "labels_aal.csv"))
    idx = lab[lab["name"].astype(str).str.contains("Cerebelum|Vermis")]["index"].astype(int).values
    cb = np.isin(np.asanyarray(aal.dataobj), idx).astype(np.float32) * 100
    mv, mf = malla_desde_volumen(cb, aal.affine, nivel=50, sigma=0.8)
    contexto["cerebelo"] = malla_a_dict(mv, mf)
    meta_fuentes.append("Cerebelo: atlas AAL; tronco encefálico: atlas Harvard-Oxford")

    # ---------------- alineación entre fuentes (control de calidad)
    plantilla = nib.load(os.path.join(ATLAS_DIR, "templates", "MNI152_T1_1mm_brain.nii.gz"))
    mask = np.asanyarray(plantilla.dataobj) > 0
    verts = np.vstack([cargar_cortex(h, subdividir=0, iter_suavizado=0)[0] for h in ("left", "right")])
    ijk = np.round(nib.affines.apply_affine(np.linalg.inv(plantilla.affine), verts)).astype(int)
    ok = np.all((ijk >= 0) & (ijk < np.array(mask.shape)), axis=1)
    dentro = np.zeros(len(verts), bool)
    dentro[ok] = mask[tuple(ijk[ok].T)]
    qc = {"pial_dentro_mascara_MNI152_pct": round(float(dentro.mean() * 100), 1)}
    print("control de alineación:", qc)

    salida = {"espacio": "MNI152 (mm); x: izquierda(-)/derecha(+), y: posterior(-)/anterior(+), z: inferior(-)/superior(+)",
              "fuentes": meta_fuentes, "control_calidad": qc,
              "cortex": cortex, "regiones": regiones, "contexto": contexto}
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    with open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, separators=(",", ":"))
    print("guardado:", os.path.abspath(SALIDA), round(os.path.getsize(SALIDA) / 1e6, 2), "MB")


if __name__ == "__main__":
    sys.exit(main())
