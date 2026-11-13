import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js';
import {
  clampToRoom,
  normalizeDegrees,
  parseLayout,
  roomBounds,
  roomToThree,
  serializeLayout,
} from './layout.js';

const PALETTE = [0x4e79a7, 0xf28e2b, 0xe15759, 0x76b7b2, 0x59a14f, 0xedc948, 0xb07aa1, 0xff9da7];
const categoryColor = (name) => {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.codePointAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
};

// --- Khung cảnh ------------------------------------------------------------------------

const viewport = document.getElementById('viewport');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(window.innerWidth, window.innerHeight);
viewport.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf3f2ee);
scene.add(new THREE.HemisphereLight(0xffffff, 0x8d8a80, 2.0));
const sun = new THREE.DirectionalLight(0xffffff, 1.5);
sun.position.set(4, 8, 3);
scene.add(sun);

const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.05, 200);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;

const transform = new TransformControls(camera, renderer.domElement);
transform.setTranslationSnap(0.05);
transform.setRotationSnap(THREE.MathUtils.degToRad(15));
transform.addEventListener('dragging-changed', (e) => {
  orbit.enabled = !e.value;
});
scene.add(transform.getHelper());

const roomGroup = new THREE.Group();
const objectGroup = new THREE.Group();
scene.add(roomGroup, objectGroup);

// --- Trạng thái ------------------------------------------------------------------------

let layout = null;
let selected = null;
const meshById = new Map();

function disposeGroup(group) {
  group.traverse((o) => {
    o.geometry?.dispose();
    o.material?.dispose?.();
  });
  group.clear();
}

function buildRoom(room) {
  disposeGroup(roomGroup);
  const shape = new THREE.Shape(room.floor_polygon.map(([x, y]) => new THREE.Vector2(x, y)));
  const floorGeom = new THREE.ShapeGeometry(shape);
  floorGeom.rotateX(-Math.PI / 2); // (x, y, 0) -> (x, 0, -y)
  const floor = new THREE.Mesh(
    floorGeom,
    new THREE.MeshStandardMaterial({ color: 0xcdc8be, side: THREE.DoubleSide }),
  );
  roomGroup.add(floor);

  const wallMat = new THREE.MeshStandardMaterial({
    color: 0xebebe6,
    transparent: true,
    opacity: 0.45,
    depthWrite: false,
  });
  const walls = new Map();
  for (const w of room.walls) {
    walls.set(w.id, w);
    const [dx, dy] = [w.end[0] - w.start[0], w.end[1] - w.start[1]];
    const len = Math.hypot(dx, dy);
    const out = [dy / len, -dx / len]; // phía ngoài của đa giác ngược chiều kim đồng hồ
    const mid = [
      (w.start[0] + w.end[0]) / 2 + (out[0] * w.thickness) / 2,
      (w.start[1] + w.end[1]) / 2 + (out[1] * w.thickness) / 2,
    ];
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(len + 2 * w.thickness, room.height, w.thickness),
      wallMat,
    );
    mesh.position.set(...roomToThree([mid[0], mid[1], room.height / 2]));
    mesh.rotation.y = Math.atan2(dy, dx);
    roomGroup.add(mesh);
  }

  for (const o of room.openings) {
    const w = walls.get(o.wall);
    if (!w) continue;
    const [dx, dy] = [w.end[0] - w.start[0], w.end[1] - w.start[1]];
    const len = Math.hypot(dx, dy);
    const t = o.offset + o.width / 2;
    const xy = [w.start[0] + (dx / len) * t - (dy / len) * 0.01, w.start[1] + (dy / len) * t + (dx / len) * 0.01];
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(o.width, o.height, 0.02),
      new THREE.MeshStandardMaterial({ color: o.type === 'door' ? 0x966e46 : 0x8cbee6 }),
    );
    mesh.position.set(...roomToThree([xy[0], xy[1], o.sill + o.height / 2]));
    mesh.rotation.y = Math.atan2(dy, dx);
    roomGroup.add(mesh);
  }
}

function buildObject(item) {
  const [sx, sy, sz] = item.size;
  const geom = new THREE.BoxGeometry(sx, sz, sy);
  const mesh = new THREE.Mesh(
    geom,
    new THREE.MeshStandardMaterial({ color: categoryColor(item.category), roughness: 0.8 }),
  );
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geom), new THREE.LineBasicMaterial({ color: 0x333333 })));
  mesh.position.set(...roomToThree(item.center));
  mesh.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
  mesh.userData.id = item.id;
  meshById.set(item.id, mesh);
  objectGroup.add(mesh);
}

function frameCamera(room) {
  const b = roomBounds(room);
  const cx = (b.minX + b.maxX) / 2;
  const cy = (b.minY + b.maxY) / 2;
  const span = Math.max(b.maxX - b.minX, b.maxY - b.minY);
  orbit.target.set(...roomToThree([cx, cy, room.height / 3]));
  camera.position.set(...roomToThree([cx - span * 0.6, cy - span * 0.9, room.height + span * 0.6]));
  orbit.update();
}

