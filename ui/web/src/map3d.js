// MEDUSA network map: a small 3D house seen from above, with every device in a room.
//
// The house is a cut-away model (low front walls, like a doll's house) in MEDUSA's night blue.
// The router sits in the living room; every other device stands in the room MEDUSA guesses for
// it from its kind (core/network_map.py, ROOM_CHOICES). Thin arcs carry the traffic from the
// router to each device. On the right, a column of cards lists the rooms and the devices.
//
// The page is driven from Python through `window.MedusaMap`:
//   MedusaMap.setScene(payload)   payload: {info, router, nodes: [{mac, name, kind, ip, room, ...}]}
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

const ONLINE = 0x34c77b, OFFLINE = 0x8a94a3, FLAGGED = 0xe5484d, ACCENT = 0x5cc8ff;
const PITCH = 0.86, YAW = 0.5;
const SCALE = 1.15;   // size of the device models inside the rooms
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
renderer.setClearColor(0x071328, 1);
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x071328);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;
const camera = new THREE.OrthographicCamera(-10, 10, 10, -10, 1, 100);   // tight depth range: no z-fighting

let composer = null, bloom = null;
try {
  composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), 0.4, 0.3, 1.05);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
} catch (error) {
  composer = null;   // no bloom: the scene still draws, just without the glow
}

scene.add(new THREE.HemisphereLight(0xd8ecff, 0x0a1a33, 0.8));
const key = new THREE.DirectionalLight(0xffffff, 1.6);
key.position.set(-7, 14, 9);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, near: 1, far: 50 });
key.shadow.radius = 4; key.shadow.bias = -0.0004;
scene.add(key);
const rim = new THREE.DirectionalLight(0x6fd6ff, 0.7);
rim.position.set(9, 6, -8);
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
// Floors: wooden planks for the living spaces, tiles for kitchen, bathroom and hall.
function floorTexture(base, pattern) {
  const t = canvasTexture(256, 256, (g, w, h) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(160,200,255,0.10)"; g.lineWidth = 2;
    if (pattern === "tiles") {
      for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(i * 64, 0); g.lineTo(i * 64, h); g.moveTo(0, i * 64); g.lineTo(w, i * 64); g.stroke(); }
    } else {
      for (let i = 0; i <= 8; i++) {
        g.beginPath(); g.moveTo(0, i * 32); g.lineTo(w, i * 32); g.stroke();
        const off = (i * 97) % 256; g.beginPath(); g.moveTo(off, i * 32); g.lineTo(off, i * 32 + 32); g.stroke();
      }
      g.fillStyle = "rgba(255,255,255,0.025)"; for (let i = 0; i < 8; i += 2) g.fillRect(0, i * 32, w, 32);
    }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

// ------------------------------------------------------------------- the house
// x grows to the right, z towards the viewer. The house spans x -8..8, z -5.5..5.5.
// `slots` are the free spots of a room, best first: [x, z, height of the surface].
const ROOMS = {
  Soggiorno: { x0: -8, x1: 1, z0: 0, z1: 5.5, floor: "#122b52", pattern: "planks",
    slots: [[-3.6, 0.5, 0.3], [-3.6, 2.6, 0.32], [-0.2, 1.1, 0], [-6.6, 4.3, 0], [-0.2, 4.6, 0], [-5.8, 3.0, 0]] },
  Cucina: { x0: 1, x1: 5.5, z0: 0, z1: 5.5, floor: "#183560", pattern: "tiles",
    slots: [[2.2, 0.45, 0.56], [4.4, 0.45, 0.56], [3.3, 3.1, 0.46], [1.8, 4.8, 0], [4.8, 4.8, 0]] },
  Ingresso: { x0: 5.5, x1: 8, z0: 0, z1: 5.5, floor: "#152e57", pattern: "tiles",
    slots: [[6.7, 1.0, 0], [6.7, 2.6, 0], [6.7, 4.0, 0], [7.5, 3.3, 0]] },
  Camera: { x0: -8, x1: -2, z0: -5.5, z1: 0, floor: "#132a50", pattern: "planks",
    slots: [[-5.0, -0.8, 0], [-6.9, -4.95, 0.46], [-3.1, -4.95, 0.46], [-7.2, -1.6, 0], [-2.8, -1.0, 0]] },
  Studio: { x0: -2, x1: 3, z0: -5.5, z1: 0, floor: "#11284c", pattern: "planks",
    slots: [[-0.5, -5.0, 0.56], [1.5, -5.0, 0.56], [2.3, -2.2, 0], [-1.3, -2.6, 0], [0.5, -1.1, 0]] },
  Bagno: { x0: 3, x1: 8, z0: -5.5, z1: 0, floor: "#1b3a66", pattern: "tiles",
    slots: [[5.2, -1.3, 0], [3.9, -1.3, 0], [6.5, -1.3, 0]] },
};
const ROOM_ORDER = ["Soggiorno", "Cucina", "Ingresso", "Camera", "Studio", "Bagno"];
// Same guess as core/network_map.py, for payloads that do not carry a room.
const ROOM_FALLBACK = { PC: "Studio", TV: "Soggiorno", Telefono: "Soggiorno", Tablet: "Soggiorno", Stampante: "Studio", "Assistente vocale": "Cucina", "Dispositivo smart": "Cucina", Sconosciuto: "Ingresso" };
const ROUTER_SPOT = [-6.5, 1.2, 0.36];
const roomOf = (d) => (ROOMS[d.room] ? d.room : ROOM_FALLBACK[d.kind] || "Ingresso");
const roomCentre = (name) => { const r = ROOMS[name]; return new THREE.Vector3((r.x0 + r.x1) / 2, 0, (r.z0 + r.z1) / 2); };

const FURN = {
  wall: new THREE.MeshStandardMaterial({ color: 0x5d79a3, roughness: 0.85 }),
  wallTop: new THREE.MeshStandardMaterial({ color: 0x8fb0d8, roughness: 0.7 }),
  wood: new THREE.MeshStandardMaterial({ color: 0x3a5884, roughness: 0.75 }),
  soft: new THREE.MeshStandardMaterial({ color: 0x2a4c80, roughness: 0.95 }),
  light: new THREE.MeshStandardMaterial({ color: 0x9db5d3, roughness: 0.6 }),
  linen: new THREE.MeshStandardMaterial({ color: 0xc3d3e8, roughness: 0.9 }),
  rug: new THREE.MeshStandardMaterial({ color: 0x24508c, roughness: 1 }),
  leaf: new THREE.MeshStandardMaterial({ color: 0x1f5d78, roughness: 0.9, flatShading: true }),
  trunk: new THREE.MeshStandardMaterial({ color: 0x2b3f5c, roughness: 0.9 }),
};
const box = (w, h, d, m, r = 0.04) => { const x = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2 - 0.001, h / 2 - 0.001, d / 2 - 0.001)), m); x.castShadow = true; x.receiveShadow = true; return x; };
const put = (o, x, y, z) => { o.position.set(x, y, z); return o; };

