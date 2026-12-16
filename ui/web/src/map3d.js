// MEDUSA network map: a dark, sober 3D scene made with three.js, plus a column of cards.
//
// Each device is a small 3D model (monitor, phone, TV, printer...) in aluminium, graphite and dark
// glass, standing directly on a slate platform, laid out in rows below the router. Floating panels
// show the real numbers of the network. A light bloom pass makes only screens and LEDs glow.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, ...}]}
//   MedusaMap.setMessage(text)    shown when there is nothing to draw
//   MedusaMap.select(mac)         select a device from outside ("" clears)
// Events go back to Python as console lines that start with "MEDUSA:" (see ui/map_web.py).
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";

const ONLINE = 0x34c77b, OFFLINE = 0x8a94a3, FLAGGED = 0xe5484d, ACCENT = 0x5b9bff;
// Muted tints for the bars of the "per tipo" panel.
const KIND_COLOR = {
  Router: 0x5b9bff, PC: 0x5b9bff, Telefono: 0x7f8cff, Tablet: 0x8fa6c7, TV: 0x6fb0d9,
  Stampante: 0x6fc2a6, "Assistente vocale": 0x79b8c9, "Dispositivo smart": 0xc9b27a, Sconosciuto: 0x8a94a3,
};
const KIND_ORDER = ["PC", "Telefono", "Tablet", "TV", "Stampante", "Assistente vocale", "Dispositivo smart", "Sconosciuto"];
const SPACING_X = 3.3, SPACING_Z = 3.1, HUB_GAP = 3.8;
const PITCH = 0.62, YAW = 0.62;
const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const emit = (kind, value = "") => console.log(`MEDUSA:${kind}:${value}`);
const hex = (n) => "#" + n.toString(16).padStart(6, "0");
const glow = (color, k) => new THREE.Color(color).multiplyScalar(k);   // above 1.0 = picked up by the bloom

// ------------------------------------------------------------------ renderer
const stage = document.getElementById("stage");
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
} catch (error) {
  emit("nowebgl", String(error));
  throw error;
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.setClearColor(0x0b0f15, 1);
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b0f15);
scene.fog = new THREE.Fog(0x0b0f15, 40, 75);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.5;
const camera = new THREE.OrthographicCamera(-10, 10, 10, -10, 1, 100);   // tight depth range: no z-fighting

let composer = null, bloom = null;
try {
  composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), 0.35, 0.3, 1.1);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
} catch (error) {
  composer = null;   // no bloom: the scene still draws, just without the glow
}

scene.add(new THREE.HemisphereLight(0xdfe8f5, 0x0b0f15, 0.9));
const key = new THREE.DirectionalLight(0xffffff, 1.5);
key.position.set(-6, 12, 8);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -16, right: 16, top: 16, bottom: -16, near: 1, far: 50 });
key.shadow.radius = 4; key.shadow.bias = -0.0004;
scene.add(key);
const rim = new THREE.DirectionalLight(0x9fb8ff, 0.7);
rim.position.set(8, 5, -8);
scene.add(rim);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

