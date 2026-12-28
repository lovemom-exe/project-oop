// Bản quét phòng chữ nhật đã căn trục, đơn vị mét.
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js';
import { SCHEMA_VERSION, threeToRoom } from './layout.js';

const insufficient = 'Chưa thấy đủ sàn, trần và bốn tường thẳng trục. ' +
  'Kiểm tra trục đứng, đơn vị mét hoặc mở layout.json từ pipeline Python.';

function readCloud(buffer) {
  const text = new TextDecoder().decode(buffer.slice(0, 16384));
  const header = text.match(/^ply\r?\n[\s\S]*?\nend_header\r?\n/)?.[0] ?? '';
  const count = Number(header.match(/^element vertex (\d+)\r?$/m)?.[1]);
  if (!count || count > 1500000 || !/^format (ascii|binary_(little|big)_endian) 1\.0\r?$/m
    .test(header) || header.match(/^\s*element\s/gm)?.length !== 1 ||
    /^\s*property\s+list/m.test(header)) {
    throw new Error('Cần PLY chỉ chứa điểm XYZ hoặc XYZRGB, tối đa 1,5 triệu điểm.');
  }
  try {
    const { position, color } = new PLYLoader().parse(buffer).attributes;
    if (position.count !== count || !position.array.every(Number.isFinite)) throw new Error();
    return { position, color };
  } catch {
    throw new Error('Không đọc được toạ độ PLY. Hãy kiểm tra dữ liệu và số điểm.');
  }
}

// Tìm dải dày nhất rộng 4 cm gần hai đầu phân bố, giảm ảnh hưởng của điểm nhiễu.
function limits(values) {
  const sorted = Float32Array.from(values).sort();
  if (sorted.length < 300) throw new Error(insufficient);
  return [0.01, 0.99].map((q) => {
    const edge = sorted[Math.floor(q * sorted.length)];
    let left = 0, best = 0, center = edge;
    for (let right = 0; right < sorted.length; right++) {
      const value = sorted[right];
      if (value > edge + 0.18) break;
      if (value < edge - 0.14) continue;
      while (value - sorted[left] > 0.04) left++;
      if (right - left > best) {
        best = right - left;
        center = sorted[(left + right) >> 1];
      }
    }
    if (best < sorted.length * 0.012) throw new Error(insufficient);
    return center;
  });
}

function checkWalls(points, bounds) {
  const [[x0, x1], [y0, y1], [z0, z1]] = bounds;
  const spans = bounds.map(([lo, hi]) => hi - lo);
  if (spans.some((n) => n < 1 || n > 80) || spans[2] < 1.6) throw new Error(insufficient);
  const hits = Array.from({ length: 4 }, () => new Uint32Array(12));
  for (const [x, y, z] of points) {
    if (z < z0 + 0.25 || z > z1 - 0.25) continue;
    const i = Math.floor(12 * (x - x0) / spans[0]);
    const j = Math.floor(12 * (y - y0) / spans[1]);
    if (Math.abs(y - y0) < 0.065 && i >= 0 && i < 12) hits[0][i]++;
    if (Math.abs(x - x1) < 0.065 && j >= 0 && j < 12) hits[1][j]++;
    if (Math.abs(y - y1) < 0.065 && i >= 0 && i < 12) hits[2][i]++;
    if (Math.abs(x - x0) < 0.065 && j >= 0 && j < 12) hits[3][j]++;
  }
  const coverage = hits.map((bins) =>
    bins.filter((n) => n >= Math.max(2, points.length / 6000)).length / bins.length);
  if (coverage.some((c) => c < 0.66)) throw new Error(insufficient);
  return coverage;
}

export function scanRoom(buffer, up = 'z') {
  const { position, color } = readCloud(buffer);
  const points = [];
  const stride = Math.ceil(position.count / 120000);
  for (let i = 0; i < position.count; i++) {
    if (up === 'y') {
      const p = [position.getX(i), position.getY(i), position.getZ(i)];
      position.setXYZ(i, ...threeToRoom(p));
    }
    if (i % stride === 0) points.push([position.getX(i), position.getY(i), position.getZ(i)]);
  }
  const z = limits(points.map((p) => p[2]));
  // Ưu tiên phần tường cao để tránh nhầm mặt tủ, mặt bàn với tường.
  const mid = points.filter((p) => p[2] > (z[0] + z[1]) / 2 && p[2] < z[1] - 0.12);
  const x = limits(mid.map((p) => p[0]));
  const y = limits(mid.map((p) => p[1]));
  const coverage = checkWalls(points, [x, y, z]);
  const w = x[1] - x[0], d = y[1] - y[0], height = z[1] - z[0];
  const polygon = [[0, 0], [w, 0], [w, d], [0, d]];
  const walls = polygon.map((start, i) => ({
    id: 'w' + i, start, end: polygon[(i + 1) % 4], thickness: 0.1,
  }));
  const layout = {
    version: SCHEMA_VERSION, units: 'meter', up_axis: 'z',
    room: { height, floor_polygon: polygon, walls, openings: [] }, objects: [],
    provenance: {
      source: 'ply', layout: 'axis_aligned_box', source_points: position.count,
      scale_source: 'provided', metric_scale_verified: false,
      wall_coverage: Object.fromEntries(walls.map((wall, i) => [wall.id, coverage[i]])),
      cut_height_m: Math.min(1.45, height * 0.75),
    },
  };
  for (let i = 0; i < position.count; i++) {
    position.setXYZ(i, position.getX(i) - x[0], position.getY(i) - y[0], position.getZ(i) - z[0]);
  }
  return { layout, cloud: { position, color } };
}
