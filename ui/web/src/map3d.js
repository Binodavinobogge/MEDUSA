// MEDUSA network map: an isometric 3D scene made with three.js.
//
// Look: deep-blue slabs with a lime edge strip on a fine grid, circuit-style links, an
// orthographic camera (no perspective distortion) and glass name chips. Status is shown by the
// colour of each slab's edge strip: lime online, blue-grey offline, coral to check.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, ...}]}
//   MedusaMap.setMessage(text)    shown when there is nothing to draw
//   MedusaMap.select(mac)         select a device from outside ("" clears)
// Events go back to Python as console lines that start with "MEDUSA:" (see ui/map_web.py).
import * as THREE from "three";

const ACCENT = {
  Router: "#7fd0ff", PC: "#7fd0ff", Telefono: "#7fd0ff", Tablet: "#7fd0ff", TV: "#7fd0ff",
  Stampante: "#7fd0ff", "Assistente vocale": "#b8f53c", "Dispositivo smart": "#b8f53c", Sconosciuto: "#8aa0bd",
};
const OK = 0xb8f53c, OFF = 0x6f88ad, ALERT = 0xff7b8a, BLUE = 0x7fd0ff;
const RING = 6.2;                       // scene units for radius 1.0 of the layout
const PITCH = 0.85;                     // camera elevation in radians; the view looks straight at the rows
const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const emit = (kind, value = "") => console.log(`MEDUSA:${kind}:${value}`);

// ------------------------------------------------------------------ renderer
const stage = document.getElementById("stage");
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
} catch (error) {
  emit("nowebgl", String(error));
  throw error;
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera(-10, 10, 10, -10, -60, 60);

// -------------------------------------------------------------------- lights
scene.add(new THREE.HemisphereLight(0xe3eeff, 0x2a4272, 2.3));
const sun = new THREE.DirectionalLight(0xffffff, 1.7);
sun.position.set(-6, 12, 7);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, near: 1, far: 40 });
sun.shadow.radius = 4; sun.shadow.bias = -0.0005;
scene.add(sun);

// --------------------------------------------------------------------- floor
function glowTexture(rgb, size = 128) {
  const c = document.createElement("canvas"); c.width = c.height = size;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, `rgba(${rgb},0.9)`); grad.addColorStop(1, `rgba(${rgb},0)`);
  g.fillStyle = grad; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const glowLime = glowTexture("184,245,60"), glowCoral = glowTexture("255,123,138"), glowBlue = glowTexture("127,208,255");

const catcher = new THREE.Mesh(new THREE.PlaneGeometry(40, 40).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: 0.38 }));
catcher.receiveShadow = true; catcher.position.y = 0.001;
scene.add(catcher);
const grid = new THREE.GridHelper(40, 40, 0x2b5f8a, 0x1f4670);
grid.position.y = 0.002;
grid.material.transparent = true; grid.material.opacity = 0.6;
scene.add(grid);
const setRings = () => {};

// ----------------------------------------------------------------- materials
const paint = {};
function lambert(color) { return (paint[color] ||= new THREE.MeshStandardMaterial({ color, roughness: 0.42, metalness: 0.15 })); }
const BODY = 0xe6ecf6, DARK = 0x2b3f66, DARKER = 0x182640, PAPER = 0xffffff;
const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x0a1426, transparent: true, opacity: 0.55 });

// A solid with crisp edges, like a drawing.
function solid(geometry, color, { edges = true, cast = true } = {}) {
  const mesh = new THREE.Mesh(geometry, typeof color === "number" ? lambert(color) : color);
  mesh.castShadow = cast; mesh.receiveShadow = true;
  if (edges) mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 28), edgeMaterial));
  return mesh;
}
const box = (w, h, d, color, opts) => solid(new THREE.BoxGeometry(w, h, d), color, opts);
const cyl = (rt, rb, h, color, seg = 40) => solid(new THREE.CylinderGeometry(rt, rb, h, seg), color);
const at = (obj, x, y, z) => { obj.position.set(x, y, z); return obj; };
function screenOf(w, h, accent) {
  const c = new THREE.Color(accent).multiplyScalar(0.3);
  return new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: c }));
}