const house = new THREE.Group(); scene.add(house);
const floors = new Map();   // room name -> floor mesh (also the click target of the room)
const WALL_T = 0.14;
// [x1, z1, x2, z2, height]: back walls are tall, inner walls medium, front walls low (cut-away).
const WALLS = [
  [-8, -5.5, 8, -5.5, 1.25], [-8, -5.5, -8, 5.5, 1.25],
  [8, -5.5, 8, 5.5, 0.22], [-8, 5.5, 5.8, 5.5, 0.22], [7.3, 5.5, 8, 5.5, 0.22],
  [-8, 0, -7.4, 0, 0.8], [-6.5, 0, -1.3, 0, 0.8], [-0.3, 0, 6.3, 0, 0.8], [7.3, 0, 8, 0, 0.8],
  [-2, -5.5, -2, -2.3, 0.8], [-2, -1.2, -2, 0, 0.8], [3, -5.5, 3, 0, 0.8],
  [1, 0, 1, 1.1, 0.8], [1, 4.1, 1, 5.5, 0.8], [5.5, 0, 5.5, 2.0, 0.8], [5.5, 3.3, 5.5, 5.5, 0.8],
];
function buildHouse() {
  // ground, garden and a path to the door
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(90, 90).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x0b1e3c, roughness: 1 }));
  ground.position.y = -0.32; ground.receiveShadow = true; house.add(ground);
  const glowPad = new THREE.Mesh(new THREE.PlaneGeometry(34, 26).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: radial, color: 0x2f7fd8, transparent: true, opacity: 0.28, depthWrite: false, blending: THREE.AdditiveBlending }));
  glowPad.position.y = -0.31; house.add(glowPad);
  const path = box(1.4, 0.05, 3.2, new THREE.MeshStandardMaterial({ color: 0x23406a, roughness: 1 }), 0.02);
  house.add(put(path, 6.55, -0.3, 7.3));
  [[-10.5, -3.5, 1.1], [-10.2, 3.8, 0.9], [10.4, -4.2, 1.0], [-6.5, 8.2, 0.8], [11, 2.2, 0.75], [2.5, -8.2, 0.95], [-2.5, 8.3, 0.7]].forEach(([x, z, s]) => {
    const t = new THREE.Group();
    t.add(put(box(0.16, 0.7, 0.16, FURN.trunk, 0.03), 0, 0.35, 0));
    const crown = new THREE.Mesh(new THREE.IcosahedronGeometry(0.75, 0), FURN.leaf); crown.castShadow = true;
    t.add(put(crown, 0, 1.2, 0));
    t.scale.setScalar(s); t.position.set(x, -0.32, z); house.add(t);
  });
  // base slab with a cyan edge
  const slab = box(16.6, 0.32, 11.6, new THREE.MeshStandardMaterial({ color: 0x0e2550, roughness: 0.7 }), 0.08);
  house.add(put(slab, 0, -0.16, 0));
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(16.6, 0.001, 11.6)), new THREE.LineBasicMaterial({ color: glow(ACCENT, 0.9), transparent: true, opacity: 0.6 }));
  edge.position.y = -0.31; house.add(edge);
  // floors
  for (const name of ROOM_ORDER) {
    const r = ROOMS[name], w = r.x1 - r.x0, d = r.z1 - r.z0;
    const tex = floorTexture(r.floor, r.pattern); tex.repeat.set(w / 2.2, d / 2.2);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(w, d).rotateX(-Math.PI / 2),
      new THREE.MeshStandardMaterial({ map: tex, roughness: 0.8, emissive: new THREE.Color(ACCENT), emissiveIntensity: 0 }));
    floor.position.set((r.x0 + r.x1) / 2, 0.002, (r.z0 + r.z1) / 2); floor.receiveShadow = true;
    floor.userData.room = name; house.add(floor); floors.set(name, floor);
  }
  // walls, with a light top so the plan reads clearly from above
  for (const [x1, z1, x2, z2, h] of WALLS) {
    const len = Math.hypot(x2 - x1, z2 - z1) + WALL_T, along = x1 === x2;
    const wall = new THREE.Mesh(new THREE.BoxGeometry(along ? WALL_T : len, h, along ? len : WALL_T), FURN.wall);
    wall.castShadow = wall.receiveShadow = true;
    wall.position.set((x1 + x2) / 2, h / 2, (z1 + z2) / 2); house.add(wall);
    const top = new THREE.Mesh(new THREE.BoxGeometry(along ? WALL_T + 0.01 : len + 0.01, 0.02, along ? len + 0.01 : WALL_T + 0.01), FURN.wallTop);
    top.position.set(wall.position.x, h + 0.01, wall.position.z); house.add(top);
  }
  buildFurniture();
}
function buildFurniture() {
  const f = new THREE.Group(); house.add(f);
  // living room: rug, sofa, coffee table, TV cabinet, console for the router
  const rug = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 2.6).rotateX(-Math.PI / 2), FURN.rug); rug.receiveShadow = true; f.add(put(rug, -3.6, 0.01, 2.7));
  f.add(put(box(3.4, 0.36, 0.95, FURN.soft, 0.1), -3.6, 0.18, 4.55));
  f.add(put(box(3.4, 0.55, 0.28, FURN.soft, 0.1), -3.6, 0.42, 4.98));
  for (const x of [-5.2, -2.0]) f.add(put(box(0.28, 0.48, 0.95, FURN.soft, 0.1), x, 0.3, 4.6));
  f.add(put(box(1.3, 0.32, 0.7, FURN.wood), -3.6, 0.16, 2.6));
  f.add(put(box(2.4, 0.3, 0.5, FURN.wood), -3.6, 0.15, 0.4));
  f.add(put(box(2.1, 0.36, 1.25, FURN.wood), ROUTER_SPOT[0], 0.18, ROUTER_SPOT[1]));
  // kitchen: counter along the wall, table with chairs
  f.add(put(box(4.2, 0.56, 0.75, FURN.light, 0.03), 3.25, 0.28, 0.45));
  f.add(put(box(1.0, 0.02, 0.5, new THREE.MeshStandardMaterial({ color: 0x0c1a30, roughness: 0.3, metalness: 0.6 })), 3.3, 0.57, 0.45));
  f.add(put(box(1.8, 0.46, 1.1, FURN.wood), 3.3, 0.23, 3.1));
  for (const [x, z] of [[2.1, 3.1], [4.5, 3.1]]) f.add(put(box(0.45, 0.3, 0.45, FURN.soft, 0.06), x, 0.15, z));
  // hall: doormat and a shoe cabinet
  f.add(put(box(1.2, 0.02, 0.7, FURN.rug, 0.01), 6.55, 0.01, 4.9));
  f.add(put(box(0.5, 0.55, 1.3, FURN.wood), 7.6, 0.28, 1.4));
  // bedroom: bed, pillows, nightstands, wardrobe
  f.add(put(box(2.7, 0.42, 3.2, FURN.wood, 0.06), -5.0, 0.21, -3.75));
  f.add(put(box(2.6, 0.14, 3.0, FURN.linen, 0.06), -5.0, 0.48, -3.7));
  f.add(put(box(2.4, 0.18, 1.6, FURN.soft, 0.06), -5.0, 0.56, -2.95));
  f.add(put(box(2.9, 0.95, 0.16, FURN.wood), -5.0, 0.48, -5.34));
  for (const x of [-5.6, -4.4]) f.add(put(box(0.95, 0.16, 0.5, FURN.linen, 0.07), x, 0.62, -4.8));
  for (const x of [-6.9, -3.1]) f.add(put(box(0.6, 0.46, 0.55, FURN.wood), x, 0.23, -4.95));
  f.add(put(box(0.6, 1.1, 2.0, FURN.light, 0.03), -7.6, 0.55, -2.0));
  // study: desk, chair, shelf
  f.add(put(box(3.6, 0.56, 0.95, FURN.wood), 0.5, 0.28, -4.95));
  f.add(put(box(0.6, 0.42, 0.6, FURN.soft, 0.08), 0.5, 0.21, -3.85));
  f.add(put(box(0.5, 1.0, 1.6, FURN.light, 0.03), 2.6, 0.5, -4.4));
  // bathroom: bathtub, sink, shower tray
  f.add(put(box(1.1, 0.55, 2.4, FURN.linen, 0.12), 7.3, 0.28, -4.1));
  f.add(put(box(0.9, 0.12, 2.1, new THREE.MeshStandardMaterial({ color: 0x5f8cc0, roughness: 0.2, metalness: 0.2 }), 0.06), 7.3, 0.5, -4.1));
  f.add(put(box(1.0, 0.75, 0.55, FURN.linen, 0.06), 4.1, 0.38, -5.1));
  f.add(put(box(0.5, 0.45, 0.6, FURN.linen, 0.12), 5.4, 0.23, -5.1));
}
buildHouse();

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
  bg.addColorStop(0, "#163a6e"); bg.addColorStop(1, "#08142b");
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  g.fillStyle = "rgba(111,214,255,0.6)"; g.fillRect(22, 22, 90, 10);
  g.fillStyle = "rgba(255,255,255,0.18)"; [52, 70, 88].forEach((y, i) => g.fillRect(22, y, 150 - i * 30, 6));
  g.fillStyle = "rgba(92,200,255,0.5)"; [0, 1, 2, 3, 4, 5].forEach((i) => { const bh = 20 + ((i * 37) % 50); g.fillRect(190 + i * 18, 160 - bh, 11, bh); });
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

