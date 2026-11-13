import { footprintInside, nearestValidCenter } from './geometry2d.js';

// Đọc, kiểm tra và quy đổi toạ độ cho layout.json (lược đồ 0.1, xem src/office3d/core/scene.py).
//
// layout.json dùng mét và trục z hướng lên; three.js dùng trục y hướng lên.
// Quy đổi giống hệt GltfExporter bên Python: (x, y, z) phòng -> (x, z, -y) three.js.

export const SCHEMA_VERSION = '0.1';

export function roomToThree([x, y, z]) {
  return [x, z, -y];
}

export function threeToRoom([x, y, z]) {
  return [x, -z, y];
}

export function parseLayout(text) {
  const data = JSON.parse(text);
  if (!data || typeof data !== 'object') throw new Error('layout.json phải là một object');
  if (data.version !== SCHEMA_VERSION) {
    throw new Error(`layout.json phiên bản ${data.version}, trình sửa hỗ trợ ${SCHEMA_VERSION}`);
  }
  if (data.units !== 'meter' || data.up_axis !== 'z') {
    throw new Error('chỉ hỗ trợ đơn vị mét và trục z hướng lên');
  }
  if (!data.room || !Array.isArray(data.room.floor_polygon)
    || data.room.floor_polygon.length < 3) {
    throw new Error('thiếu phòng hoặc đa giác sàn có ít hơn 3 đỉnh');
  }
  data.room.walls ??= [];
  data.room.openings ??= [];
  data.objects ??= [];
  data.provenance ??= {};
  return validateLayout(data);
}

export function roomBounds(room) {
  const xs = room.floor_polygon.map((p) => p[0]);
  const ys = room.floor_polygon.map((p) => p[1]);
  return {
    minX: Math.min(...xs),
    maxX: Math.max(...xs),
    minY: Math.min(...ys),
    maxY: Math.max(...ys),
  };
}

// Giữ bốn góc chân hộp nằm trong đa giác sàn.
export function clampToRoom(item, room, previousCenter = item.center) {
  if (footprintInside(item, room.floor_polygon)) return item;
  if (footprintInside(item, room.floor_polygon, previousCenter)) {
    item.center[0] = previousCenter[0];
    item.center[1] = previousCenter[1];
    return item;
  }
  const nearest = nearestValidCenter(item, room.floor_polygon, previousCenter);
  if (nearest) {
    item.center[0] = nearest[0];
    item.center[1] = nearest[1];
  }
  return item;
}

export function normalizeDegrees(deg) {
  const d = ((deg % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

export function serializeLayout(data) {
  validateLayout(data);
  return `${JSON.stringify(data, null, 2)}\n`;
}

function requireUniqueIds(items, label) {
  const ids = items.map((item) => item.id);
  if (ids.some((id) => typeof id !== 'string' || !id)) {
    throw new Error(`${label}: id phải là chuỗi không rỗng`);
  }
  if (new Set(ids).size !== ids.length) throw new Error(`${label}: id bị trùng`);
}

export function validateLayout(data) {
  if (data.version !== SCHEMA_VERSION || data.units !== 'meter' || data.up_axis !== 'z') {
    throw new Error('layout.json phải dùng lược đồ 0.1, mét và trục z hướng lên');
  }
  if (!data.room || !Number.isFinite(data.room.height) || !(data.room.height > 0)
    || !Array.isArray(data.room.floor_polygon)
    || data.room.floor_polygon.length < 3) {
    throw new Error('phòng cần chiều cao dương và đa giác sàn có ít nhất 3 đỉnh');
  }
  if (!data.room.floor_polygon.every((point) => Array.isArray(point) && point.length === 2
    && point.every(Number.isFinite))) {
    throw new Error('mỗi đỉnh sàn phải gồm hai số hữu hạn');
  }
  if (!Array.isArray(data.room.walls) || !Array.isArray(data.room.openings)
    || !Array.isArray(data.objects)) {
    throw new Error('layout.json thiếu danh sách tường, cửa hoặc đồ vật');
  }
  requireUniqueIds(data.room.walls, 'Tường');
  requireUniqueIds(data.room.openings, 'Cửa');
  requireUniqueIds(data.objects, 'Đồ vật');
  for (const wall of data.room.walls) {
    if (!Array.isArray(wall.start) || wall.start.length !== 2
      || !wall.start.every(Number.isFinite) || !Array.isArray(wall.end)
      || wall.end.length !== 2 || !wall.end.every(Number.isFinite)
      || Math.hypot(wall.end[0] - wall.start[0], wall.end[1] - wall.start[1]) === 0
      || (wall.thickness != null
        && (!Number.isFinite(wall.thickness) || wall.thickness < 0))) {
      throw new Error(`${wall.id}: thông tin tường không hợp lệ`);
    }
  }
  const wallIds = new Set(data.room.walls.map((wall) => wall.id));
  for (const opening of data.room.openings) {
    if (!['door', 'window'].includes(opening.type) || !wallIds.has(opening.wall)
      || !Number.isFinite(opening.offset) || opening.offset < 0
      || !Number.isFinite(opening.width) || opening.width <= 0
      || !Number.isFinite(opening.height) || opening.height <= 0
      || !Number.isFinite(opening.sill ?? 0) || (opening.sill ?? 0) < 0) {
      throw new Error(`${opening.id}: thông tin cửa không hợp lệ`);
    }
    const wall = data.room.walls.find((item) => item.id === opening.wall);
    const length = Math.hypot(wall.end[0] - wall.start[0], wall.end[1] - wall.start[1]);
    if (opening.offset + opening.width > length + 1e-9) {
      throw new Error(`${opening.id}: cửa vượt quá chiều dài tường`);
    }
  }
  for (const item of data.objects) {
    if (typeof item.category !== 'string' || !item.category
      || (item.asset != null && typeof item.asset !== 'string')) {
      throw new Error(`${item.id}: loại đồ vật hoặc asset không hợp lệ`);
    }
    if (!Array.isArray(item.center) || item.center.length !== 3
      || !item.center.every(Number.isFinite)) {
      throw new Error(`${item.id}: tâm phải gồm ba số hữu hạn`);
    }
    if (!Array.isArray(item.size) || item.size.length !== 3
      || !item.size.every((value) => Number.isFinite(value) && value > 0)) {
      throw new Error(`${item.id}: kích thước phải gồm ba số dương`);
    }
    const confidence = item.confidence ?? 1;
    if (!Number.isFinite(item.yaw_deg) || !Number.isFinite(confidence)
      || confidence < 0 || confidence > 1) {
      throw new Error(`${item.id}: góc hoặc độ tin cậy không hợp lệ`);
    }
  }
  return data;
}
