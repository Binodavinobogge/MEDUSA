// MEDUSA network map, drawn in 3D with three.js.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, ...}]}
//   MedusaMap.setMessage(text)    shown when there is nothing to draw
//   MedusaMap.select(mac)         select a device from outside ("" clears)
// Events go back to Python as console lines that start with "MEDUSA:" (see ui/map_web.py).
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

const ACCENT = {
  Router: "#5ac8fa", PC: "#0a84ff", Telefono: "#bf5af2", Tablet: "#ff6bd6", TV: "#ff9f0a",
  Stampante: "#30d158", "Assistente vocale": "#64d2ff", "Dispositivo smart": "#ffd60a", Sconosciuto: "#98989d",
};
const GREEN = "#30d158", RED = "#ff453a", GREY = "#8e8e93";
const RING = 6.2;                       // scene units for radius 1.0 of the layout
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
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;

const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);

// -------------------------------------------------------------------- lights
scene.add(new THREE.HemisphereLight(0x8fb4ff, 0x05070d, 0.35));
const key = new THREE.DirectionalLight(0xffffff, 2.4);
key.position.set(-6, 11, 7);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.camera.left = -11; key.shadow.camera.right = 11;
key.shadow.camera.top = 11; key.shadow.camera.bottom = -11;
key.shadow.camera.near = 1; key.shadow.camera.far = 30;
key.shadow.radius = 5; key.shadow.bias = -0.0004;
scene.add(key);
const rim = new THREE.DirectionalLight(0x4aa8ff, 1.2);
rim.position.set(7, 4, -8);
scene.add(rim);

// --------------------------------------------------------------------- floor
function radialTexture(inner, outer, size = 256) {
  const c = document.createElement("canvas"); c.width = c.height = size;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, inner); grad.addColorStop(1, outer);
  g.fillStyle = grad; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const floor = new THREE.Mesh(
  new THREE.CircleGeometry(11, 96).rotateX(-Math.PI / 2),
  new THREE.MeshStandardMaterial({ color: 0x0a1226, roughness: 0.55, metalness: 0.35, envMapIntensity: 0.4 }),
);
floor.receiveShadow = true;
scene.add(floor);
const floorGlow = new THREE.Mesh(
  new THREE.CircleGeometry(8.5, 96).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ map: radialTexture("rgba(60,130,255,0.40)", "rgba(60,130,255,0)"),
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }),
);
floorGlow.position.y = 0.002;
scene.add(floorGlow);
const rings = new THREE.Group();
scene.add(rings);
function setRings(radii) {
  rings.clear();
  radii.forEach((r, i) => {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(r * RING, 0.012, 8, 160).rotateX(Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: 0x5aa8ff, transparent: true, opacity: 0.22 - i * 0.04 }),
    );
    ring.position.y = 0.01;
    rings.add(ring);
  });
}

// ----------------------------------------------------------------- materials
const mats = {};
function mat(name, make) { return (mats[name] ||= make()); }
const aluminum = () => mat("aluminum", () => new THREE.MeshStandardMaterial({ color: 0xd3d8e0, metalness: 0.9, roughness: 0.28 }));
const ceramic = () => mat("ceramic", () => new THREE.MeshPhysicalMaterial({ color: 0xf4f6fa, roughness: 0.32, clearcoat: 1, clearcoatRoughness: 0.15 }));
const graphite = () => mat("graphite", () => new THREE.MeshStandardMaterial({ color: 0x2b2f38, metalness: 0.6, roughness: 0.4 }));
const fabric = () => mat("fabric", () => new THREE.MeshStandardMaterial({ color: 0x3a3d45, roughness: 0.95 }));

function screenMaterial(accent) {
  return mat("screen" + accent, () => {
    const c = document.createElement("canvas"); c.width = 256; c.height = 160;
    const g = c.getContext("2d");
    const grad = g.createLinearGradient(0, 0, 256, 160);
    grad.addColorStop(0, accent); grad.addColorStop(1, "#0b1020");
    g.fillStyle = grad; g.fillRect(0, 0, 256, 160);
    g.fillStyle = "rgba(255,255,255,0.14)";
    g.beginPath(); g.moveTo(0, 0); g.lineTo(150, 0); g.lineTo(0, 100); g.fill();   // soft glass reflection
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    return new THREE.MeshStandardMaterial({ map: t, emissive: new THREE.Color(accent), emissiveMap: t,
      emissiveIntensity: 0.55, roughness: 0.2, metalness: 0.1 });
  });
}
function led(color) {
  return new THREE.MeshBasicMaterial({ color });
}

