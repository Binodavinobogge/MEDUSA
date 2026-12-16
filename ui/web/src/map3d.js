// MEDUSA network map: a clean, light 3D scene made with three.js, plus a column of cards.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, ...}]}
//   MedusaMap.setMessage(text)    shown when there is nothing to draw
//   MedusaMap.select(mac)         select a device from outside ("" clears)
// Events go back to Python as console lines that start with "MEDUSA:" (see ui/map_web.py).
import * as THREE from "three";

const GREEN = 0x3ddc84, GREY = 0x7d8a90, CORAL = 0xff7a66;
const KIND_COLOR = {
  Router: 0x3ddc84, PC: 0x4a8cff, Telefono: 0x8d6bff, Tablet: 0xd96bd0, TV: 0xff9b3d,
  Stampante: 0x3dbf8f, "Assistente vocale": 0x35c7d9, "Dispositivo smart": 0xf2c230, Sconosciuto: 0x9aa5a0,
};
const KIND_ORDER = ["PC", "Telefono", "Tablet", "TV", "Stampante", "Assistente vocale", "Dispositivo smart", "Sconosciuto"];
const SPACING_X = 3.0, SPACING_Z = 3.0, HUB_GAP = 3.7;
const PITCH = 0.74, YAW = 0.5;
const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const emit = (kind, value = "") => console.log(`MEDUSA:${kind}:${value}`);
const hex = (n) => "#" + n.toString(16).padStart(6, "0");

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
const camera = new THREE.OrthographicCamera(-10, 10, 10, -10, -80, 80);

// -------------------------------------------------------------------- lights
scene.add(new THREE.HemisphereLight(0xffffff, 0xcfe0c4, 1.75));
const sun = new THREE.DirectionalLight(0xffffff, 1.9);
sun.position.set(-8, 14, 6);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -16, right: 16, top: 16, bottom: -16, near: 1, far: 50 });
sun.shadow.radius = 5; sun.shadow.bias = -0.0004;
scene.add(sun);

// ----------------------------------------------------------------- materials
const paint = {};
function std(color, roughness = 0.62) { return (paint[color + ":" + roughness] ||= new THREE.MeshStandardMaterial({ color, roughness, metalness: 0.02 })); }
const WHITE = 0xfdfdfb, SOFT = 0xe9eee6, DARK = 0x59646d, DARKER = 0x252d34;

function solid(geometry, color, cast = true) {
  const mesh = new THREE.Mesh(geometry, typeof color === "number" ? std(color) : color);
  mesh.castShadow = cast; mesh.receiveShadow = true;
  return mesh;
}
const box = (w, h, d, color) => solid(new THREE.BoxGeometry(w, h, d), color);
const cyl = (rt, rb, h, color, seg = 40) => solid(new THREE.CylinderGeometry(rt, rb, h, seg), color);
const at = (obj, x, y, z) => { obj.position.set(x, y, z); return obj; };
function screenOf(w, h, accent) {
  const c = new THREE.Color(0x1c2830).lerp(new THREE.Color(accent), 0.38);
  return new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: c }));
}