// ---------------------------------------------------------------- textures
function canvasTexture(w, h, draw) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return t;
}
const radial = canvasTexture(128, 128, (g, w) => {
  const r = g.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
  r.addColorStop(0, "rgba(255,255,255,0.85)"); r.addColorStop(0.4, "rgba(255,255,255,0.25)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, w, w);
});

function rrect(g, x, y, w, h, r) {
  g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}

// -------------------------------------------------------------------- platform
const platform = new THREE.Group(); scene.add(platform);
function roundedLoop(w, d, r, y) {
  const s = new THREE.Shape();
  s.moveTo(-w / 2 + r, -d / 2); s.lineTo(w / 2 - r, -d / 2); s.quadraticCurveTo(w / 2, -d / 2, w / 2, -d / 2 + r);
  s.lineTo(w / 2, d / 2 - r); s.quadraticCurveTo(w / 2, d / 2, w / 2 - r, d / 2); s.lineTo(-w / 2 + r, d / 2);
  s.quadraticCurveTo(-w / 2, d / 2, -w / 2, d / 2 - r); s.lineTo(-w / 2, -d / 2 + r); s.quadraticCurveTo(-w / 2, -d / 2, -w / 2 + r, -d / 2);
  return new THREE.BufferGeometry().setFromPoints(s.getPoints(8).map((p) => new THREE.Vector3(p.x, y, p.y)));
}
function buildPlatform() {
  platform.clear();
  const w = layout.w + 0.5, d = layout.d + 0.5;
  const slab = new THREE.Mesh(new RoundedBoxGeometry(w, 0.4, d, 4, 0.35),
    new THREE.MeshStandardMaterial({ color: 0x1a212b, metalness: 0.2, roughness: 0.55 }));
  slab.position.set(layout.cx, -0.2, layout.cz); slab.receiveShadow = true; platform.add(slab);
  const grid = new THREE.GridHelper(Math.max(w, d), Math.round(Math.max(w, d) / 0.9), 0x2a3340, 0x242c37);
  grid.position.set(layout.cx, 0.005, layout.cz); grid.scale.set(w / Math.max(w, d), 1, d / Math.max(w, d));
  grid.material.transparent = true; grid.material.opacity = 0.6; platform.add(grid);
  const edge = new THREE.LineLoop(roundedLoop(w - 0.04, d - 0.04, 0.33, 0.01), new THREE.LineBasicMaterial({ color: 0x3a4657 }));
  edge.position.set(layout.cx, 0, layout.cz); platform.add(edge);
  const halo = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.6, d * 1.6).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radial, color: 0x2b4f8f, transparent: true, opacity: 0.12, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.position.set(layout.cx, -0.42, layout.cz); platform.add(halo);
}

// -------------------------------------------------------------------- devices
const MAT = {
  alu: new THREE.MeshPhysicalMaterial({ color: 0xb9bec6, metalness: 0.85, roughness: 0.32 }),
  grey: new THREE.MeshPhysicalMaterial({ color: 0x3b4048, metalness: 0.7, roughness: 0.38 }),
  black: new THREE.MeshPhysicalMaterial({ color: 0x0c0e12, metalness: 0.3, roughness: 0.18, clearcoat: 1, clearcoatRoughness: 0.1 }),
  white: new THREE.MeshPhysicalMaterial({ color: 0xc9cdd3, metalness: 0.0, roughness: 0.5, clearcoat: 0.3 }),
  fabric: new THREE.MeshStandardMaterial({ color: 0x4a5059, roughness: 0.95 }),
  paper: new THREE.MeshStandardMaterial({ color: 0xd8dade, roughness: 0.9 }),
};
// A screen: dark blue gradient with a few quiet interface lines, slightly self-lit.
const screenTexture = canvasTexture(320, 200, (g, w, h) => {
  const bg = g.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, "#1d3352"); bg.addColorStop(1, "#0d1624");
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  g.fillStyle = "rgba(120,170,255,0.55)"; g.fillRect(22, 22, 90, 10);
  g.fillStyle = "rgba(255,255,255,0.18)"; [52, 70, 88].forEach((y, i) => g.fillRect(22, y, 150 - i * 30, 6));
  g.fillStyle = "rgba(91,155,255,0.45)"; [0, 1, 2, 3, 4, 5].forEach((i) => { const bh = 20 + ((i * 37) % 50); g.fillRect(190 + i * 18, 160 - bh, 11, bh); });
  g.fillStyle = "rgba(255,255,255,0.08)"; g.beginPath(); g.moveTo(0, 0); g.lineTo(w * 0.55, 0); g.lineTo(0, h * 0.7); g.fill();
});
const screenMaterial = new THREE.MeshStandardMaterial({ map: screenTexture, emissive: 0xffffff, emissiveMap: screenTexture, emissiveIntensity: 0.55, roughness: 0.2 });
const unknownTexture = canvasTexture(128, 128, (g) => {
  g.fillStyle = "#3b4048"; g.fillRect(0, 0, 128, 128);
  g.fillStyle = "#aab3c0"; g.font = "bold 80px Segoe UI, system-ui, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("?", 64, 70);
});

