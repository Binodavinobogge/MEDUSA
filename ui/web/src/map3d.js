// MEDUSA network map: a dark, holographic 3D scene made with three.js, plus a column of cards.
//
// Devices are glass tiles with a glowing line icon, laid out in rows below the router on a dark
// platform. Floating glass panels above show the real numbers of the network. A bloom pass makes
// only the neon parts glow (their colours are pushed above 1.0); text and glass stay sharp.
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

const ONLINE = 0x3dffa2, OFFLINE = 0x5f7186, FLAGGED = 0xff4d8d, CYAN = 0x38e1ff;
const KIND_COLOR = {
  Router: 0x38e1ff, PC: 0x4da8ff, Telefono: 0xa77bff, Tablet: 0xff6bd5, TV: 0xffb23d,
  Stampante: 0x3dffa2, "Assistente vocale": 0x38e1ff, "Dispositivo smart": 0xffe14d, Sconosciuto: 0x8aa0bd,
};
const KIND_ORDER = ["PC", "Telefono", "Tablet", "TV", "Stampante", "Assistente vocale", "Dispositivo smart", "Sconosciuto"];
const SPACING_X = 3.2, SPACING_Z = 3.0, HUB_GAP = 3.7;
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
renderer.setClearColor(0x04070d, 1);
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0x04070d, 40, 75);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.35;
const camera = new THREE.OrthographicCamera(-10, 10, 10, -10, 1, 100);   // tight depth range: no z-fighting

let composer = null, bloom = null;
try {
  composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), 0.85, 0.55, 1.0);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
} catch (error) {
  composer = null;   // no bloom: the scene still draws, just without the glow
}

scene.add(new THREE.HemisphereLight(0x9fc8ff, 0x05070d, 0.5));
const key = new THREE.DirectionalLight(0xffffff, 1.1);
key.position.set(-6, 12, 8);
scene.add(key);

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
// Line icons, white on transparent; the material tints them with the kind colour.
const ICONS = {
  PC(g) { rrect(g, 46, 56, 164, 108, 10); g.stroke(); g.beginPath(); g.moveTo(128, 164); g.lineTo(128, 196); g.moveTo(88, 200); g.lineTo(168, 200); g.stroke(); },
  Telefono(g) { rrect(g, 88, 36, 80, 184, 16); g.stroke(); g.beginPath(); g.arc(128, 198, 6, 0, 7); g.fill(); },
  Tablet(g) { rrect(g, 50, 60, 156, 136, 14); g.stroke(); g.beginPath(); g.arc(128, 180, 5, 0, 7); g.fill(); },
  TV(g) { rrect(g, 30, 58, 196, 120, 8); g.stroke(); g.beginPath(); g.moveTo(84, 178); g.lineTo(70, 206); g.moveTo(172, 178); g.lineTo(186, 206); g.stroke(); },
  Stampante(g) { rrect(g, 44, 100, 168, 76, 10); g.stroke(); g.strokeRect(80, 52, 96, 48); g.strokeRect(80, 150, 96, 56); },
  "Assistente vocale"(g) { g.beginPath(); g.arc(128, 128, 30, 0, 7); g.stroke(); [56, 82].forEach((r) => { g.beginPath(); g.arc(128, 128, r, -0.7, 0.7); g.stroke(); g.beginPath(); g.arc(128, 128, r, Math.PI - 0.7, Math.PI + 0.7); g.stroke(); }); },
  "Dispositivo smart"(g) { g.beginPath(); g.arc(128, 104, 54, 0.75, Math.PI * 2 + 0.4 - 0.75 + 0.35); g.stroke(); g.beginPath(); g.moveTo(104, 164); g.lineTo(152, 164); g.moveTo(108, 186); g.lineTo(148, 186); g.stroke(); },
  Sconosciuto(g) { g.font = "bold 150px Segoe UI, system-ui, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("?", 128, 138); },
  Router(g) { rrect(g, 40, 136, 176, 60, 12); g.stroke(); g.beginPath(); g.moveTo(80, 136); g.lineTo(70, 96); g.moveTo(176, 136); g.lineTo(186, 96); g.stroke();
    [34, 62].forEach((r) => { g.beginPath(); g.arc(128, 112, r, Math.PI * 1.2, Math.PI * 1.8); g.stroke(); }); [96, 128, 160].forEach((x) => { g.beginPath(); g.arc(x, 166, 6, 0, 7); g.fill(); }); },
};
const iconCache = {};
function iconTexture(kind) {
  return (iconCache[kind] ||= canvasTexture(256, 256, (g) => {
    g.strokeStyle = "#fff"; g.fillStyle = "#fff"; g.lineWidth = 9; g.lineCap = "round"; g.lineJoin = "round";
    (ICONS[kind] || ICONS.Sconosciuto)(g);
  }));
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
    new THREE.MeshPhysicalMaterial({ color: 0x0a1222, metalness: 0.5, roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.2 }));
  slab.position.set(layout.cx, -0.2, layout.cz); platform.add(slab);
  const grid = new THREE.GridHelper(Math.max(w, d), Math.round(Math.max(w, d) / 0.9), 0x1b4a7a, 0x123456);
  grid.position.set(layout.cx, 0.005, layout.cz); grid.scale.set(w / Math.max(w, d), 1, d / Math.max(w, d));
  grid.material.transparent = true; grid.material.opacity = 0.45; platform.add(grid);
  const edge = new THREE.LineLoop(roundedLoop(w - 0.04, d - 0.04, 0.33, 0.01), new THREE.LineBasicMaterial({ color: glow(CYAN, 2.2) }));
  edge.position.set(layout.cx, 0, layout.cz); platform.add(edge);
  const under = new THREE.LineLoop(roundedLoop(w, d, 0.35, -0.39), new THREE.LineBasicMaterial({ color: glow(0x7b5cff, 1.8) }));
  under.position.set(layout.cx, 0, layout.cz); platform.add(under);
  const halo = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.6, d * 1.6).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radial, color: 0x1f5cff, transparent: true, opacity: 0.2, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.position.set(layout.cx, -0.42, layout.cz); platform.add(halo);
}