// ------------------------------------------------------------------- models
// Each builder returns a Group standing on y = 0 and about one unit wide.
const MODELS = {
  PC(a) {
    const g = new THREE.Group();
    g.add(at(cyl(0.2, 0.22, 0.03, DARK), 0, 0.015, 0));
    g.add(at(box(0.08, 0.3, 0.05, DARK), 0, 0.18, -0.02));
    g.add(at(box(1.0, 0.62, 0.05, WHITE), 0, 0.62, 0));
    g.add(at(screenOf(0.92, 0.54, a), 0, 0.62, 0.0265));
    g.add(at(box(0.62, 0.02, 0.2, SOFT), 0, 0.01, 0.42));
    return g;
  },
  Telefono(a) {
    const g = new THREE.Group();
    const body = at(box(0.34, 0.7, 0.05, WHITE), 0, 0.43, 0); g.add(body);
    body.add(at(screenOf(0.3, 0.64, a), 0, 0, 0.0265));
    g.add(at(box(0.34, 0.03, 0.22, SOFT), 0, 0.015, -0.02));
    g.rotation.x = -0.14;
    return g;
  },
  Tablet(a) {
    const g = new THREE.Group();
    const body = at(box(0.82, 0.58, 0.04, WHITE), 0, 0.36, 0); g.add(body);
    body.add(at(screenOf(0.76, 0.52, a), 0, 0, 0.0215));
    g.add(at(box(0.5, 0.03, 0.2, SOFT), 0, 0.015, -0.02));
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
    g.add(at(box(1.0, 0.34, 0.66, WHITE), 0, 0.17, 0));
    g.add(at(box(0.7, 0.03, 0.3, SOFT), 0, 0.36, -0.1));
    g.add(at(box(0.56, 0.012, 0.3, 0xffffff), 0, 0.2, 0.42));
    g.add(at(new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.02, 0.02), new THREE.MeshBasicMaterial({ color: a })), 0.38, 0.35, 0.335));
    return g;
  },
  "Assistente vocale"(a) {
    const g = new THREE.Group();
    g.add(at(cyl(0.3, 0.32, 0.56, 0x6b7780), 0, 0.28, 0));
    g.add(at(cyl(0.3, 0.3, 0.03, WHITE), 0, 0.575, 0));
    g.add(at(new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.014, 8, 64).rotateX(Math.PI / 2), new THREE.MeshBasicMaterial({ color: a })), 0, 0.595, 0));
    return g;
  },
  "Dispositivo smart"() {
    const g = new THREE.Group();
    g.add(at(cyl(0.13, 0.16, 0.22, DARK), 0, 0.11, 0));
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.27, 32, 24), std(0xfff3c4, 0.3));
    bulb.castShadow = true;
    g.add(at(bulb, 0, 0.45, 0));
    return g;
  },
  Sconosciuto() {
    const g = new THREE.Group();
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"); x.fillStyle = "#fdfdfb"; x.fillRect(0, 0, 128, 128);
    x.fillStyle = "#59646d"; x.font = "bold 84px Segoe UI, system-ui, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("?", 64, 70);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const cube = solid(new THREE.BoxGeometry(0.5, 0.5, 0.5), new THREE.MeshStandardMaterial({ map: t, roughness: 0.6 }));
    cube.position.y = 0.25; cube.rotation.y = 0.5; g.add(cube);
    return g;
  },
  Router() {
    const g = new THREE.Group();
    g.add(at(box(1.7, 0.28, 1.05, WHITE), 0, 0.14, 0));
    g.add(at(solid(new THREE.BoxGeometry(1.2, 0.05, 0.01), DARKER, false), 0, 0.15, 0.5275));
    [0x3ddc84, 0x3ddc84, 0x3ddc84, 0xf2c230].forEach((c, i) => {
      const led = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.03, 0.01), new THREE.MeshBasicMaterial({ color: c }));
      led.position.set(-0.3 + i * 0.2, 0.15, 0.535); led.userData.blink = i; g.add(led);
    });
    for (const x of [-0.62, 0.62]) g.add(at(box(0.07, 0.85, 0.07, DARK), x, 0.7, -0.4));
    return g;
  },
};

// -------------------------------------------------------------------- ground
// A light tile on a green lawn, a few simple trees, soft shadows: the same calm look as OMEN.
const ground = new THREE.Group(); scene.add(ground);
const catcher = new THREE.Mesh(new THREE.PlaneGeometry(120, 120).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: 0.2 }));
catcher.receiveShadow = true; catcher.position.y = -0.3; scene.add(catcher);
function tree(x, z, s = 1) {
  const g = new THREE.Group();
  g.add(at(cyl(0.1 * s, 0.14 * s, 0.5 * s, 0x8a6a4a, 8), 0, 0.25 * s, 0));
  g.add(at(solid(new THREE.ConeGeometry(0.62 * s, 1.0 * s, 8), 0x6fbf73), 0, 0.95 * s, 0));
  g.add(at(solid(new THREE.ConeGeometry(0.46 * s, 0.8 * s, 8), 0x82cc84), 0, 1.45 * s, 0));
  g.position.set(x, -0.3, z); return g;
}
function buildGround() {
  ground.clear();
  const w = layout.w + 0.4, d = layout.d + 0.2;
  const rim = box(w + 0.5, 0.2, d + 0.5, 0xc9dcbe); rim.position.set(layout.cx, -0.2, layout.cz); ground.add(rim);
  const tile = box(w, 0.3, d, 0xe9f1e2); tile.position.set(layout.cx, -0.15, layout.cz); ground.add(tile);
  const trees = [[-1, -1, 1.1], [1, -1, 0.9], [-1, 0.2, 0.8], [1, 0.4, 1.15], [-1, 1, 1], [1, 1, 0.85], [0.1, -1.1, 0.8]];
  trees.forEach(([fx, fz, s]) => ground.add(tree(layout.cx + fx * (w / 2 + 1.1), layout.cz + fz * (d / 2 + 0.9), s)));
}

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
let filter = "all";
let layout = { w: 8, d: 8, cx: 0, cz: 0, hubZ: 0, busZ: [], places: new Map() };
const startedAt = performance.now();