const rbox = (w, h, d, r, m) => { const x = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2 - 0.001, h / 2 - 0.001, d / 2 - 0.001)), m); x.castShadow = true; x.receiveShadow = true; return x; };
const cyl = (rt, rb, h, m, seg = 40) => { const x = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), m); x.castShadow = true; x.receiveShadow = true; return x; };
const at = (o, x, y, z) => { o.position.set(x, y, z); return o; };
const screen = (w, h) => new THREE.Mesh(new THREE.PlaneGeometry(w, h), screenMaterial);
const led = (color, k = 2.6) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k) });

// Each builder returns a Group standing on y = 0, about one unit wide, facing +z.
const MODELS = {
  PC() {
    const g = new THREE.Group();
    g.add(at(rbox(0.42, 0.03, 0.28, 0.012, MAT.alu), 0, 0.015, -0.02));
    g.add(at(rbox(0.09, 0.32, 0.04, 0.015, MAT.alu), 0, 0.19, -0.06));
    g.add(at(rbox(1.04, 0.66, 0.05, 0.03, MAT.black), 0, 0.66, 0));
    g.add(at(screen(0.98, 0.6), 0, 0.66, 0.0262));
    g.add(at(rbox(0.66, 0.02, 0.2, 0.008, MAT.alu), 0, 0.01, 0.42));
    return g;
  },
  Telefono() {
    const g = new THREE.Group();
    g.add(at(rbox(0.42, 0.04, 0.3, 0.015, MAT.grey), 0, 0.02, -0.02));
    const body = at(rbox(0.36, 0.74, 0.045, 0.06, MAT.black), 0, 0.42, -0.02); body.rotation.x = -0.18; g.add(body);
    const s = screen(0.32, 0.68); s.position.z = 0.0235; body.add(s);
    return g;
  },
  Tablet() {
    const g = new THREE.Group();
    g.add(at(rbox(0.6, 0.04, 0.3, 0.015, MAT.grey), 0, 0.02, -0.02));
    const body = at(rbox(0.9, 0.62, 0.04, 0.05, MAT.grey), 0, 0.37, -0.02); body.rotation.x = -0.22; g.add(body);
    const s = screen(0.84, 0.56); s.position.z = 0.0205; body.add(s);
    return g;
  },
  TV() {
    const g = new THREE.Group();
    const panel = at(rbox(1.6, 0.9, 0.05, 0.02, MAT.black), 0, 0.62, 0); g.add(panel);
    const s = screen(1.54, 0.84); s.position.z = 0.0262; panel.add(s);
    for (const x of [-0.55, 0.55]) g.add(at(rbox(0.06, 0.18, 0.26, 0.015, MAT.grey), x, 0.09, 0));
    return g;
  },
  Stampante() {
    const g = new THREE.Group();
    g.add(at(rbox(1.0, 0.36, 0.7, 0.06, MAT.white), 0, 0.18, 0));
    g.add(at(rbox(0.8, 0.03, 0.4, 0.01, MAT.grey), 0, 0.375, -0.08));
    g.add(at(rbox(0.56, 0.01, 0.3, 0.003, MAT.paper), 0, 0.21, 0.43));
    g.add(at(new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.02, 0.01), led(ONLINE)), 0.38, 0.3, 0.352));
    return g;
  },
  "Assistente vocale"() {
    const g = new THREE.Group();
    g.add(at(cyl(0.3, 0.32, 0.56, MAT.fabric, 48), 0, 0.28, 0));
    g.add(at(cyl(0.3, 0.3, 0.025, MAT.grey, 48), 0, 0.57, 0));
    g.add(at(new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.012, 8, 64).rotateX(Math.PI / 2), led(ACCENT, 1.8)), 0, 0.585, 0));
    return g;
  },
  "Dispositivo smart"() {
    const g = new THREE.Group();
    g.add(at(cyl(0.12, 0.15, 0.22, MAT.alu), 0, 0.11, 0));
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.28, 40, 28),
      new THREE.MeshPhysicalMaterial({ color: 0xd9d4c8, roughness: 0.4, emissive: 0xffe3a6, emissiveIntensity: 0.12 }));
    bulb.castShadow = true; g.add(at(bulb, 0, 0.47, 0));
    return g;
  },
  Sconosciuto() {
    const g = new THREE.Group();
    const cube = rbox(0.55, 0.55, 0.55, 0.06, new THREE.MeshStandardMaterial({ map: unknownTexture, metalness: 0.4, roughness: 0.45 }));
    cube.position.y = 0.275; cube.rotation.y = 0.45; g.add(cube);
    return g;
  },
  Router() {
    const g = new THREE.Group();
    g.add(at(rbox(1.7, 0.3, 1.05, 0.1, MAT.white), 0, 0.15, 0));
    g.add(at(rbox(1.2, 0.05, 0.01, 0.004, MAT.black), 0, 0.16, 0.527));
    [ONLINE, ONLINE, ONLINE, ACCENT].forEach((c, i) => {
      const l = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.025, 0.01), led(c)); l.position.set(-0.3 + i * 0.2, 0.16, 0.535); l.userData.blink = i; g.add(l);
    });
    for (const x of [-0.62, 0.62]) { const a = at(cyl(0.035, 0.045, 0.85, MAT.grey, 16), x, 0.72, -0.4); a.rotation.z = x < 0 ? 0.1 : -0.1; g.add(a); }
    return g;
  },
};