// ------------------------------------------------------------------- models
// Each builder returns a Group standing on y = 0 and about one unit wide.
const MODELS = {
  PC(a) {
    const g = new THREE.Group();
    g.add(at(box(0.42, 0.03, 0.26, DARK), 0, 0.015, 0));
    g.add(at(box(0.08, 0.3, 0.05, DARK), 0, 0.18, -0.02));
    g.add(at(box(1.0, 0.62, 0.05, BODY), 0, 0.62, 0));
    g.add(at(screenOf(0.92, 0.54, a), 0, 0.62, 0.0265));
    g.add(at(box(0.62, 0.02, 0.2, DARK), 0, 0.01, 0.42));
    return g;
  },
  Telefono(a) {
    const g = new THREE.Group();
    const body = at(box(0.34, 0.7, 0.05, BODY), 0, 0.43, 0); g.add(body);
    body.add(at(screenOf(0.3, 0.64, a), 0, 0, 0.0265));
    g.add(at(box(0.34, 0.03, 0.22, DARK), 0, 0.015, -0.02));
    g.rotation.x = -0.14;
    return g;
  },
  Tablet(a) {
    const g = new THREE.Group();
    const body = at(box(0.82, 0.58, 0.04, BODY), 0, 0.36, 0); g.add(body);
    body.add(at(screenOf(0.76, 0.52, a), 0, 0, 0.0215));
    g.add(at(box(0.5, 0.03, 0.2, DARK), 0, 0.015, -0.02));
    g.rotation.x = -0.2;
    return g;
  },
  TV(a) {
    const g = new THREE.Group();
    const panel = at(box(1.5, 0.84, 0.05, DARKER), 0, 0.62, 0); g.add(panel);
    panel.add(at(screenOf(1.44, 0.78, a), 0, 0, 0.0265));
    for (const x of [-0.5, 0.5]) g.add(at(box(0.1, 0.2, 0.2, DARK), x, 0.1, -0.02));
    return g;
  },
  Stampante(a) {
    const g = new THREE.Group();
    g.add(at(box(1.0, 0.34, 0.66, BODY), 0, 0.17, 0));
    g.add(at(box(0.7, 0.03, 0.3, DARK), 0, 0.36, -0.1));
    g.add(at(box(0.56, 0.012, 0.3, PAPER), 0, 0.2, 0.42));
    g.add(at(box(0.05, 0.02, 0.02, new THREE.MeshBasicMaterial({ color: a }), { edges: false }), 0.38, 0.35, 0.335));
    return g;
  },
  "Assistente vocale"(a) {
    const g = new THREE.Group();
    g.add(at(cyl(0.3, 0.32, 0.56, DARK), 0, 0.28, 0));
    g.add(at(cyl(0.3, 0.3, 0.03, BODY), 0, 0.575, 0));
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.012, 8, 64).rotateX(Math.PI / 2), new THREE.MeshBasicMaterial({ color: a }));
    g.add(at(ring, 0, 0.595, 0));
    return g;
  },
  "Dispositivo smart"() {
    const g = new THREE.Group();
    g.add(at(cyl(0.13, 0.16, 0.22, DARK), 0, 0.11, 0));
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.27, 32, 24), lambert(0xeef0f3));
    bulb.castShadow = true;
    g.add(at(bulb, 0, 0.45, 0));
    return g;
  },
  Sconosciuto() {
    const g = new THREE.Group();
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"); x.fillStyle = "#e6ecf6"; x.fillRect(0, 0, 128, 128);
    x.fillStyle = "#2b3f66"; x.font = "bold 84px Segoe UI, system-ui, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("?", 64, 70);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const cube = box(0.5, 0.5, 0.5, new THREE.MeshStandardMaterial({ map: t, roughness: 0.45 }));
    cube.position.y = 0.25; cube.rotation.y = 0.5; g.add(cube);
    return g;
  },
  Router(a) {
    const g = new THREE.Group();
    g.add(at(box(1.7, 0.28, 1.05, BODY), 0, 0.14, 0));
    g.add(at(box(1.2, 0.05, 0.01, DARKER, { edges: false }), 0, 0.15, 0.5275));
    [0x7fd0ff, 0xb8f53c, 0xb8f53c, 0xffd666].forEach((c, i) => {
      const led = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.03, 0.01), new THREE.MeshBasicMaterial({ color: c }));
      led.position.set(-0.3 + i * 0.2, 0.15, 0.535); led.userData.blink = i; g.add(led);
    });
    for (const x of [-0.62, 0.62]) g.add(at(box(0.07, 0.85, 0.07, DARK), x, 0.7, -0.4));
    return g;
  },
};