const labels = document.getElementById("labels");
const el = (id) => document.getElementById(id);
const stateColor = (d) => (d.flagged ? CORAL : d.online ? GREEN : GREY);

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
    places.set(d.mac, { x: (col - (inRow - 1) / 2) * SPACING_X, z: hubZ + HUB_GAP + row * SPACING_Z, row });
  });
  const busZ = Array.from({ length: rows }, (_, r) => hubZ + HUB_GAP + r * SPACING_Z - 1.4);
  layout = { w: (cols - 1) * SPACING_X + 3.4, d: HUB_GAP + (rows - 1) * SPACING_Z + 3.6, cx: 0, cz: hubZ + (HUB_GAP + (rows - 1) * SPACING_Z) / 2 - 0.3, hubZ, busZ, places };
}

// A round white pedestal with a ring in the state colour.
function makePedestal(radius = 0.95) {
  const base = cyl(radius, radius + 0.04, 0.14, 0xffffff, 56); base.position.y = 0.07;
  const ringMaterial = new THREE.MeshBasicMaterial({ color: GREEN });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(radius - 0.05, 0.028, 8, 72).rotateX(Math.PI / 2), ringMaterial);
  ring.position.y = 0.145; base.add(ring); ring.position.y = 0.075;
  return { base, ringMaterial };
}

function makeLabel() {
  const t = document.createElement("div");
  t.className = "tag";
  t.innerHTML = "<i></i><span></span>";
  labels.appendChild(t);
  return t;
}
const short = (text) => (text.length > 18 ? text.slice(0, 17) + "…" : text);

function buildNode(data) {
  const group = new THREE.Group();
  const pedestal = makePedestal();
  group.add(pedestal.base);
  const model = (MODELS[data.kind] || MODELS.Sconosciuto)(KIND_COLOR[data.kind] || KIND_COLOR.Sconosciuto);
  model.position.y = 0.14;
  group.add(model);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.1, 1.6, 12), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.7; pick.userData.mac = data.mac; group.add(pick);
  nodeGroup.add(group);
  return { data, group, pedestal, model, pick, label: makeLabel(), born: performance.now(), link: null, pulse: null };
}
function disposeNode(rec) { nodeGroup.remove(rec.group); rec.label.remove(); dropLink(rec); }
function dropLink(rec) { if (rec.link) { linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); rec.link = rec.pulse = null; } }