// -------------------------------------------------------------------- state
const nodeGroup = new THREE.Group(); scene.add(nodeGroup);
const linkGroup = new THREE.Group(); scene.add(linkGroup);
let hub = null;
const nodes = new Map();
let info = {};
let selectedMac = "";
let selectedRoom = "";
let hoverMac = "";
let hoverRoom = "";
let message = "";
let filter = "rooms";   // rooms | all | flag | room
const startedAt = performance.now();

const labels = document.getElementById("labels");
const el = (id) => document.getElementById(id);
const stateColor = (d) => (d.flagged ? FLAGGED : d.online ? ONLINE : OFFLINE);

// Free spots of a room, then a simple grid when a room is crowded.
function spotsFor(name, count) {
  const r = ROOMS[name], spots = r.slots.slice(0, count);
  for (let i = spots.length; i < count; i++) {
    const j = i - r.slots.length, cols = 3;
    spots.push([r.x0 + 0.9 + (j % cols) * ((r.x1 - r.x0 - 1.8) / (cols - 1)), r.z1 - 0.9 - Math.floor(j / cols) * 1.4, 0]);
  }
  return spots;
}
function arrange(list) {
  const places = new Map(), byRoom = new Map(ROOM_ORDER.map((n) => [n, []]));
  // screens and computers take the best spot of a room (in front of the sofa, at the desk...)
  const rank = { TV: 0, PC: 1, Stampante: 2 };
  const sorted = [...list].sort((a, b) => (rank[a.kind] ?? 5) - (rank[b.kind] ?? 5) || String(a.name).localeCompare(String(b.name)));
  sorted.forEach((d) => byRoom.get(roomOf(d)).push(d));
  for (const [name, members] of byRoom) spotsFor(name, members.length).forEach(([x, z, y], i) => places.set(members[i].mac, { x, y, z, room: name }));
  return { places, byRoom };
}
let layout = { places: new Map(), byRoom: new Map() };