// -------------------------------------------------------------------- state
const nodeGroup = new THREE.Group(); scene.add(nodeGroup);
const linkGroup = new THREE.Group(); scene.add(linkGroup);
const busGroup = new THREE.Group(); scene.add(busGroup);
let hub = null;
const nodes = new Map();
let info = {};
let selectedMac = "";
let hoverMac = "";
let message = "";
const startedAt = performance.now();

const labels = document.getElementById("labels");
const hud = { title: document.getElementById("title"), sub: document.getElementById("subtitle"), empty: document.getElementById("empty") };
const accentFor = (kind) => ACCENT[kind] || ACCENT.Sconosciuto;
const stateColor = (d) => (d.flagged ? ALERT : d.online ? OK : OFF);

// Base plate: a deep-blue slab with a glowing strip along its two front edges (status colour).
function makePlate(size = 1.9) {
  const slab = new THREE.Mesh(new THREE.BoxGeometry(size, 0.14, size),
    new THREE.MeshStandardMaterial({ color: 0x2c5199, roughness: 0.32, metalness: 0.2 }));
  slab.position.y = 0.07; slab.receiveShadow = true; slab.castShadow = true;
  slab.add(new THREE.LineSegments(new THREE.EdgesGeometry(slab.geometry), new THREE.LineBasicMaterial({ color: 0x0a1a3a })));
  const stripMaterial = new THREE.MeshBasicMaterial({ color: OK });
  const h = size / 2;
  const strips = [new THREE.BoxGeometry(size + 0.04, 0.05, 0.05), new THREE.BoxGeometry(0.05, 0.05, size + 0.04)];
  const a = new THREE.Mesh(strips[0], stripMaterial); a.position.set(0, 0.06, h);
  const b = new THREE.Mesh(strips[1], stripMaterial); b.position.set(h, 0.06, 0);
  slab.add(a, b);
  // four small studs on the corners of the top face
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([x, z]) => {
    const dot = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.012, 10), new THREE.MeshBasicMaterial({ color: 0x5d8fd0 }));
    dot.position.set(x * (h - 0.16), 0.073, z * (h - 0.16)); slab.add(dot);
  });
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(size * 2.4, size * 2.4).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: glowLime, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.22 }));
  glow.position.y = -0.065; slab.add(glow);
  return { slab, outline: { material: stripMaterial }, glow };
}

function makeLabel() {
  const el = document.createElement("div");
  el.className = "tag";
  el.innerHTML = '<span class="name"></span><span class="state"></span><span class="meta"></span>';
  labels.appendChild(el);
  return el;
}

// Rows layout: the router on top, the devices below in tidy rows, grouped by kind.
const SPACING_X = 3.5, SPACING_Z = 3.3, HUB_GAP = 3.9;
let layout = { w: 8, d: 8, cx: 0, cz: 0, hubZ: 0, busZ: [] };
const KIND_ORDER = ["PC", "Telefono", "Tablet", "TV", "Stampante", "Assistente vocale", "Dispositivo smart", "Sconosciuto"];
function arrange(list) {
  const sorted = [...list].sort((a, b) => {
    const ka = KIND_ORDER.indexOf(a.kind), kb = KIND_ORDER.indexOf(b.kind);
    return (ka < 0 ? 99 : ka) - (kb < 0 ? 99 : kb) || String(a.name).localeCompare(String(b.name));
  });
  const n = sorted.length;
  const cols = Math.max(1, Math.min(5, Math.ceil(Math.sqrt(n * 1.7))));
  const rows = Math.max(1, Math.ceil(n / cols));
  const hubZ = -HUB_GAP - ((rows - 1) * SPACING_Z) / 2;
  const places = new Map();
  sorted.forEach((d, i) => {
    const row = Math.floor(i / cols), inRow = Math.min(cols, n - row * cols), col = i % cols;
    places.set(d.mac, { x: (col - (inRow - 1) / 2) * SPACING_X, z: hubZ + HUB_GAP + row * SPACING_Z, row, inRow });
  });
  const busZ = Array.from({ length: rows }, (_, r) => hubZ + HUB_GAP + r * SPACING_Z - 1.55);
  layout = { w: (cols - 1) * SPACING_X + 3.4, d: HUB_GAP + (rows - 1) * SPACING_Z + 3.8, cx: 0, cz: hubZ + (HUB_GAP + (rows - 1) * SPACING_Z) / 2, hubZ, busZ, places };
}

