// MEDUSA network map: a technical 3D drawing made with three.js.
//
// Look: matte off-white solids with crisp dark edges on a graphite floor, an orthographic camera
// (no perspective distortion) and one accent colour. Status is shown by the colour of each base
// plate edge, never by glow.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, ...}]}
//   MedusaMap.setMessage(text)    shown when there is nothing to draw
//   MedusaMap.select(mac)         select a device from outside ("" clears)
// Events go back to Python as console lines that start with "MEDUSA:" (see ui/map_web.py).
import * as THREE from "three";

const ACCENT = {
  Router: "#4da3ff", PC: "#4da3ff", Telefono: "#4da3ff", Tablet: "#4da3ff", TV: "#4da3ff",
  Stampante: "#4da3ff", "Assistente vocale": "#4da3ff", "Dispositivo smart": "#4da3ff", Sconosciuto: "#7d8794",
};
const OK = 0x3fb950, OFF = 0x6e7681, ALERT = 0xf85149, BLUE = 0x4da3ff;
const RING = 6.2;                       // scene units for radius 1.0 of the layout
const PITCH = 0.615;                    // true isometric elevation, in radians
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
scene.add(new THREE.HemisphereLight(0xffffff, 0x4a5462, 2.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.6);
sun.position.set(-7, 12, 6);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 40 });
sun.shadow.radius = 3; sun.shadow.bias = -0.0005;
scene.add(sun);

// --------------------------------------------------------------------- floor
const floor = new THREE.Mesh(
  new THREE.CircleGeometry(10.6, 128).rotateX(-Math.PI / 2),
  new THREE.MeshLambertMaterial({ color: 0x1a2028 }),
);
floor.receiveShadow = true;
scene.add(floor);
const floorEdge = new THREE.LineLoop(
  new THREE.BufferGeometry().setFromPoints(Array.from({ length: 129 }, (_, i) => new THREE.Vector3(Math.cos(i / 128 * 6.2832) * 10.6, 0.004, Math.sin(i / 128 * 6.2832) * 10.6))),
  new THREE.LineBasicMaterial({ color: 0x3a4452 }),
);
scene.add(floorEdge);
const grid = new THREE.GridHelper(21, 21, 0x2a323d, 0x222a34);
grid.position.y = 0.002;
grid.material.transparent = true; grid.material.opacity = 0.55;
scene.add(grid);
const rings = new THREE.Group();
scene.add(rings);
function setRings(radii) {
  rings.clear();
  radii.forEach((r) => {
    const pts = Array.from({ length: 129 }, (_, i) => new THREE.Vector3(Math.cos(i / 128 * 6.2832) * r * RING, 0.006, Math.sin(i / 128 * 6.2832) * r * RING));
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineDashedMaterial({ color: 0x4a5566, dashSize: 0.22, gapSize: 0.18, transparent: true, opacity: 0.8 }));
    line.computeLineDistances();
    rings.add(line);
  });
}

// ----------------------------------------------------------------- materials
const paint = {};
function lambert(color) { return (paint[color] ||= new THREE.MeshLambertMaterial({ color })); }
const BODY = 0xe3e7ec, DARK = 0x3a414c, DARKER = 0x252b34, PAPER = 0xffffff;
const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x0d1117 });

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
  const c = new THREE.Color(accent).multiplyScalar(0.22);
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
    const x = c.getContext("2d"); x.fillStyle = "#d6dae0"; x.fillRect(0, 0, 128, 128);
    x.fillStyle = "#3a414c"; x.font = "bold 84px Segoe UI, system-ui, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("?", 64, 70);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const cube = box(0.5, 0.5, 0.5, new THREE.MeshLambertMaterial({ map: t }));
    cube.position.y = 0.25; cube.rotation.y = 0.5; g.add(cube);
    return g;
  },
  Router(a) {
    const g = new THREE.Group();
    g.add(at(box(1.7, 0.28, 1.05, BODY), 0, 0.14, 0));
    g.add(at(box(1.2, 0.05, 0.01, DARKER, { edges: false }), 0, 0.15, 0.5275));
    [0x4da3ff, 0x3fb950, 0x3fb950, 0xf2cc60].forEach((c, i) => {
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
let hub = null;
const nodes = new Map();
let info = {};
let selectedMac = "";
let hoverMac = "";
let message = "";
let nodeScale = 1;
const startedAt = performance.now();

const labels = document.getElementById("labels");
const hud = { title: document.getElementById("title"), sub: document.getElementById("subtitle"), empty: document.getElementById("empty") };
const accentFor = (kind) => ACCENT[kind] || ACCENT.Sconosciuto;
const stateColor = (d) => (d.flagged ? ALERT : d.online ? OK : OFF);

// Base plate: a flat square slab whose edge shows the device state.
function makePlate(size = 1.9) {
  const geo = new THREE.BoxGeometry(size, 0.12, size);
  const slab = new THREE.Mesh(geo, lambert(0x3b4552));
  slab.position.y = 0.06; slab.receiveShadow = true; slab.castShadow = true;
  const outline = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: OK }));
  slab.add(outline);
  return { slab, outline };
}

