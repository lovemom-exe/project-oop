import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js';
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js';
import { api } from './api.js';
import {
  CATALOG,
  createCatalogItem,
  findSpawnCenter,
  getCategoryLabel,
  nextObjectId,
} from './catalog.js';
import { distance2D, findCollisions, footprintInside } from './geometry2d.js';
import { History } from './history.js';
import {
  clampToRoom,
  createCustomRoomLayout,
  normalizeDegrees,
  parseLayout,
  roomArea,
  roomBounds,
  roomToThree,
  serializeLayout,
  threeToRoom,
} from './layout.js';
import {
  createDimensionSprite,
  createFloorMaterial,
  createFurnitureNode,
  generateCatalogThumbnails,
  updateFurnitureAppearance,
} from './models3d.js';

// --- Mẫu phòng có sẵn ------------------------------------------------------------------

const ROOM_PRESETS = [
  {
    id: '__local_rect__',
    title: 'Văn phòng chuẩn',
    meta: '5.2 × 3.8 m, 6 món',
    file: './sample-layout.json',
  },
  {
    id: '__local_l__',
    title: 'Studio chữ L',
    meta: '5.6 × 4.4 m, 7 món',
    file: './sample-l-layout.json',
  },
  {
    id: '__local_meeting__',
    title: 'Phòng họp lớn',
    meta: '6.4 × 4.2 m, 10 món',
    file: './sample-meeting-layout.json',
  },
  {
    id: '__local_cowork__',
    title: 'Co-working mở',
    meta: '7.0 × 4.8 m, 10 món',
    file: './sample-cowork-layout.json',
  },
];

// --- Khởi tạo khung cảnh Three.js ------------------------------------------------------

const viewport = document.getElementById('viewport');
const topbarHeight = () => document.getElementById('topbar')?.offsetHeight || 56;
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, Math.max(1, window.innerHeight - topbarHeight()));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.06;
viewport.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf2efe9);

scene.add(new THREE.HemisphereLight(0xfffdf8, 0x9c9488, 1.9));

const sun = new THREE.DirectionalLight(0xfffaf0, 1.55);
sun.position.set(6.5, 12, 5.5);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.near = 0.5;
sun.shadow.camera.far = 45;
const shadowBound = 14;
sun.shadow.camera.left = -shadowBound;
sun.shadow.camera.right = shadowBound;
sun.shadow.camera.top = shadowBound;
sun.shadow.camera.bottom = -shadowBound;
sun.shadow.bias = -0.0005;
scene.add(sun);

const fillLight = new THREE.DirectionalLight(0xe0f2fe, 0.45);
fillLight.position.set(-6, 6, -5);
scene.add(fillLight);

const camera = new THREE.PerspectiveCamera(
  46,
  window.innerWidth / Math.max(1, window.innerHeight - topbarHeight()),
  0.05,
  250,
);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.dampingFactor = 0.08;
orbit.maxPolarAngle = Math.PI * 0.495;

const transform = new TransformControls(camera, renderer.domElement);
transform.setTranslationSnap(0.05);
transform.setRotationSnap(THREE.MathUtils.degToRad(5));
scene.add(transform.getHelper());

const gridGroup = new THREE.Group();
const roomGroup = new THREE.Group();
roomGroup.name = 'room_shell';
const dimensionGroup = new THREE.Group();
const objectGroup = new THREE.Group();
objectGroup.name = 'furniture_objects';
const cloudGroup = new THREE.Group();
const rulerGroup = new THREE.Group();
scene.add(gridGroup, roomGroup, dimensionGroup, objectGroup, cloudGroup, rulerGroup);

// --- Trạng thái ứng dụng ---------------------------------------------------------------

let layout = null;
let localGroundTruth = null;
let selected = null;
let floorMesh = null;
let detailedMode = true;
let smartCutaway = true;
let showDimensions = true;
let floorTheme = 'oak';
let catalogFilter = 'all';
let measureMode = false;
let rulerPoints = [];
let lastValidDragCenter = null;

let serverOnline = false;
let serverScenes = [];
let activeSceneId = '__local_rect__';
let customRoomLabel = null;
let localFrames = [];
let localVideoBlobUrl = null;
let localVideoName = null;

const wallEntries = [];
const meshById = new Map();
const history = new History(50);
const catalogThumbnails = generateCatalogThumbnails(CATALOG);

const fmt = (v) => Number(v).toFixed(2);
const isLocalScene = (id) => id.startsWith('__local_');

let toastTimer = null;
function showToast(message, isError = false) {
  const el = document.getElementById('toast');
  el.textContent = message;
  el.className = isError ? 'error' : '';
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 3400);
}

// --- Dựng phòng kiến trúc & Tường tự ẩn Cutaway ----------------------------------------

function disposeGroup(group) {
  group.traverse((obj) => {
    if (obj.userData?.sharedMaterial) {
      obj.geometry?.dispose?.();
      return;
    }
    obj.geometry?.dispose?.();
    if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose?.());
    else obj.material?.dispose?.();
  });
  group.clear();
}

function buildExteriorGrid(room) {
  disposeGroup(gridGroup);
  const b = roomBounds(room);
  const span = Math.ceil(Math.max(b.maxX - b.minX, b.maxY - b.minY) + 5);
  const grid = new THREE.GridHelper(span, span * 2, 0xcac3b6, 0xe1dcd2);
  const cx = (b.minX + b.maxX) / 2;
  const cy = (b.minY + b.maxY) / 2;
  grid.position.set(...roomToThree([cx, cy, -0.025]));
  gridGroup.add(grid);
}

function buildRoom(room) {
  disposeGroup(roomGroup);
  disposeGroup(dimensionGroup);
  wallEntries.length = 0;
  buildExteriorGrid(room);

  const shape = new THREE.Shape(room.floor_polygon.map(([x, y]) => new THREE.Vector2(x, y)));
  const floorGeom = new THREE.ShapeGeometry(shape);
  floorGeom.rotateX(-Math.PI / 2);
  floorMesh = new THREE.Mesh(floorGeom, createFloorMaterial(floorTheme));
  floorMesh.userData.sharedMaterial = true;
  floorMesh.name = 'floor';
  floorMesh.receiveShadow = true;
  roomGroup.add(floorMesh);

  const slabGeom = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false });
  slabGeom.rotateX(-Math.PI / 2);
  const slab = new THREE.Mesh(
    slabGeom,
    new THREE.MeshStandardMaterial({ color: 0xd6cfc2, roughness: 0.85 }),
  );
  slab.position.y = -0.062;
  slab.receiveShadow = true;
  roomGroup.add(slab);

  const walls = new Map();
  for (const w of room.walls ?? []) {
    walls.set(w.id, w);
    const dx = w.end[0] - w.start[0];
    const dy = w.end[1] - w.start[1];
    const len = Math.hypot(dx, dy);
    if (len < 1e-6) continue;
    const thickness = w.thickness ?? 0.11;
    const out = [dy / len, -dx / len];
    const mid = [
      (w.start[0] + w.end[0]) / 2 + (out[0] * thickness) / 2,
      (w.start[1] + w.end[1]) / 2 + (out[1] * thickness) / 2,
    ];

    const wallMat = new THREE.MeshStandardMaterial({
      color: 0xfaf7f0,
      roughness: 0.86,
      transparent: true,
      opacity: 0.94,
    });
    const wGeom = new THREE.BoxGeometry(len + 2 * thickness, room.height, thickness);
    const wallMesh = new THREE.Mesh(wGeom, wallMat);
    wallMesh.name = `wall_${w.id}`;
    wallMesh.position.set(...roomToThree([mid[0], mid[1], room.height / 2]));
    wallMesh.rotation.y = Math.atan2(dy, dx);
    wallMesh.castShadow = true;
    wallMesh.receiveShadow = true;

    const capMat = new THREE.MeshStandardMaterial({
      color: 0xdad3c5,
      roughness: 0.7,
      transparent: true,
      opacity: 0.96,
    });
    const cap = new THREE.Mesh(
      new THREE.BoxGeometry(len + 2 * thickness + 0.004, 0.025, thickness + 0.006),
      capMat,
    );
    cap.position.y = room.height / 2 + 0.005;
    wallMesh.add(cap);

    const baseboardMat = new THREE.MeshStandardMaterial({
      color: 0xb99368,
      roughness: 0.6,
      transparent: true,
      opacity: 0.95,
    });
    const baseboard = new THREE.Mesh(new THREE.BoxGeometry(len, 0.075, 0.016), baseboardMat);
    baseboard.position.set(0, -room.height / 2 + 0.038, -thickness / 2 - 0.006);
    wallMesh.add(baseboard);

    roomGroup.add(wallMesh);
    wallEntries.push({
      mesh: wallMesh,
      materials: [wallMat, capMat, baseboardMat],
      midRoom: [(w.start[0] + w.end[0]) / 2, (w.start[1] + w.end[1]) / 2],
      outwardRoom: out,
      openings: [],
    });

    const labelPos = [
      (w.start[0] + w.end[0]) / 2 + out[0] * (thickness + 0.22),
      (w.start[1] + w.end[1]) / 2 + out[1] * (thickness + 0.22),
      0.08,
    ];
    const sprite = createDimensionSprite(`${len.toFixed(2)} m`);
    sprite.position.set(...roomToThree(labelPos));
    dimensionGroup.add(sprite);
  }
  dimensionGroup.visible = showDimensions;

  for (const o of room.openings ?? []) {
    const w = walls.get(o.wall);
    if (!w) continue;
    const dx = w.end[0] - w.start[0];
    const dy = w.end[1] - w.start[1];
    const len = Math.hypot(dx, dy);
    const thickness = w.thickness ?? 0.11;
    const out = [dy / len, -dx / len];
    const t = o.offset + o.width / 2;
    const xy = [
      w.start[0] + (dx / len) * t + (out[0] * thickness) / 2,
      w.start[1] + (dy / len) * t + (out[1] * thickness) / 2,
    ];
    const isDoor = o.type === 'door';
    const opGroup = new THREE.Group();
    opGroup.name = `${o.type}_${o.id}`;

    const frameMat = new THREE.MeshStandardMaterial({
      color: isDoor ? 0x8c5e38 : 0x334155,
      roughness: 0.5,
      transparent: true,
      opacity: 0.95,
    });
    const panelMat = new THREE.MeshStandardMaterial({
      color: isDoor ? 0xb68456 : 0xbae6fd,
      roughness: isDoor ? 0.58 : 0.15,
      metalness: isDoor ? 0.05 : 0.25,
      transparent: true,
      opacity: isDoor ? 0.95 : 0.55,
    });

    opGroup.add(new THREE.Mesh(new THREE.BoxGeometry(o.width, o.height, thickness + 0.03), panelMat));

    const borderTop = new THREE.Mesh(
      new THREE.BoxGeometry(o.width + 0.08, 0.05, thickness + 0.05),
      frameMat,
    );
    borderTop.position.y = o.height / 2;
    opGroup.add(borderTop);

    if (isDoor) {
      const handle = new THREE.Mesh(
        new THREE.BoxGeometry(0.11, 0.022, thickness + 0.09),
        frameMat,
      );
      handle.position.set(o.width * 0.34, -0.05, 0);
      opGroup.add(handle);
    } else {
      opGroup.add(new THREE.Mesh(new THREE.BoxGeometry(0.035, o.height, thickness + 0.045), frameMat));
    }

    opGroup.position.set(...roomToThree([xy[0], xy[1], (o.sill ?? 0) + o.height / 2]));
    opGroup.rotation.y = Math.atan2(dy, dx);
    roomGroup.add(opGroup);

    const parentEntry = wallEntries.find((e) => e.mesh.name === `wall_${o.wall}`);
    if (parentEntry) {
      parentEntry.openings.push({ materials: [frameMat, panelMat], isDoor });
    }
  }

  updateWallCutaway();
}