function buildNode(data) {
  const group = new THREE.Group();
  const plate = makePlate();
  group.add(plate.slab);
  const model = (MODELS[data.kind] || MODELS.Sconosciuto)(accentFor(data.kind));
  model.position.y = 0.12;
  group.add(model);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.1, 1.6, 12), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.7; pick.userData.mac = data.mac; group.add(pick);
  nodeGroup.add(group);
  return { data, group, plate, model, pick, label: makeLabel(), born: performance.now(), link: null, pulse: null };
}

function disposeNode(rec) {
  nodeGroup.remove(rec.group);
  rec.label.remove();
  dropLink(rec);
}
function dropLink(rec) {
  if (rec.link) { linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); rec.link = rec.pulse = null; }
}

function bar(group, a, b, color, opacity, width = 0.05) {
  const length = a.distanceTo(b);
  if (length < 0.01) return;
  const m = new THREE.Mesh(new THREE.BoxGeometry(length, 0.02, width), new THREE.MeshBasicMaterial({ color, transparent: true, opacity }));
  m.position.copy(a).lerp(b, 0.5);
  m.rotation.y = -Math.atan2(b.z - a.z, b.x - a.x);
  group.add(m);
}
function dot(group, p, color, r = 0.08) {
  const d = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.03, 14), new THREE.MeshBasicMaterial({ color }));
  d.position.copy(p); group.add(d);
}
function buildBus() {
  // the shared wiring: a spine from the router down, and one bus across each row
  busGroup.clear();
  const place = [...layout.places.values()];
  if (!place.length) return;
  const y = 0.03, top = new THREE.Vector3(0, y, layout.hubZ), last = layout.busZ[layout.busZ.length - 1];
  bar(busGroup, top, new THREE.Vector3(0, y, last), OK, 0.55, 0.07);
  layout.busZ.forEach((z, r) => {
    const xs = place.filter((p) => p.row === r).map((p) => p.x);
    const lo = Math.min(0, ...xs), hi = Math.max(0, ...xs);
    bar(busGroup, new THREE.Vector3(lo, y, z), new THREE.Vector3(hi, y, z), OK, 0.55, 0.07);
    dot(busGroup, new THREE.Vector3(0, y, z), OK, 0.11);
  });
}
function buildLink(rec) {
  const place = layout.places.get(rec.data.mac);
  const y = 0.03, bz = layout.busZ[place.row];
  const path = [new THREE.Vector3(0, y, layout.hubZ), new THREE.Vector3(0, y, bz), new THREE.Vector3(place.x, y, bz), new THREE.Vector3(place.x, y, place.z)];
  const online = rec.data.online;
  const color = rec.data.flagged ? ALERT : online ? OK : OFF;
  const group = new THREE.Group();
  bar(group, path[2], path[3], color, online ? 0.9 : 0.55, 0.06);
  dot(group, path[2], color); dot(group, path[3], color, 0.06);
  const pulse = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.04, 16), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  pulse.visible = false;
  linkGroup.add(group); linkGroup.add(pulse);
  const lengths = path.slice(1).map((p, i) => p.distanceTo(path[i]));
  rec.link = group; rec.pulse = pulse; rec.path = path; rec.lengths = lengths; rec.total = lengths.reduce((a, b) => a + b, 0);
}
function pointAt(rec, u) {
  let d = u * rec.total;
  for (let i = 0; i < rec.lengths.length; i++) {
    if (d <= rec.lengths[i] || i === rec.lengths.length - 1) return rec.pulse.position.lerpVectors(rec.path[i], rec.path[i + 1], Math.min(1, d / (rec.lengths[i] || 1)));
    d -= rec.lengths[i];
  }
}

function applyState(rec) {
  const d = rec.data;
  rec.plate.outline.material.color.set(stateColor(d));
  const l = rec.label;
  l.querySelector(".name").textContent = d.name;
  const color = "#" + stateColor(d).toString(16).padStart(6, "0");
  l.querySelector(".state").textContent = d.flagged ? "Controllare" : d.online ? "Online" : "Non visto";
  l.querySelector(".state").style.color = color;
  l.querySelector(".meta").textContent = `${d.kind}${d.estimated ? " (stima)" : ""} · ${d.ip || "—"}`;
  l.classList.toggle("flagged", !!d.flagged);
  l.classList.toggle("offline", !d.online);
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  arrange(incoming);
  buildBus();
  const seen = new Set();
  incoming.forEach((data) => {
    seen.add(data.mac);
    let rec = nodes.get(data.mac);
    if (!rec || rec.data.kind !== data.kind) {
      if (rec) disposeNode(rec);
      rec = buildNode(data);
      nodes.set(data.mac, rec);
      rec.born = performance.now() + nodes.size * 40;
    }
    rec.data = data;
    const spot = layout.places.get(data.mac);
    rec.group.position.set(spot.x, 0, spot.z);
    dropLink(rec);
    buildLink(rec);
    applyState(rec);
  });
  for (const [mac, rec] of nodes) if (!seen.has(mac)) { disposeNode(rec); nodes.delete(mac); }
  if (hub) { scene.remove(hub.group); hub.label.remove(); hub = null; }
  if (payload.router) buildHub(payload.router);
  if (selectedMac && !nodes.has(selectedMac) && !(payload.router && payload.router.mac === selectedMac)) selectedMac = "";
  updateHud();
  resize();
}