function makeLabel() {
  const el = document.createElement("div");
  el.className = "tag";
  el.innerHTML = '<span class="dot"></span><span class="name"></span><span class="meta"></span>';
  labels.appendChild(el);
  return el;
}

function placeOnRing(rec, data) {
  rec.group.position.set(Math.cos(data.angle) * data.radius * RING, 0, Math.sin(data.angle) * data.radius * RING);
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

function buildLink(rec) {
  const end = new THREE.Vector3(rec.group.position.x, 0.02, rec.group.position.z);
  const start = new THREE.Vector3(0, 0.02, 0);
  const geometry = new THREE.BufferGeometry().setFromPoints([start, end]);
  const online = rec.data.online;
  const color = rec.data.flagged ? ALERT : BLUE;
  const material = online
    ? new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.8 })
    : new THREE.LineDashedMaterial({ color: OFF, dashSize: 0.18, gapSize: 0.14, transparent: true, opacity: 0.7 });
  const line = new THREE.Line(geometry, material);
  if (!online) line.computeLineDistances();
  const pulse = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.05, 0.16), new THREE.MeshBasicMaterial({ color }));
  pulse.visible = false;
  linkGroup.add(line); linkGroup.add(pulse);
  rec.link = line; rec.pulse = pulse; rec.start = start; rec.end = end;
}

function applyState(rec) {
  const d = rec.data;
  rec.plate.outline.material.color.set(stateColor(d));
  const l = rec.label;
  l.querySelector(".name").textContent = d.name;
  l.querySelector(".meta").textContent = `${d.kind}${d.estimated ? " (stima)" : ""} · ${d.ip || "—"}`;
  l.querySelector(".dot").style.background = "#" + stateColor(d).toString(16).padStart(6, "0");
  l.classList.toggle("flagged", !!d.flagged);
  l.classList.toggle("offline", !d.online);
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  nodeScale = Math.max(0.68, Math.min(1, 1.3 - incoming.length * 0.045));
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
      rec.born = performance.now() + nodes.size * 40;
    }
    rec.data = data;
    placeOnRing(rec, data);
    dropLink(rec);
    buildLink(rec);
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
  const base = solid(new THREE.CylinderGeometry(1.7, 1.7, 0.14, 96), 0x2b323c);
  base.position.y = 0.07; group.add(base);
  const ring = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(Array.from({ length: 97 }, (_, i) => new THREE.Vector3(Math.cos(i / 96 * 6.2832) * 1.7, 0.145, Math.sin(i / 96 * 6.2832) * 1.7))),
    new THREE.LineBasicMaterial({ color: BLUE }));
  group.add(ring);
  const model = MODELS.Router(ACCENT.Router); model.position.y = 0.14; model.scale.setScalar(1.1); group.add(model);
  const pick = new THREE.Mesh(new THREE.CylinderGeometry(1.8, 1.8, 1.6, 16), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.8; pick.userData.mac = data.mac; group.add(pick);
  scene.add(group);
  const label = makeLabel();
  label.classList.add("hubtag");
  label.querySelector(".name").textContent = "Router";
  label.querySelector(".meta").textContent = data.ip || "";
  label.querySelector(".dot").style.background = "#4da3ff";
  hub = { group, model, pick, label, data };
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
const cam = { yaw: Math.PI / 4, pitch: PITCH, zoom: 1, focus: new THREE.Vector3(0, 0.4, 0),
  tyaw: Math.PI / 4, tpitch: PITCH, tzoom: 1, tfocus: new THREE.Vector3(0, 0.4, 0) };

function fitHalfHeight() {
  // half of the visible height that shows the whole ring, whatever the window shape is
  const aspect = camera.aspect || 1;
  const vertical = RING * 1.12 * Math.sin(PITCH) + 1.7;
  const horizontal = (RING * 1.2) / aspect;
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
  cam.tfocus.copy(rec ? rec.group.position.clone().multiplyScalar(0.45).setY(0.4) : new THREE.Vector3(0, 0.4, 0));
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
  el.style.transform = `translate(-50%, 0) translate(${Math.round((tmp.x * 0.5 + 0.5) * w)}px, ${Math.round((-tmp.y * 0.5 + 0.5) * h)}px)`;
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
    project(hub.group, -0.25, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 420));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.group.scale.set(nodeScale, nodeScale * Math.max(0.001, ease(age)), nodeScale);
    rec.plate.outline.material.color.set(sel || hov ? BLUE : stateColor(rec.data));
    if (rec.data.online && !reduceMotion && rec.link) {
      const u = (t * 0.2 + (rec.group.position.x * 0.37 + rec.group.position.z * 0.21)) % 1;
      rec.pulse.position.lerpVectors(rec.start, rec.end, u < 0 ? u + 1 : u); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    rec.label.style.opacity = String(Math.min(1, age * 1.5));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, -0.25, rec.label);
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