function bar(group, a, b, color, opacity, width = 0.06) {
  const length = a.distanceTo(b);
  if (length < 0.01) return;
  const m = new THREE.Mesh(new THREE.BoxGeometry(length, 0.02, width), new THREE.MeshBasicMaterial({ color, transparent: true, opacity }));
  m.position.copy(a).lerp(b, 0.5);
  m.rotation.y = -Math.atan2(b.z - a.z, b.x - a.x);
  group.add(m);
}
function dot(group, p, color, r = 0.09) {
  const d = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.03, 14), new THREE.MeshBasicMaterial({ color }));
  d.position.copy(p); group.add(d);
}
function buildBus() {
  busGroup.clear();
  const places = [...layout.places.values()];
  if (!places.length) return;
  const y = 0.01, last = layout.busZ[layout.busZ.length - 1], pale = 0xb9cdb0;
  bar(busGroup, new THREE.Vector3(0, y, layout.hubZ), new THREE.Vector3(0, y, last), pale, 1, 0.08);
  layout.busZ.forEach((z, r) => {
    const xs = places.filter((p) => p.row === r).map((p) => p.x);
    bar(busGroup, new THREE.Vector3(Math.min(0, ...xs), y, z), new THREE.Vector3(Math.max(0, ...xs), y, z), pale, 1, 0.08);
    dot(busGroup, new THREE.Vector3(0, y + 0.01, z), pale, 0.13);
  });
}
function buildLink(rec) {
  const place = layout.places.get(rec.data.mac);
  const y = 0.02, bz = layout.busZ[place.row];
  const path = [new THREE.Vector3(0, y, layout.hubZ), new THREE.Vector3(0, y, bz), new THREE.Vector3(place.x, y, bz), new THREE.Vector3(place.x, y, place.z)];
  const color = stateColor(rec.data);
  const group = new THREE.Group();
  bar(group, path[2], path[3], color, rec.data.online ? 1 : 0.6, 0.07);
  dot(group, path[2], color, 0.1);
  const pulse = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.05, 16), new THREE.MeshBasicMaterial({ color: GREEN }));
  pulse.visible = false;
  linkGroup.add(group); linkGroup.add(pulse);
  const lengths = path.slice(1).map((p, i) => p.distanceTo(path[i]));
  Object.assign(rec, { link: group, pulse, path, lengths, total: lengths.reduce((a, b) => a + b, 0) });
}
function pointAt(rec, u) {
  let d = u * rec.total;
  for (let i = 0; i < rec.lengths.length; i++) {
    if (d <= rec.lengths[i] || i === rec.lengths.length - 1) return rec.pulse.position.lerpVectors(rec.path[i], rec.path[i + 1], Math.min(1, d / (rec.lengths[i] || 1)));
    d -= rec.lengths[i];
  }
}

function applyState(rec) {
  const d = rec.data, t = rec.label;
  t.querySelector("span").textContent = short(d.name);
  t.classList.toggle("flagged", !!d.flagged);
  t.classList.toggle("offline", !d.online);
  rec.pedestal.ringMaterial.color.set(stateColor(d));
}

function buildHub(data) {
  const group = new THREE.Group();
  const pedestal = makePedestal(1.45);
  group.add(pedestal.base);
  const model = MODELS.Router(); model.position.y = 0.14; model.scale.setScalar(0.95); group.add(model);
  group.position.set(0, 0, layout.hubZ);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 1.6, 16), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.8; pick.userData.mac = data.mac; group.add(pick);
  scene.add(group);
  const label = makeLabel();
  label.querySelector("span").textContent = "Router";
  hub = { group, model, pick, label, data };
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  arrange(incoming);
  buildGround();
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
    dropLink(rec); buildLink(rec); applyState(rec);
  });
  for (const [mac, rec] of nodes) if (!seen.has(mac)) { disposeNode(rec); nodes.delete(mac); }
  if (hub) { scene.remove(hub.group); hub.label.remove(); hub = null; }
  if (payload.router) buildHub(payload.router);
  if (selectedMac && !nodes.has(selectedMac) && !(payload.router && payload.router.mac === selectedMac)) selectedMac = "";
  renderPanel();
  resize();
}

// -------------------------------------------------------------------- panel
function ago(text) {
  const t = Date.parse(text);
  if (!text || Number.isNaN(t)) return text || "—";
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 90) return "pochi secondi fa";
  if (s < 3600) return `${Math.round(s / 60)} min fa`;
  if (s < 86400) return `${Math.round(s / 3600)} h fa`;
  return `${Math.round(s / 86400)} g fa`;
}
function why(d, isRouter) {
  if (isRouter) return "Il router: porta la rete in casa. Tutti gli altri dispositivi passano da qui.";
  if (d.flagged) return "Mai visto prima sulla rete: controlla che lo riconosci.";
  if (d.online) return `In linea, visto ${ago(d.last_seen)}.`;
  return `Non risponde: ultimo avvistamento ${ago(d.last_seen)}.`;
}
function matches(d) { return filter === "all" || (filter === "flag" && d.flagged) || (filter === "off" && !d.online); }

