// Đọc, kiểm tra và quy đổi toạ độ cho layout.json (lược đồ 0.1, xem src/office3d/core/scene.py).
//
// layout.json dùng mét và trục z hướng lên; three.js dùng trục y hướng lên.
// Quy đổi giống hệt GltfExporter bên Python: (x, y, z) phòng -> (x, z, -y) three.js.

import { footprintInside, nearestValidCenter } from './geometry2d.js';

export const SCHEMA_VERSION = '0.1';

export function roomToThree([x, y, z]) {
  return [x, z, -y];
}

export function threeToRoom([x, y, z]) {
  return [x, -z, y];
}

function assertUniqueIds(items, label) {
  const seen = new Set();
  for (const item of items) {
    if (!item?.id || typeof item.id !== 'string') {
      throw new Error(`thiếu id hợp lệ cho ${label}`);
    }
    if (seen.has(item.id)) {
      throw new Error(`id ${label} bị trùng: ${item.id}`);
    }
    seen.add(item.id);
  }
}

export function validateLayout(data) {
  if (!data || typeof data !== 'object') {
    throw new Error('dữ liệu layout không hợp lệ');
  }
  if (data.version !== SCHEMA_VERSION) {
    throw new Error(`layout.json phiên bản ${data.version}, trình sửa hỗ trợ ${SCHEMA_VERSION}`);
  }
  if (data.units !== 'meter' || data.up_axis !== 'z') {
    throw new Error('chỉ hỗ trợ đơn vị mét và trục z hướng lên');
  }
  const { room } = data;
  if (!room || typeof room.height !== 'number' || !(room.height > 0)) {
    throw new Error('chiều cao phòng phải là số dương');
  }
  if (!Array.isArray(room.floor_polygon) || room.floor_polygon.length < 3) {
    throw new Error('thiếu phòng hoặc đa giác sàn có ít hơn 3 đỉnh');
  }
  const walls = room.walls ?? [];
  const openings = room.openings ?? [];
  const objects = data.objects ?? [];
  assertUniqueIds(walls, 'tường');
  assertUniqueIds(openings, 'cửa');
  assertUniqueIds(objects, 'đồ vật');

  const wallMap = new Map(walls.map((w) => [w.id, w]));
  for (const op of openings) {
    const wall = wallMap.get(op.wall);
    if (!wall) throw new Error(`cửa ${op.id} gắn vào tường không tồn tại: ${op.wall}`);
    const wallLen = Math.hypot(wall.end[0] - wall.start[0], wall.end[1] - wall.start[1]);
    if (op.offset < 0 || op.offset + op.width > wallLen + 1e-6) {
      throw new Error(`cửa ${op.id} vượt ra ngoài chiều dài tường ${op.wall}`);
    }
  }

  for (const obj of objects) {
    if (!Array.isArray(obj.size) || obj.size.length !== 3 || obj.size.some((v) => !(v > 0))) {
      throw new Error(`kích thước đồ vật ${obj.id} phải gồm 3 số dương`);
    }
    if (!Array.isArray(obj.center) || obj.center.length !== 3 || obj.center.some((v) => !Number.isFinite(v))) {
      throw new Error(`tâm đồ vật ${obj.id} không hợp lệ`);
    }
    const conf = obj.confidence ?? 1;
    if (!(conf >= 0 && conf <= 1)) {
      throw new Error(`độ tin cậy của ${obj.id} phải nằm trong [0, 1]`);
    }
  }
  return data;
}