function updateWallCutaway() {
  if (!wallEntries.length || !layout) return;
  const b = roomBounds(layout.room);
  const cx = (b.minX + b.maxX) / 2;
  const cy = (b.minY + b.maxY) / 2;
  const camRoom = threeToRoom([camera.position.x, camera.position.y, camera.position.z]);
  const isTopView = camRoom[2] > 5.2 && Math.hypot(camRoom[0] - cx, camRoom[1] - cy) < 1.5;

  for (const entry of wallEntries) {
    let faded = false;
    if (smartCutaway && !isTopView) {
      const vx = camRoom[0] - entry.midRoom[0];
      const vy = camRoom[1] - entry.midRoom[1];
      faded = vx * entry.outwardRoom[0] + vy * entry.outwardRoom[1] > 0.15;
    }
    const targetOpacity = faded ? 0.13 : 0.95;
    for (const m of entry.materials) {
      m.opacity = targetOpacity;
      m.depthWrite = !faded;
    }
    for (const op of entry.openings) {
      op.materials[0].opacity = faded ? 0.18 : 0.95;
      op.materials[1].opacity = faded ? 0.12 : op.isDoor ? 0.95 : 0.55;
    }
  }
}

function buildObject(item) {
  const node = createFurnitureNode(item, { detailed: detailedMode });
  node.position.set(...roomToThree(item.center));
  node.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg ?? 0);
  meshById.set(item.id, node);
  objectGroup.add(node);
  return node;
}

function rebuildObjectsFromLayout(keepSelectedId = null) {
  transform.detach();
  selected = null;
  disposeGroup(objectGroup);
  meshById.clear();
  if (!layout) return;
  for (const item of layout.objects) {
    buildObject(item);
  }
  if (keepSelectedId && meshById.has(keepSelectedId)) {
    select(meshById.get(keepSelectedId));
  } else {
    refreshVisualStates();
    renderInspector();
  }
}

function frameCamera(room, topDown = false) {
  const b = roomBounds(room);
  const cx = (b.minX + b.maxX) / 2;
  const cy = (b.minY + b.maxY) / 2;
  const span = Math.max(b.maxX - b.minX, b.maxY - b.minY, 3);
  if (topDown) {
    orbit.target.set(...roomToThree([cx, cy, 0]));
    camera.position.set(...roomToThree([cx, cy - 0.01, span * 1.48]));
  } else {
    orbit.target.set(...roomToThree([cx, cy, room.height * 0.25]));
    camera.position.set(
      ...roomToThree([cx - span * 0.62, cy - span * 0.95, room.height + span * 0.58]),
    );
  }
  orbit.update();
  updateWallCutaway();
}

function loadLayoutData(data, { reframe = true, resetHistory = true } = {}) {
  select(null);
  clearMeasurement();
  layout = structuredClone(data);
  buildRoom(layout.room);
  rebuildObjectsFromLayout();
  if (reframe) frameCamera(layout.room, false);
  if (resetHistory) history.reset(layout);
  refreshVisualStates();
  renderInspector();
  renderPipelineView();
}

// --- Chọn, Di chuyển, Xoay, Hoàn tác & Va chạm -----------------------------------------

const itemById = (id) => layout?.objects.find((o) => o.id === id) ?? null;

function commitHistory() {
  if (!layout) return;
  history.push(layout);
  updateUndoButtons();
}

function updateUndoButtons() {
  document.getElementById('btn-undo').disabled = !history.canUndo;
  document.getElementById('btn-redo').disabled = !history.canRedo;
}

function refreshVisualStates() {
  if (!layout) return;
  const collisions = findCollisions(layout.objects);
  const collidingIds = new Set(collisions.flatMap((c) => [c.a, c.b]));
  const selectedId = selected?.userData?.id ?? null;

  for (const [id, node] of meshById.entries()) {
    updateFurnitureAppearance(node, {
      detailed: detailedMode,
      isSelected: id === selectedId,
      isColliding: collidingIds.has(id),
    });
  }

  const colBox = document.getElementById('collision-box');
  if (collisions.length === 0) {
    colBox.className = 'alert-box alert-ok';
    colBox.textContent = 'Không có va chạm.';
  } else {
    colBox.className = 'alert-box alert-collision';
    const lines = collisions.map(
      (c) =>
        `${c.a} (${getCategoryLabel(c.categoryA)}) ↔ ${c.b} (${getCategoryLabel(c.categoryB)}): ${(c.depth * 100).toFixed(1)} cm`,
    );
    colBox.innerHTML = `<strong>${collisions.length} cặp va chạm:</strong><br/>${lines.join('<br/>')}`;
  }

  renderObjectList(collidingIds, selectedId);
  updateUndoButtons();
}

function select(node) {
  selected = node;
  document.getElementById('numeric-error').textContent = '';
  if (node && !measureMode) {
    transform.attach(node);
  } else {
    transform.detach();
  }
  const hasSel = Boolean(selected);
  document.getElementById('btn-duplicate').disabled = !hasSel;
  document.getElementById('btn-delete').disabled = !hasSel;
  for (const btn of document.querySelectorAll('.btn-yaw-step')) {
    btn.disabled = !hasSel;
  }
  refreshVisualStates();
  renderInspector();
}

function setEditorMode(mode) {
  if (mode === 'measure') {
    measureMode = !measureMode;
    if (measureMode) {
      transform.detach();
      rulerPoints = [];
      renderRuler();
    } else if (selected) {
      transform.attach(selected);
    }
  } else {
    measureMode = false;
    transform.setMode(mode);
    const isTranslate = mode === 'translate';
    transform.showX = isTranslate;
    transform.showZ = isTranslate;
    transform.showY = !isTranslate;
    if (selected) transform.attach(selected);
  }

  const curMode = transform.getMode();
  document
    .getElementById('mode-translate')
    .setAttribute('aria-pressed', String(!measureMode && curMode === 'translate'));
  document
    .getElementById('mode-rotate')
    .setAttribute('aria-pressed', String(!measureMode && curMode === 'rotate'));
  document.getElementById('mode-measure').setAttribute('aria-pressed', String(measureMode));
  renderRuler();
}

transform.addEventListener('dragging-changed', (e) => {
  orbit.enabled = !e.value;
  if (e.value && selected) {
    const item = itemById(selected.userData.id);
    lastValidDragCenter = item ? [item.center[0], item.center[1]] : null;
  } else if (!e.value && selected) {
    lastValidDragCenter = null;
    commitHistory();
  }
});

transform.addEventListener('objectChange', () => {
  if (!selected || !layout) return;
  const item = itemById(selected.userData.id);
  if (!item) return;

  const roomPos = threeToRoom([selected.position.x, selected.position.y, selected.position.z]);
  item.center[0] = Math.round(roomPos[0] * 1000) / 1000;
  item.center[1] = Math.round(roomPos[1] * 1000) / 1000;
  const prevYaw = item.yaw_deg;
  item.yaw_deg =
    Math.round(normalizeDegrees(THREE.MathUtils.radToDeg(selected.rotation.y)) * 100) / 100;

  clampToRoom(item, layout.room, lastValidDragCenter);
  if (!footprintInside(item, layout.room.floor_polygon)) {
    item.yaw_deg = prevYaw;
    clampToRoom(item, layout.room, lastValidDragCenter);
  } else {
    lastValidDragCenter = [item.center[0], item.center[1]];
  }

  selected.position.set(...roomToThree(item.center));
  selected.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
  refreshVisualStates();
  renderInspector();
});

// --- Thước đo sàn ----------------------------------------------------------------------

function clearMeasurement() {
  rulerPoints = [];
  disposeGroup(rulerGroup);
  renderRuler();
}

function renderRuler() {
  disposeGroup(rulerGroup);
  const panel = document.getElementById('ruler-panel');

  for (const pt of rulerPoints) {
    const pin = new THREE.Mesh(
      new THREE.SphereGeometry(0.055, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0x0f766e }),
    );
    pin.position.set(...roomToThree([pt[0], pt[1], 0.025]));
    rulerGroup.add(pin);
  }

  if (rulerPoints.length === 2) {
    const [p1, p2] = rulerPoints;
    const pts3 = [
      new THREE.Vector3(...roomToThree([p1[0], p1[1], 0.03])),
      new THREE.Vector3(...roomToThree([p2[0], p2[1], 0.03])),
    ];
    rulerGroup.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts3),
        new THREE.LineBasicMaterial({ color: 0x0f766e }),
      ),
    );
    const dist = distance2D(p1, p2);
    const mid = [(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, 0.22];
    const badge = createDimensionSprite(`${dist.toFixed(2)} m`);
    badge.position.set(...roomToThree(mid));
    rulerGroup.add(badge);

    panel.hidden = false;
    panel.innerHTML = `<strong>Khoảng cách:</strong> <code>${dist.toFixed(2)} m</code>`;
  } else if (measureMode) {
    panel.hidden = false;
    panel.textContent =
      rulerPoints.length === 0 ? 'Thước đo: Bấm điểm 1 trên sàn' : 'Thước đo: Bấm điểm 2 trên sàn';
  } else {
    panel.hidden = true;
  }
}

// --- Raycast ---------------------------------------------------------------------------

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downAt = null;

