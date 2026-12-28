// Đo trên đa giác thông thuỷ, giữ nguyên đủ đỉnh của các phòng có góc lõm.
import { roomBounds } from './layout.js';

export function lengthOf({ start, end }) {
  return Math.hypot(end[0] - start[0], end[1] - start[1]);
}

export function dimensions(room) {
  const vertices = room.floor_polygon;
  const sum = vertices.reduce((total, [x, y], i) => {
    const [u, v] = vertices[(i + 1) % vertices.length];
    return total + x * v - y * u;
  }, 0);
  const b = roomBounds(room);
  return {
    area: Math.abs(sum) / 2,
    width: b.maxX - b.minX,
    depth: b.maxY - b.minY,
    perimeter: room.walls.reduce((n, wall) => n + lengthOf(wall), 0),
  };
}

function measurement(room, id, meters) {
  const wall = room.walls.find((entry) => entry.id === id);
  if (!wall || !lengthOf(wall) || !Number.isFinite(meters) || meters <= 0) {
    throw new Error('Chọn tường và nhập số đo dương bằng mét.');
  }
  return { wall: id, meters, length: lengthOf(wall) };
}

// Chỉ cạnh chuẩn tham gia tính tỉ lệ. Cạnh thứ hai dùng riêng để đối chiếu.
export function calibrate(layout, reference, meters, control, actual) {
  const ref = measurement(layout.room, reference, meters);
  const factor = ref.meters / ref.length;
  const data = structuredClone(layout);
  const { room } = data;
  const scaled = (point) => point.map((value) => value * factor);
  room.floor_polygon = room.floor_polygon.map(scaled);
  room.height *= factor;
  for (const wall of room.walls) {
    wall.start = scaled(wall.start);
    wall.end = scaled(wall.end);
    wall.thickness *= factor;
  }
  for (const opening of room.openings) {
    for (const key of ['offset', 'width', 'height', 'sill']) opening[key] *= factor;
  }
  for (const item of data.objects) {
    item.center = scaled(item.center);
    item.size = scaled(item.size);
  }
  const info = data.provenance ??= {};
  info.wall_reference = { ...ref, factor };
  info.scale_factor = (info.scale_factor ?? 1) * factor;
  info.scale_source = 'manual_wall';
  info.metric_scale_verified = false;
  delete info.wall_check;
  if (actual != null) {
    if (control === reference) throw new Error('Chọn một tường khác để kiểm tra.');
    const check = measurement(room, control, actual);
    const error = Math.abs(check.length - actual);
    info.wall_check = { ...check, error_m: error, error_pct: 100 * error / actual };
  }
  return data;
}

export function scaleNote({ provenance: info = {} }) {
  const check = info.wall_check;
  const sample = String(info.source).startsWith('synthetic') ? 'Bản mẫu. ' : '';
  if (check && Number.isFinite(check.error_pct)) {
    const result = check.error_pct <= 3 ? 'trong ngưỡng 3%' : 'vượt ngưỡng 3%';
    return sample + `Tường ${check.wall} lệch ${check.error_pct.toFixed(2)}%, ${result}. ` +
      'Kết quả chỉ áp dụng cho cạnh đã kiểm tra.';
  }
  if (info.scale_source === 'manual_wall') {
    return sample + 'Đã chỉnh tỉ lệ theo một tường. Chưa kiểm tra bằng cạnh khác.';
  }
  if (info.scale_source === 'aruco') {
    return `Đã căn tỉ lệ bằng ArUco. Cần đối chiếu thêm chiều dài tường.`;
  }
  if (sample) return 'Dữ liệu tổng hợp để thử công cụ. Có thể nhập số đo để thử hiệu chỉnh.';
  return 'Chưa kiểm chứng tỉ lệ. Hãy so đường bao và số đo với phòng thật.';
}