function buildHub(data) {
  const group = new THREE.Group();
  const plate = makePlate(3.0);
  plate.outline.material.color.set(BLUE);
  group.add(plate.slab);
  const ringMat = new THREE.LineBasicMaterial({ color: OK, transparent: true, opacity: 0.85 });
  [1.0, 1.3].forEach((r, i) => {
    const pts = Array.from({ length: 97 }, (_, k) => new THREE.Vector3(Math.cos(k / 96 * 6.2832) * r, 0.16, Math.sin(k / 96 * 6.2832) * r));
    group.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), i ? ringMat.clone() : ringMat));
  });
  const model = MODELS.Router(ACCENT.Router); model.position.y = 0.14; model.scale.setScalar(0.9); group.add(model);
  group.position.set(0, 0, layout.hubZ);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.8, 1.8, 1.6, 16), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.8; pick.userData.mac = data.mac; group.add(pick);
  scene.add(group);
  const label = makeLabel();
  label.classList.add("hubtag");
  label.querySelector(".name").textContent = "Router";
  label.querySelector(".state").textContent = data.ip || "";
  label.querySelector(".state").style.color = "#b8f53c";
  hub = { group, model, pick, label, data };
}

function updateHud() {
  hud.title.textContent = "Mappa di rete";
  const parts = [];
  if (info.router_ip) parts.push(`Router ${info.router_ip}`);
  if (info.subnet) parts.push(`rete ${info.subnet}`);
  parts.push(`${info.total || 0} ${info.total === 1 ? "dispositivo" : "dispositivi"}`, `${info.online || 0} in linea`);
  if (info.flagged) parts.push(`${info.flagged} da controllare`);
  hud.sub.textContent = parts.join("  ·  ");
  const empty = !hub && nodes.size === 0;
  hud.empty.textContent = message;
  hud.empty.style.display = empty ? "flex" : "none";
}

// ------------------------------------------------------------------- camera
const cam = { yaw: 0, pitch: PITCH, zoom: 1, focus: new THREE.Vector3(0, 0.4, 0),
  tyaw: 0, tpitch: PITCH, tzoom: 1, tfocus: new THREE.Vector3(0, 0.4, 0) };

function fitHalfHeight() {
  // half of the visible height that shows the whole layout, whatever the window shape is
  const aspect = camera.aspect || 1;
  const vertical = (layout.d * Math.sin(PITCH) + 2.6) / 2 + 0.5;
  const horizontal = (layout.w / 2 + 0.8) / aspect;
  return Math.max(vertical, horizontal);
}

function resize() {
  const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
  renderer.setSize(w, h, false);
  renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
  camera.aspect = w / h;
  const hh = fitHalfHeight();
  Object.assign(camera, { left: -hh * camera.aspect, right: hh * camera.aspect, top: hh, bottom: -hh });
  camera.updateProjectionMatrix();
  cam.tfocus.set(layout.cx, 0.4, layout.cz);
}
new ResizeObserver(resize).observe(stage);

// -------------------------------------------------------------- interaction
const ray = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let drag = null;