// -------------------------------------------------------------------- tiles
const glassMaterial = () => new THREE.MeshPhysicalMaterial({
  color: 0x0f1d33, metalness: 0.1, roughness: 0.12, clearcoat: 1, clearcoatRoughness: 0.05, transparent: true, opacity: 0.86,
  emissive: 0x061224,
});
function makeTile(kind, size = 1.7) {
  const group = new THREE.Group();
  const h = 0.3;
  const body = new THREE.Mesh(new RoundedBoxGeometry(size, h, size, 4, 0.16), glassMaterial());
  body.position.y = h / 2; group.add(body);
  const topLine = new THREE.LineLoop(roundedLoop(size - 0.06, size - 0.06, 0.14, h + 0.004), new THREE.LineBasicMaterial({ color: glow(ONLINE, 2.4) }));
  const baseLine = new THREE.LineLoop(roundedLoop(size + 0.02, size + 0.02, 0.17, 0.02), new THREE.LineBasicMaterial({ color: glow(ONLINE, 1.2), transparent: true, opacity: 0.8 }));
  group.add(topLine, baseLine);
  const icon = new THREE.Mesh(new THREE.PlaneGeometry(size * 0.62, size * 0.62).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: iconTexture(kind), color: glow(KIND_COLOR[kind] || KIND_COLOR.Sconosciuto, 1.7), transparent: true, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }));
  icon.position.y = h + 0.03; icon.renderOrder = 3; group.add(icon);   // always after the glass
  const under = new THREE.Mesh(new THREE.PlaneGeometry(size * 2.2, size * 2.2).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radial, color: ONLINE, transparent: true, opacity: 0.22, depthWrite: false, blending: THREE.AdditiveBlending }));
  under.position.y = 0.008; group.add(under);
  return { group, body, topLine, baseLine, icon, under };
}