function cardFor(d, isRouter) {
  const c = document.createElement("div");
  c.className = "card" + (d.mac === selectedMac ? " selected" : "");
  c.dataset.mac = d.mac;
  const color = isRouter ? GREEN : stateColor(d);
  c.style.setProperty("--bar", hex(color));
  const stateText = isRouter ? "ROUTER" : d.flagged ? "NUOVO" : d.online ? "ONLINE" : "OFFLINE";
  const kind = isRouter ? "Gateway" : d.kind;
  c.innerHTML = `<div class="row"><span class="name"></span><span class="chip"></span><span class="state">${stateText}</span></div><div class="why"></div>`
    + '<dl class="more"></dl>';
  c.querySelector(".name").textContent = d.name;
  c.querySelector(".chip").textContent = kind;
  c.querySelector(".why").textContent = why(d, isRouter);
  const rows = [["Indirizzo", d.ip || "—"], ["MAC", d.mac], ["Produttore", d.randomized ? "MAC casuale (privacy del telefono)" : d.vendor || "sconosciuto"],
    ["Tipo", d.estimated ? `${d.kind} (stima)` : kind], ["Primo avvistamento", d.first_seen ? ago(d.first_seen) : "—"], ["Ultimo avvistamento", d.last_seen ? ago(d.last_seen) : "—"]];
  const dl = c.querySelector(".more");
  rows.forEach(([k, v]) => { const dt = document.createElement("dt"), dd = document.createElement("dd"); dt.textContent = k; dd.textContent = v; dl.append(dt, dd); });
  if (d.estimated) { const n = document.createElement("div"); n.className = "note"; n.textContent = "Il tipo è una stima fatta da nome e produttore: puoi correggerlo."; dl.append(n); }
  c.addEventListener("click", () => choose(d.mac === selectedMac ? "" : d.mac));
  return c;
}

function renderPanel() {
  const cards = el("cards");
  cards.replaceChildren();
  let count = 0;
  if (hub && filter === "all") { cards.append(cardFor(hub.data, true)); count++; }
  const list = [...nodes.values()].map((r) => r.data).filter(matches);
  list.sort((a, b) => (b.flagged ? 1 : 0) - (a.flagged ? 1 : 0) || (b.online ? 1 : 0) - (a.online ? 1 : 0) || String(a.name).localeCompare(String(b.name)));
  list.forEach((d) => { cards.append(cardFor(d, false)); count++; });
  if (!count) { const none = document.createElement("div"); none.id = "none"; none.textContent = filter === "all" ? "Nessun dispositivo ancora." : "Nessun dispositivo in questa categoria."; cards.append(none); }
  el("sub").textContent = [info.subnet ? `Rete ${info.subnet}` : "La tua rete", info.router_ip ? `Router ${info.router_ip}` : ""].filter(Boolean).join("  ·  ");
  el("pOnline").textContent = `${info.online || 0} IN LINEA`;
  el("pTotal").textContent = `${info.total || 0} TOTALE`;
  el("pFlag").hidden = !info.flagged; el("pFlag").textContent = `${info.flagged || 0} DA CONTROLLARE`;
  el("empty").textContent = message;
  el("empty").style.display = !hub && nodes.size === 0 ? "flex" : "none";
}
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  filter = b.dataset.f;
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("on", x === b));
  renderPanel();
}));

// ------------------------------------------------------------------- camera
const cam = { yaw: YAW, pitch: PITCH, zoom: 1, focus: new THREE.Vector3(), tyaw: YAW, tpitch: PITCH, tzoom: 1, tfocus: new THREE.Vector3() };

function fitHalfHeight() {
  const aspect = camera.aspect || 1;
  const c = Math.abs(Math.cos(YAW)), s = Math.abs(Math.sin(YAW));
  const screenW = (layout.w - 1.2) * c + (layout.d - 1.2) * s + 2.6;
  const screenH = ((layout.w - 1.2) * s + (layout.d - 1.2) * c) * Math.sin(PITCH) + 3.6;
  return Math.max(screenH / 2, screenW / 2 / aspect);
}
function resize() {
  const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
  renderer.setSize(w, h, false);
  renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
  camera.aspect = w / h;
  const hh = fitHalfHeight();
  Object.assign(camera, { left: -hh * camera.aspect, right: hh * camera.aspect, top: hh, bottom: -hh });
  camera.updateProjectionMatrix();
  if (!selectedMac) cam.tfocus.set(layout.cx, 0.2, layout.cz - 0.3);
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
    if (drag.moved) { cam.tyaw -= dx * 0.006; cam.tpitch = THREE.MathUtils.clamp(cam.tpitch + dy * 0.004, 0.45, 1.25); drag.x = e.clientX; drag.y = e.clientY; }
    return;
  }
  const mac = pick(e);
  if (mac !== hoverMac) { hoverMac = mac; dom.style.cursor = mac ? "pointer" : "grab"; }
});
dom.addEventListener("pointerup", (e) => { const was = drag && drag.moved; drag = null; if (!was) choose(pick(e)); });
dom.addEventListener("pointerleave", () => { hoverMac = ""; });
dom.addEventListener("wheel", (e) => { e.preventDefault(); cam.tzoom = THREE.MathUtils.clamp(cam.tzoom * (1 - e.deltaY * 0.001), 0.7, 3); }, { passive: false });
window.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") cam.tyaw += 0.12;
  if (e.key === "ArrowRight") cam.tyaw -= 0.12;
  if (e.key === "Escape") choose("");
});

