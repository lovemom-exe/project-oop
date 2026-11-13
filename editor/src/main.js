import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js';
import { CATALOG } from './catalog.js';
import {
  boxesIntersect,
  distance2d,
  footprintInside,
  polygonCentroid,
} from './geometry2d.js';
import { History } from './history.js';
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
  let hash = 0;
  for (const character of name) hash = (hash * 31 + character.codePointAt(0)) >>> 0;
  return PALETTE[hash % PALETTE.length];
};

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
transform.addEventListener('dragging-changed', (event) => {
  orbit.enabled = !event.value;
  if (!event.value && dragBefore) {
    history?.record(snapshotObjects());
    dragBefore = null;
    renderInfo();
  } else if (event.value) {
    dragBefore = snapshotObjects();
  }
});
scene.add(transform.getHelper());

const roomGroup = new THREE.Group();
const objectGroup = new THREE.Group();
const measurementGroup = new THREE.Group();
scene.add(roomGroup, objectGroup, measurementGroup);
let layout = null;
let selected = null;
let floorMesh = null;
let history = null;
let dragBefore = null;
let measuring = false;
let measureStart = null;
let nextObjectNumber = 0;
const meshById = new Map();
const lastValidCenter = new Map();

function disposeGroup(group) {
  group.traverse((object) => {
    object.geometry?.dispose();
    if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose());
    else object.material?.dispose?.();
  });
  group.clear();
}

function buildRoom(room) {
  disposeGroup(roomGroup);
  const shape = new THREE.Shape(room.floor_polygon.map(([x, y]) => new THREE.Vector2(x, y)));
  const floorGeometry = new THREE.ShapeGeometry(shape);
  floorGeometry.rotateX(-Math.PI / 2);
  floorMesh = new THREE.Mesh(
    floorGeometry,
    new THREE.MeshStandardMaterial({ color: 0xcdc8be, side: THREE.DoubleSide }),
  );
  floorMesh.userData.isFloor = true;
  roomGroup.add(floorMesh);

  const wallMaterial = new THREE.MeshStandardMaterial({
    color: 0xebebe6,
    transparent: true,
    opacity: 0.45,
    depthWrite: false,
  });
  const walls = new Map();
  for (const wall of room.walls) {
    walls.set(wall.id, wall);
    const thickness = wall.thickness ?? 0.1;
    const dx = wall.end[0] - wall.start[0];
    const dy = wall.end[1] - wall.start[1];
    const length = Math.hypot(dx, dy);
    const outside = [dy / length, -dx / length];
    const mid = [
      (wall.start[0] + wall.end[0]) / 2 + (outside[0] * thickness) / 2,
      (wall.start[1] + wall.end[1]) / 2 + (outside[1] * thickness) / 2,
    ];
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(length + 2 * thickness, room.height, thickness),
      wallMaterial,
    );
    mesh.position.set(...roomToThree([mid[0], mid[1], room.height / 2]));
    mesh.rotation.y = Math.atan2(dy, dx);
    roomGroup.add(mesh);
  }

  for (const opening of room.openings) {
    const wall = walls.get(opening.wall);
    if (!wall) continue;
    const dx = wall.end[0] - wall.start[0];
    const dy = wall.end[1] - wall.start[1];
    const length = Math.hypot(dx, dy);
    const offset = opening.offset + opening.width / 2;
    const xy = [
      wall.start[0] + (dx / length) * offset - (dy / length) * 0.01,
      wall.start[1] + (dy / length) * offset + (dx / length) * 0.01,
    ];
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(opening.width, opening.height, 0.02),
      new THREE.MeshStandardMaterial({
        color: opening.type === 'door' ? 0x966e46 : 0x8cbee6,
      }),
    );
    mesh.position.set(...roomToThree([
      xy[0],
      xy[1],
      (opening.sill ?? 0) + opening.height / 2,
    ]));
    mesh.rotation.y = Math.atan2(dy, dx);
    roomGroup.add(mesh);
  }
}