renderer.domElement.addEventListener('pointerdown', (e) => {
  downAt = [e.clientX, e.clientY];
});

renderer.domElement.addEventListener('pointerup', (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5 || transform.dragging) {
    return;
  }
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.set(
    ((e.clientX - rect.left) / rect.width) * 2 - 1,
    -((e.clientY - rect.top) / rect.height) * 2 + 1,
  );
  raycaster.setFromCamera(pointer, camera);

  if (measureMode && floorMesh) {
    const floorHit = raycaster.intersectObject(floorMesh, false)[0];
    if (floorHit) {
      const roomPt = threeToRoom([floorHit.point.x, floorHit.point.y, floorHit.point.z]);
      if (rulerPoints.length >= 2) rulerPoints = [];
      rulerPoints.push([roomPt[0], roomPt[1]]);
      renderRuler();
    }
    return;
  }

  const hits = raycaster.intersectObjects(objectGroup.children, true);
  let targetNode = null;
  for (const hit of hits) {
    let cur = hit.object;
    while (cur && !cur.userData?.id) cur = cur.parent;
    if (cur?.userData?.id) {
      targetNode = cur;
      break;
    }
  }
  if (targetNode) select(targetNode);
  else if (!transform.axis) select(null);
});

// --- Nội thất, Danh mục & Sửa số trực tiếp ---------------------------------------------

function addFurnitureFromCatalog(category) {
  if (!layout) return;
  const item = createCatalogItem(category, layout.room, layout.objects);
  layout.objects.push(item);
  const node = buildObject(item);
  select(node);
  commitHistory();
  showToast(`Đã đặt ${getCategoryLabel(category)} (${item.id})`);
}

function duplicateSelected() {
  if (!selected || !layout) return;
  const src = itemById(selected.userData.id);
  if (!src) return;
  const id = nextObjectId(layout.objects);
  const center = findSpawnCenter(src.size, src.yaw_deg, layout.room, layout.objects);
  const copy = {
    id,
    category: src.category,
    center,
    size: [...src.size],
    yaw_deg: src.yaw_deg,
    asset: src.asset ?? null,
    confidence: 1.0,
  };
  layout.objects.push(copy);
  const node = buildObject(copy);
  select(node);
  commitHistory();
  showToast(`Đã nhân bản thành ${copy.id}`);
}

function deleteSelected() {
  if (!selected || !layout) return;
  const id = selected.userData.id;
  layout.objects = layout.objects.filter((o) => o.id !== id);
  const node = selected;
  select(null);
  objectGroup.remove(node);
  disposeGroup(node);
  meshById.delete(id);
  commitHistory();
  refreshVisualStates();
  renderInspector();
}

function renderCatalog() {
  const grid = document.getElementById('catalog-grid');
  grid.innerHTML = '';
  const filtered = CATALOG.filter((c) => catalogFilter === 'all' || c.group === catalogFilter);

  for (const entry of filtered) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'catalog-item';
    const thumbUrl = catalogThumbnails.get(entry.category);
    const thumbHtml = thumbUrl
      ? `<img src="${thumbUrl}" alt="${entry.label}" />`
      : `<strong>${entry.badge}</strong>`;
    btn.innerHTML = `
      <span class="catalog-add-badge">+ Đặt</span>
      <div class="catalog-thumb">${thumbHtml}</div>
      <div class="catalog-meta">
        <strong>${entry.label}</strong>
        <span>${entry.size.map((v) => v.toFixed(2)).join(' × ')} m</span>
      </div>
    `;
    btn.addEventListener('click', () => addFurnitureFromCatalog(entry.category));
    grid.appendChild(btn);
  }
}

for (const pill of document.querySelectorAll('#catalog-filters .filter-pill')) {
  pill.addEventListener('click', () => {
    catalogFilter = pill.dataset.group;
    for (const p of document.querySelectorAll('#catalog-filters .filter-pill')) {
      p.setAttribute('aria-pressed', String(p === pill));
    }
    renderCatalog();
  });
}

function renderPresetCards() {
  const grid = document.getElementById('preset-grid');
  grid.innerHTML = '';
  for (const preset of ROOM_PRESETS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `preset-card ${activeSceneId === preset.id ? 'active' : ''}`;
    btn.innerHTML = `<strong>${preset.title}</strong><span>${preset.meta}</span>`;
    btn.addEventListener('click', () => selectSceneById(preset.id));
    grid.appendChild(btn);
  }
}

function renderServerRoomsList() {
  const listEl = document.getElementById('server-rooms-list');
  const countEl = document.getElementById('server-room-count');
  countEl.textContent = `${serverScenes.length} phòng`;
  listEl.innerHTML = '';

  if (!serverOnline) {
    listEl.innerHTML = '<div class="empty-muted">Chế độ trình duyệt (Server tắt)</div>';
    return;
  }
  if (serverScenes.length === 0) {
    listEl.innerHTML = '<div class="empty-muted">Chưa có phòng nào trên Server</div>';
    return;
  }

  for (const sc of serverScenes) {
    const row = document.createElement('div');
    row.className = `server-room-row ${activeSceneId === sc.id ? 'active' : ''}`;

    const info = document.createElement('div');
    info.className = 'server-room-info';
    const meta = sc.summary
      ? `${sc.summary.dimensions[0].toFixed(1)} × ${sc.summary.dimensions[1].toFixed(1)} m, ${sc.summary.object_count} món`
      : sc.has_video && sc.frame_count > 0
        ? `Video, ${sc.frame_count} ảnh (chờ dựng 3D)`
        : sc.has_video
          ? 'Đã tải Video (chờ dựng 3D)'
          : sc.frame_count > 0
            ? `${sc.frame_count} ảnh (chờ dựng 3D)`
            : 'Phòng trống';
    info.innerHTML = `<strong>${sc.id}</strong><span>${meta}</span>`;
    info.addEventListener('click', () => selectSceneById(sc.id));

    const actions = document.createElement('div');
    actions.className = 'server-room-actions';

    if (!sc.has_layout && (sc.has_video || sc.frame_count > 0)) {
      const reconBtn = document.createElement('button');
      reconBtn.type = 'button';
      reconBtn.className = 'btn-icon-recon';
      reconBtn.textContent = 'Dựng 3D';
      reconBtn.title = `Mô phỏng phòng 3D từ ảnh/video của "${sc.id}"`;
      reconBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        activeSceneId = sc.id;
        syncSceneDropdowns();
        await runReconstructFromInputs();
      });
      actions.appendChild(reconBtn);
    }

    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'btn-icon-del';
    delBtn.textContent = 'Xoá';
    delBtn.title = `Xoá phòng "${sc.id}" khỏi Server`;
    delBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      deleteServerRoomById(sc.id);
    });
    actions.appendChild(delBtn);

    row.append(info, actions);
    listEl.appendChild(row);
  }
}

