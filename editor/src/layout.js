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
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new SyntaxError('Không đọc được JSON. Hãy kiểm tra cú pháp của layout.json.');
  }
  if (!data || typeof data !== 'object') throw new Error('Tệp phải chứa một bố trí phòng.');
  if (data.version !== SCHEMA_VERSION) {
    throw new Error(`layout.json phiên bản ${data.version}, trình sửa hỗ trợ ${SCHEMA_VERSION}`);
  }
  if (data.units !== 'meter' || data.up_axis !== 'z') {
    throw new Error('chỉ hỗ trợ đơn vị mét và trục z hướng lên');
  }
  if (!Array.isArray(data.room?.floor_polygon) || data.room.floor_polygon.length < 3) {
    throw new Error('thiếu phòng hoặc đa giác sàn có ít hơn 3 đỉnh');
  }
  return data;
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

// Giữ chân đồ vật trong hộp bao của sàn. Người B: thay bằng kiểm tra đa giác và va chạm tường.
export function clampToRoom(item, room) {
  const b = roomBounds(room);
  const yaw = (item.yaw_deg * Math.PI) / 180;
  const c = Math.abs(Math.cos(yaw));
  const s = Math.abs(Math.sin(yaw));
  const halfX = (item.size[0] * c + item.size[1] * s) / 2;
  const halfY = (item.size[0] * s + item.size[1] * c) / 2;
  const clamp = (v, lo, hi) => (lo > hi ? (lo + hi) / 2 : Math.min(Math.max(v, lo), hi));
  item.center[0] = clamp(item.center[0], b.minX + halfX, b.maxX - halfX);
  item.center[1] = clamp(item.center[1], b.minY + halfY, b.maxY - halfY);
  return item;
}

export function normalizeDegrees(deg) {
  const d = ((deg % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

// Chỉ cập nhật vị trí trên sàn; chiều cao tâm giữ nguyên khi kéo hoặc xoay.
export function updateItemFromThree(item, position, yawRadians, room) {
  const [x, y] = threeToRoom(position);
  item.center[0] = x;
  item.center[1] = y;
  item.yaw_deg = Math.round(normalizeDegrees(yawRadians * (180 / Math.PI)) * 100) / 100;
  return clampToRoom(item, room);
}

export function serializeLayout(data) {
  return `${JSON.stringify(data, null, 2)}\n`;
}