// ------------------------------------------------------------------- models
// Each builder returns a Group standing on y = 0 and about one unit wide.
const rbox = (w, h, d, r, material) => {
  const m = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 4, Math.min(r, w / 2 - 0.001, h / 2 - 0.001, d / 2 - 0.001)), material);
  m.castShadow = true; m.receiveShadow = true; return m;
};
const cyl = (rt, rb, h, material, seg = 48) => {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), material);
  m.castShadow = true; m.receiveShadow = true; return m;
};
function plane(w, h, material) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), material); return m;
}

const MODELS = {
  PC(accent) {
    const g = new THREE.Group();
    const base = cyl(0.26, 0.3, 0.04, aluminum()); base.position.y = 0.02; g.add(base);
    const neck = cyl(0.05, 0.07, 0.34, aluminum()); neck.position.y = 0.21; g.add(neck);
    const frame = rbox(1.0, 0.64, 0.05, 0.03, aluminum()); frame.position.y = 0.62; g.add(frame);
    const screen = plane(0.94, 0.58, screenMaterial(accent)); screen.position.set(0, 0.62, 0.0265); g.add(screen);
    const kb = rbox(0.62, 0.025, 0.2, 0.01, graphite()); kb.position.set(0, 0.0125, 0.42); g.add(kb);
    g.rotation.y = 0;
    return g;
  },
  Telefono(accent) {
    const g = new THREE.Group();
    const body = rbox(0.34, 0.7, 0.05, 0.05, aluminum()); body.position.y = 0.43; g.add(body);
    const screen = plane(0.31, 0.66, screenMaterial(accent)); screen.position.set(0, 0.43, 0.0265); g.add(screen);
    const stand = rbox(0.34, 0.03, 0.22, 0.012, graphite()); stand.position.set(0, 0.015, -0.02); g.add(stand);
    g.rotation.x = -0.14;
    return g;
  },
  Tablet(accent) {
    const g = new THREE.Group();
    const body = rbox(0.82, 0.58, 0.04, 0.05, aluminum()); body.position.y = 0.36; g.add(body);
    const screen = plane(0.76, 0.52, screenMaterial(accent)); screen.position.set(0, 0.36, 0.0215); g.add(screen);
    const stand = rbox(0.5, 0.03, 0.2, 0.012, graphite()); stand.position.set(0, 0.015, -0.02); g.add(stand);
    g.rotation.x = -0.2;
    return g;
  },
  TV(accent) {
    const g = new THREE.Group();
    const panel = rbox(1.5, 0.84, 0.05, 0.02, graphite()); panel.position.y = 0.62; g.add(panel);
    const screen = plane(1.46, 0.8, screenMaterial(accent)); screen.position.set(0, 0.62, 0.0265); g.add(screen);
    for (const x of [-0.5, 0.5]) { const foot = rbox(0.1, 0.2, 0.2, 0.02, aluminum()); foot.position.set(x, 0.1, -0.02); g.add(foot); }
    return g;
  },
  Stampante(accent) {
    const g = new THREE.Group();
    const body = rbox(1.0, 0.34, 0.66, 0.06, ceramic()); body.position.y = 0.17; g.add(body);
    const tray = rbox(0.7, 0.03, 0.34, 0.01, aluminum()); tray.position.set(0, 0.35, -0.12); tray.rotation.x = -0.35; g.add(tray);
    const paper = plane(0.56, 0.3, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.9, side: THREE.DoubleSide }));
    paper.rotation.x = -Math.PI / 2 + 0.05; paper.position.set(0, 0.2, 0.42); g.add(paper);
    const dot = new THREE.Mesh(new THREE.SphereGeometry(0.025, 12, 12), led(accent)); dot.position.set(0.38, 0.3, 0.335); g.add(dot);
    return g;
  },
  "Assistente vocale"(accent) {
    const g = new THREE.Group();
    const body = cyl(0.3, 0.32, 0.56, fabric()); body.position.y = 0.28; g.add(body);
    const top = cyl(0.3, 0.3, 0.03, aluminum()); top.position.y = 0.575; g.add(top);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.014, 12, 64).rotateX(Math.PI / 2), led(accent));
    ring.position.y = 0.595; ring.userData.pulse = true; g.add(ring);
    return g;
  },
  "Dispositivo smart"(accent) {
    const g = new THREE.Group();
    const socket = cyl(0.13, 0.16, 0.22, aluminum()); socket.position.y = 0.11; g.add(socket);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.27, 40, 32),
      new THREE.MeshPhysicalMaterial({ color: 0xfff4c8, emissive: new THREE.Color(accent), emissiveIntensity: 0.9, roughness: 0.15, clearcoat: 1 }));
    bulb.position.y = 0.45; bulb.castShadow = true; bulb.userData.pulse = true; g.add(bulb);
    return g;
  },
  Sconosciuto(accent) {
    const g = new THREE.Group();
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"); x.fillStyle = "#222733"; x.fillRect(0, 0, 128, 128);
    x.fillStyle = "#c7cdd9"; x.font = "bold 88px -apple-system, Segoe UI, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("?", 64, 70);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const cube = rbox(0.5, 0.5, 0.5, 0.07, new THREE.MeshStandardMaterial({ map: t, metalness: 0.3, roughness: 0.4 }));
    cube.position.y = 0.3; cube.rotation.y = 0.5; g.add(cube);
    return g;
  },
  Router(accent) {
    const g = new THREE.Group();
    const body = rbox(1.7, 0.3, 1.05, 0.12, ceramic()); body.position.y = 0.15; g.add(body);
    const face = plane(1.2, 0.05, new THREE.MeshBasicMaterial({ color: 0x0b1020 })); face.position.set(0, 0.16, 0.5275); g.add(face);
    [0x5ac8fa, 0x30d158, 0x30d158, 0xffd60a].forEach((c, i) => {
      const d = new THREE.Mesh(new THREE.SphereGeometry(0.028, 14, 14), led(c)); d.position.set(-0.3 + i * 0.2, 0.16, 0.535); d.userData.blink = i; g.add(d);
    });
    for (const x of [-0.62, 0.62]) {
      const ant = new THREE.Mesh(new THREE.CapsuleGeometry(0.045, 0.9, 6, 16), graphite());
      ant.position.set(x, 0.72, -0.4); ant.rotation.z = x < 0 ? 0.12 : -0.12; ant.castShadow = true; g.add(ant);
    }
    return g;
  },
};