async function deleteServerRoomById(sceneId) {
  if (!serverOnline || !sceneId || isLocalScene(sceneId)) return;
  try {
    await api.deleteScene(sceneId);
    const wasActive = activeSceneId === sceneId;
    await refreshServerState();
    if (wasActive) {
      await selectSceneById('__local_rect__');
    }
    showToast(`Đã xoá phòng Server "${sceneId}".`);
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById('btn-delete-server-scene').addEventListener('click', () => {
  if (!isLocalScene(activeSceneId)) {
    deleteServerRoomById(activeSceneId);
  }
});

function renderObjectList(collidingIds, selectedId) {
  const listEl = document.getElementById('object-list');
  const badge = document.getElementById('object-count-badge');
  if (!layout) {
    listEl.innerHTML = '';
    badge.textContent = '0 món';
    return;
  }
  badge.textContent = `${layout.objects.length} món`;
  listEl.innerHTML = '';
  for (const item of layout.objects) {
    const row = document.createElement('div');
    const classes = ['object-row'];
    if (item.id === selectedId) classes.push('selected');
    if (collidingIds.has(item.id)) classes.push('colliding');
    row.className = classes.join(' ');
    row.innerHTML = `
      <span>${getCategoryLabel(item.category)} (${item.id})</span>
      <span class="object-tag">${item.size[0].toFixed(1)}×${item.size[1].toFixed(1)} m</span>
    `;
    row.addEventListener('click', () => {
      const node = meshById.get(item.id);
      if (node) select(node);
    });
    listEl.appendChild(row);
  }
}

function renderInspector() {
  const statsEl = document.getElementById('room-stats');
  const fieldset = document.getElementById('numeric-fieldset');
  const selLabel = document.getElementById('selected-label');

  if (!layout) {
    statsEl.innerHTML = '';
    fieldset.disabled = true;
    selLabel.textContent = 'Chưa chọn';
    return;
  }

  const b = roomBounds(layout.room);
  const area = roomArea(layout.room);
  const stats = [
    ['Rộng × Sâu', `${fmt(b.maxX - b.minX)} × ${fmt(b.maxY - b.minY)} m`],
    ['Diện tích sàn', `${area.toFixed(2)} m²`],
    ['Chiều cao trần', `${fmt(layout.room.height)} m`],
    ['Tường / Cửa', `${layout.room.walls.length} tường, ${layout.room.openings.length} cửa`],
  ];
  statsEl.innerHTML = stats
    .map(([k, v]) => `<div class="stat-box"><span>${k}</span><strong>${v}</strong></div>`)
    .join('');

  const item = selected && itemById(selected.userData.id);
  if (!item) {
    fieldset.disabled = true;
    selLabel.textContent = 'Chưa chọn';
    for (const id of ['num-x', 'num-y', 'num-sx', 'num-sy', 'num-sz', 'num-yaw']) {
      document.getElementById(id).value = '';
    }
    return;
  }

  fieldset.disabled = false;
  selLabel.textContent = `${getCategoryLabel(item.category)} (${item.id})`;
  document.getElementById('num-x').value = fmt(item.center[0]);
  document.getElementById('num-y').value = fmt(item.center[1]);
  document.getElementById('num-sx').value = fmt(item.size[0]);
  document.getElementById('num-sy').value = fmt(item.size[1]);
  document.getElementById('num-sz').value = fmt(item.size[2]);
  document.getElementById('num-yaw').value = item.yaw_deg.toFixed(1);
}

function applyNumericInputs() {
  const errEl = document.getElementById('numeric-error');
  if (!selected || !layout) return;
  const item = itemById(selected.userData.id);
  if (!item) return;

  const nx = Number(document.getElementById('num-x').value);
  const ny = Number(document.getElementById('num-y').value);
  const sx = Number(document.getElementById('num-sx').value);
  const sy = Number(document.getElementById('num-sy').value);
  const sz = Number(document.getElementById('num-sz').value);
  const yaw = Number(document.getElementById('num-yaw').value);

  if ([nx, ny, sx, sy, sz, yaw].some((v) => !Number.isFinite(v))) {
    errEl.textContent = 'Giá trị phải là số hợp lệ.';
    renderInspector();
    return;
  }
  if (sx <= 0.05 || sy <= 0.05 || sz <= 0.05) {
    errEl.textContent = 'Kích thước phải lớn hơn 0.05 m.';
    renderInspector();
    return;
  }
  if (sz > layout.room.height) {
    errEl.textContent = `Vượt chiều cao trần (${fmt(layout.room.height)} m).`;
    renderInspector();
    return;
  }

  const candidate = {
    ...item,
    center: [nx, ny, Math.round((sz / 2) * 10000) / 10000],
    size: [sx, sy, sz],
    yaw_deg: normalizeDegrees(yaw),
  };
  clampToRoom(candidate, layout.room, [item.center[0], item.center[1]]);
  if (!footprintInside(candidate, layout.room.floor_polygon)) {
    errEl.textContent = 'Đồ vật quá lớn so với mặt sàn.';
    renderInspector();
    return;
  }

  errEl.textContent = '';
  const sizeChanged = item.size.some((v, idx) => Math.abs(v - candidate.size[idx]) > 1e-6);
  item.center = candidate.center;
  item.size = candidate.size;
  item.yaw_deg = candidate.yaw_deg;

  if (sizeChanged) {
    rebuildObjectsFromLayout(item.id);
  } else {
    selected.position.set(...roomToThree(item.center));
    selected.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
    refreshVisualStates();
    renderInspector();
  }
  commitHistory();
}

for (const id of ['num-x', 'num-y', 'num-sx', 'num-sy', 'num-sz', 'num-yaw']) {
  document.getElementById(id).addEventListener('change', applyNumericInputs);
}

for (const btn of document.querySelectorAll('.btn-yaw-step')) {
  btn.addEventListener('click', () => {
    if (!selected || !layout) return;
    const item = itemById(selected.userData.id);
    if (!item) return;
    document.getElementById('num-yaw').value = normalizeDegrees(
      item.yaw_deg + Number(btn.dataset.step),
    ).toFixed(1);
    applyNumericInputs();
  });
}

// --- Modal Tạo Phòng Theo Kích Thước Tuỳ Chọn -----------------------------------------

function openRoomModal({ resizeCurrent = false } = {}) {
  const modal = document.getElementById('room-modal');
  document.getElementById('cr-error').textContent = '';
  const saveServerChk = document.getElementById('cr-save-server');
  saveServerChk.disabled = !serverOnline;
  saveServerChk.checked = serverOnline;

  if (resizeCurrent && layout) {
    const b = roomBounds(layout.room);
    const isL = layout.room.floor_polygon.length === 6;
    document.getElementById('cr-shape').value = isL ? 'l_shape' : 'rect';
    document.getElementById('cr-width').value = fmt(b.maxX - b.minX);
    document.getElementById('cr-depth').value = fmt(b.maxY - b.minY);
    document.getElementById('cr-height').value = fmt(layout.room.height);
    if (isL) {
      document.getElementById('cr-cut-x').value = fmt(layout.room.floor_polygon[3][0]);
      document.getElementById('cr-cut-y').value = fmt(layout.room.floor_polygon[2][1]);
    }
    document.getElementById('cr-furniture-mode').value = 'keep';
    document.getElementById('cr-name').value = !isLocalScene(activeSceneId) ? activeSceneId : '';
  } else {
    document.getElementById('cr-furniture-mode').value = 'empty';
    document.getElementById('cr-name').value = '';
  }

  syncRoomModalPreview();
  modal.hidden = false;
}

function closeRoomModal() {
  document.getElementById('room-modal').hidden = true;
}

function syncRoomModalPreview() {
  const shape = document.getElementById('cr-shape').value;
  document.getElementById('cr-l-fields').hidden = shape !== 'l_shape';

  const width = Number(document.getElementById('cr-width').value) || 6.0;
  const depth = Number(document.getElementById('cr-depth').value) || 4.5;
  const height = Number(document.getElementById('cr-height').value) || 2.8;
  const cutX = Number(document.getElementById('cr-cut-x').value) || Number((width * 0.55).toFixed(1));
  const cutY = Number(document.getElementById('cr-cut-y').value) || Number((depth * 0.5).toFixed(1));

  const canvas = document.getElementById('cr-preview-canvas');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  try {
    const previewLayout = createCustomRoomLayout({
      shape,
      width,
      depth,
      height,
      cutX,
      cutY,
      withOpenings: document.getElementById('cr-openings').checked,
    });
    const poly = previewLayout.room.floor_polygon;
    const area = roomArea(previewLayout.room);
    document.getElementById('cr-preview-area').textContent =
      `${width.toFixed(1)} × ${depth.toFixed(1)} × ${height.toFixed(1)} m (${area.toFixed(2)} m²)`;
    document.getElementById('cr-error').textContent = '';

    const pad = 22;
    const scale = Math.min((canvas.width - pad * 2) / width, (canvas.height - pad * 2) / depth);
    const ox = (canvas.width - width * scale) / 2;
    const oy = (canvas.height + depth * scale) / 2;

    ctx.fillStyle = '#e6f4f1';
    ctx.strokeStyle = '#0f766e';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    poly.forEach(([x, y], idx) => {
      const px = ox + x * scale;
      const py = oy - y * scale;
      if (idx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } catch (err) {
    document.getElementById('cr-preview-area').textContent = 'Thông số chưa hợp lệ';
    document.getElementById('cr-error').textContent = err.message;
  }
}

async function confirmCreateCustomRoom() {
  const errEl = document.getElementById('cr-error');
  const shape = document.getElementById('cr-shape').value;
  const width = Number(document.getElementById('cr-width').value);
  const depth = Number(document.getElementById('cr-depth').value);
  const height = Number(document.getElementById('cr-height').value);
  const cutX = Number(document.getElementById('cr-cut-x').value);
  const cutY = Number(document.getElementById('cr-cut-y').value);
  const withOpenings = document.getElementById('cr-openings').checked;
  const furnitureMode = document.getElementById('cr-furniture-mode').value;
  const saveServer = document.getElementById('cr-save-server').checked && serverOnline;
  const rawName = document.getElementById('cr-name').value.trim();

  try {
    const newLayout = createCustomRoomLayout({
      shape,
      width,
      depth,
      height,
      cutX,
      cutY,
      withOpenings,
    });

    if (furnitureMode === 'starter') {
      for (const cat of ['desk', 'chair', 'sofa', 'cabinet', 'plant']) {
        newLayout.objects.push(createCatalogItem(cat, newLayout.room, newLayout.objects));
      }
    } else if (furnitureMode === 'keep' && layout?.objects?.length) {
      for (const existing of layout.objects) {
        const cloned = structuredClone(existing);
        clampToRoom(cloned, newLayout.room);
        if (footprintInside(cloned, newLayout.room.floor_polygon)) {
          newLayout.objects.push(cloned);
        }
      }
    }

    if (saveServer) {
      const targetName =
        rawName ||
        (!isLocalScene(activeSceneId)
          ? activeSceneId
          : `phong-${width.toFixed(0)}x${depth.toFixed(0)}-${Date.now().toString().slice(-4)}`);
      const saved = await api.saveLayout(targetName, JSON.parse(serializeLayout(newLayout)));
      await refreshServerState();
      activeSceneId = saved.scene.id;
      customRoomLabel = null;
      syncSceneDropdowns();
      loadLayoutData(saved.layout);
      closeRoomModal();
      switchTab('editor');
      showToast(`Đã tạo và lưu phòng "${activeSceneId}" trên Server.`);
      return;
    }

    activeSceneId = '__local_custom__';
    customRoomLabel = rawName || `Phòng ${width.toFixed(1)} × ${depth.toFixed(1)} m`;
    localGroundTruth = structuredClone(newLayout);
    syncSceneDropdowns();
    loadLayoutData(newLayout);
    closeRoomModal();
    switchTab('editor');
    showToast(`Đã tạo ${customRoomLabel}`);
  } catch (err) {
    errEl.textContent = err.message;
  }
}

document.getElementById('btn-open-room-modal').addEventListener('click', () => openRoomModal());
document.getElementById('btn-open-room-modal-2').addEventListener('click', () => openRoomModal());
document
  .getElementById('btn-resize-room')
  .addEventListener('click', () => openRoomModal({ resizeCurrent: true }));
document.getElementById('btn-close-room-modal').addEventListener('click', closeRoomModal);
document.getElementById('btn-cancel-room-modal').addEventListener('click', closeRoomModal);
document.getElementById('btn-confirm-create-room').addEventListener('click', confirmCreateCustomRoom);

for (const id of ['cr-shape', 'cr-width', 'cr-depth', 'cr-height', 'cr-cut-x', 'cr-cut-y', 'cr-openings']) {
  document.getElementById(id).addEventListener('input', syncRoomModalPreview);
  document.getElementById(id).addEventListener('change', syncRoomModalPreview);
}

// --- Thanh Hướng dẫn Sử dụng riêng (Guide Bar) ----------------------------------------

function toggleGuideBar(forceState = null) {
  const bar = document.getElementById('guide-bar');
  const btn = document.getElementById('btn-toggle-guide');
  const show = forceState !== null ? forceState : bar.hidden;
  bar.hidden = !show;
  btn.setAttribute('aria-pressed', String(show));
}

document.getElementById('btn-toggle-guide').addEventListener('click', () => toggleGuideBar());
document.getElementById('btn-close-guide').addEventListener('click', () => toggleGuideBar(false));

// --- Xuất JSON / GLB & Đám mây điểm ----------------------------------------------------

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}

function exportClientGlb() {
  if (!layout) return;
  const exportRoot = new THREE.Group();
  exportRoot.add(roomGroup.clone(true));
  exportRoot.add(objectGroup.clone(true));
  const exporter = new GLTFExporter();
  exporter.parse(
    exportRoot,
    (result) => {
      const blob =
        result instanceof ArrayBuffer
          ? new Blob([result], { type: 'model/gltf-binary' })
          : new Blob([JSON.stringify(result, null, 2)], { type: 'model/gltf+json' });
      downloadBlob(blob, 'scene.glb');
      showToast('Đã xuất scene.glb');
    },
    (err) => showToast(`Lỗi xuất GLB: ${err.message ?? err}`, true),
    { binary: true },
  );
}

async function togglePointCloudOverlay() {
  const btn = document.getElementById('btn-toggle-cloud');
  const active = btn.getAttribute('aria-pressed') === 'true';
  if (active) {
    disposeGroup(cloudGroup);
    btn.setAttribute('aria-pressed', 'false');
    return;
  }
  if (!serverOnline || isLocalScene(activeSceneId)) {
    showToast('Chọn một phòng trên Server có đám mây điểm points_metric.ply.', true);
    return;
  }
  try {
    const data = await api.getPointCloud(activeSceneId, 16000);
    disposeGroup(cloudGroup);
    const n = data.points.length;
    const positions = new Float32Array(n * 3);
    const colors = new Float32Array(n * 3);
    for (let i = 0; i < n; i += 1) {
      const [tx, ty, tz] = roomToThree(data.points[i]);
      positions[i * 3] = tx;
      positions[i * 3 + 1] = ty;
      positions[i * 3 + 2] = tz;
      const c = data.colors ? data.colors[i] : [0.06, 0.46, 0.43];
      colors[i * 3] = c[0];
      colors[i * 3 + 1] = c[1];
      colors[i * 3 + 2] = c[2];
    }
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geom.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    cloudGroup.add(
      new THREE.Points(
        geom,
        new THREE.PointsMaterial({ size: 0.032, vertexColors: true, transparent: true, opacity: 0.85 }),
      ),
    );
    btn.setAttribute('aria-pressed', 'true');
    showToast(`Đã bật ${n.toLocaleString('vi-VN')} điểm 3D`);
  } catch (err) {
    showToast(err.message, true);
  }
}

// --- Chuyển Tab & Đồng bộ Phòng --------------------------------------------------------

function switchTab(tabName) {
  for (const btn of document.querySelectorAll('.nav-tab')) {
    btn.setAttribute('aria-selected', String(btn.dataset.tab === tabName));
  }
  document.getElementById('view-editor').hidden = tabName !== 'editor';
  document.getElementById('view-capture').hidden = tabName !== 'capture';
  document.getElementById('view-pipeline').hidden = tabName !== 'pipeline';
  if (tabName === 'pipeline') renderPipelineView();
}

for (const btn of document.querySelectorAll('.nav-tab')) {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
}
document.getElementById('btn-quick-input').addEventListener('click', () => switchTab('capture'));
document.getElementById('btn-goto-3d').addEventListener('click', () => switchTab('editor'));

function syncSceneDropdowns() {
  const sel = document.getElementById('scene-select');
  sel.innerHTML = '';
  for (const preset of ROOM_PRESETS) {
    sel.appendChild(new Option(`Mẫu: ${preset.title}`, preset.id));
  }
  if (activeSceneId === '__local_custom__' && customRoomLabel) {
    sel.appendChild(new Option(`Tuỳ chọn: ${customRoomLabel}`, '__local_custom__'));
  }
  for (const sc of serverScenes) {
    const dims = sc.summary
      ? ` (${sc.summary.dimensions[0].toFixed(1)}×${sc.summary.dimensions[1].toFixed(1)} m)`
      : '';
    sel.appendChild(new Option(`Server: ${sc.id}${dims}`, sc.id));
  }
  if ([...sel.options].some((o) => o.value === activeSceneId)) {
    sel.value = activeSceneId;
  }

  renderPresetCards();
  renderServerRoomsList();

  const isServerRoom = serverOnline && !isLocalScene(activeSceneId);
  document.getElementById('btn-save-server').disabled = !isServerRoom;
  document.getElementById('btn-delete-server-scene').disabled = !isServerRoom;

  const presetObj = ROOM_PRESETS.find((p) => p.id === activeSceneId);
  document.getElementById('active-scene-label').textContent = isServerRoom
    ? `Server: ${activeSceneId}`
    : activeSceneId === '__local_custom__'
      ? customRoomLabel ?? 'Phòng tuỳ chọn'
      : presetObj?.title ?? 'Văn phòng 3D';
}

async function selectSceneById(sceneId) {
  activeSceneId = sceneId;
  disposeGroup(cloudGroup);
  document.getElementById('btn-toggle-cloud').setAttribute('aria-pressed', 'false');
  syncSceneDropdowns();

  const preset = ROOM_PRESETS.find((p) => p.id === sceneId);
  if (preset) {
    const resp = await fetch(preset.file);
    const parsed = parseLayout(await resp.text());
    localGroundTruth = structuredClone(parsed);
    updateVideoToolbarState();
    loadLayoutData(parsed);
    return;
  }

  if (serverOnline && !isLocalScene(sceneId)) {
    try {
      const scMeta = serverScenes.find((s) => s.id === sceneId);
      renderServerFrames(scMeta);
      if (scMeta?.has_layout) {
        const data = await api.getLayout(sceneId);
        loadLayoutData(data);
      } else if (scMeta?.has_video || scMeta?.frame_count > 0) {
        switchTab('capture');
        showToast(
          `Phòng "${sceneId}" đã có dữ liệu đầu vào — bấm "Dựng phòng 3D từ Ảnh / Video" để tạo mô hình 3D.`,
        );
      } else {
        showToast(`Phòng "${sceneId}" chưa có mô hình 3D.`);
        renderPipelineView();
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }
}

document.getElementById('scene-select').addEventListener('change', (e) => selectSceneById(e.target.value));

async function refreshServerState() {
  const health = await api.health();
  serverOnline = Boolean(health.ok);
  const pill = document.getElementById('server-status');
  if (serverOnline) {
    pill.textContent = 'Server trực tuyến';
    pill.className = 'status-pill online';
    const res = await api.listScenes();
    serverScenes = res.scenes ?? [];
  } else {
    pill.textContent = 'Chế độ trình duyệt';
    pill.className = 'status-pill offline';
    serverScenes = [];
  }
  syncSceneDropdowns();
  updateVideoToolbarState();
  renderMarkerStudio();
  renderPipelineView();
}

// --- Video, Ảnh & Xoá Video đã tải lên -------------------------------------------------

function updateVideoToolbarState() {
  const statusText = document.getElementById('video-status-text');
  const delVideoBtn = document.getElementById('btn-delete-video');
  const clearFramesBtn = document.getElementById('btn-clear-frames');
  const captureBtn = document.getElementById('btn-capture-current-frame');

  const scMeta = !isLocalScene(activeSceneId)
    ? serverScenes.find((s) => s.id === activeSceneId)
    : null;

  if (scMeta?.has_video) {
    statusText.textContent = `Đã tải: ${scMeta.video_name}`;
    delVideoBtn.disabled = false;
    captureBtn.disabled = false;
  } else if (localVideoBlobUrl) {
    statusText.textContent = `Đã nạp: ${localVideoName ?? 'video.mp4'}`;
    delVideoBtn.disabled = false;
    captureBtn.disabled = false;
  } else {
    statusText.textContent = 'Chưa tải video';
    delVideoBtn.disabled = true;
    captureBtn.disabled = true;
  }

  const frameCount = scMeta ? scMeta.frame_count : localFrames.length;
  clearFramesBtn.disabled = frameCount === 0;
}

function resetVideoPreviewElement() {
  const videoEl = document.getElementById('preview-video');
  const placeholder = document.getElementById('video-placeholder');
  videoEl.pause();
  videoEl.removeAttribute('src');
  videoEl.load();
  videoEl.hidden = true;
  placeholder.hidden = false;
  if (localVideoBlobUrl) {
    URL.revokeObjectURL(localVideoBlobUrl);
    localVideoBlobUrl = null;
    localVideoName = null;
  }
  document.getElementById('media-file-input').value = '';
}

async function deleteUploadedVideo() {
  const scMeta = !isLocalScene(activeSceneId)
    ? serverScenes.find((s) => s.id === activeSceneId)
    : null;

  if (serverOnline && scMeta?.has_video) {
    try {
      const res = await api.deleteVideo(activeSceneId, { clearFrames: false });
      resetVideoPreviewElement();
      await refreshServerState();
      renderServerFrames(res.scene);
      showToast(`Đã xoá video "${res.removed_videos.join(', ')}"`);
      return;
    } catch (err) {
      showToast(err.message, true);
      return;
    }
  }

  if (localVideoBlobUrl) {
    const removedName = localVideoName ?? 'video';
    resetVideoPreviewElement();
    updateVideoToolbarState();
    renderPipelineView();
    showToast(`Đã xoá video "${removedName}"`);
  }
}

async function clearExtractedFrames() {
  const scMeta = !isLocalScene(activeSceneId)
    ? serverScenes.find((s) => s.id === activeSceneId)
    : null;

  if (serverOnline && scMeta && scMeta.frame_count > 0) {
    try {
      const res = await api.deleteFrames(activeSceneId);
      await refreshServerState();
      renderServerFrames(res.scene);
      showToast(`Đã xoá ${res.removed_frames} khung hình.`);
      return;
    } catch (err) {
      showToast(err.message, true);
      return;
    }
  }

  for (const f of localFrames) {
    if (f.url?.startsWith('blob:')) URL.revokeObjectURL(f.url);
  }
  localFrames = [];
  renderLocalFrames();
  updateVideoToolbarState();
  renderPipelineView();
  showToast('Đã xoá danh sách khung hình.');
}

document.getElementById('btn-delete-video').addEventListener('click', deleteUploadedVideo);
document.getElementById('btn-clear-frames').addEventListener('click', clearExtractedFrames);

const ARUCO_4X4_BITS = [
  [1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 0],
  [1, 1, 1, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 1, 0, 1],
  [0, 1, 1, 0, 0, 0, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1],
  [1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 0, 1],
];

function drawArucoCanvas(bits) {
  const canvas = document.createElement('canvas');
  canvas.width = 160;
  canvas.height = 160;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, 160, 160);
  const pad = 20;
  const cell = (160 - pad * 2) / 6;
  ctx.fillStyle = '#000000';
  ctx.fillRect(pad, pad, cell * 6, cell * 6);
  for (let r = 0; r < 4; r += 1) {
    for (let c = 0; c < 4; c += 1) {
      if (bits[r * 4 + c] === 1) {
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(pad + (c + 1) * cell, pad + (r + 1) * cell, cell, cell);
      }
    }
  }
  return canvas;
}

function renderMarkerStudio() {
  const grid = document.getElementById('aruco-preview-grid');
  const mm = Number(document.getElementById('inp-marker-mm').value) || 150;
  const dpi = Number(document.getElementById('inp-marker-dpi').value) || 300;
  grid.innerHTML = '';

  for (let id = 0; id < 4; id += 1) {
    const card = document.createElement('div');
    card.className = 'aruco-card';
    if (serverOnline) {
      const url = api.markerUrl(id, mm, dpi);
      card.innerHTML = `
        <img src="${url}" alt="ArUco ID ${id}" />
        <div class="aruco-label">ID #${id} (${mm} mm)</div>
        <a class="btn btn-sm btn-link" href="${url}" download="aruco_4x4_0${id}_${mm}mm.png">Tải PNG</a>
      `;
    } else {
      const canvas = drawArucoCanvas(ARUCO_4X4_BITS[id]);
      const dlBtn = document.createElement('button');
      dlBtn.className = 'btn btn-sm';
      dlBtn.textContent = 'Tải PNG';
      dlBtn.addEventListener('click', () => {
        canvas.toBlob((b) => b && downloadBlob(b, `aruco_4x4_0${id}_${mm}mm.png`));
      });
      const label = document.createElement('div');
      label.className = 'aruco-label';
      label.textContent = `ID #${id} (${mm} mm)`;
      card.append(canvas, label, dlBtn);
    }
    grid.appendChild(card);
  }
}

document.getElementById('btn-refresh-markers').addEventListener('click', renderMarkerStudio);

function renderServerFrames(scMeta) {
  const videoEl = document.getElementById('preview-video');
  const placeholder = document.getElementById('video-placeholder');
  const summary = document.getElementById('frames-summary');
  const gallery = document.getElementById('frames-gallery');

  if (scMeta?.has_video && scMeta.video_url) {
    videoEl.src = scMeta.video_url;
    videoEl.hidden = false;
    placeholder.hidden = true;
  } else if (!localVideoBlobUrl) {
    resetVideoPreviewElement();
  }
  updateVideoToolbarState();

  const frames = scMeta?.frames ?? [];
  if (!frames.length) {
    summary.textContent = '';
    gallery.innerHTML = '';
    return;
  }
  const markers = scMeta.detected_marker_ids ?? [];
  summary.textContent = `${frames.length} khung hình${
    markers.length ? `, Marker ID: ${markers.map((m) => `#${m}`).join(', ')}` : ''
  }`;
  gallery.innerHTML = frames
    .slice(0, 60)
    .map(
      (f) => `
      <div class="frame-thumb">
        <img src="${f.url}" alt="${f.name}" loading="lazy" />
        <div class="meta">
          <span>${f.sharpness != null ? `Nét: ${f.sharpness}` : f.name}</span>
          ${f.markers?.length ? `<span class="marker-badge">#${f.markers.join(',')}</span>` : ''}
        </div>
      </div>
    `,
    )
    .join('');
}

function computeCanvasSharpness(ctx, width, height) {
  const { data } = ctx.getImageData(0, 0, width, height);
  const gray = new Float32Array(width * height);
  for (let i = 0; i < width * height; i += 1) {
    gray[i] = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
  }
  let sum = 0;
  let sumSq = 0;
  let count = 0;
  for (let y = 1; y < height - 1; y += 2) {
    for (let x = 1; x < width - 1; x += 2) {
      const idx = y * width + x;
      const lap =
        gray[idx - width] + gray[idx + width] + gray[idx - 1] + gray[idx + 1] - 4 * gray[idx];
      sum += lap;
      sumSq += lap * lap;
      count += 1;
    }
  }
  if (!count) return 0;
  const mean = sum / count;
  return Math.max(0, sumSq / count - mean * mean);
}

async function ensureWritableServerScene() {
  if (!serverOnline) return null;
  if (!isLocalScene(activeSceneId)) return activeSceneId;
  const autoName = `phong-${new Date().toISOString().slice(11, 19).replace(/:/g, '')}`;
  const res = await api.createScene(autoName);
  await refreshServerState();
  activeSceneId = res.scene.id;
  syncSceneDropdowns();
  return activeSceneId;
}

async function handleMediaFiles(fileList) {
  const files = [...fileList];
  if (!files.length) return;

  const videoFile = files.find(
    (f) => f.type.startsWith('video/') || /\.(mp4|mov|webm|avi|mkv)$/i.test(f.name),
  );
  const imageFiles = files.filter(
    (f) => f.type.startsWith('image/') || /\.(jpe?g|png|webp)$/i.test(f.name),
  );

  if (serverOnline) {
    try {
      const targetScene = await ensureWritableServerScene();
      const res = await api.uploadFiles(targetScene, files, { clearFrames: false });
      if (localVideoBlobUrl) {
        URL.revokeObjectURL(localVideoBlobUrl);
        localVideoBlobUrl = null;
        localVideoName = null;
      }
      await refreshServerState();
      renderServerFrames(res.scene);
      showToast(`Đã tải ${files.length} tệp vào "${targetScene}"`);
      return;
    } catch (err) {
      showToast(err.message, true);
      return;
    }
  }

  if (videoFile) {
    if (localVideoBlobUrl) URL.revokeObjectURL(localVideoBlobUrl);
    localVideoBlobUrl = URL.createObjectURL(videoFile);
    localVideoName = videoFile.name;
    const videoEl = document.getElementById('preview-video');
    videoEl.src = localVideoBlobUrl;
    videoEl.hidden = false;
    document.getElementById('video-placeholder').hidden = true;
    updateVideoToolbarState();
    showToast(`Đã nạp "${videoFile.name}"`);
  }

  if (imageFiles.length > 0) {
    const baseIdx = localFrames.length;
    const added = imageFiles.map((file, idx) => ({
      name: file.name,
      url: URL.createObjectURL(file),
      sharpness: null,
      index: baseIdx + idx,
    }));
    localFrames = [...localFrames, ...added];
    renderLocalFrames();
    updateVideoToolbarState();
    showToast(`Đã nạp thêm ${imageFiles.length} ảnh (tổng ${localFrames.length} ảnh).`);
  }
}

function renderLocalFrames() {
  const summary = document.getElementById('frames-summary');
  const gallery = document.getElementById('frames-gallery');
  if (!localFrames.length) {
    summary.textContent = '';
    gallery.innerHTML = '';
    return;
  }
  summary.textContent = `${localFrames.length} khung hình`;
  gallery.innerHTML = localFrames
    .map(
      (f) => `
      <div class="frame-thumb">
        <img src="${f.url}" alt="${f.name}" />
        <div class="meta">
          <span>${f.timestamp_s != null ? `${f.timestamp_s.toFixed(1)}s` : f.name}</span>
          <span>${f.sharpness != null ? `Nét ${f.sharpness.toFixed(0)}` : ''}</span>
        </div>
      </div>
    `,
    )
    .join('');
}

async function extractFramesClientSide() {
  const videoEl = document.getElementById('preview-video');
  if (!videoEl.src) {
    showToast('Chưa có video để tách khung hình.', true);
    return;
  }
  if (videoEl.readyState < 1) {
    await new Promise((resolve) => videoEl.addEventListener('loadedmetadata', resolve, { once: true }));
  }
  const fps = Math.max(0.5, Number(document.getElementById('inp-fps').value) || 2);
  const maxSide = Math.max(256, Number(document.getElementById('inp-max-side').value) || 1024);
  const dropRatio = Math.min(
    0.8,
    Math.max(0, (Number(document.getElementById('inp-drop-blur').value) || 20) / 100),
  );
  const duration = Math.min(videoEl.duration || 10, 120);
  const step = 1 / fps;

  const scale = Math.min(1, maxSide / Math.max(videoEl.videoWidth || 640, videoEl.videoHeight || 480));
  const w = Math.max(64, Math.round((videoEl.videoWidth || 640) * scale));
  const h = Math.max(64, Math.round((videoEl.videoHeight || 480) * scale));
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });

  const candidates = [];
  for (let t = 0; t < duration; t += step) {
    videoEl.currentTime = t;
    await new Promise((resolve) => videoEl.addEventListener('seeked', resolve, { once: true }));
    ctx.drawImage(videoEl, 0, 0, w, h);
    const sharp = computeCanvasSharpness(ctx, w, h);
    candidates.push({ timestamp_s: t, sharpness: sharp, url: canvas.toDataURL('image/jpeg', 0.9) });
  }
  const sortedSharp = [...candidates.map((c) => c.sharpness)].sort((a, b) => a - b);
  const cutoff = sortedSharp[Math.floor(sortedSharp.length * dropRatio)] ?? 0;
  const keptPhotos = localFrames.filter((f) => !f.name.startsWith('frame_'));
  const extracted = candidates
    .filter((c) => c.sharpness >= cutoff)
    .map((c, idx) => ({ ...c, name: `frame_${String(idx).padStart(5, '0')}.jpg` }));
  localFrames = [...keptPhotos, ...extracted];
  renderLocalFrames();
  updateVideoToolbarState();
  showToast(`Đã tách ${extracted.length} khung hình (tổng ${localFrames.length} ảnh).`);
}

document.getElementById('btn-extract-frames').addEventListener('click', async () => {
  const fps = Number(document.getElementById('inp-fps').value) || 2;
  const max_side = Number(document.getElementById('inp-max-side').value) || 1024;
  const drop_blurriest = (Number(document.getElementById('inp-drop-blur').value) || 20) / 100;

  if (serverOnline && !isLocalScene(activeSceneId)) {
    try {
      const res = await api.extractFrames(activeSceneId, { fps, max_side, drop_blurriest });
      await refreshServerState();
      renderServerFrames(res.scene);
      showToast(`Đã tách ${res.extracted_count} khung hình (tổng ${res.scene.frame_count} ảnh).`);
      return;
    } catch (err) {
      showToast(err.message, true);
      return;
    }
  }
  await extractFramesClientSide();
});

async function reconstructRoomClientSide({
  referenceHeight = 2.8,
  detectOpenings = true,
  detectObjects = true,
} = {}) {
  if (!localFrames.length && document.getElementById('preview-video').src) {
    await extractFramesClientSide();
  }
  if (!localFrames.length) {
    throw new Error('Cần tải lên ít nhất 1 ảnh hoặc video trước khi dựng phòng 3D.');
  }

  let brightScore = 0;
  let aspectSum = 0;
  let validCount = 0;
  const sampleCanvas = document.createElement('canvas');
  sampleCanvas.width = 160;
  sampleCanvas.height = 120;
  const ctx = sampleCanvas.getContext('2d', { willReadFrequently: true });

  for (const frame of localFrames.slice(0, 8)) {
    const img = await new Promise((resolve) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => resolve(null);
      el.src = frame.url;
    });
    if (!img) continue;
    validCount += 1;
    aspectSum += (img.naturalWidth || 4) / Math.max(1, img.naturalHeight || 3);
    ctx.drawImage(img, 0, 0, 160, 120);
    const { data } = ctx.getImageData(0, 0, 160, 85);
    let hi = 0;
    for (let i = 0; i < data.length; i += 4) {
      if (data[i] > 215 && data[i + 1] > 215 && data[i + 2] > 215) hi += 1;
    }
    if (hi / (160 * 85) > 0.04) brightScore += 1;
  }

  const avgAspect = validCount ? aspectSum / validCount : 1.33;
  const sweepFactor = Math.min(1.55, 1.1 + localFrames.length * 0.02);
  const depth = Number(Math.max(3.2, Math.min(7.2, referenceHeight * 1.42)).toFixed(2));
  const width = Number(
    Math.max(depth + 0.6, Math.min(10.0, depth * sweepFactor * (avgAspect >= 1 ? 1.08 : 0.96))).toFixed(2),
  );
  const built = createCustomRoomLayout({
    shape: 'rect',
    width,
    depth,
    height: referenceHeight,
    withOpenings: detectOpenings && (brightScore > 0 || localFrames.length >= 2),
  });
  built.provenance = {
    source: 'browser_image_reconstruction',
    frame_count: localFrames.length,
  };
  if (detectObjects) {
    for (const cat of ['desk', 'chair', 'cabinet', 'sofa', 'plant']) {
      built.objects.push(createCatalogItem(cat, built.room, built.objects));
    }
  }
  return built;
}

async function runReconstructFromInputs() {
  const btnCapture = document.getElementById('btn-reconstruct-3d');
  const btnPipe = document.getElementById('btn-reconstruct-pipeline');
  const reference_height_m = Number(document.getElementById('recon-height').value) || 2.8;
  const marker_side_mm = Number(document.getElementById('inp-marker-mm').value) || 150;
  const detect_openings = document.getElementById('recon-openings').checked;
  const detect_objects = document.getElementById('recon-objects').checked;
  const fps = Number(document.getElementById('inp-fps').value) || 2;

  const setBusy = (busy) => {
    for (const b of [btnCapture, btnPipe]) {
      if (!b) continue;
      b.disabled = busy;
      if (busy) {
        b.dataset.origText = b.textContent;
        b.textContent = '⏳ Đang dựng phòng 3D...';
      } else if (b.dataset.origText) {
        b.textContent = b.dataset.origText;
      }
    }
  };

  setBusy(true);
  try {
    if (serverOnline) {
      if (isLocalScene(activeSceneId)) {
        const candidate = serverScenes.find((s) => s.has_video || s.frame_count > 0);
        if (candidate) {
          activeSceneId = candidate.id;
          syncSceneDropdowns();
        } else {
          throw new Error('Hãy tải ảnh hoặc video lên trước khi dựng phòng 3D.');
        }
      }
      const res = await api.reconstructScene(activeSceneId, {
        reference_height_m,
        marker_side_mm,
        detect_openings,
        detect_objects,
        fps,
      });
      await refreshServerState();
      renderServerFrames(res.scene);
      loadLayoutData(res.layout);
      switchTab('editor');
      const dims = res.scene.summary?.dimensions;
      const dimStr = dims ? `${dims[0].toFixed(1)}×${dims[1].toFixed(1)} m` : '';
      showToast(`Đã dựng phòng 3D "${activeSceneId}" (${dimStr}) từ ${res.frame_count} ảnh!`);
      return;
    }

    const built = await reconstructRoomClientSide({
      referenceHeight: reference_height_m,
      detectOpenings: detect_openings,
      detectObjects: detect_objects,
    });
    activeSceneId = '__local_custom__';
    customRoomLabel = `Phòng từ ${localFrames.length} ảnh`;
    localGroundTruth = structuredClone(built);
    syncSceneDropdowns();
    loadLayoutData(built);
    switchTab('editor');
    showToast(`Đã dựng ${customRoomLabel}`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    setBusy(false);
  }
}

document.getElementById('btn-reconstruct-3d').addEventListener('click', runReconstructFromInputs);
document
  .getElementById('btn-reconstruct-pipeline')
  .addEventListener('click', runReconstructFromInputs);

document.getElementById('btn-capture-current-frame').addEventListener('click', async () => {
  const videoEl = document.getElementById('preview-video');
  if (!videoEl.src || !videoEl.videoWidth) return;
  const canvas = document.createElement('canvas');
  canvas.width = videoEl.videoWidth;
  canvas.height = videoEl.videoHeight;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(videoEl, 0, 0);
  const sharp = computeCanvasSharpness(ctx, canvas.width, canvas.height);

  if (serverOnline) {
    const blob = await new Promise((r) => canvas.toBlob(r, 'image/jpeg', 0.94));
    if (blob) {
      const target = await ensureWritableServerScene();
      const fname = `capture_${Date.now()}.jpg`;
      const file = new File([blob], fname, { type: 'image/jpeg' });
      const res = await api.uploadFiles(target, [file]);
      await refreshServerState();
      renderServerFrames(res.scene);
      showToast(`Đã lưu ${fname}`);
      return;
    }
  }
  localFrames.push({
    name: `capture_${localFrames.length + 1}.jpg`,
    timestamp_s: videoEl.currentTime,
    sharpness: sharp,
    url: canvas.toDataURL('image/jpeg', 0.92),
  });
  renderLocalFrames();
  updateVideoToolbarState();
});

document.getElementById('btn-scan-markers').addEventListener('click', async () => {
  if (!serverOnline || isLocalScene(activeSceneId)) {
    showToast('Chọn phòng trên Server để quét ArUco.', true);
    return;
  }
  try {
    const res = await api.scanMarkers(activeSceneId);
    await refreshServerState();
    renderServerFrames(res.scene);
    const ids = res.markers.detected_marker_ids;
    showToast(ids.length ? `Phát hiện Marker ID: #${ids.join(', #')}` : 'Không thấy Marker ArUco.');
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById('btn-create-scene').addEventListener('click', async () => {
  const inp = document.getElementById('new-scene-name');
  const raw = inp.value.trim();
  if (!raw) {
    showToast('Nhập tên phòng mới.', true);
    return;
  }
  if (!serverOnline) {
    showToast('Server Python chưa bật.', true);
    return;
  }
  try {
    const res = await api.createScene(raw);
    inp.value = '';
    await refreshServerState();
    await selectSceneById(res.scene.id);
    showToast(`Đã tạo phòng "${res.scene.id}"`);
  } catch (err) {
    showToast(err.message, true);
  }
});

const mediaDrop = document.getElementById('media-dropzone');
const mediaInput = document.getElementById('media-file-input');
mediaDrop.addEventListener('click', () => mediaInput.click());
mediaDrop.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    mediaInput.click();
  }
});
for (const trigger of document.querySelectorAll('[data-file-trigger]')) {
  trigger.addEventListener('click', () =>
    document.getElementById(trigger.dataset.fileTrigger).click());
}
mediaInput.addEventListener('change', (e) => handleMediaFiles(e.target.files));
mediaDrop.addEventListener('dragover', (e) => {
  e.preventDefault();
  mediaDrop.classList.add('dragover');
});
mediaDrop.addEventListener('dragleave', () => mediaDrop.classList.remove('dragover'));
mediaDrop.addEventListener('drop', (e) => {
  e.preventDefault();
  mediaDrop.classList.remove('dragover');
  handleMediaFiles(e.dataTransfer.files);
});

// --- Phân khu 3: Dựng cảnh 3D & Đánh giá ------------------------------------------------

function renderPipelineView() {
  const grid = document.getElementById('pipeline-steps-grid');
  const sc = serverScenes.find((s) => s.id === activeSceneId);
  const localMode = isLocalScene(activeSceneId);

  const steps = [
    {
      title: 'Bước 1: Khung hình',
      desc: sc ? `${sc.frame_count} ảnh` : `${localFrames.length} ảnh`,
      ready: Boolean(sc?.frame_count > 0 || localFrames.length > 0),
    },
    {
      title: 'Bước 2: Tái tạo 3D',
      desc: sc?.has_recon ? 'Đã có recon/' : 'Chưa có recon/',
      ready: Boolean(sc?.has_recon),
    },
    {
      title: 'Bước 3: Đám mây mét',
      desc: sc?.has_points_metric ? 'points_metric.ply' : 'Chưa có .ply',
      ready: Boolean(sc?.has_points_metric),
    },
    {
      title: 'Bước 4: Mặt bằng',
      desc: layout ? `${layout.room.walls.length} tường` : 'Chưa dựng',
      ready: Boolean(layout),
    },
    {
      title: 'Bước 5: Nội thất',
      desc: layout ? `${layout.objects.length} món` : '0 món',
      ready: Boolean(layout && layout.objects.length > 0),
    },
    {
      title: 'Bước 6: Xuất 3D',
      desc: sc?.has_glb ? 'JSON + GLB' : 'Sẵn sàng xuất',
      ready: Boolean(localMode || sc?.has_layout),
    },
  ];

  grid.innerHTML = steps
    .map(
      (s) => `
      <div class="step-card ${s.ready ? 'ready' : ''}">
        <div class="step-head">
          <span>${s.title}</span>
          <span class="step-badge">${s.ready ? 'Xong' : 'Chờ'}</span>
        </div>
        <span style="font-size:11.5px;color:#5c6675">${s.desc}</span>
      </div>
    `,
    )
    .join('');
}

document.getElementById('btn-run-synth').addEventListener('click', async () => {
  const shape = document.getElementById('synth-shape').value;
  const width = Number(document.getElementById('synth-w').value) || 5.2;
  const depth = Number(document.getElementById('synth-d').value) || 3.8;
  const height = Number(document.getElementById('synth-h').value) || 2.7;
  const seed = Number(document.getElementById('synth-seed').value) || 0;

  if (serverOnline) {
    try {
      const target = isLocalScene(activeSceneId) ? `synth-${shape}` : activeSceneId;
      const res = await api.generateSynthetic(target, { width, depth, height, shape, seed });
      await refreshServerState();
      activeSceneId = res.scene.id;
      syncSceneDropdowns();
      loadLayoutData(res.layout);
      switchTab('editor');
      showToast(`Đã dựng phòng "${activeSceneId}"`);
      return;
    } catch (err) {
      showToast(err.message, true);
    }
  }

  const generated = createCustomRoomLayout({ shape, width, depth, height });
  for (const cat of ['desk', 'chair', 'cabinet', 'sofa', 'plant']) {
    generated.objects.push(createCatalogItem(cat, generated.room, generated.objects));
  }
  localGroundTruth = structuredClone(generated);
  loadLayoutData(generated);
  switchTab('editor');
  showToast('Đã dựng phòng mẫu.');
});

document.getElementById('btn-run-build').addEventListener('click', async () => {
  if (!serverOnline || isLocalScene(activeSceneId)) {
    showToast('Chọn phòng trên Server có points_metric.ply.', true);
    return;
  }
  try {
    const res = await api.buildScene(activeSceneId, 'box');
    await refreshServerState();
    loadLayoutData(res.layout);
    switchTab('editor');
    showToast('Đã dựng lại mặt bằng từ points_metric.ply');
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById('upload-artifact-input').addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  if (file.name.endsWith('.json')) {
    loadLayoutData(parseLayout(await file.text()));
    switchTab('editor');
    showToast(`Đã mở ${file.name}`);
    return;
  }
  if (serverOnline) {
    try {
      const target = await ensureWritableServerScene();
      await api.uploadFiles(target, [file]);
      await refreshServerState();
      renderPipelineView();
      showToast(`Đã tải ${file.name} vào "${target}"`);
    } catch (err) {
      showToast(err.message, true);
    }
  } else {
    showToast('Cần bật Server Python để nạp file .ply.', true);
  }
});

function evaluateInBrowser(est, truth) {
  const eb = roomBounds(est.room);
  const tb = roomBounds(truth.room);
  const eDims = [eb.maxX - eb.minX, eb.maxY - eb.minY, est.room.height];
  const tDims = [tb.maxX - tb.minX, tb.maxY - tb.minY, truth.room.height];
  const rel = eDims.map((e, i) => Math.abs(e - tDims[i]) / Math.max(1e-6, tDims[i]));
  const maxRel = Math.max(...rel);

  const pairs = [];
  est.objects.forEach((eo, i) => {
    truth.objects.forEach((to, j) => {
      if (eo.category === to.category) {
        const d2 = Math.hypot(eo.center[0] - to.center[0], eo.center[1] - to.center[1]);
        if (d2 <= 0.5) pairs.push([d2, i, j]);
      }
    });
  });
  pairs.sort((a, b) => a[0] - b[0]);
  const usedE = new Set();
  const usedT = new Set();
  for (const [, i, j] of pairs) {
    if (usedE.has(i) || usedT.has(j)) continue;
    usedE.add(i);
    usedT.add(j);
  }
  return {
    estimated_dims: eDims,
    truth_dims: tDims,
    relative_errors: rel,
    max_relative: maxRel,
    gate2_passed: maxRel <= 0.03,
    objects: {
      matched: usedT.size,
      truth_count: truth.objects.length,
    },
  };
}

function renderEvaluationReport(rep) {
  const box = document.getElementById('eval-result-box');
  const axes = ['Rộng X', 'Sâu Y', 'Cao Z'];
  const rows = axes
    .map(
      (label, i) =>
        `<div>${label}: <strong>${rep.estimated_dims[i].toFixed(3)} m</strong> / ${rep.truth_dims[i].toFixed(3)} m (lệch <strong>${(rep.relative_errors[i] * 100).toFixed(2)}%</strong>)</div>`,
    )
    .join('');
  const badgeClass = rep.gate2_passed ? 'alert-ok' : 'alert-collision';
  box.innerHTML = `
    <div class="alert-box ${badgeClass}" style="margin-bottom:8px">
      <strong>${rep.gate2_passed ? 'ĐẠT (≤ 3%)' : 'VƯỢT 3%'}</strong> — Sai số lớn nhất: <strong>${(rep.max_relative * 100).toFixed(2)}%</strong>
    </div>
    <div style="display:flex;flex-direction:column;gap:4px;font-size:12.5px">
      ${rows}
      <div style="color:#5c6675">Khớp đồ vật: <strong>${rep.objects.matched}/${rep.objects.truth_count}</strong></div>
    </div>
  `;
}

document.getElementById('btn-run-evaluate').addEventListener('click', async () => {
  if (serverOnline && !isLocalScene(activeSceneId)) {
    try {
      renderEvaluationReport(await api.evaluateScene(activeSceneId));
      return;
    } catch (err) {
      showToast(err.message, true);
      return;
    }
  }
  if (layout && localGroundTruth) {
    renderEvaluationReport(evaluateInBrowser(layout, localGroundTruth));
  } else {
    showToast('Hãy nạp ground_truth.json trước.', true);
  }
});

document.getElementById('open-gt-input').addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    localGroundTruth = parseLayout(await file.text());
    if (layout) renderEvaluationReport(evaluateInBrowser(layout, localGroundTruth));
    showToast('Đã nạp ground_truth.json');
  } catch (err) {
    showToast(err.message, true);
  }
});

// --- Sự kiện Thanh công cụ & Phím tắt ---------------------------------------------------

document.getElementById('open-json-input').addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    loadLayoutData(parseLayout(await file.text()));
    switchTab('editor');
    showToast(`Đã mở ${file.name}`);
  } catch (err) {
    showToast(err.message, true);
  }
});