// A device on the platform: the model, a soft contact shadow and a quiet highlight for selection.
function makeDevice(kind, scale = 1.4) {
  const group = new THREE.Group();
  const model = (MODELS[kind] || MODELS.Sconosciuto)();
  model.scale.setScalar(scale);
  group.add(model);
  const highlight = new THREE.Mesh(new THREE.PlaneGeometry(2.6 * scale, 2.6 * scale).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radial, color: ACCENT, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }));
  highlight.position.y = 0.006; group.add(highlight);
  return { group, model, highlight };
}

// -------------------------------------------------------------------- holo panels
// Floating glass panels with the real numbers of the network, drawn on a canvas.
const PANEL_W = 640, PANEL_H = 400;
function panelFrame(g, title) {
  g.clearRect(0, 0, PANEL_W, PANEL_H);
  const bg = g.createLinearGradient(0, 0, 0, PANEL_H);
  bg.addColorStop(0, "rgba(30,38,50,0.9)"); bg.addColorStop(1, "rgba(18,24,33,0.85)");
  rrect(g, 6, 6, PANEL_W - 12, PANEL_H - 12, 22); g.fillStyle = bg; g.fill();
  g.lineWidth = 2; g.strokeStyle = "rgba(160,180,210,0.35)"; g.stroke();
  g.fillStyle = "rgba(170,185,205,0.95)"; g.font = "600 30px Segoe UI, system-ui, sans-serif"; g.fillText(title.toUpperCase(), 40, 68);
}
const PANELS = [
  { title: "Dispositivi", draw(g) {
    g.fillStyle = "#fff"; g.font = "700 150px Segoe UI, system-ui, sans-serif"; g.fillText(String(info.total || 0), 36, 230);
    g.font = "500 30px Segoe UI, system-ui, sans-serif"; g.fillStyle = "rgba(190,215,240,0.85)";
    g.fillText(info.subnet ? `rete ${info.subnet}` : "rete locale", 40, 290);
    g.fillStyle = info.flagged ? hex(FLAGGED) : hex(ONLINE);
    g.fillText(info.flagged ? `${info.flagged} da controllare` : "nessun avviso", 40, 340);
  } },
  { title: "In linea", draw(g) {
    const total = info.total || 0, online = info.online || 0, f = total ? Math.min(1, online / total) : 0;
    g.lineWidth = 26; g.lineCap = "round";
    g.strokeStyle = "rgba(90,130,180,0.35)"; g.beginPath(); g.arc(470, 225, 110, 0, Math.PI * 2); g.stroke();
    g.strokeStyle = hex(ONLINE); g.beginPath(); g.arc(470, 225, 110, -Math.PI / 2, -Math.PI / 2 + f * Math.PI * 2); g.stroke();
    g.fillStyle = "#fff"; g.font = "700 64px Segoe UI, system-ui, sans-serif"; g.textAlign = "center"; g.fillText(`${Math.round(f * 100)}%`, 470, 248); g.textAlign = "left";
    g.font = "700 120px Segoe UI, system-ui, sans-serif"; g.fillText(String(online), 40, 230);
    g.font = "500 30px Segoe UI, system-ui, sans-serif"; g.fillStyle = "rgba(190,215,240,0.85)"; g.fillText(`su ${total}`, 44, 290);
  } },
  { title: "Per tipo", draw(g) {
    const counts = KIND_ORDER.map((k) => [k, [...nodes.values()].filter((r) => r.data.kind === k).length]).filter(([, n]) => n);
    const max = Math.max(1, ...counts.map(([, n]) => n));
    const n = Math.max(1, counts.length), bw = Math.min(70, 520 / n - 14);
    counts.forEach(([k, c], i) => {
      const x = 46 + i * (bw + 14), bh = (c / max) * 200, y = 330 - bh;
      const grad = g.createLinearGradient(0, y, 0, 330);
      grad.addColorStop(0, hex(KIND_COLOR[k])); grad.addColorStop(1, "rgba(60,80,110,0.35)");
      g.fillStyle = grad; rrect(g, x, y, bw, bh, 8); g.fill();
      g.fillStyle = "#fff"; g.font = "700 26px Segoe UI, system-ui, sans-serif"; g.textAlign = "center"; g.fillText(String(c), x + bw / 2, y - 10);
      g.fillStyle = "rgba(190,215,240,0.8)"; g.font = "500 20px Segoe UI, system-ui, sans-serif"; g.fillText(({ Telefono: "Tel", Tablet: "Tab", Stampante: "Stamp", "Assistente vocale": "Voce", "Dispositivo smart": "Smart", Sconosciuto: "?" })[k] || k, x + bw / 2, 362);
      g.textAlign = "left";
    });
  } },
];
const panelGroup = new THREE.Group(); scene.add(panelGroup);
const panelMeshes = PANELS.map((p) => {
  const c = document.createElement("canvas"); c.width = PANEL_W; c.height = PANEL_H;
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 2.25), new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, side: THREE.DoubleSide }));
  const beam = new THREE.Mesh(new THREE.PlaneGeometry(0.03, 1), new THREE.MeshBasicMaterial({ color: 0x8a9bb5, transparent: true, opacity: 0.35 }));
  panelGroup.add(mesh, beam);
  return { ...p, canvas: c, texture: t, mesh, beam };
});
function drawPanels() {
  panelMeshes.forEach((p) => { const g = p.canvas.getContext("2d"); panelFrame(g, p.title); p.draw(g); p.texture.needsUpdate = true; });
}
function placePanels() {
  const z = layout.hubZ - 1.2, y = 2.6;
  panelMeshes.forEach((p, i) => {
    const x = (i - 1) * 4.0 * Math.cos(YAW), dz = -(i - 1) * 4.0 * Math.sin(YAW);
    p.mesh.position.set(x, y, z + dz);
    p.beam.position.set(x, y / 2 - 0.5, z + dz); p.beam.scale.y = y - 1;
  });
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
const stateColor = (d) => (d.flagged ? FLAGGED : d.online ? ONLINE : OFFLINE);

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
  const busZ = Array.from({ length: rows }, (_, r) => hubZ + HUB_GAP + r * SPACING_Z - 1.45);
  layout = { w: (cols - 1) * SPACING_X + 3.2, d: HUB_GAP + (rows - 1) * SPACING_Z + 3.4, cx: 0, cz: hubZ + (HUB_GAP + (rows - 1) * SPACING_Z) / 2, hubZ, busZ, places };
}