// -------------------------------------------------------------------- state
const nodeGroup = new THREE.Group(); scene.add(nodeGroup);
const linkGroup = new THREE.Group(); scene.add(linkGroup);
let hub = null;                 // {group, label}
const nodes = new Map();        // mac -> node record
let info = {};
let selectedMac = "";
let hoverMac = "";
let message = "";
let startedAt = performance.now();

const labels = document.getElementById("labels");
const hud = { title: document.getElementById("title"), sub: document.getElementById("subtitle"), empty: document.getElementById("empty") };

function accentFor(kind) { return ACCENT[kind] || ACCENT.Sconosciuto; }
function plinthColor(rec) {
  if (rec.data.flagged) return 0x4a1a24;
  return rec.data.online ? 0x14284d : 0x1f2736;
}

function makePlinth() {
  const g = new THREE.Group();
  const slab = rbox(1.9, 0.16, 1.9, 0.14, new THREE.MeshPhysicalMaterial({
    color: 0x14284d, roughness: 0.18, metalness: 0.25, clearcoat: 1, clearcoatRoughness: 0.08 }));
  slab.position.y = 0.08; g.add(slab);
  const edge = new THREE.Mesh(new RoundedBoxGeometry(1.96, 0.02, 1.96, 3, 0.12), new THREE.MeshBasicMaterial({ color: 0x30d158 }));
  edge.position.y = 0.012; g.add(edge);
  return { g, slab, edge };
}