function pick(event) {
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1);
  ray.setFromCamera(pointer, camera);
  const targets = [...[...nodes.values()].map((r) => r.pick), ...(hub ? [hub.pick] : [])];
  const hit = ray.intersectObjects(targets, false)[0];
  return hit ? hit.object.userData.mac : "";
}
const dom = renderer.domElement;
dom.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, moved: false }; dom.setPointerCapture(e.pointerId); });
dom.addEventListener("pointermove", (e) => {
  if (drag) {
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    if (drag.moved) {
      cam.tyaw -= dx * 0.006; cam.tpitch = THREE.MathUtils.clamp(cam.tpitch + dy * 0.004, 0.35, 1.2);
      drag.x = e.clientX; drag.y = e.clientY;
    }
    return;
  }
  const mac = pick(e);
  if (mac !== hoverMac) { hoverMac = mac; dom.style.cursor = mac ? "pointer" : "grab"; }
});
dom.addEventListener("pointerup", (e) => { const was = drag && drag.moved; drag = null; if (!was) choose(pick(e)); });
dom.addEventListener("pointerleave", () => { hoverMac = ""; });
dom.addEventListener("wheel", (e) => {
  e.preventDefault();
  cam.tzoom = THREE.MathUtils.clamp(cam.tzoom * (1 - e.deltaY * 0.001), 0.7, 3);
}, { passive: false });
window.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") cam.tyaw += 0.12;
  if (e.key === "ArrowRight") cam.tyaw -= 0.12;
  if (e.key === "Escape") choose("");
});

function choose(mac) {
  selectedMac = mac;
  emit("select", mac);
  const rec = nodes.get(mac);
  cam.tfocus.copy(rec ? rec.group.position.clone().lerp(new THREE.Vector3(layout.cx, 0, layout.cz), 0.4).setY(0.4) : new THREE.Vector3(layout.cx, 0.4, layout.cz));
  cam.tzoom = rec ? 1.25 : 1;
}

// -------------------------------------------------------------------- loop
const ease = (t) => 1 - Math.pow(1 - t, 3);
const tmp = new THREE.Vector3();

function project(obj, yOffset, el) {
  obj.getWorldPosition(tmp);
  tmp.y += yOffset;
  tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  const unit = (w / (camera.right - camera.left)) * camera.zoom;          // pixels per scene unit
  const k = Math.max(0.62, Math.min(1, (unit * SPACING_X * 0.94) / 170));  // keep neighbouring chips apart
  el.style.transform = `translate(${Math.round((tmp.x * 0.5 + 0.5) * w)}px, ${Math.round((-tmp.y * 0.5 + 0.5) * h)}px) translate(-50%, 0) scale(${k.toFixed(3)})`;
  el.style.zIndex = String(Math.round((1 - tmp.z) * 1000));
}

function animate(now) {
  requestAnimationFrame(animate);
  const t = (now - startedAt) / 1000;
  const k = reduceMotion ? 1 : 0.12;
  cam.yaw += (cam.tyaw - cam.yaw) * k; cam.pitch += (cam.tpitch - cam.pitch) * k;
  cam.zoom += (cam.tzoom - cam.zoom) * k; cam.focus.lerp(cam.tfocus, k);
  camera.zoom = cam.zoom; camera.updateProjectionMatrix();
  const d = 30;
  camera.position.set(
    cam.focus.x + Math.sin(cam.yaw) * Math.cos(cam.pitch) * d,
    cam.focus.y + Math.sin(cam.pitch) * d,
    cam.focus.z + Math.cos(cam.yaw) * Math.cos(cam.pitch) * d);
  camera.lookAt(cam.focus);

  if (hub) {
    hub.model.traverse((o) => { if (o.userData.blink !== undefined) o.material.color.setScalar(0.65 + 0.35 * Math.sin(t * 3 + o.userData.blink)); });
    project(hub.group, -0.8, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 420));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.group.scale.set(1, Math.max(0.001, ease(age)), 1);
    rec.plate.outline.material.color.set(sel || hov ? 0xffffff : stateColor(rec.data));
    rec.plate.glow.material.map = rec.data.flagged ? glowCoral : rec.data.online ? glowLime : glowBlue;
    rec.plate.glow.material.opacity = (sel ? 0.5 : hov ? 0.38 : rec.data.online ? 0.2 : 0.1) + (rec.data.flagged ? 0.08 * Math.sin(t * 3) : 0);
    if (rec.data.online && !reduceMotion && rec.link) {
      const phase = t * 0.12 + rec.path[3].x * 0.05 + rec.path[3].z * 0.03;
      pointAt(rec, phase - Math.floor(phase)); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    rec.label.style.opacity = String(Math.min(1, age * 1.5));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, -0.62, rec.label);
  }
  renderer.render(scene, camera);
}

window.MedusaMap = {
  setScene,
  setMessage(text) { message = text || ""; updateHud(); },
  select(mac) { choose(mac || ""); },
  ready: true,
};
resize();
requestAnimationFrame(animate);
emit("ready");