function load(data) {
  select(null);
  disposeGroup(objectGroup);
  meshById.clear();
  layout = data;
  buildRoom(layout.room);
  layout.objects.forEach(buildObject);
  frameCamera(layout.room);
  renderInfo();
}

// --- Chọn và sửa -----------------------------------------------------------------------

const itemById = (id) => layout?.objects.find((o) => o.id === id);

function select(mesh) {
  selected = mesh;
  if (mesh) transform.attach(mesh);
  else transform.detach();
  renderInfo();
}

function setMode(mode) {
  transform.setMode(mode);
  const translate = mode === 'translate';
  transform.showX = translate;
  transform.showZ = translate;
  transform.showY = !translate; // di chuyển trên mặt sàn; xoay quanh trục đứng
  document.getElementById('mode-translate').setAttribute('aria-pressed', String(translate));
  document.getElementById('mode-rotate').setAttribute('aria-pressed', String(!translate));
}

transform.addEventListener('objectChange', () => {
  if (!selected) return;
  const item = itemById(selected.userData.id);
  item.center[0] = selected.position.x;
  item.center[1] = -selected.position.z;
  item.yaw_deg = Math.round(normalizeDegrees(THREE.MathUtils.radToDeg(selected.rotation.y)) * 100) / 100;
  clampToRoom(item, layout.room);
  selected.position.set(...roomToThree(item.center));
  renderInfo();
});

function deleteSelected() {
  if (!selected) return;
  const id = selected.userData.id;
  layout.objects = layout.objects.filter((o) => o.id !== id);
  const mesh = selected;
  select(null);
  objectGroup.remove(mesh);
  mesh.geometry.dispose();
  meshById.delete(id);
  renderInfo();
}

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downAt = null;
renderer.domElement.addEventListener('pointerdown', (e) => {
  downAt = [e.clientX, e.clientY];
});
renderer.domElement.addEventListener('pointerup', (e) => {
  // Bỏ qua khi người dùng kéo để xoay góc nhìn hoặc đang kéo tay cầm.
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4 || transform.dragging) return;
  pointer.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster.intersectObjects(objectGroup.children, false)[0];
  if (hit) select(hit.object);
  else if (!transform.axis) select(null);
});

// --- Bảng thông tin --------------------------------------------------------------------

const fmt = (v) => v.toFixed(2);

function renderInfo() {
  const info = document.getElementById('info');
  if (!layout) {
    info.innerHTML = '';
    return;
  }
  const b = roomBounds(layout.room);
  const rows = [
    ['Phòng (m)', `${fmt(b.maxX - b.minX)} × ${fmt(b.maxY - b.minY)} × ${fmt(layout.room.height)}`],
    ['Đồ vật', String(layout.objects.length)],
  ];
  const item = selected && itemById(selected.userData.id);
  if (item) {
    rows.push(
      ['Đang chọn', `${item.id} · ${item.category}`],
      ['Kích thước (m)', item.size.map(fmt).join(' × ')],
      ['Tâm x, y (m)', `${fmt(item.center[0])}, ${fmt(item.center[1])}`],
      ['Góc xoay', `${item.yaw_deg.toFixed(0)}°`],
    );
  }
  info.replaceChildren(
    ...rows.flatMap(([k, v]) => {
      const dt = document.createElement('dt');
      const dd = document.createElement('dd');
      dt.textContent = k;
      dd.textContent = v;
      return [dt, dd];
    }),
  );
}

function showError(err) {
  document.getElementById('error').textContent = err ? String(err.message ?? err) : '';
}

async function loadText(text) {
  try {
    load(parseLayout(text));
    showError(null);
  } catch (err) {
    showError(err);
  }
}

// --- Sự kiện giao diện -----------------------------------------------------------------

document.getElementById('open').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  if (file) await loadText(await file.text());
});
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', async (e) => {
  e.preventDefault();
  const file = e.dataTransfer.files[0];
  if (file) await loadText(await file.text());
});
document.getElementById('save').addEventListener('click', () => {
  if (!layout) return;
  const url = URL.createObjectURL(new Blob([serializeLayout(layout)], { type: 'application/json' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: 'layout.json' });
  a.click();
  URL.revokeObjectURL(url);
});
document.getElementById('mode-translate').addEventListener('click', () => setMode('translate'));
document.getElementById('mode-rotate').addEventListener('click', () => setMode('rotate'));
document.getElementById('delete').addEventListener('click', deleteSelected);
window.addEventListener('keydown', (e) => {
  if (e.target instanceof HTMLInputElement) return;
  if (e.key === 'g' || e.key === 'G') setMode('translate');
  else if (e.key === 'r' || e.key === 'R') setMode('rotate');
  else if (e.key === 'Delete' || e.key === 'Backspace') deleteSelected();
  else if (e.key === 'Escape') select(null);
});
window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

renderer.setAnimationLoop(() => {
  orbit.update();
  renderer.render(scene, camera);
});

setMode('translate');
fetch('./sample-layout.json')
  .then((r) => (r.ok ? r.text() : Promise.reject(new Error('không tìm thấy sample-layout.json'))))
  .then(loadText)
  .catch(showError);