function makeLabel() {
  const el = document.createElement("div");
  el.className = "tag";
  el.innerHTML = '<span class="dot"></span><span class="name"></span><span class="meta"></span>';
  labels.appendChild(el);
  return el;
}

function buildNode(data) {
  const group = new THREE.Group();
  const plinth = makePlinth();
  group.add(plinth.g);
  const accent = accentFor(data.kind);
  const build = MODELS[data.kind] || MODELS.Sconosciuto;
  const model = build(accent);
  model.position.y = 0.16;
  model.scale.setScalar(1.05);
  group.add(model);
  const halo = new THREE.Mesh(
    new THREE.CircleGeometry(1.6, 48).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radialTexture("rgba(255,255,255,0.55)", "rgba(255,255,255,0)"), transparent: true,
      depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.0 }));
  halo.position.y = 0.004; group.add(halo);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.1, 1.6, 12), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.7; pick.userData.mac = data.mac; group.add(pick);
  const rec = { data, group, plinth, model, halo, pick, label: makeLabel(), born: performance.now(), lift: 0, link: null, pulse: null };
  nodeGroup.add(group);
  return rec;
}

function disposeNode(rec) {
  nodeGroup.remove(rec.group);
  rec.label.remove();
  if (rec.link) { linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); }
}

function buildLink(rec) {
  const start = new THREE.Vector3(0, 0.5, 0);
  const end = new THREE.Vector3(rec.group.position.x, 0.28, rec.group.position.z);
  const mid = start.clone().lerp(end, 0.5); mid.y = 1.15;
  const curve = new THREE.CatmullRomCurve3([start, mid, end]);
  const color = new THREE.Color(rec.data.flagged ? RED : accentFor(rec.data.kind));
  const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 48, 0.022, 8, false),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.0 }));
  const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 16), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  pulse.visible = false;
  linkGroup.add(tube); linkGroup.add(pulse);
  rec.link = tube; rec.curve = curve; rec.pulse = pulse;
}

function applyState(rec) {
  const d = rec.data;
  const tint = d.flagged ? RED : d.online ? GREEN : GREY;
  rec.plinth.edge.material.color.set(tint);
  rec.plinth.slab.material.color.set(plinthColor(rec));
  rec.link.material.color.set(d.flagged ? RED : accentFor(d.kind));
  const l = rec.label;
  l.querySelector(".name").textContent = d.name;
  l.querySelector(".meta").textContent = `${d.kind}${d.estimated ? " (stima)" : ""} · ${d.ip || "—"}`;
  l.querySelector(".dot").style.background = tint;
  l.classList.toggle("flagged", !!d.flagged);
  l.classList.toggle("offline", !d.online);
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  const seen = new Set();
  const radii = new Set();
  incoming.forEach((data) => {
    seen.add(data.mac);
    radii.add(Math.round(data.radius * 1000) / 1000);
    let rec = nodes.get(data.mac);
    if (!rec || rec.data.kind !== data.kind) {
      if (rec) disposeNode(rec);
      rec = buildNode(data);
      nodes.set(data.mac, rec);
      rec.group.position.set(Math.cos(data.angle) * data.radius * RING, 0, Math.sin(data.angle) * data.radius * RING);
      buildLink(rec);
      rec.born = performance.now() + nodes.size * 55;
    } else {
      rec.data = data;
      rec.group.position.set(Math.cos(data.angle) * data.radius * RING, 0, Math.sin(data.angle) * data.radius * RING);
      linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); buildLink(rec);
    }
    applyState(rec);
  });
  for (const [mac, rec] of nodes) if (!seen.has(mac)) { disposeNode(rec); nodes.delete(mac); }
  setRings([...radii].sort());
  if (hub) { scene.remove(hub.group); hub.label.remove(); hub = null; }
  if (payload.router) buildHub(payload.router);
  if (selectedMac && !nodes.has(selectedMac) && !(payload.router && payload.router.mac === selectedMac)) selectedMac = "";
  updateHud();
}