function updateMeshGeometry(mesh, item) {
  mesh.geometry.dispose();
  mesh.children[0].geometry.dispose();
  const geometry = new THREE.BoxGeometry(item.size[0], item.size[2], item.size[1]);
  mesh.geometry = geometry;
  mesh.children[0].geometry = new THREE.EdgesGeometry(geometry);
}

function buildObject(item) {
  const geometry = new THREE.BoxGeometry(item.size[0], item.size[2], item.size[1]);
  const mesh = new THREE.Mesh(
    geometry,
    new THREE.MeshStandardMaterial({ color: categoryColor(item.category), roughness: 0.8 }),
  );
  const outline = new THREE.LineSegments(
    new THREE.EdgesGeometry(geometry),
    new THREE.LineBasicMaterial({ color: 0x333333 }),
  );
  mesh.add(outline);
  mesh.userData.id = item.id;
  mesh.userData.outline = outline;
  mesh.position.set(...roomToThree(item.center));
  mesh.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
  meshById.set(item.id, mesh);
  objectGroup.add(mesh);
}

function frameCamera(room) {
  const bounds = roomBounds(room);
  const centerX = (bounds.minX + bounds.maxX) / 2;
  const centerY = (bounds.minY + bounds.maxY) / 2;
  const span = Math.max(bounds.maxX - bounds.minX, bounds.maxY - bounds.minY);
  orbit.target.set(...roomToThree([centerX, centerY, room.height / 3]));
  camera.position.set(...roomToThree([
    centerX - span * 0.6,
    centerY - span * 0.9,
    room.height + span * 0.6,
  ]));
  orbit.update();
}

const itemById = (id) => layout?.objects.find((item) => item.id === id);
const snapshotObjects = () => structuredClone(layout?.objects ?? []);

function updateCollisions() {
  const collisions = [];
  for (let i = 0; i < layout.objects.length; i += 1) {
    for (let j = i + 1; j < layout.objects.length; j += 1) {
      const first = layout.objects[i];
      const second = layout.objects[j];
      if (boxesIntersect(first, second)) collisions.push([first, second]);
    }
  }
  const collidingIds = new Set(collisions.flatMap(([first, second]) => [first.id, second.id]));
  for (const [id, mesh] of meshById) {
    mesh.userData.outline.material.color.set(collidingIds.has(id) ? 0xd32f2f : 0x333333);
  }
  return collisions;
}

function rebuildObjects(selectedId = selected?.userData.id ?? null) {
  transform.detach();
  disposeGroup(objectGroup);
  meshById.clear();
  layout.objects.forEach(buildObject);
  selected = selectedId ? meshById.get(selectedId) ?? null : null;
  if (selected) transform.attach(selected);
  renderInfo();
  renderFields();
}

function load(data) {
  setMeasuring(false);
  select(null);
  disposeGroup(objectGroup);
  meshById.clear();
  lastValidCenter.clear();
  layout = data;
  nextObjectNumber = layout.objects.reduce((next, item) => {
    const match = /^o(\d+)$/.exec(item.id);
    return match ? Math.max(next, Number(match[1]) + 1) : next;
  }, 0);
  for (const item of layout.objects) {
    if (!footprintInside(item, layout.room.floor_polygon)) {
      clampToRoom(item, layout.room, item.center);
    }
    if (footprintInside(item, layout.room.floor_polygon)) {
      lastValidCenter.set(item.id, [...item.center]);
    }
  }
  buildRoom(layout.room);
  layout.objects.forEach(buildObject);
  history = new History(snapshotObjects(), 50);
  frameCamera(layout.room);
  renderInfo();
  renderFields();
}

function select(mesh) {
  selected = mesh;
  if (mesh) transform.attach(mesh);
  else transform.detach();
  renderInfo();
  renderFields();
}

function setMode(mode) {
  transform.setMode(mode);
  const translate = mode === 'translate';
  transform.showX = translate;
  transform.showZ = translate;
  transform.showY = !translate;
  document.getElementById('mode-translate').setAttribute('aria-pressed', String(translate));
  document.getElementById('mode-rotate').setAttribute('aria-pressed', String(!translate));
}