function makeLabel(cls = "") {
  const t = document.createElement("div");
  t.className = "tag " + cls;
  t.innerHTML = "<i></i><b></b><em></em>";
  labels.appendChild(t);
  return t;
}
const short = (text) => (text.length > 18 ? text.slice(0, 17) + "…" : text);
const roomTags = new Map(ROOM_ORDER.map((name) => {
  const t = document.createElement("div");
  t.className = "roomtag"; t.innerHTML = "<b></b><span></span>";
  t.querySelector("b").textContent = name;
  labels.appendChild(t);
  return [name, t];
}));

function buildNode(data) {
  const device = makeDevice(data.kind, SCALE);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(1.5, 1.2, 1.3), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.5; pick.userData.mac = data.mac; device.group.add(pick);
  nodeGroup.add(device.group);
  return { data, device, group: device.group, pick, label: makeLabel(), born: performance.now(), link: null, pulse: null, lift: 0, base: 0 };
}
function disposeNode(rec) { nodeGroup.remove(rec.group); rec.label.remove(); dropLink(rec); }
function dropLink(rec) { if (rec.link) { linkGroup.remove(rec.link); linkGroup.remove(rec.pulse); rec.link = rec.pulse = null; } }

// A thin arc from the router over the walls down to the device: the Wi-Fi or cable link.
function buildLink(rec) {
  const a = new THREE.Vector3(ROUTER_SPOT[0], ROUTER_SPOT[2] + 0.55, ROUTER_SPOT[1]);
  const b = rec.group.position.clone().setY(rec.base + 0.75);
  const mid = a.clone().lerp(b, 0.5); mid.y = Math.max(a.y, b.y) + 1.2 + a.distanceTo(b) * 0.12;
  const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
  const color = stateColor(rec.data);
  const link = new THREE.Line(new THREE.BufferGeometry().setFromPoints(curve.getPoints(48)),
    new THREE.LineBasicMaterial({ color: rec.data.online ? glow(color === ONLINE ? ACCENT : color, 0.9) : color, transparent: true, opacity: rec.data.online ? 0.55 : 0.25 }));
  const pulse = new THREE.Mesh(new THREE.SphereGeometry(0.055, 12, 12), new THREE.MeshBasicMaterial({ color: glow(ACCENT, 1.8) }));
  pulse.visible = false;
  linkGroup.add(link); linkGroup.add(pulse);
  Object.assign(rec, { link, pulse, curve });
}