function makeLabel() {
  const t = document.createElement("div");
  t.className = "tag";
  t.innerHTML = "<i></i><b></b><em></em>";
  labels.appendChild(t);
  return t;
}
const short = (text) => (text.length > 18 ? text.slice(0, 17) + "…" : text);

function buildNode(data) {
  const device = makeDevice(data.kind);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(1.9, 1.4, 1.6), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.6; pick.userData.mac = data.mac; device.group.add(pick);
  nodeGroup.add(device.group);
  return { data, device, group: device.group, pick, label: makeLabel(), born: performance.now(), link: null, pulse: null, lift: 0 };
}
function disposeNode(rec) { nodeGroup.remove(rec.group); rec.label.remove(); dropLink(rec); }
function dropLink(rec) { if (rec.link) { linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); rec.link = rec.pulse = null; } }

function line(points, color, opacity = 1) {
  return new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity }));
}
function buildBus() {
  busGroup.clear();
  const places = [...layout.places.values()];
  if (!places.length) return;
  const y = 0.02, last = layout.busZ[layout.busZ.length - 1], c = 0x4a5a72;
  busGroup.add(line([new THREE.Vector3(0, y, layout.hubZ + 0.9), new THREE.Vector3(0, y, last)], c));
  layout.busZ.forEach((z, r) => {
    const xs = places.filter((p) => p.row === r).map((p) => p.x);
    busGroup.add(line([new THREE.Vector3(Math.min(0, ...xs), y, z), new THREE.Vector3(Math.max(0, ...xs), y, z)], c));
    const node = new THREE.Mesh(new THREE.CircleGeometry(0.1, 16).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x6d7f9c }));
    node.position.set(0, y + 0.01, z); busGroup.add(node);
  });
}
function buildLink(rec) {
  const place = layout.places.get(rec.data.mac);
  const y = 0.02, bz = layout.busZ[place.row];
  const path = [new THREE.Vector3(0, y, layout.hubZ + 0.9), new THREE.Vector3(0, y, bz), new THREE.Vector3(place.x, y, bz), new THREE.Vector3(place.x, y, place.z - 0.6)];
  const group = new THREE.Group();
  group.add(line([path[2], path[3]], stateColor(rec.data), rec.data.online ? 1 : 0.6));
  const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 12), new THREE.MeshBasicMaterial({ color: glow(ACCENT, 1.6) }));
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
  const d = rec.data, t = rec.label, c = stateColor(d);
  t.querySelector("b").textContent = short(d.name);
  t.querySelector("em").textContent = d.ip || "";
  t.classList.toggle("flagged", !!d.flagged);
  t.classList.toggle("offline", !d.online);
  rec.device.highlight.material.color.set(d.flagged ? FLAGGED : ACCENT);
}