transform.addEventListener('objectChange', () => {
  if (!selected || !layout) return;
  const item = itemById(selected.userData.id);
  const oldCenter = lastValidCenter.get(item.id) ?? [...item.center];
  item.center[0] = selected.position.x;
  item.center[1] = -selected.position.z;
  item.yaw_deg = Math.round(
    normalizeDegrees(THREE.MathUtils.radToDeg(selected.rotation.y)) * 100,
  ) / 100;
  clampToRoom(item, layout.room, oldCenter);
  selected.position.set(...roomToThree(item.center));
  if (footprintInside(item, layout.room.floor_polygon)) {
    lastValidCenter.set(item.id, [...item.center]);
  }
  renderInfo();
  renderFields();
});

function recordChange() {
  history?.record(snapshotObjects());
  renderInfo();
}

function deleteSelected() {
  if (!selected || !layout) return;
  const id = selected.userData.id;
  layout.objects = layout.objects.filter((item) => item.id !== id);
  lastValidCenter.delete(id);
  const mesh = selected;
  select(null);
  objectGroup.remove(mesh);
  mesh.traverse((object) => {
    object.geometry?.dispose();
    object.material?.dispose?.();
  });
  meshById.delete(id);
  recordChange();
}

function nextId() {
  const ids = new Set(layout.objects.map((item) => item.id));
  while (ids.has(`o${nextObjectNumber}`)) nextObjectNumber += 1;
  const id = `o${nextObjectNumber}`;
  nextObjectNumber += 1;
  return id;
}

function freePlacement(item, preferred) {
  const bounds = roomBounds(layout.room);
  const candidates = [];
  const step = 0.1;
  for (let y = bounds.minY; y <= bounds.maxY + 1e-9; y += step) {
    for (let x = bounds.minX; x <= bounds.maxX + 1e-9; x += step) {
      const center = [x, y];
      if (footprintInside(item, layout.room.floor_polygon, center)) {
        candidates.push({ center, distance: distance2d(center, preferred) });
      }
    }
  }
  candidates.sort((a, b) => a.distance - b.distance);
  return candidates.find(({ center }) => {
    const candidate = { ...item, center: [center[0], center[1], item.size[2] / 2] };
    return layout.objects.every((other) => !boxesIntersect(candidate, other));
  })?.center ?? null;
}

function addObject(category, source = null) {
  if (!layout) return;
  const definition = CATALOG[category];
  const item = source
    ? structuredClone(source)
    : {
      category,
      center: [0, 0, definition.size[2] / 2],
      size: [...definition.size],
      yaw_deg: 0,
      asset: null,
      confidence: 1,
    };
  item.id = nextId();
  const preferred = source
    ? [source.center[0] + 0.25, source.center[1] + 0.25]
    : polygonCentroid(layout.room.floor_polygon);
  const placement = freePlacement(item, preferred);
  if (!placement) {
    showError(new Error('Không tìm thấy chỗ trống phù hợp trong phòng'));
    return;
  }
  item.center = [placement[0], placement[1], item.size[2] / 2];
  layout.objects.push(item);
  lastValidCenter.set(item.id, [...placement]);
  buildObject(item);
  select(meshById.get(item.id));
  showError(null);
  recordChange();
}

function restoreObjects(objects) {
  const selectedId = selected?.userData.id ?? null;
  layout.objects = objects;
  lastValidCenter.clear();
  for (const item of layout.objects) {
    if (footprintInside(item, layout.room.floor_polygon)) {
      lastValidCenter.set(item.id, [...item.center]);
    }
  }
  rebuildObjects(selectedId);
}

function undo() {
  const state = history?.undo();
  if (state) restoreObjects(state);
}

function redo() {
  const state = history?.redo();
  if (state) restoreObjects(state);
}