// -------------------------------------------------------------------- holo panels
// Floating glass panels with the real numbers of the network, drawn on a canvas.
const PANEL_W = 640, PANEL_H = 400;
function panelFrame(g, title) {
  g.clearRect(0, 0, PANEL_W, PANEL_H);
  const bg = g.createLinearGradient(0, 0, 0, PANEL_H);
  bg.addColorStop(0, "rgba(20,48,88,0.78)"); bg.addColorStop(1, "rgba(8,18,38,0.62)");
  rrect(g, 6, 6, PANEL_W - 12, PANEL_H - 12, 26); g.fillStyle = bg; g.fill();
  g.lineWidth = 3; g.strokeStyle = "rgba(120,220,255,0.75)"; g.stroke();
  g.fillStyle = "rgba(150,225,255,0.9)"; g.font = "600 30px Segoe UI, system-ui, sans-serif"; g.fillText(title.toUpperCase(), 40, 68);
}
const PANELS = [
  { title: "Dispositivi", draw(g) {
    g.fillStyle = "#fff"; g.font = "700 150px Segoe UI, system-ui, sans-serif"; g.fillText(String(info.total || 0), 36, 230);
    g.font = "500 30px Segoe UI, system-ui, sans-serif"; g.fillStyle = "rgba(190,215,240,0.85)";
    g.fillText(info.subnet ? `rete ${info.subnet}` : "rete locale", 40, 290);
    g.fillStyle = info.flagged ? "#ff7aa8" : "#3dffa2";
    g.fillText(info.flagged ? `${info.flagged} da controllare` : "nessun avviso", 40, 340);
  } },
  { title: "In linea", draw(g) {
    const total = info.total || 0, online = info.online || 0, f = total ? Math.min(1, online / total) : 0;
    g.lineWidth = 26; g.lineCap = "round";
    g.strokeStyle = "rgba(90,130,180,0.35)"; g.beginPath(); g.arc(470, 225, 110, 0, Math.PI * 2); g.stroke();
    g.strokeStyle = "#3dffa2"; g.beginPath(); g.arc(470, 225, 110, -Math.PI / 2, -Math.PI / 2 + f * Math.PI * 2); g.stroke();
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
      grad.addColorStop(0, hex(KIND_COLOR[k])); grad.addColorStop(1, "rgba(40,80,140,0.4)");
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
  const beam = new THREE.Mesh(new THREE.PlaneGeometry(0.03, 1), new THREE.MeshBasicMaterial({ color: glow(CYAN, 1.4), transparent: true, opacity: 0.5 }));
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
  const tile = makeTile(data.kind);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(1.8, 1, 1.8), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.4; pick.userData.mac = data.mac; tile.group.add(pick);
  nodeGroup.add(tile.group);
  return { data, tile, group: tile.group, pick, label: makeLabel(), born: performance.now(), link: null, pulse: null, lift: 0 };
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
  const y = 0.02, last = layout.busZ[layout.busZ.length - 1], c = glow(CYAN, 1.3);
  busGroup.add(line([new THREE.Vector3(0, y, layout.hubZ), new THREE.Vector3(0, y, last)], c));
  layout.busZ.forEach((z, r) => {
    const xs = places.filter((p) => p.row === r).map((p) => p.x);
    busGroup.add(line([new THREE.Vector3(Math.min(0, ...xs), y, z), new THREE.Vector3(Math.max(0, ...xs), y, z)], c));
    const node = new THREE.Mesh(new THREE.CircleGeometry(0.1, 16).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: glow(CYAN, 2.5) }));
    node.position.set(0, y + 0.01, z); busGroup.add(node);
  });
}
function buildLink(rec) {
  const place = layout.places.get(rec.data.mac);
  const y = 0.02, bz = layout.busZ[place.row];
  const path = [new THREE.Vector3(0, y, layout.hubZ), new THREE.Vector3(0, y, bz), new THREE.Vector3(place.x, y, bz), new THREE.Vector3(place.x, y, place.z - 0.85)];
  const group = new THREE.Group();
  group.add(line([path[2], path[3]], glow(stateColor(rec.data), rec.data.online ? 1.6 : 0.8)));
  const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.07, 12, 12), new THREE.MeshBasicMaterial({ color: glow(0xffffff, 3) }));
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
  rec.tile.topLine.material.color.copy(glow(c, d.online || d.flagged ? 2.4 : 1.1));
  rec.tile.baseLine.material.color.copy(glow(c, 1.1));
  rec.tile.under.material.color.set(c);
  rec.tile.under.material.opacity = d.online ? 0.22 : 0.08;
  rec.tile.icon.material.color.copy(glow(KIND_COLOR[d.kind] || KIND_COLOR.Sconosciuto, d.online ? 1.7 : 0.55));
}