function buildHub(data) {
  const device = makeDevice("Router", 1.45);
  device.highlight.material.opacity = 0.18;
  device.group.position.set(0, 0, layout.hubZ);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(2.6, 1.2, 1.8), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.5; pick.userData.mac = data.mac; device.group.add(pick);
  scene.add(device.group);
  const label = makeLabel();
  label.classList.add("hubtag");
  label.querySelector("b").textContent = "Router";
  label.querySelector("em").textContent = data.ip || "";
  hub = { device, group: device.group, pick, label, data };
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  arrange(incoming);
  buildPlatform();
  buildBus();
  const seen = new Set();
  incoming.forEach((data) => {
    seen.add(data.mac);
    let rec = nodes.get(data.mac);
    if (!rec || rec.data.kind !== data.kind) {
      if (rec) disposeNode(rec);
      rec = buildNode(data);
      nodes.set(data.mac, rec);
      rec.born = performance.now() + nodes.size * 45;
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
  panelGroup.visible = !!(payload.router || incoming.length);
  placePanels(); drawPanels();
  renderPanel();
  resize();
}

// -------------------------------------------------------------------- side panel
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
  const color = isRouter ? ACCENT : stateColor(d);
  c.style.setProperty("--bar", hex(color));
  const stateText = isRouter ? "ROUTER" : d.flagged ? "NUOVO" : d.online ? "ONLINE" : "OFFLINE";
  const kind = isRouter ? "Gateway" : d.kind;
  c.innerHTML = `<div class="row"><span class="name"></span><span class="chip"></span><span class="state">${stateText}</span></div><div class="why"></div><dl class="more"></dl>`;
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
const centre = () => new THREE.Vector3(layout.cx, 0.9, layout.cz);
function fitHalfHeight() {
  const aspect = camera.aspect || 1;
  const c = Math.abs(Math.cos(YAW)), s = Math.abs(Math.sin(YAW));
  const screenW = Math.max(layout.w * c + layout.d * s, 10.5) + 1.0;
  const screenH = (layout.w * s + layout.d * c) * Math.sin(PITCH) + 4.6;
  return Math.max(screenH / 2, screenW / 2 / aspect);
}
function resize() {
  const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
  renderer.setSize(w, h, false);
  renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
  if (composer) { composer.setPixelRatio(renderer.getPixelRatio()); composer.setSize(w, h); }
  camera.aspect = w / h;
  const hh = fitHalfHeight();
  Object.assign(camera, { left: -hh * camera.aspect, right: hh * camera.aspect, top: hh, bottom: -hh });
  camera.updateProjectionMatrix();
  if (!selectedMac) cam.tfocus.copy(centre());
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
    if (drag.moved) { cam.tyaw -= dx * 0.006; cam.tpitch = THREE.MathUtils.clamp(cam.tpitch + dy * 0.004, 0.35, 1.2); drag.x = e.clientX; drag.y = e.clientY; }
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
  cam.tfocus.copy(rec ? rec.group.position.clone().lerp(centre(), 0.45).setY(0.6) : centre());
  cam.tzoom = rec ? 1.3 : 1;
  document.querySelectorAll(".card").forEach((c) => c.classList.toggle("selected", c.dataset.mac === mac));
  const chosen = document.querySelector(".card.selected");
  if (chosen) chosen.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
}

// -------------------------------------------------------------------- loop
const ease = (t) => 1 - Math.pow(1 - t, 3);
const tmp = new THREE.Vector3();
const HEIGHT = { PC: 1.0, TV: 1.1, Telefono: 0.85, Tablet: 0.75, Stampante: 0.55, "Assistente vocale": 0.62, "Dispositivo smart": 0.78, Sconosciuto: 0.6, Router: 1.05 };
function project(obj, top, node) {
  // the label floats just above the device: `top` is the height of its model in scene units
  obj.getWorldPosition(tmp);
  tmp.y += top;
  tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  const unit = (w / (camera.right - camera.left)) * camera.zoom;
  const k = Math.max(0.62, Math.min(1, (unit * SPACING_X * 0.9) / 150));
  const x = (tmp.x * 0.5 + 0.5) * w, y = (-tmp.y * 0.5 + 0.5) * h - 6;
  node.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px) translate(-50%, -100%) scale(${k.toFixed(3)})`;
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

  panelMeshes.forEach((p, i) => { p.mesh.rotation.y = cam.yaw; p.mesh.position.y = 2.6 + (reduceMotion ? 0 : Math.sin(t * 1.1 + i) * 0.06); });
  if (hub) {
    hub.device.model.traverse((o) => { if (o.userData.blink !== undefined) o.material.color.copy(glow(o.userData.blink === 3 ? ACCENT : ONLINE, 1.2 + Math.max(0, Math.sin(t * 3 + o.userData.blink)) * 1.4)); });
    project(hub.group, HEIGHT.Router * 1.45, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 500));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.lift += ((sel ? 0.35 : hov ? 0.18 : 0) - rec.lift) * 0.15;
    rec.group.position.y = rec.lift;
    rec.group.scale.setScalar(Math.max(0.001, ease(age)));
    const base = rec.data.flagged ? 0.18 + (reduceMotion ? 0 : 0.1 * Math.sin(t * 3)) : 0;
    rec.device.highlight.material.opacity += ((sel ? 0.5 : hov ? 0.3 : base) - rec.device.highlight.material.opacity) * 0.2;
    if (rec.data.online && !reduceMotion && rec.link) {
      const phase = t * 0.12 + rec.path[3].x * 0.05 + rec.path[3].z * 0.03;
      pointAt(rec, phase - Math.floor(phase)); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    rec.label.style.opacity = String(Math.min(1, age * 1.5) * (rec.data.online ? 1 : 0.7));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, (HEIGHT[rec.data.kind] || 0.8) * 1.4 + rec.lift, rec.label);
  }
  if (composer) composer.render(); else renderer.render(scene, camera);
}

window.MedusaMap = {
  setScene,
  setMessage(text) { message = text || ""; renderPanel(); },
  select(mac) { choose(mac || ""); },
  ready: true,
};
resize();
requestAnimationFrame(animate);
emit("ready");