function applyState(rec) {
  const d = rec.data, t = rec.label;
  t.querySelector("b").textContent = short(d.name);
  t.querySelector("em").textContent = d.ip || "";
  t.classList.toggle("flagged", !!d.flagged);
  t.classList.toggle("offline", !d.online);
  rec.device.highlight.material.color.set(d.flagged ? FLAGGED : ACCENT);
}

function buildHub(data) {
  const device = makeDevice("Router", 1.0);
  device.highlight.material.opacity = 0.2;
  device.group.position.set(ROUTER_SPOT[0], ROUTER_SPOT[2], ROUTER_SPOT[1]);
  const pick = new THREE.Mesh(new THREE.BoxGeometry(1.9, 1.0, 1.3), new THREE.MeshBasicMaterial({ visible: false }));
  pick.position.y = 0.4; pick.userData.mac = data.mac; device.group.add(pick);
  scene.add(device.group);
  const label = makeLabel("hubtag");
  label.querySelector("b").textContent = "Router";
  label.querySelector("em").textContent = data.ip || "";
  hub = { device, group: device.group, pick, label, data };
}

function setScene(payload) {
  info = payload.info || {};
  const incoming = payload.nodes || [];
  layout = arrange(incoming);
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
    rec.base = spot.y;
    rec.group.position.set(spot.x, spot.y, spot.z);
    dropLink(rec);
    if (payload.router) buildLink(rec);
    applyState(rec);
  });
  for (const [mac, rec] of nodes) if (!seen.has(mac)) { disposeNode(rec); nodes.delete(mac); }
  if (hub) { scene.remove(hub.group); hub.label.remove(); hub = null; }
  if (payload.router) buildHub(payload.router);
  if (selectedMac && !nodes.has(selectedMac) && !(payload.router && payload.router.mac === selectedMac)) selectedMac = "";
  renderTop();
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
const devicesIn = (name) => (layout.byRoom.get(name) || []);
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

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
  const room = isRouter ? "Soggiorno" : roomOf(d);
  const rows = [["Stanza", `${room} (stima)`], ["Indirizzo", d.ip || "—"], ["MAC", d.mac], ["Produttore", d.randomized ? "MAC casuale (privacy del telefono)" : d.vendor || "sconosciuto"],
    ["Tipo", d.estimated ? `${d.kind} (stima)` : kind], ["Primo avvistamento", d.first_seen ? ago(d.first_seen) : "—"], ["Ultimo avvistamento", d.last_seen ? ago(d.last_seen) : "—"]];
  const dl = c.querySelector(".more");
  rows.forEach(([k, v]) => { const dt = document.createElement("dt"), dd = document.createElement("dd"); dt.textContent = k; dd.textContent = v; dl.append(dt, dd); });
  const note = document.createElement("div"); note.className = "note";
  note.textContent = "MEDUSA non sa dove si trova davvero un dispositivo: la stanza è una stima fatta dal tipo." + (d.estimated ? " Anche il tipo è una stima da nome e produttore." : "");
  dl.append(note);
  c.addEventListener("click", () => choose(d.mac === selectedMac ? "" : d.mac));
  return c;
}
function roomCard(name) {
  const list = devicesIn(name), withHub = name === "Soggiorno" && hub;
  const flagged = list.filter((d) => d.flagged).length, off = list.filter((d) => !d.online).length;
  const total = list.length + (withHub ? 1 : 0);
  const c = document.createElement("div");
  c.className = "card room" + (name === selectedRoom ? " selected" : "");
  const color = flagged ? FLAGGED : total === 0 ? OFFLINE : off === total ? OFFLINE : ONLINE;
  c.style.setProperty("--bar", hex(color));
  const state = flagged ? "AVVISO" : total === 0 ? "VUOTA" : off ? `${total - off}/${total}` : "OK";
  c.innerHTML = `<div class="row"><span class="name"></span><span class="state">${state}</span><span class="count">${total}</span></div><div class="why"></div>`;
  c.querySelector(".name").textContent = name;
  const names = [...(withHub ? ["Router"] : []), ...list.map((d) => d.name)];
  c.querySelector(".why").textContent = total === 0 ? "Nessun dispositivo stimato qui."
    : flagged ? `Da controllare: ${list.filter((d) => d.flagged).map((d) => d.name).join(", ")}.` : names.join(" · ");
  c.addEventListener("click", () => chooseRoom(name));
  return c;
}
function renderPanel() {
  const cards = el("cards");
  cards.replaceChildren();
  let count = 0;
  if (filter === "rooms") {
    ROOM_ORDER.forEach((name) => { cards.append(roomCard(name)); count++; });
  } else {
    if (filter === "room") {
      const head = document.createElement("button");
      head.id = "back"; head.textContent = `‹  Tutte le stanze  ·  ${selectedRoom}`;
      head.addEventListener("click", () => { setFilter("rooms"); chooseRoom(""); });
      cards.append(head);
    }
    const showHub = hub && (filter === "all" || (filter === "room" && selectedRoom === "Soggiorno"));
    if (showHub) { cards.append(cardFor(hub.data, true)); count++; }
    const list = [...nodes.values()].map((r) => r.data)
      .filter((d) => filter === "all" || (filter === "flag" && (d.flagged || !d.online)) || (filter === "room" && roomOf(d) === selectedRoom));
    list.sort((a, b) => (b.flagged ? 1 : 0) - (a.flagged ? 1 : 0) || (b.online ? 1 : 0) - (a.online ? 1 : 0) || String(a.name).localeCompare(String(b.name)));
    list.forEach((d) => { cards.append(cardFor(d, false)); count++; });
  }
  if (!count) {
    const none = document.createElement("div"); none.id = "none";
    none.textContent = filter === "flag" ? "Niente da controllare: tutti i dispositivi sono noti e in linea." : "Nessun dispositivo qui.";
    cards.append(none);
  }
  el("empty").textContent = message;
  el("empty").style.display = !hub && nodes.size === 0 && message ? "flex" : "none";
}
function renderTop() {
  el("sub").textContent = [info.subnet ? `Rete ${info.subnet}` : "La tua rete", info.router_ip ? `Router ${info.router_ip}` : ""].filter(Boolean).join("  ·  ");
  const total = info.total || 0, online = info.online || 0, flagged = info.flagged || 0;
  el("pills").innerHTML = "";
  [[plural(total, "DISPOSITIVO", "DISPOSITIVI"), ""], [`${online} IN LINEA`, "ok"], [flagged ? `${flagged} DA CONTROLLARE` : "NESSUN AVVISO", flagged ? "warn" : "ok"]].forEach(([text, cls]) => {
    if (!total && cls) return;
    const p = document.createElement("span"); p.className = "pill " + cls; p.textContent = text; el("pills").append(p);
  });
}
function setFilter(f) {
  filter = f;
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("on", x.dataset.f === f));
  renderPanel();
}
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => { setFilter(b.dataset.f); if (b.dataset.f !== "room") chooseRoom("", false); }));

