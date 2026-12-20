/**
 * brain.js - Escena 3D de MESSI (Three.js)
 *
 * Dibuja un cerebro humano real en 3D:
 *   - ambos hemisferios: superficie cortical (pial) FreeSurfer fsaverage5, con sombreado
 *     por curvatura (giros claros, surcos oscuros) y efecto holográfico;
 *   - las cuatro regiones del MCC como mallas del atlas Harvard-Oxford, ubicadas en
 *     coordenadas MNI reales (no inventadas);
 *   - cerebelo y tronco encefálico como contexto;
 *   - las conexiones del MCC como tubos 3D cuyo grosor y brillo dependen del peso w.
 *
 * Este módulo NO calcula nada del MCC: recibe los pesos ya calculados por Python.
 */
import * as THREE from "three";
import { OrbitControls } from "../vendor/three/OrbitControls.js";

export const REGION_COLORS = { P: "#f6c445", Am: "#ff5d73", H: "#52e0a0", Cg: "#b388ff" };
const CENTRO = new THREE.Vector3(0, -18, 8);          // centro aproximado del cerebro (mm MNI)
const DIST_MIN = 90, DIST_MAX = 620, DIST_INICIAL = 315;
const POLAR_MIN = 0.03 * Math.PI, POLAR_MAX = 0.97 * Math.PI;

// ----------------------------------------------------------------------------- utilidades
function decodificar(b64, Tipo) {
  const bin = atob(b64);
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new Tipo(u8.buffer);
}

function geometriaDesde(m, conSulc = true) {
  const g = new THREE.BufferGeometry();
  const pos = decodificar(m.positions, Float32Array);
  const idx = decodificar(m.indices, m.index_type === "uint16" ? Uint16Array : Uint32Array);
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  const sulc = m.sulc ? decodificar(m.sulc, Float32Array) : new Float32Array(pos.length / 3);
  if (conSulc) g.setAttribute("sulc", new THREE.BufferAttribute(sulc, 1));
  g.computeVertexNormals();
  g.computeBoundingSphere();
  return g;
}

// ----------------------------------------------------------------------------- material holográfico
const VERT = /* glsl */ `
  attribute float sulc;
  varying vec3 vNormalV; varying vec3 vToCam; varying float vSulc; varying float vZ;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vToCam = -mv.xyz;
    vNormalV = normalize(normalMatrix * normal);
    vSulc = sulc; vZ = position.z;
    gl_Position = projectionMatrix * mv;
  }`;
const FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uOpacity; uniform float uTime;
  varying vec3 vNormalV; varying vec3 vToCam; varying float vSulc; varying float vZ;
  void main() {
    vec3 n = normalize(vNormalV);
    if (!gl_FrontFacing) n = -n;
    vec3 v = normalize(vToCam);
    float ndv = clamp(dot(n, v), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.2);
    float diff = 0.30 + 0.70 * ndv;                          // luz desde la cámara
    float giro = mix(0.50, 1.18, smoothstep(0.55, -0.55, vSulc)); // sulc>0: surco (oscuro); sulc<0: giro (claro)
    float scan = 0.955 + 0.045 * sin(vZ * 1.3 + uTime * 0.8);   // barrido holográfico muy leve
    vec3 col = uColor * diff * giro * scan + vec3(0.30, 0.78, 1.0) * fres * 0.75;
    float a = uOpacity * (0.30 + 0.55 * fres + 0.35 * (giro - 0.50));
    gl_FragColor = vec4(col, clamp(a, 0.0, 1.0));
  }`;

function materialHolo(uniformes) {
  return new THREE.ShaderMaterial({
    uniforms: uniformes, vertexShader: VERT, fragmentShader: FRAG,
    transparent: true, depthWrite: false, side: THREE.FrontSide,
  });
}

// ----------------------------------------------------------------------------- escena
export function crearEscena({ contenedor, capaEtiquetas, assets, payload, onSeleccion, onHover }) {
  const reducirMovimiento = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  contenedor.appendChild(renderer.domElement);
  renderer.domElement.setAttribute("aria-label", "Cerebro tridimensional interactivo");
  renderer.domElement.tabIndex = 0;

  const escena = new THREE.Scene();
  const camara = new THREE.PerspectiveCamera(38, 1, 5, 2500);
  camara.up.set(0, 0, 1);                                 // z = superior (convención MNI)
  escena.add(camara);
  camara.add(new THREE.AmbientLight(0x9fb8e8, 0.55));
  const luz = new THREE.DirectionalLight(0xffffff, 1.15);
  luz.position.set(0.4, 0.6, 1.0);
  camara.add(luz);

  const controles = new OrbitControls(camara, renderer.domElement);
  controles.target.copy(CENTRO);
  controles.enableDamping = true;
  controles.dampingFactor = 0.08;
  controles.rotateSpeed = 0.7;
  controles.zoomSpeed = 0.9;
  controles.enablePan = false;
  controles.minDistance = DIST_MIN;
  controles.maxDistance = DIST_MAX;
  controles.minPolarAngle = POLAR_MIN;
  controles.maxPolarAngle = POLAR_MAX;

  // ---------------------------------------------------------------- cerebro: cortex y contexto
  const uniformesCortex = { uColor: { value: new THREE.Color("#6fa8e8") }, uOpacity: { value: 0.62 }, uTime: { value: 0 } };
  const uniformesContexto = { uColor: { value: new THREE.Color("#5f7aa8") }, uOpacity: { value: 0.55 }, uTime: uniformesCortex.uTime };
  const cortex = {};
  for (const lado of ["left", "right"]) {
    const m = new THREE.Mesh(geometriaDesde(assets.cortex[lado]), materialHolo(uniformesCortex));
    m.renderOrder = 3;
    m.name = `cortex-${lado}`;
    escena.add(m);
    cortex[lado] = m;
  }
  const contexto = new THREE.Group();
  contexto.name = "contexto";
  for (const [nombre, malla] of Object.entries(assets.contexto)) {
    const m = new THREE.Mesh(geometriaDesde(malla, true), materialHolo(uniformesContexto));
    m.renderOrder = 2;
    m.name = nombre;
    contexto.add(m);
  }
  escena.add(contexto);

  // ---------------------------------------------------------------- regiones del MCC
  const regiones = {};        // id -> {malla, material, marcadores:[{pos, esfera, etiqueta, hemi}]}
  const objetosPicking = [];
  for (const [rid, datos] of Object.entries(assets.regiones)) {
    const color = new THREE.Color(REGION_COLORS[rid]);
    const material = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.35, roughness: 0.45, metalness: 0.0 });
    const malla = new THREE.Mesh(geometriaDesde(datos.malla, false), material);
    malla.userData.region = rid;
    malla.renderOrder = 1;
    escena.add(malla);
    objetosPicking.push(malla);
    const marcadores = datos.marcadores.map((mk) => {
      const pos = new THREE.Vector3(...mk.mni_mm);
      const esfera = new THREE.Mesh(
        new THREE.SphereGeometry(2.6, 20, 14),
        new THREE.MeshBasicMaterial({ color: 0xffffff }));
      esfera.position.copy(pos);
      esfera.renderOrder = 1;
      const zona = new THREE.Mesh(                         // zona de clic más grande e invisible
        new THREE.SphereGeometry(8, 12, 8),
        new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false, colorWrite: false }));
      zona.position.copy(pos);
      zona.userData.region = rid;
      escena.add(esfera, zona);
      objetosPicking.push(zona);
      const etiqueta = document.createElement("button");
      etiqueta.type = "button";
      etiqueta.className = "etiqueta-region";
      etiqueta.dataset.region = rid;
      etiqueta.style.setProperty("--color-region", REGION_COLORS[rid]);
      etiqueta.textContent = `${rid}${mk.hemisferio === "L" ? "ᴵ" : "ᴰ"}`;
      etiqueta.setAttribute("aria-label", `${payload.regiones[rid].nombre}, hemisferio ${mk.hemisferio === "L" ? "izquierdo" : "derecho"}`);
      etiqueta.addEventListener("click", (e) => { e.stopPropagation(); seleccionar(rid); });
      capaEtiquetas.appendChild(etiqueta);
      return { pos, esfera, etiqueta, hemi: mk.hemisferio };
    });
    regiones[rid] = { malla, material, marcadores };
  }

  // ---------------------------------------------------------------- conexiones
  let modelo = "A";
  let seleccionada = null;
  let hover = null;
  let conexionesVisibles = true;
  const grupoConexiones = new THREE.Group();
  escena.add(grupoConexiones);
  const radioDePeso = (w) => 0.2 + 2.8 * w;                // mm: grosor proporcional al peso w
  const colorBajo = new THREE.Color("#2a6fdb"), colorAlto = new THREE.Color("#9ff8ff");

  function reconstruirConexiones() {
    for (const h of [...grupoConexiones.children]) {
      h.geometry.dispose(); h.material.dispose(); grupoConexiones.remove(h);
    }
    const pesos = payload.modelos[modelo].pesos_unicos;
    for (const hemi of ["L", "R"]) {
      for (const { par, peso } of pesos) {
        const [a, b] = par;
        const pa = regiones[a].marcadores.find((m) => m.hemi === hemi).pos;
        const pb = regiones[b].marcadores.find((m) => m.hemi === hemi).pos;
        const medio = pa.clone().add(pb).multiplyScalar(0.5);
        const largo = pa.distanceTo(pb);
        const lateral = new THREE.Vector3(hemi === "L" ? -1 : 1, 0, 0.4).normalize().multiplyScalar(0.16 * largo);
        const curva = new THREE.QuadraticBezierCurve3(pa, medio.add(lateral), pb);
        const geo = new THREE.TubeGeometry(curva, 28, radioDePeso(peso), 10, false);
        const col = colorBajo.clone().lerp(colorAlto, Math.min(1, peso / 0.7));
        const mat = new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.25 + 0.9 * peso, roughness: 0.4, transparent: true });
        const tubo = new THREE.Mesh(geo, mat);
        tubo.userData = { par, peso, hemi };
        tubo.renderOrder = 1;
        grupoConexiones.add(tubo);
      }
    }
    actualizarEstilos();
  }

  function actualizarEstilos() {
    grupoConexiones.visible = conexionesVisibles;
    for (const t of grupoConexiones.children) {
      const implicada = seleccionada && t.userData.par.includes(seleccionada);
      t.material.opacity = !seleccionada ? 0.9 : implicada ? 1.0 : 0.22;
    }
    for (const [rid, r] of Object.entries(regiones)) {
      const sel = rid === seleccionada, hov = rid === hover;
      r.material.emissiveIntensity = sel ? 1.0 : hov ? 0.75 : seleccionada ? 0.12 : 0.35;
      r.material.opacity = 1;
      for (const m of r.marcadores) {
        m.esfera.material.color.set(sel || hov ? REGION_COLORS[rid] : seleccionada ? "#5a6577" : "#e8f0ff");
        m.esfera.scale.setScalar(sel ? 1.5 : 1);
        m.etiqueta.classList.toggle("seleccionada", sel);
        m.etiqueta.classList.toggle("atenuada", !!seleccionada && !sel);
      }
    }
  }

  // ---------------------------------------------------------------- selección, vistas, controles
  function seleccionar(rid) {
    seleccionada = rid && regiones[rid] ? rid : null;
    actualizarEstilos();
    if (onSeleccion) onSeleccion(seleccionada);
  }
  function setModelo(m) { modelo = m; reconstruirConexiones(); }
  function setConexionesVisibles(v) { conexionesVisibles = !!v; actualizarEstilos(); }
  function setHemisferio(lado, v) { cortex[lado].visible = !!v; }
  function setContexto(v) { contexto.visible = !!v; }
  function setOpacidadCortex(x) { uniformesCortex.uOpacity.value = x; uniformesContexto.uOpacity.value = Math.min(0.9, x * 0.9); }

  const VISTAS = {
    inicial: [-1.0, 0.55, 0.62],
    izquierda: [-1, 0, 0.001], derecha: [1, 0, 0.001],
    superior: [0, -0.001, 1], frontal: [0, 1, 0.12], posterior: [0, -1, 0.12],
  };
  let transicion = null;
  function irAVista(nombre, animar = true) {
    const d = new THREE.Vector3(...(VISTAS[nombre] || VISTAS.inicial)).normalize();
    const destino = CENTRO.clone().add(d.multiplyScalar(DIST_INICIAL));
    if (!animar || reducirMovimiento) { camara.position.copy(destino); controles.update(); return; }
    const rel0 = camara.position.clone().sub(CENTRO);
    const rel1 = destino.clone().sub(CENTRO);
    const q = new THREE.Quaternion().setFromUnitVectors(rel0.clone().normalize(), rel1.clone().normalize());
    transicion = { t0: performance.now(), dur: 650, rel0, r0: rel0.length(), r1: rel1.length(), q };
  }
  function pasoTransicion(ahora) {
    if (!transicion) return;
    const k = Math.min(1, (ahora - transicion.t0) / transicion.dur);
    const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
    const qi = new THREE.Quaternion().slerp(transicion.q, e);
    const dir = transicion.rel0.clone().normalize().applyQuaternion(qi);
    camara.position.copy(CENTRO).add(dir.multiplyScalar(transicion.r0 + (transicion.r1 - transicion.r0) * e));
    if (k >= 1) transicion = null;
  }
  function restablecer() { irAVista("inicial", true); }

  /** Giro a partir de un movimiento en pantalla (rad): dx>0 mueve la superficie a la derecha; dy>0, hacia abajo. */
  function rotarPantalla(dx, dy) {
    transicion = null;
    const rel = camara.position.clone().sub(controles.target);
    const r = rel.length();
    let az = Math.atan2(rel.y, rel.x);
    let pol = Math.acos(THREE.MathUtils.clamp(rel.z / r, -1, 1));
    az -= dx;
    pol = THREE.MathUtils.clamp(pol - dy, POLAR_MIN, POLAR_MAX);
    camara.position.set(
      controles.target.x + r * Math.sin(pol) * Math.cos(az),
      controles.target.y + r * Math.sin(pol) * Math.sin(az),
      controles.target.z + r * Math.cos(pol));
    controles.update();
  }
  function zoomFactor(f) {
    transicion = null;
    const rel = camara.position.clone().sub(controles.target);
    const r = THREE.MathUtils.clamp(rel.length() * f, DIST_MIN, DIST_MAX);
    camara.position.copy(controles.target).add(rel.setLength(r));
    controles.update();
  }

  // ---------------------------------------------------------------- selección con el ratón
  const rayo = new THREE.Raycaster();
  const puntero = new THREE.Vector2();
  function regionBajoPuntero(ev) {
    // 1) etiquetas flotantes: no capturan el ratón (así la rueda y los arrastres siempre llegan al cerebro),
    //    pero un clic sobre una etiqueta visible selecciona su región
    for (const [rid, reg] of Object.entries(regiones)) {
      for (const m of reg.marcadores) {
        if (m.etiqueta.style.display === "none") continue;
        const b = m.etiqueta.getBoundingClientRect();
        if (ev.clientX >= b.left - 3 && ev.clientX <= b.right + 3 && ev.clientY >= b.top - 3 && ev.clientY <= b.bottom + 3) return rid;
      }
    }
    // 2) rayo 3D contra las regiones y las zonas de clic de los marcadores
    const r = renderer.domElement.getBoundingClientRect();
    puntero.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    rayo.setFromCamera(puntero, camara);
    const hit = rayo.intersectObjects(objetosPicking, false)[0];
    return hit ? hit.object.userData.region : null;
  }
  let inicioClic = null;
  renderer.domElement.addEventListener("pointerdown", (e) => { inicioClic = { x: e.clientX, y: e.clientY, t: performance.now() }; });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (!inicioClic) return;
    const mov = Math.hypot(e.clientX - inicioClic.x, e.clientY - inicioClic.y);
    const dur = performance.now() - inicioClic.t;
    inicioClic = null;
    if (mov > 5 || dur > 600) return;                      // fue un arrastre, no un clic
    seleccionar(regionBajoPuntero(e));
  });
  let pendienteHover = null;
  renderer.domElement.addEventListener("pointermove", (e) => {
    if (e.buttons) return;
    if (pendienteHover) return;
    pendienteHover = requestAnimationFrame(() => {
      pendienteHover = null;
      const rid = regionBajoPuntero(e);
      if (rid !== hover) { hover = rid; renderer.domElement.style.cursor = rid ? "pointer" : "grab"; actualizarEstilos(); if (onHover) onHover(rid); }
    });
  });
  renderer.domElement.addEventListener("pointerleave", () => { if (hover) { hover = null; actualizarEstilos(); if (onHover) onHover(null); } });
  renderer.domElement.style.cursor = "grab";

  // ---------------------------------------------------------------- bucle de dibujo
  const v3 = new THREE.Vector3();
  function actualizarEtiquetas() {
    const ancho = renderer.domElement.clientWidth, alto = renderer.domElement.clientHeight;
    for (const [rid, r] of Object.entries(regiones)) {
      // para no saturar la pantalla, cada región muestra la etiqueta del marcador más cercano a la cámara
      // (las dos si la región está seleccionada)
      let cercano = r.marcadores[0];
      for (const m of r.marcadores) if (m.pos.distanceToSquared(camara.position) < cercano.pos.distanceToSquared(camara.position)) cercano = m;
      for (const m of r.marcadores) {
        v3.copy(m.pos).project(camara);
        const hemiVisible = m.hemi === "L" ? cortex.left.visible : cortex.right.visible;
        const mostrar = (m === cercano || rid === seleccionada) && v3.z < 1 && Math.abs(v3.x) < 1.1 && Math.abs(v3.y) < 1.1;
        m.etiqueta.style.display = mostrar ? "" : "none";
        m.etiqueta.classList.toggle("sin-hemisferio", !hemiVisible);
        if (mostrar) m.etiqueta.style.transform = `translate(${(v3.x * 0.5 + 0.5) * ancho}px, ${(-v3.y * 0.5 + 0.5) * alto}px) translate(-50%, -135%)`;
      }
    }
  }
  function redimensionar() {
    const w = contenedor.clientWidth || 1, h = contenedor.clientHeight || 1;
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = "100%"; renderer.domElement.style.height = "100%";
    camara.aspect = w / h; camara.updateProjectionMatrix();
  }
  new ResizeObserver(redimensionar).observe(contenedor);
  redimensionar();

  let cuadros = 0;
  const reloj = new THREE.Clock();
  function dibujar() {
    const ahora = performance.now();
    pasoTransicion(ahora);
    controles.update();
    uniformesCortex.uTime.value = reloj.getElapsedTime();
    if (seleccionada && !reducirMovimiento) {              // pulso muy leve de la región seleccionada
      regiones[seleccionada].material.emissiveIntensity = 0.85 + 0.2 * Math.sin(ahora / 320);
    }
    actualizarEtiquetas();
    renderer.render(escena, camara);
    cuadros++;
  }
  renderer.setAnimationLoop(dibujar);

  irAVista("inicial", false);
  reconstruirConexiones();

  return {
    seleccionar, setModelo, setConexionesVisibles, setHemisferio, setContexto, setOpacidadCortex,
    irAVista, restablecer, rotarPantalla, zoomFactor,
    getEstado() {
      const rel = camara.position.clone().sub(controles.target);
      return {
        seleccionada, modelo, hover, conexionesVisibles, cuadros,
        hemisferios: { izquierdo: cortex.left.visible, derecho: cortex.right.visible },
        contexto: contexto.visible, opacidad: uniformesCortex.uOpacity.value,
        camara: {
          posicion: camara.position.toArray().map((x) => +x.toFixed(2)),
          distancia: +rel.length().toFixed(2),
          azimutGrados: +THREE.MathUtils.radToDeg(Math.atan2(rel.y, rel.x)).toFixed(2),
          polarGrados: +THREE.MathUtils.radToDeg(Math.acos(rel.z / rel.length())).toFixed(2),
        },
        tubos: grupoConexiones.children.map((t) => ({ par: t.userData.par.join("-"), hemi: t.userData.hemi, peso: t.userData.peso, radio: +t.geometry.parameters.radius.toFixed(3) })),
        marcadores: Object.fromEntries(Object.entries(regiones).map(([k, r]) => [k, r.marcadores.map((m) => m.pos.toArray())])),
        renderer: renderer.getContext().getParameter(renderer.getContext().VERSION),
      };
    },
    proyectarMarcador(rid, hemi = "L") {                   // posición en píxeles (para pruebas de clic)
      const m = regiones[rid].marcadores.find((x) => x.hemi === hemi);
      const v = m.pos.clone().project(camara);
      const r = renderer.domElement.getBoundingClientRect();
      return { x: r.left + (v.x * 0.5 + 0.5) * r.width, y: r.top + (-v.y * 0.5 + 0.5) * r.height, delante: v.z < 1 };
    },
    elemento: renderer.domElement,
    controles,                                             // expuesto para diagnóstico y pruebas
    liberar() { renderer.setAnimationLoop(null); renderer.dispose(); },
  };
}