function buildHub(data) {
  const group = new THREE.Group();
  const pedestal = cyl(1.75, 1.95, 0.26, new THREE.MeshPhysicalMaterial({ color: 0x16284a, roughness: 0.2, metalness: 0.3, clearcoat: 1 }), 96);
  pedestal.position.y = 0.13; group.add(pedestal);
  const glow = new THREE.Mesh(new THREE.TorusGeometry(1.78, 0.03, 12, 128).rotateX(Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x5ac8fa }));
  glow.position.y = 0.265; group.add(glow);
  const model = MODELS.Router(ACCENT.Router); model.position.y = 0.26; model.scale.setScalar(1.15); group.add(model);
  const halo = new THREE.Mesh(new THREE.CircleGeometry(3.2, 64).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radialTexture("rgba(90,200,250,0.55)", "rgba(90,200,250,0)"), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.position.y = 0.006; group.add(halo);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.8, 1.8, 1.6, 16), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.8; pick.userData.mac = data.mac; group.add(pick);
  scene.add(group);
  const label = makeLabel();
  label.classList.add("hubtag");
  label.querySelector(".name").textContent = "Router";
  label.querySelector(".meta").textContent = data.ip || "";
  label.querySelector(".dot").style.background = ACCENT.Router;
  hub = { group, model, glow, halo, pick, label, data };
}

function updateHud() {
  hud.title.textContent = "La tua rete";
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
const cam = { yaw: 0.6, pitch: 0.62, dist: 19, focus: new THREE.Vector3(0, 0.6, 0),
  tyaw: 0.6, tpitch: 0.62, tdist: 19, tfocus: new THREE.Vector3(0, 0.6, 0), parX: 0, parY: 0, tparX: 0, tparY: 0, idle: 0 };

function frame() {
  // keep the whole ring in view whatever the window shape is
  const aspect = camera.aspect;
  const need = RING * 1.55;
  const vFov = THREE.MathUtils.degToRad(camera.fov);
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * aspect);
  return Math.max(need / Math.tan(vFov / 2) * 0.62, need / Math.tan(hFov / 2) * 0.72);
}