function choose(mac) {
  selectedMac = mac;
  emit("select", mac);
  const rec = nodes.get(mac);
  const centre = new THREE.Vector3(layout.cx, 0.2, layout.cz - 0.3);
  cam.tfocus.copy(rec ? rec.group.position.clone().lerp(centre, 0.45).setY(0.2) : centre);
  cam.tzoom = rec ? 1.3 : 1;
  document.querySelectorAll(".card").forEach((c) => c.classList.toggle("selected", c.dataset.mac === mac));
  const chosen = document.querySelector(".card.selected");
  if (chosen) chosen.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
}

// -------------------------------------------------------------------- loop
const ease = (t) => 1 - Math.pow(1 - t, 3);
const tmp = new THREE.Vector3();
function project(obj, yOffset, node) {
  obj.getWorldPosition(tmp);
  tmp.y += yOffset;
  tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  const unit = (w / (camera.right - camera.left)) * camera.zoom;
  const k = Math.max(0.6, Math.min(1, (unit * SPACING_X * Math.cos(YAW) * 0.95) / 150));
  node.style.transform = `translate(${Math.round((tmp.x * 0.5 + 0.5) * w)}px, ${Math.round((-tmp.y * 0.5 + 0.5) * h)}px) translate(-50%, 0) scale(${k.toFixed(3)})`;
  node.style.zIndex = String(Math.round((1 - tmp.z) * 1000));
}

function animate(now) {
  requestAnimationFrame(animate);
  const t = (now - startedAt) / 1000;
  const k = reduceMotion ? 1 : 0.12;
  cam.yaw += (cam.tyaw - cam.yaw) * k; cam.pitch += (cam.tpitch - cam.pitch) * k;
  cam.zoom += (cam.tzoom - cam.zoom) * k; cam.focus.lerp(cam.tfocus, k);
  camera.zoom = cam.zoom; camera.updateProjectionMatrix();
  const d = 40;
  camera.position.set(cam.focus.x + Math.sin(cam.yaw) * Math.cos(cam.pitch) * d, cam.focus.y + Math.sin(cam.pitch) * d, cam.focus.z + Math.cos(cam.yaw) * Math.cos(cam.pitch) * d);
  camera.lookAt(cam.focus);

  if (hub) {
    hub.model.traverse((o) => { if (o.userData.blink !== undefined) o.material.color.setScalar(0.7 + 0.3 * Math.sin(t * 3 + o.userData.blink)); });
    project(hub.group, -0.1, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 450));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.group.scale.set(1, Math.max(0.001, ease(age)), 1);
    rec.model.position.y = 0.14 + (sel ? 0.12 : hov ? 0.06 : 0);
    rec.pedestal.ringMaterial.color.set(sel || hov ? 0xffffff : stateColor(rec.data));
    if (rec.data.online && !reduceMotion && rec.link) {
      const phase = t * 0.12 + rec.path[3].x * 0.05 + rec.path[3].z * 0.03;
      pointAt(rec, phase - Math.floor(phase)); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    rec.label.style.opacity = String(Math.min(1, age * 1.5));
    rec.label.classList.toggle("selected", sel);
    project(rec.group, -0.1, rec.label);
  }
  renderer.render(scene, camera);
}

window.MedusaMap = {
  setScene,
  setMessage(text) { message = text || ""; renderPanel(); },
  select(mac) { choose(mac || ""); },
  ready: true,
};
buildGround();
resize();
requestAnimationFrame(animate);
emit("ready");
