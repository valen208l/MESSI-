# MESSI 

Interfaz científica 3D que complementa el **MCC (Modelo de Comparación Cerebral)**: un cerebro humano
tridimensional, con las cuatro regiones del MCC seleccionables, la red de conectividad simulada y los
resultados matemáticos reales del MCC.

> **Datos simulados.** Los valores del MCC son simulados con fines educativos: no son mediciones, no
> representan personas y no sirven para diagnosticar, clasificar ni predecir conductas.
> **La cámara**, si se activa, solo controla la interfaz con gestos de la mano: se procesa en tu navegador,
> no se envía a ningún servidor, no mide actividad cerebral y no analiza personas.

## Arquitectura

```
mcc_core.py      Núcleo matemático del MCC (única fuente de los cálculos)
mcc_analysis.py  Análisis por lotes del MCC (tablas, figuras, Excel); importa mcc_core
app.py           Servidor Flask: expone mcc_core como JSON (/api/mcc) y sirve la interfaz
static/          Interfaz web (JavaScript sin compilar; three.js y MediaPipe incluidos en local)
  data/brain_assets.json   Cerebro real: superficie cortical, regiones, cerebelo y tronco
tools/           Construcción de los recursos anatómicos (solo para regenerarlos)
tests/           Pruebas (Python, Node y navegador real)
```

La interfaz **no recalcula nada del MCC**: muestra lo que entrega Python.
El análisis por lotes y MESSI importan el mismo `mcc_core.py` (se comprobó que las 11 tablas y las
141 verificaciones del análisis son idénticas antes y después de separar el núcleo).

## Instalación y ejecución

Requiere Python 3.10 o superior (se probó con 3.12). En Windows (PowerShell), dentro de esta carpeta:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Abre **http://127.0.0.1:5000** en Chrome, Edge o Firefox. No necesita internet (three.js y MediaPipe están
en `static/vendor`). Si el puerto 5000 está ocupado: `$env:PORT=5055; python app.py`.

Si `pip` falla con Python 3.14 (versión muy reciente), instala Python 3.12 o 3.13 y repite.
Usa siempre `python -m pip` para instalar en el mismo Python que ejecuta el programa.

Análisis por lotes del MCC (tablas, figuras, Excel): `python -m pip install -r requirements-analisis.txt` y
`python mcc_analysis.py`.

## Uso

| Acción | Ratón / teclado |
|---|---|
| Rotar el cerebro | Arrastrar |
| Acercar / alejar | Rueda |
| Seleccionar una región | Clic en el cerebro, en su etiqueta, o en la lista de la izquierda |
| Deseleccionar | `Esc` o la ✕ del panel |
| Restablecer la vista | Botón «Restablecer» o `R` |
| Vistas predefinidas | Selector «Vistas…» |
| Mostrar u ocultar conexiones | Botón «Conexiones» o `C` |
| Ver estructuras profundas / la cara medial | Opacidad, ocultar un hemisferio, ocultar cerebelo y tronco |
| Cambiar de modelo | Botones A, B, C (la red y el panel se actualizan) |

Al seleccionar una región, el panel muestra su nombre y abreviatura, su función, su localización (etiqueta del
atlas y coordenadas MNI), los datos simulados del modelo, la gráfica de su función temporal y sus operaciones
matemáticas (fórmula, sustitución con números y resultado).

**Red de conectividad.** Cada tubo une dos regiones y su **grosor y brillo son proporcionales al peso *w*
(0–1)** de la matriz del modelo (radio = 0,2 + 2,8·*w* mm). La misma matriz se dibuja en ambos hemisferios.

### Control con cámara y gestos (opcional)

Botón «📷 Cámara y gestos». El navegador pedirá permiso. Si lo niegas, todo lo demás sigue funcionando.

| Gesto | Efecto |
|---|---|
| Mover la mano lateralmente | Rotar el cerebro en horizontal |
| Subir o bajar la mano | Cambiar el ángulo de visualización |
| Pinza: acercar pulgar e índice | Acercar la cámara |
| Separar pulgar e índice | Alejar la cámara |
| Mano quieta | Sin movimiento |

Los gestos usan zona muerta, suavizado y límites por fotograma (sin saltos bruscos). En «Ajustes de gestos»
puedes cambiar la sensibilidad de rotación y de zoom, el suavizado, el modelo de mano (rápido o preciso) y la
vista previa. Consejo: buena luz, la mano a unos 40–60 cm de la cámara y el fondo sin otras manos.

## Datos anatómicos

- **Cerebro**: superficie pial FreeSurfer *fsaverage5* de ambos hemisferios (≈ 82 000 triángulos tras una
  subdivisión suavizada), sombreada con la curvatura real (giros claros, surcos oscuros).
- **Regiones del MCC**: etiquetas del atlas *Harvard-Oxford* (probabilidad ≥ 50 %) en espacio MNI152:
  P = *Frontal Medial Cortex* (vmPFC), Am = amígdala, H = hipocampo, Cg = *Cingulate Gyrus, anterior division*.
  Los marcadores están en los **centroides del atlas** (mm MNI): no se inventó ninguna ubicación.
- **Contexto**: cerebelo (atlas AAL) y tronco encefálico (Harvard-Oxford).
- **Alineación**: el 99,2 % de los vértices corticales caen dentro de la máscara del cerebro MNI152.

Limitaciones: fsaverage5 es una resolución moderada (se ven los giros principales, no el detalle fino); es un
cerebro *promedio*, no el de una persona; las regiones del atlas son aproximaciones probabilísticas y la etiqueta
«Frontal Medial Cortex» se usa como representación de la vmPFC.

## Pruebas

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests -q            # API, valores del MCC, recursos anatómicos, sin cálculos duplicados en JS
node tests/test_gestures.mjs         # lógica de gestos con manos sintéticas
python app.py                        # en otra terminal, luego:
python tests/e2e_messi.py http://127.0.0.1:5000   # navegador real (Playwright/Chromium)
```

Qué se comprobó en esta entrega (todo pasó): 8 pruebas de Python, 13 de gestos y 58 de navegador real
(carga sin errores, render continuo, rotación y zoom con ratón, restablecer y vistas, selección de las cuatro
regiones, cambio de modelo y red, conexiones, hemisferios, opacidad, permiso de cámara denegado, carga real de
MediaPipe con una cámara simulada y gestos con manos sintéticas).

**Qué NO se pudo comprobar aquí:** el reconocimiento de una mano real frente a una cámara real, y el
rendimiento en una GPU real (las pruebas usan un navegador sin GPU, con renderizado por software, mucho más
lento). Pruébalo con tu cámara y ajusta la sensibilidad si hace falta.

## Solución de problemas

- *«No se pudo iniciar MESSI» / sin WebGL*: activa la aceleración por hardware del navegador o actualiza los controladores de la GPU.
- *La cámara no se activa*: debe abrirse como `http://127.0.0.1:5000` o `http://localhost:5000`; permite el permiso de cámara y cierra otras apps que la usen.
- *Los gestos van lentos*: en «Ajustes de gestos» elige «Rápido (lite)» y cierra otras pestañas.
- *Regenerar el cerebro 3D*: `python tools/build_brain_assets.py` (requiere `requirements-dev.txt`).


-------------------------------------------------------------------------------------------------------------------------------------------------------
**Algo importante para el MCC**: Para ello fuerón las verificaciones. Asi que si ejecutas el archivo que esta en MESSI, que es mcc_analysis por aparte, puedes ver las verificaciones y la estructura que se tuvo para las figuras tambien, el cual fue como el motorcito para complementar a MESSI. 