function buildHub(data) {
  const tile = makeTile("Router", 2.5);
  tile.topLine.material.color.copy(glow(CYAN, 2.6)); tile.baseLine.material.color.copy(glow(CYAN, 1.3)); tile.under.material.color.set(CYAN);
  tile.under.material.opacity = 0.35;
  const ring = new THREE.Mesh(new THREE.TorusGeometry(1.55, 0.025, 8, 96).rotateX(Math.PI / 2), new THREE.MeshBasicMaterial({ color: glow(CYAN, 2) }));
  ring.position.y = 0.05; tile.group.add(ring);
  tile.group.position.set(0, 0, layout.hubZ);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(2.6, 1, 2.6), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.4; pick.userData.mac = data.mac; tile.group.add(pick);
  scene.add(tile.group);
  const label = makeLabel();
  label.classList.add("hubtag");
  label.querySelector("b").textContent = "Router";
  label.querySelector("em").textContent = data.ip || "";
  hub = { tile, group: tile.group, pick, label, data, ring };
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
  const color = isRouter ? CYAN : stateColor(d);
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
function project(obj, below, node) {
  // the label sits centred under the tile, `below` scene units lower on screen
  obj.getWorldPosition(tmp);
  tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  const unit = (w / (camera.right - camera.left)) * camera.zoom;
  const k = Math.max(0.62, Math.min(1, (unit * SPACING_X * 0.9) / 150));
  const x = (tmp.x * 0.5 + 0.5) * w, y = (-tmp.y * 0.5 + 0.5) * h + below * unit;
  node.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px) translate(-50%, 0) scale(${k.toFixed(3)})`;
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

  const bob = reduceMotion ? 0 : Math.sin(t * 1.2) * 0.06;
  panelMeshes.forEach((p, i) => { p.mesh.rotation.y = cam.yaw; p.mesh.position.y = 2.6 + (reduceMotion ? 0 : Math.sin(t * 1.1 + i) * 0.06); });
  if (hub) {
    hub.ring.scale.setScalar(1 + (reduceMotion ? 0 : 0.03 * Math.sin(t * 2)));
    hub.tile.icon.position.y = 0.33 + Math.abs(bob) * 0.6;
    project(hub.group, 0.95, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 500));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.lift += ((sel ? 0.35 : hov ? 0.18 : 0) - rec.lift) * 0.15;
    rec.group.position.y = rec.lift;
    rec.group.scale.setScalar(Math.max(0.001, ease(age)));
    if (rec.data.flagged && !reduceMotion) rec.tile.under.material.opacity = 0.18 + 0.14 * Math.sin(t * 3);
    rec.tile.topLine.material.color.copy(glow(sel || hov ? 0xffffff : stateColor(rec.data), sel ? 3 : rec.data.online || rec.data.flagged ? 2.4 : 1.1));
    if (rec.data.online && !reduceMotion && rec.link) {
      const phase = t * 0.12 + rec.path[3].x * 0.05 + rec.path[3].z * 0.03;
      pointAt(rec, phase - Math.floor(phase)); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    rec.label.style.opacity = String(Math.min(1, age * 1.5) * (rec.data.online ? 1 : 0.7));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, 0.62, rec.label);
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