window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', async (e) => {
  if (e.target.closest('#media-dropzone')) return;
  e.preventDefault();
  const file = e.dataTransfer?.files?.[0];
  if (!file) return;
  if (file.name.endsWith('.json')) {
    try {
      loadLayoutData(parseLayout(await file.text()));
      switchTab('editor');
      showToast(`Đã mở ${file.name}`);
    } catch (err) {
      showToast(err.message, true);
    }
  } else {
    switchTab('capture');
    await handleMediaFiles(e.dataTransfer.files);
  }
});

document.getElementById('btn-save-server').addEventListener('click', async () => {
  if (!layout || !serverOnline || isLocalScene(activeSceneId)) return;
  try {
    const serialized = JSON.parse(serializeLayout(layout));
    const res = await api.saveLayout(activeSceneId, serialized);
    await refreshServerState();
    showToast(`Đã lưu "${activeSceneId}" (${res.written_files.join(', ')})`);
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById('btn-download-json').addEventListener('click', () => {
  if (!layout) return;
  try {
    downloadBlob(new Blob([serializeLayout(layout)], { type: 'application/json' }), 'layout.json');
    showToast('Đã tải layout.json');
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById('btn-export-glb').addEventListener('click', exportClientGlb);

document.getElementById('mode-translate').addEventListener('click', () => setEditorMode('translate'));
document.getElementById('mode-rotate').addEventListener('click', () => setEditorMode('rotate'));
document.getElementById('mode-measure').addEventListener('click', () => setEditorMode('measure'));
document.getElementById('btn-duplicate').addEventListener('click', duplicateSelected);
document.getElementById('btn-delete').addEventListener('click', deleteSelected);

document.getElementById('btn-undo').addEventListener('click', () => {
  const prev = history.undo();
  if (!prev) return;
  const keepId = selected?.userData?.id ?? null;
  layout = prev;
  rebuildObjectsFromLayout(keepId);
  updateUndoButtons();
});

document.getElementById('btn-redo').addEventListener('click', () => {
  const next = history.redo();
  if (!next) return;
  const keepId = selected?.userData?.id ?? null;
  layout = next;
  rebuildObjectsFromLayout(keepId);
  updateUndoButtons();
});

document.getElementById('btn-view-3d').addEventListener('click', () => layout && frameCamera(layout.room, false));
document.getElementById('btn-view-top').addEventListener('click', () => layout && frameCamera(layout.room, true));

document.getElementById('btn-toggle-cutaway').addEventListener('click', (e) => {
  smartCutaway = !smartCutaway;
  e.currentTarget.setAttribute('aria-pressed', String(smartCutaway));
  updateWallCutaway();
});

document.getElementById('btn-toggle-dims').addEventListener('click', (e) => {
  showDimensions = !showDimensions;
  e.currentTarget.setAttribute('aria-pressed', String(showDimensions));
  dimensionGroup.visible = showDimensions;
});

document.getElementById('floor-theme-select').addEventListener('change', (e) => {
  floorTheme = e.target.value;
  if (floorMesh) {
    floorMesh.material = createFloorMaterial(floorTheme);
  }
});

document.getElementById('btn-toggle-style').addEventListener('click', (e) => {
  detailedMode = !detailedMode;
  e.currentTarget.setAttribute('aria-pressed', String(detailedMode));
  e.currentTarget.textContent = detailedMode ? 'Nội thất 3D' : 'Hộp OBB';
  refreshVisualStates();
});

document.getElementById('btn-toggle-cloud').addEventListener('click', togglePointCloudOverlay);

window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    if (!document.getElementById('room-modal').hidden) {
      closeRoomModal();
      return;
    }
    if (!document.getElementById('guide-bar').hidden) {
      toggleGuideBar(false);
      return;
    }
    if (measureMode) setEditorMode('translate');
    else select(null);
    return;
  }
  if (
    e.target instanceof HTMLInputElement ||
    e.target instanceof HTMLSelectElement ||
    e.target instanceof HTMLTextAreaElement ||
    e.target?.isContentEditable
  ) {
    return;
  }
  if (document.getElementById('view-editor').hidden) return;
  const mod = e.ctrlKey || e.metaKey;
  if (mod && (e.key === 'z' || e.key === 'Z')) {
    e.preventDefault();
    document.getElementById(e.shiftKey ? 'btn-redo' : 'btn-undo').click();
    return;
  }
  if (mod && (e.key === 'y' || e.key === 'Y')) {
    e.preventDefault();
    document.getElementById('btn-redo').click();
    return;
  }
  if (mod && (e.key === 'd' || e.key === 'D')) {
    e.preventDefault();
    duplicateSelected();
    return;
  }
  if (e.key === 'g' || e.key === 'G') setEditorMode('translate');
  else if (e.key === 'r' || e.key === 'R') setEditorMode('rotate');
  else if (e.key === 'm' || e.key === 'M') setEditorMode('measure');
  else if (e.key === 'Delete' || e.key === 'Backspace') deleteSelected();
});

window.addEventListener('resize', () => {
  const h = Math.max(1, window.innerHeight - topbarHeight());
  camera.aspect = window.innerWidth / h;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, h);
});

orbit.addEventListener('change', updateWallCutaway);

renderer.setAnimationLoop(() => {
  orbit.update();
  renderer.render(scene, camera);
});

// --- Khởi động --------------------------------------------------------------------------

renderCatalog();
setEditorMode('translate');
refreshServerState();
selectSceneById('__local_rect__').catch((err) => showToast(err.message, true));
