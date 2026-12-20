# Componentes de terceros

| Componente | Uso | Licencia |
|---|---|---|
| three.js r170 (`static/vendor/three/`) | Gráficos 3D (WebGL) | MIT |
| MediaPipe Hands 0.4 (`static/vendor/mediapipe/hands/`) | Reconocimiento de la mano en el navegador (WebAssembly) | Apache-2.0 |
| FreeSurfer fsaverage5 (vía nilearn) | Superficie cortical (pial) y curvatura | Licencia de FreeSurfer (uso académico) |
| Atlas Harvard-Oxford (vía atlasreader / FSL) | Etiquetas de amígdala, hipocampo, cingulada, corteza frontal medial y tronco | Licencia de FSL (uso no comercial) |
| Atlas AAL (vía atlasreader) | Cerebelo | Uso en investigación; citar a Tzourio-Mazoyer et al. (2002) |
| Plantilla MNI152 (vía atlasreader) | Control de alineación | Uso en investigación |
| Flask, NumPy | Servidor y cálculo | BSD-3-Clause |

Los recursos anatómicos se incluyen ya procesados en `static/data/brain_assets.json`.
Revisa las licencias anteriores si vas a usar MESSI fuera de un contexto académico.