function applyNumericEdits() {
  if (!selected || !layout) return;
  const fields = Object.fromEntries(
    [...document.querySelectorAll('#editor-fields [data-field]')]
      .map((input) => [input.dataset.field, input.value.trim() === ''
        ? Number.NaN
        : Number(input.value)]),
  );
  if (Object.values(fields).some((value) => !Number.isFinite(value))
    || fields.x < 0 || fields.y < 0 || fields.length <= 0
    || fields.width <= 0 || fields.height <= 0) {
    showError(new Error('Nhập số hợp lệ; tâm không âm và kích thước phải lớn hơn 0.'));
    renderFields(true);
    return;
  }
  const item = itemById(selected.userData.id);
  const oldCenter = lastValidCenter.get(item.id) ?? [...item.center];
  const edited = {
    ...item,
    center: [fields.x, fields.y, fields.height / 2],
    size: [fields.length, fields.width, fields.height],
    yaw_deg: normalizeDegrees(fields.yaw),
  };
  clampToRoom(edited, layout.room, oldCenter);
  if (!footprintInside(edited, layout.room.floor_polygon)) {
    showError(new Error('Kích thước này không vừa trong phòng.'));
    renderFields(true);
    return;
  }
  Object.assign(item, edited);
  lastValidCenter.set(item.id, [...item.center]);
  selected.position.set(...roomToThree(item.center));
  selected.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
  updateMeshGeometry(selected, item);
  showError(null);
  renderFields(true);
  recordChange();
}

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downAt = null;

function floorPoint(event) {
  pointer.set(
    (event.clientX / window.innerWidth) * 2 - 1,
    -(event.clientY / window.innerHeight) * 2 + 1,
  );
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster.intersectObject(floorMesh, false)[0];
  if (!hit) return null;
  const [x, , z] = hit.point.toArray();
  return [x, -z];
}

function clearMeasurement() {
  disposeGroup(measurementGroup);
  document.getElementById('measurement').textContent = '';
}

function setMeasuring(enabled) {
  measuring = enabled;
  measureStart = null;
  clearMeasurement();
  document.getElementById('measure').setAttribute('aria-pressed', String(enabled));
  document.getElementById('measure-help').textContent = enabled
    ? 'Chọn hai điểm trên sàn để đo. Esc thoát.'
    : '';
}

function placeMeasurementPoint(point) {
  if (!measureStart) {
    measureStart = point;
    clearMeasurement();
    document.getElementById('measurement').textContent = 'Chọn điểm thứ hai';
    return;
  }
  const distance = distance2d(measureStart, point);
  const geometry = new THREE.BufferGeometry().setFromPoints([
    new THREE.Vector3(...roomToThree([measureStart[0], measureStart[1], 0.01])),
    new THREE.Vector3(...roomToThree([point[0], point[1], 0.01])),
  ]);
  measurementGroup.add(new THREE.Line(
    geometry,
    new THREE.LineBasicMaterial({ color: 0x1565c0, linewidth: 2 }),
  ));
  document.getElementById('measurement').textContent = `${distance.toFixed(2)} m`;
  measureStart = null;
}

renderer.domElement.addEventListener('pointerdown', (event) => {
  downAt = [event.clientX, event.clientY];
});
renderer.domElement.addEventListener('pointerup', (event) => {
  if (!downAt || Math.hypot(event.clientX - downAt[0], event.clientY - downAt[1]) > 4
    || transform.dragging) return;
  if (measuring) {
    const point = floorPoint(event);
    if (point) placeMeasurementPoint(point);
    return;
  }
  pointer.set(
    (event.clientX / window.innerWidth) * 2 - 1,
    -(event.clientY / window.innerHeight) * 2 + 1,
  );
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster.intersectObjects(objectGroup.children, false)[0];
  if (hit) select(hit.object);
  else if (!transform.axis) select(null);
});

const fmt = (value) => value.toFixed(2);

function renderInfo() {
  const info = document.getElementById('info');
  if (!layout) {
    info.replaceChildren();
    return;
  }
  const bounds = roomBounds(layout.room);
  const roomSize = [
    bounds.maxX - bounds.minX,
    bounds.maxY - bounds.minY,
    layout.room.height,
  ].map(fmt).join(' × ');
  const rows = [
    ['Phòng (m)', roomSize],
    ['Đồ vật', String(layout.objects.length)],
  ];
  const collisions = updateCollisions();
  if (collisions.length) {
    rows.push(['Va chạm', collisions.map(([a, b]) => `${a.id}–${b.id}`).join(', ')]);
  }
  const item = selected && itemById(selected.userData.id);
  if (item) {
    rows.push(
      ['Đang chọn', `${item.id} · ${item.category}`],
      ['Kích thước (m)', item.size.map(fmt).join(' × ')],
      ['Tâm x, y (m)', `${fmt(item.center[0])}, ${fmt(item.center[1])}`],
      ['Góc xoay', `${item.yaw_deg.toFixed(0)}°`],
    );
  }
  info.replaceChildren(...rows.flatMap(([key, value]) => {
    const term = document.createElement('dt');
    const detail = document.createElement('dd');
    term.textContent = key;
    detail.textContent = value;
    return [term, detail];
  }));
}