function resize() {
  const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
  renderer.setSize(w, h, false);
  renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
  camera.aspect = w / h; camera.updateProjectionMatrix();
  cam.tdist = cam.dist = frame();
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
renderer.domElement.addEventListener("pointerdown", (e) => {
  drag = { x: e.clientX, y: e.clientY, moved: false };
  renderer.domElement.setPointerCapture(e.pointerId);
});
renderer.domElement.addEventListener("pointermove", (e) => {
  cam.tparX = (e.clientX / window.innerWidth - 0.5); cam.tparY = (e.clientY / window.innerHeight - 0.5);
  cam.idle = performance.now();
  if (drag) {
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    if (drag.moved) {
      cam.tyaw -= dx * 0.006; cam.tpitch = THREE.MathUtils.clamp(cam.tpitch + dy * 0.004, 0.25, 1.15);
      drag.x = e.clientX; drag.y = e.clientY;
    }
    return;
  }
  const mac = pick(e);
  if (mac !== hoverMac) { hoverMac = mac; renderer.domElement.style.cursor = mac ? "pointer" : "grab"; }
});
renderer.domElement.addEventListener("pointerup", (e) => {
  const wasDrag = drag && drag.moved; drag = null;
  if (wasDrag) return;
  choose(pick(e));
});
renderer.domElement.addEventListener("pointerleave", () => { hoverMac = ""; });
renderer.domElement.addEventListener("wheel", (e) => {
  e.preventDefault();
  cam.tdist = THREE.MathUtils.clamp(cam.tdist * (1 + e.deltaY * 0.001), frame() * 0.55, frame() * 1.3);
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
  cam.tfocus.copy(rec ? rec.group.position.clone().multiplyScalar(0.35).setY(0.6) : new THREE.Vector3(0, 0.6, 0));
  cam.tdist = rec ? frame() * 0.82 : frame();
}

// -------------------------------------------------------------------- loop
const ease = (t) => 1 - Math.pow(1 - t, 3);
const back = (t) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
const tmp = new THREE.Vector3();

function project(obj, yOffset, el, scaleHint = 1) {
  obj.getWorldPosition(tmp);
  tmp.y += yOffset;
  tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  el.style.transform = `translate(-50%, 0) translate(${(tmp.x * 0.5 + 0.5) * w}px, ${(-tmp.y * 0.5 + 0.5) * h}px) scale(${scaleHint})`;
  el.style.zIndex = String(Math.round((1 - tmp.z) * 1000));
}

function animate(now) {
  requestAnimationFrame(animate);
  const t = (now - startedAt) / 1000;
  // idle drift, parallax and easing of the camera
  if (!reduceMotion && !drag && now - cam.idle > 4000 && !selectedMac) cam.tyaw += 0.0011;
  cam.yaw += (cam.tyaw - cam.yaw) * 0.08; cam.pitch += (cam.tpitch - cam.pitch) * 0.08;
  cam.dist += (cam.tdist - cam.dist) * 0.07; cam.focus.lerp(cam.tfocus, 0.07);
  cam.parX += (cam.tparX - cam.parX) * 0.05; cam.parY += (cam.tparY - cam.parY) * 0.05;
  const yaw = cam.yaw + (reduceMotion ? 0 : cam.parX * 0.18), pitch = cam.pitch - (reduceMotion ? 0 : cam.parY * 0.1);
  camera.position.set(
    cam.focus.x + Math.sin(yaw) * Math.cos(pitch) * cam.dist,
    cam.focus.y + Math.sin(pitch) * cam.dist,
    cam.focus.z + Math.cos(yaw) * Math.cos(pitch) * cam.dist);
  camera.lookAt(cam.focus);

  const ringPhase = (t * 0.5) % 1;
  if (hub) {
    hub.model.position.y = 0.26 + (reduceMotion ? 0 : Math.sin(t * 1.3) * 0.04);
    hub.glow.material.opacity = 1;
    hub.halo.scale.setScalar(1 + 0.04 * Math.sin(t * 1.3));
    hub.model.traverse((o) => { if (o.userData.blink !== undefined) o.material.color.setScalar(0.6 + 0.4 * Math.sin(t * 3 + o.userData.blink)); });
    project(hub.group, -0.35, hub.label, 1);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 900));
    const s = Math.max(0.0001, back(age));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    const target = sel ? 0.34 : hov ? 0.2 : 0;
    rec.lift += (target - rec.lift) * 0.14;
    rec.group.scale.setScalar(s * (1 + rec.lift * 0.18));
    const bob = reduceMotion ? 0 : Math.sin(t * 1.1 + rec.group.position.x * 0.9) * 0.03;
    rec.model.position.y = 0.16 + rec.lift * 0.5 + bob + (rec.data.online ? 0 : -0.02);
    rec.halo.material.opacity = (sel ? 0.9 : hov ? 0.55 : rec.data.flagged ? 0.35 + 0.25 * Math.sin(t * 3) : 0.0) * (age);
    rec.halo.material.color.set(rec.data.flagged ? RED : accentFor(rec.data.kind));
    rec.group.traverse((o) => { if (o.userData.pulse && o.material && o.material.emissiveIntensity !== undefined) o.material.emissiveIntensity = 0.7 + 0.3 * Math.sin(t * 2); });
    rec.link.material.opacity = (rec.data.online ? 0.55 : 0.12) * age * (sel ? 1.6 : 1);
    if (rec.data.online && !reduceMotion) {
      const u = (t * 0.22 + (rec.group.position.x * 0.37 + rec.group.position.z * 0.21)) % 1;
      rec.pulse.position.copy(rec.curve.getPoint(u < 0 ? u + 1 : u)); rec.pulse.visible = age > 0.9;
      rec.pulse.material.color.set(rec.data.flagged ? 0xff9b94 : 0xffffff);
    } else rec.pulse.visible = false;
    // label: always the name, details only for hover/selection
    rec.label.style.opacity = String(Math.min(1, age * 1.4) * (rec.data.online ? 1 : 0.6));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, -0.3, rec.label, 1);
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