// ------------------------------------------------------------------- camera
const HOUSE_W = 19, HOUSE_D = 14;
const cam = { yaw: YAW, pitch: PITCH, zoom: 1, focus: new THREE.Vector3(), tyaw: YAW, tpitch: PITCH, tzoom: 1, tfocus: new THREE.Vector3() };
const centre = () => new THREE.Vector3(0.4, 0.3, 0.2);
function fitHalfHeight() {
  const aspect = camera.aspect || 1;
  const c = Math.abs(Math.cos(YAW)), s = Math.abs(Math.sin(YAW));
  const screenW = HOUSE_W * c + HOUSE_D * s;
  const screenH = (HOUSE_W * s + HOUSE_D * c) * Math.sin(PITCH) + 2.2;
  return Math.max(screenH / 2, screenW / 2 / aspect) * 0.94;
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
  if (!selectedMac && !selectedRoom) cam.tfocus.copy(centre());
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
  if (hit) return { mac: hit.object.userData.mac, room: "" };
  const floor = ray.intersectObjects([...floors.values()], false)[0];
  return { mac: "", room: floor ? floor.object.userData.room : "" };
}
const dom = renderer.domElement;
dom.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, moved: false }; dom.setPointerCapture(e.pointerId); });
dom.addEventListener("pointermove", (e) => {
  if (drag) {
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    if (drag.moved) { cam.tyaw -= dx * 0.006; cam.tpitch = THREE.MathUtils.clamp(cam.tpitch + dy * 0.004, 0.45, 1.3); drag.x = e.clientX; drag.y = e.clientY; }
    return;
  }
  const hit = pick(e);
  hoverMac = hit.mac; hoverRoom = hit.room;
  dom.style.cursor = hit.mac || hit.room ? "pointer" : "grab";
});
dom.addEventListener("pointerup", (e) => {
  const was = drag && drag.moved; drag = null;
  if (was) return;
  const hit = pick(e);
  if (hit.mac) choose(hit.mac);
  else if (hit.room && hit.room !== selectedRoom) chooseRoom(hit.room);
  else { choose(""); chooseRoom(""); if (filter === "room") setFilter("rooms"); }
});
dom.addEventListener("pointerleave", () => { hoverMac = ""; hoverRoom = ""; });
dom.addEventListener("wheel", (e) => { e.preventDefault(); cam.tzoom = THREE.MathUtils.clamp(cam.tzoom * (1 - e.deltaY * 0.001), 0.7, 3); }, { passive: false });
window.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") cam.tyaw += 0.12;
  if (e.key === "ArrowRight") cam.tyaw -= 0.12;
  if (e.key === "Escape") { choose(""); chooseRoom(""); if (filter === "room") setFilter("rooms"); }
});
function choose(mac) {
  selectedMac = mac;
  emit("select", mac);
  const rec = nodes.get(mac) || (hub && hub.data.mac === mac ? hub : null);
  if (rec) {
    cam.tfocus.copy(rec.group.position.clone().setY(0.6)); cam.tzoom = 1.6;
    if (filter === "rooms") setFilter("all");
  } else if (!selectedRoom) { cam.tfocus.copy(centre()); cam.tzoom = 1; }
  document.querySelectorAll(".card").forEach((c) => c.classList.toggle("selected", !!mac && c.dataset.mac === mac));
  const chosen = document.querySelector(".card.selected");
  if (chosen) chosen.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
}
function chooseRoom(name, list = true) {
  selectedRoom = name;
  if (name) {
    selectedMac = ""; emit("select", "");
    cam.tfocus.copy(roomCentre(name).setY(0.4));
    const r = ROOMS[name]; cam.tzoom = Math.min(2.2, 15 / Math.max(r.x1 - r.x0, (r.z1 - r.z0) * 1.3));
    if (list) setFilter("room");
  } else if (!selectedMac) { cam.tfocus.copy(centre()); cam.tzoom = 1; }
}