function renderFields(force = false) {
  const fields = document.getElementById('editor-fields');
  const item = selected && itemById(selected.userData.id);
  fields.disabled = !item;
  if (!item) return;
  if (!force && fields.contains(document.activeElement)) return;
  const values = {
    x: item.center[0],
    y: item.center[1],
    length: item.size[0],
    width: item.size[1],
    height: item.size[2],
    yaw: item.yaw_deg,
  };
  for (const [name, value] of Object.entries(values)) {
    fields.querySelector(`[data-field="${name}"]`).value = String(Number(value.toFixed(3)));
  }
}

function showError(error) {
  document.getElementById('error').textContent = error ? String(error.message ?? error) : '';
}

async function loadText(text) {
  try {
    load(parseLayout(text));
    showError(null);
  } catch (error) {
    showError(error);
  }
}

function isEditingText(target) {
  return target instanceof HTMLInputElement || target instanceof HTMLSelectElement
    || target instanceof HTMLTextAreaElement || target.isContentEditable;
}

document.getElementById('open').addEventListener('change', async (event) => {
  const file = event.target.files[0];
  if (file) await loadText(await file.text());
});
window.addEventListener('dragover', (event) => event.preventDefault());
window.addEventListener('drop', async (event) => {
  event.preventDefault();
  const file = event.dataTransfer.files[0];
  if (file) await loadText(await file.text());
});
document.getElementById('save').addEventListener('click', () => {
  if (!layout) return;
  try {
    const blob = new Blob([serializeLayout(layout)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = Object.assign(document.createElement('a'), {
      href: url,
      download: 'layout.json',
    });
    link.click();
    URL.revokeObjectURL(url);
    showError(null);
  } catch (error) {
    showError(error);
  }
});
document.getElementById('mode-translate').addEventListener('click', () => setMode('translate'));
document.getElementById('mode-rotate').addEventListener('click', () => setMode('rotate'));
document.getElementById('delete').addEventListener('click', deleteSelected);
document.getElementById('add').addEventListener('click', () => {
  addObject(document.getElementById('catalog').value);
});
document.getElementById('duplicate').addEventListener('click', () => {
  if (selected) addObject(itemById(selected.userData.id).category, itemById(selected.userData.id));
});
document.getElementById('measure').addEventListener('click', () => setMeasuring(!measuring));
document.querySelectorAll('#editor-fields [data-field]')
  .forEach((input) => input.addEventListener('change', applyNumericEdits));
window.addEventListener('keydown', (event) => {
  const editing = isEditingText(event.target);
  if (event.key === 'Escape') {
    if (measuring) setMeasuring(false);
    else if (!editing) select(null);
    return;
  }
  if (editing) return;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
    event.preventDefault();
    if (event.shiftKey) redo();
    else undo();
  } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') {
    event.preventDefault();
    redo();
  } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'd') {
    event.preventDefault();
    if (selected) {
      const item = itemById(selected.userData.id);
      addObject(item.category, item);
    }
  } else if (event.key.toLowerCase() === 'm') {
    setMeasuring(!measuring);
  } else if (event.key === 'g' || event.key === 'G') setMode('translate');
  else if (event.key === 'r' || event.key === 'R') setMode('rotate');
  else if (event.key === 'Delete' || event.key === 'Backspace') deleteSelected();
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
  .then((response) => (response.ok
    ? response.text()
    : Promise.reject(new Error('không tìm thấy sample-layout.json'))))
  .then(loadText)
  .catch(showError);