export function parseLayout(text) {
  const data = JSON.parse(text);
  data.room.walls = data.room.walls ?? [];
  data.room.openings = data.room.openings ?? [];
  data.objects = data.objects ?? [];
  data.provenance = data.provenance ?? {};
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

export function roomArea(room) {
  const poly = room.floor_polygon;
  let sum = 0;
  for (let i = 0; i < poly.length; i += 1) {
    const [x0, y0] = poly[i];
    const [x1, y1] = poly[(i + 1) % poly.length];
    sum += x0 * y1 - x1 * y0;
  }
  return Math.abs(sum) / 2;
}

// Giữ toàn bộ 4 góc và cạnh chân hộp nằm trong đa giác sàn (cả phòng chữ nhật lẫn phòng lõm chữ L).
export function clampToRoom(item, room, fallbackCenter = null) {
  if (footprintInside(item, room.floor_polygon)) {
    return item;
  }
  const [nx, ny] = nearestValidCenter(item, room.floor_polygon, fallbackCenter);
  item.center[0] = nx;
  item.center[1] = ny;
  return item;
}

export function normalizeDegrees(deg) {
  const d = ((deg % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

// Tạo dữ liệu phòng mới với kích thước tuỳ chọn (chữ nhật hoặc chữ L) đúng chuẩn lược đồ 0.1.
export function createCustomRoomLayout({
  shape = 'rect',
  width = 6.0,
  depth = 4.5,
  height = 2.8,
  cutX = null,
  cutY = null,
  withOpenings = true,
  wallThickness = 0.11,
} = {}) {
  const w = Math.round(Number(width) * 100) / 100;
  const d = Math.round(Number(depth) * 100) / 100;
  const h = Math.round(Number(height) * 100) / 100;
  if (!(w >= 1.5 && d >= 1.5 && h >= 1.8)) {
    throw new Error('Kích thước tối thiểu: Rộng ≥ 1.5 m, Sâu ≥ 1.5 m, Cao ≥ 1.8 m');
  }

  let poly;
  if (shape === 'l_shape') {
    const cx = Math.round((cutX ?? w * 0.55) * 100) / 100;
    const cy = Math.round((cutY ?? d * 0.5) * 100) / 100;
    if (!(cx >= 1.0 && cx <= w - 0.8 && cy >= 1.0 && cy <= d - 0.8)) {
      throw new Error('Kích thước nhánh chữ L phải nằm gọn trong chiều rộng và chiều sâu tổng');
    }
    poly = [
      [0, 0],
      [w, 0],
      [w, cy],
      [cx, cy],
      [cx, d],
      [0, d],
    ];
  } else {
    poly = [
      [0, 0],
      [w, 0],
      [w, d],
      [0, d],
    ];
  }

  const walls = poly.map((start, i) => ({
    id: `w${i}`,
    start,
    end: poly[(i + 1) % poly.length],
    thickness: wallThickness,
  }));

  const openings = [];
  if (withOpenings) {
    const w0Len = Math.hypot(walls[0].end[0] - walls[0].start[0], walls[0].end[1] - walls[0].start[1]);
    const doorW = Math.min(0.95, Math.max(0.7, w0Len * 0.25));
    const doorH = Math.min(2.1, h - 0.2);
    if (w0Len >= doorW + 0.3) {
      openings.push({
        id: 'd0',
        type: 'door',
        wall: 'w0',
        offset: Math.round(Math.min(0.8, (w0Len - doorW) / 2) * 100) / 100,
        width: Math.round(doorW * 100) / 100,
        height: Math.round(doorH * 100) / 100,
        sill: 0.0,
      });
    }
    // Đặt cửa sổ trên bức tường dài phía đối diện hoặc cạnh bên.
    const winWall = shape === 'l_shape' ? walls[4] : walls[2];
    const winWallLen = Math.hypot(
      winWall.end[0] - winWall.start[0],
      winWall.end[1] - winWall.start[1],
    );
    const winW = Math.min(2.4, Math.max(0.9, winWallLen * 0.48));
    const winH = Math.min(1.3, h * 0.45);
    const sill = Math.min(0.9, h - winH - 0.15);
    if (winWallLen >= winW + 0.3 && sill >= 0.2) {
      openings.push({
        id: 'win0',
        type: 'window',
        wall: winWall.id,
        offset: Math.round(((winWallLen - winW) / 2) * 100) / 100,
        width: Math.round(winW * 100) / 100,
        height: Math.round(winH * 100) / 100,
        sill: Math.round(sill * 100) / 100,
      });
    }
  }

  return validateLayout({
    version: SCHEMA_VERSION,
    units: 'meter',
    up_axis: 'z',
    room: {
      height: h,
      floor_polygon: poly,
      walls,
      openings,
    },
    objects: [],
    provenance: {
      source: 'custom_room_builder',
      shape,
    },
  });
}

export function serializeLayout(data) {
  const normalized = {
    version: SCHEMA_VERSION,
    units: 'meter',
    up_axis: 'z',
    room: {
      height: Math.round(data.room.height * 10000) / 10000,
      floor_polygon: data.room.floor_polygon.map(([x, y]) => [
        Math.round(x * 10000) / 10000,
        Math.round(y * 10000) / 10000,
      ]),
      walls: (data.room.walls ?? []).map((w) => ({
        id: w.id,
        start: [Math.round(w.start[0] * 10000) / 10000, Math.round(w.start[1] * 10000) / 10000],
        end: [Math.round(w.end[0] * 10000) / 10000, Math.round(w.end[1] * 10000) / 10000],
        thickness: w.thickness ?? 0.1,
      })),
      openings: (data.room.openings ?? []).map((o) => ({ ...o })),
    },
    objects: (data.objects ?? []).map((o) => ({
      id: o.id,
      category: o.category,
      center: o.center.map((v) => Math.round(v * 10000) / 10000),
      size: o.size.map((v) => Math.round(v * 10000) / 10000),
      yaw_deg: Math.round(normalizeDegrees(o.yaw_deg ?? 0) * 100) / 100,
      asset: o.asset ?? null,
      confidence: Math.round((o.confidence ?? 1) * 1000) / 1000,
    })),
    provenance: data.provenance ?? {},
  };
  validateLayout(normalized);
  return `${JSON.stringify(normalized, null, 2)}\n`;
}