// -------------------------------------------------------------------- loop
const ease = (t) => 1 - Math.pow(1 - t, 3);
const tmp = new THREE.Vector3();
const HEIGHT = { PC: 1.0, TV: 1.1, Telefono: 0.85, Tablet: 0.75, Stampante: 0.55, "Assistente vocale": 0.62, "Dispositivo smart": 0.78, Sconosciuto: 0.6, Router: 1.05 };
function toScreen(position, top) {
  tmp.copy(position); tmp.y += top; tmp.project(camera);
  const w = stage.clientWidth, h = stage.clientHeight;
  return { x: (tmp.x * 0.5 + 0.5) * w, y: (-tmp.y * 0.5 + 0.5) * h, z: tmp.z };
}
const labelScale = () => Math.max(0.7, Math.min(1, ((stage.clientWidth / (camera.right - camera.left)) * camera.zoom * 2.6) / 150));
function project(obj, top, node) {
  // the label floats just above the device: `top` is the height of its model in scene units
  obj.getWorldPosition(tmp);
  const p = toScreen(tmp.clone(), top);
  node.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(p.y - 6)}px) translate(-50%, -100%) scale(${labelScale().toFixed(3)})`;
  node.style.zIndex = String(Math.round((1 - p.z) * 1000));
}
// Room names sit on a free corner of their room: the first corner whose tag does not cover a
// device label (or another room name) is used, and kept while it stays free.
const boxOf = (node) => { const r = node.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom }; };
const hits = (a, b) => a.l < b.r + 4 && a.r > b.l - 4 && a.t < b.b + 4 && a.b > b.t - 4;
function placeRoomTags() {
  const origin = stage.getBoundingClientRect();
  const taken = [...(hub ? [hub.label] : []), ...[...nodes.values()].map((r) => r.label)].map(boxOf);
  for (const [name, t] of roomTags) {
    const r = ROOMS[name], i = 0.3;
    const front = [[r.x0 + i, r.z1 - i], [r.x1 - i, r.z1 - i]], back = [[r.x0 + i, r.z0 + 1.1], [r.x1 - i, r.z0 + 1.1]];
    // rooms at the back are seen over a wall: their front corners hide behind it
    const corners = [...(r.z0 < 0 ? [...back, ...front] : [...front, ...back]), [(r.x0 + r.x1) / 2, (r.z0 + r.z1) / 2]];
    const w = t.offsetWidth, h = t.offsetHeight;
    const boxAt = (c) => {
      const p = toScreen(new THREE.Vector3(c[0], 0, c[1]), 0.02);
      const x = p.x - (c[0] > (r.x0 + r.x1) / 2 + 0.1 ? w : c[0] < (r.x0 + r.x1) / 2 - 0.1 ? 0 : w / 2);
      return { x, y: p.y - h, box: { l: origin.left + x, r: origin.left + x + w, t: origin.top + p.y - h, b: origin.top + p.y } };
    };
    const order = [t._corner || 0, ...corners.keys()];
    let best = null;
    for (const k of order) { const c = boxAt(corners[k]); if (!taken.some((b) => hits(b, c.box))) { best = c; t._corner = k; break; } }
    if (!best) best = boxAt(corners[t._corner || 0]);
    taken.push(best.box);
    t.style.transform = `translate(${Math.round(best.x)}px, ${Math.round(best.y)}px)`;
    const total = devicesIn(name).length + (name === "Soggiorno" && hub ? 1 : 0);
    t.querySelector("span").textContent = String(total);
    t.classList.toggle("flagged", devicesIn(name).some((d) => d.flagged));
    t.classList.toggle("on", name === selectedRoom || name === hoverRoom);
  }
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

  for (const [name, floor] of floors) {
    const target = name === selectedRoom ? 0.16 : name === hoverRoom ? 0.08 : 0;
    floor.material.emissiveIntensity += (target - floor.material.emissiveIntensity) * 0.15;
  }
  if (hub) {
    hub.device.model.traverse((o) => { if (o.userData.blink !== undefined) o.material.color.copy(glow(o.userData.blink === 3 ? ACCENT : ONLINE, 1.2 + Math.max(0, Math.sin(t * 3 + o.userData.blink)) * 1.4)); });
    project(hub.group, HEIGHT.Router, hub.label);
    hub.label.classList.toggle("selected", selectedMac === hub.data.mac);
  }
  for (const rec of nodes.values()) {
    const age = Math.max(0, Math.min(1, (now - rec.born) / 500));
    const sel = rec.data.mac === selectedMac, hov = rec.data.mac === hoverMac;
    rec.lift += ((sel ? 0.3 : hov ? 0.15 : 0) - rec.lift) * 0.15;
    rec.group.position.y = rec.base + rec.lift;
    rec.group.scale.setScalar(Math.max(0.001, ease(age)));
    const base = rec.data.flagged ? 0.2 + (reduceMotion ? 0 : 0.12 * Math.sin(t * 3)) : 0;
    rec.device.highlight.material.opacity += ((sel ? 0.55 : hov ? 0.3 : base) - rec.device.highlight.material.opacity) * 0.2;
    if (rec.data.online && !reduceMotion && rec.link) {
      const phase = t * 0.35 + rec.group.position.x * 0.07 + rec.group.position.z * 0.05;
      rec.pulse.position.copy(rec.curve.getPoint(phase - Math.floor(phase))); rec.pulse.visible = age >= 1;
    } else if (rec.pulse) rec.pulse.visible = false;
    if (rec.link) rec.link.material.opacity = (rec.data.online ? 0.5 : 0.22) + (sel || hov ? 0.4 : 0);
    rec.label.style.opacity = String(Math.min(1, age * 1.5) * (rec.data.online ? 1 : 0.75));
    rec.label.classList.toggle("selected", sel);
    rec.label.classList.toggle("hover", hov);
    project(rec.group, (HEIGHT[rec.data.kind] || 0.8) * SCALE, rec.label);
  }
  placeRoomTags();
  if (composer) composer.render(); else renderer.render(scene, camera);
}

window.MedusaMap = {
  setScene,
  setMessage(text) { message = text || ""; renderPanel(); },
  select(mac) { choose(mac || ""); },
  ready: true,
};
renderTop();
renderPanel();
resize();
requestAnimationFrame(animate);
emit("ready");
