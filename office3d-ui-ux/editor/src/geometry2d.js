// Hình học 2D thuần trên mặt sàn hệ phòng (đơn vị mét, không phụ thuộc three.js).

const EPS = 1e-7;

export function distance2D(a, b) {
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

function cross2D(o, a, b) {
  return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
}

export function pointOnSegment(pt, a, b, eps = EPS) {
  const len = distance2D(a, b);
  if (len <= eps) return distance2D(pt, a) <= eps;
  if (Math.abs(cross2D(a, b, pt)) > eps * Math.max(1, len)) return false;
  const dot = (pt[0] - a[0]) * (b[0] - a[0]) + (pt[1] - a[1]) * (b[1] - a[1]);
  return dot >= -eps && dot <= len * len + eps;
}

// Kiểm tra điểm nằm trong hoặc trên biên đa giác (hỗ trợ cả đa giác lồi và lõm hình chữ L).
export function pointInPolygon(pt, polygon) {
  const n = polygon.length;
  if (n < 3) return false;
  for (let i = 0; i < n; i += 1) {
    if (pointOnSegment(pt, polygon[i], polygon[(i + 1) % n])) return true;
  }
  let inside = false;
  const [px, py] = pt;
  for (let i = 0, j = n - 1; i < n; j = i, i += 1) {
    const [xi, yi] = polygon[i];
    const [xj, yj] = polygon[j];
    const intersects = yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi;
    if (intersects) inside = !inside;
  }
  return inside;
}

// Trả về 4 góc chân hộp theo thứ tự ngược chiều kim đồng hồ trong mặt phẳng sàn (x, y).
export function boxFootprintCorners(item) {
  const [cx, cy] = item.center;
  const hx = item.size[0] / 2;
  const hy = item.size[1] / 2;
  const yaw = ((item.yaw_deg ?? 0) * Math.PI) / 180;
  const c = Math.cos(yaw);
  const s = Math.sin(yaw);
  const local = [
    [-hx, -hy],
    [hx, -hy],
    [hx, hy],
    [-hx, hy],
  ];
  return local.map(([lx, ly]) => [cx + lx * c - ly * s, cy + lx * s + ly * c]);
}

// Kiểm tra điểm nằm hẳn bên trong hình chữ nhật chân hộp (không tính biên).
export function pointStrictlyInBox(pt, item, eps = EPS) {
  const dx = pt[0] - item.center[0];
  const dy = pt[1] - item.center[1];
  const yaw = ((item.yaw_deg ?? 0) * Math.PI) / 180;
  const c = Math.cos(yaw);
  const s = Math.sin(yaw);
  const lx = dx * c + dy * s;
  const ly = -dx * s + dy * c;
  return Math.abs(lx) < item.size[0] / 2 - eps && Math.abs(ly) < item.size[1] / 2 - eps;
}

// Giao nhau thật sự giữa hai đoạn thẳng (cắt xuyên qua phần trong, không tính chạm biên/đầu mút).
export function segmentsProperlyIntersect(a, b, c, d, eps = EPS) {
  const d1 = cross2D(a, b, c);
  const d2 = cross2D(a, b, d);
  const d3 = cross2D(c, d, a);
  const d4 = cross2D(c, d, b);
  const abSplit = (d1 > eps && d2 < -eps) || (d1 < -eps && d2 > eps);
  const cdSplit = (d3 > eps && d4 < -eps) || (d3 < -eps && d4 > eps);
  return abSplit && cdSplit;
}

// Kiểm tra toàn bộ chân hộp nằm trọn trong đa giác sàn (chặn hộp vắt chéo qua góc lõm chữ L).
export function footprintInside(item, polygon) {
  const corners = boxFootprintCorners(item);
  for (const corner of corners) {
    if (!pointInPolygon(corner, polygon)) return false;
  }
  if (!pointInPolygon([item.center[0], item.center[1]], polygon)) return false;
  for (let i = 0; i < 4; i += 1) {
    const c1 = corners[i];
    const c2 = corners[(i + 1) % 4];
    const mid = [(c1[0] + c2[0]) / 2, (c1[1] + c2[1]) / 2];
    if (!pointInPolygon(mid, polygon)) return false;
  }
  for (const vertex of polygon) {
    if (pointStrictlyInBox(vertex, item)) return false;
  }
  const n = polygon.length;
  for (let i = 0; i < 4; i += 1) {
    const b1 = corners[i];
    const b2 = corners[(i + 1) % 4];
    for (let j = 0; j < n; j += 1) {
      const p1 = polygon[j];
      const p2 = polygon[(j + 1) % n];
      if (segmentsProperlyIntersect(b1, b2, p1, p2)) return false;
    }
  }
  return true;
}

export function polygonCentroid(polygon) {
  let area2 = 0;
  let cx = 0;
  let cy = 0;
  const n = polygon.length;
  for (let i = 0; i < n; i += 1) {
    const [x0, y0] = polygon[i];
    const [x1, y1] = polygon[(i + 1) % n];
    const cross = x0 * y1 - x1 * y0;
    area2 += cross;
    cx += (x0 + x1) * cross;
    cy += (y0 + y1) * cross;
  }
  if (Math.abs(area2) < EPS) {
    const sx = polygon.reduce((s, p) => s + p[0], 0) / Math.max(1, n);
    const sy = polygon.reduce((s, p) => s + p[1], 0) / Math.max(1, n);
    return [sx, sy];
  }
  return [cx / (3 * area2), cy / (3 * area2)];
}

// Tìm tâm hợp lệ gần nhất để giữ chân hộp nằm trọn trong đa giác sàn.
export function nearestValidCenter(item, polygon, fallbackCenter = null) {
  const target = [item.center[0], item.center[1]];
  if (footprintInside(item, polygon)) return target;

  const probe = (x, y) =>
    footprintInside({ ...item, center: [x, y, item.center[2] ?? 0] }, polygon);

  let best = null;
  let bestDist = Infinity;
  const consider = (x, y) => {
    const d = Math.hypot(x - target[0], y - target[1]);
    if (d < bestDist && probe(x, y)) {
      best = [x, y];
      bestDist = d;
    }
  };

  if (fallbackCenter && probe(fallbackCenter[0], fallbackCenter[1])) {
    let lo = 0;
    let hi = 1;
    for (let iter = 0; iter < 18; iter += 1) {
      const mid = (lo + hi) / 2;
      const mx = fallbackCenter[0] + (target[0] - fallbackCenter[0]) * mid;
      const my = fallbackCenter[1] + (target[1] - fallbackCenter[1]) * mid;
      if (probe(mx, my)) lo = mid;
      else hi = mid;
    }
    consider(
      fallbackCenter[0] + (target[0] - fallbackCenter[0]) * lo,
      fallbackCenter[1] + (target[1] - fallbackCenter[1]) * lo,
    );
  }

  const radii = [0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.4, 1.9, 2.5];
  for (const r of radii) {
    if (r >= bestDist) break;
    const steps = 24;
    for (let k = 0; k < steps; k += 1) {
      const ang = (2 * Math.PI * k) / steps;
      consider(target[0] + Math.cos(ang) * r, target[1] + Math.sin(ang) * r);
    }
  }

  if (!best) {
    const xs = polygon.map((p) => p[0]);
    const ys = polygon.map((p) => p[1]);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const step = Math.max(0.15, Math.min(maxX - minX, maxY - minY) / 22);
    for (let x = minX; x <= maxX; x += step) {
      for (let y = minY; y <= maxY; y += step) {
        consider(x, y);
      }
    }
  }

  if (best) {
    let [bx, by] = best;
    for (const step of [0.08, 0.03, 0.01]) {
      for (const [dx, dy] of [
        [step, 0],
        [-step, 0],
        [0, step],
        [0, -step],
        [step, step],
        [step, -step],
        [-step, step],
        [-step, -step],
      ]) {
        const nx = bx + dx;
        const ny = by + dy;
        const d = Math.hypot(nx - target[0], ny - target[1]);
        if (d < bestDist && probe(nx, ny)) {
          bx = nx;
          by = ny;
          bestDist = d;
        }
      }
    }
    return [Math.round(bx * 1000) / 1000, Math.round(by * 1000) / 1000];
  }

  return fallbackCenter ? [...fallbackCenter] : target;
}

// Tính độ chồng lấn (mét) theo định lý trục tách (SAT); <= 0 nghĩa là hai hộp tách rời hoặc chỉ chạm biên.
export function overlapDepthSAT(itemA, itemB, eps = 1e-6) {
  const ca = boxFootprintCorners(itemA);
  const cb = boxFootprintCorners(itemB);
  const axes = [];
  for (const corners of [ca, cb]) {
    for (let i = 0; i < 2; i += 1) {
      const dx = corners[i + 1][0] - corners[i][0];
      const dy = corners[i + 1][1] - corners[i][1];
      const len = Math.hypot(dx, dy);
      if (len > EPS) axes.push([-dy / len, dx / len]);
    }
  }
  let minOverlap = Infinity;
  for (const [ax, ay] of axes) {
    let minA = Infinity;
    let maxA = -Infinity;
    for (const [x, y] of ca) {
      const p = x * ax + y * ay;
      if (p < minA) minA = p;
      if (p > maxA) maxA = p;
    }
    let minB = Infinity;
    let maxB = -Infinity;
    for (const [x, y] of cb) {
      const p = x * ax + y * ay;
      if (p < minB) minB = p;
      if (p > maxB) maxB = p;
    }
    const overlap = Math.min(maxA, maxB) - Math.max(minA, minB);
    if (overlap <= eps) return 0;
    if (overlap < minOverlap) minOverlap = overlap;
  }
  return minOverlap === Infinity ? 0 : minOverlap;
}

export function boxesOverlapSAT(itemA, itemB, eps = 1e-6) {
  return overlapDepthSAT(itemA, itemB, eps) > 0;
}

export function findCollisions(objects, eps = 1e-6) {
  const pairs = [];
  for (let i = 0; i < objects.length; i += 1) {
    for (let j = i + 1; j < objects.length; j += 1) {
      const depth = overlapDepthSAT(objects[i], objects[j], eps);
      if (depth > 0) {
        pairs.push({
          a: objects[i].id,
          b: objects[j].id,
          categoryA: objects[i].category,
          categoryB: objects[j].category,
          depth,
        });
      }
    }
  }
  return pairs;
}
