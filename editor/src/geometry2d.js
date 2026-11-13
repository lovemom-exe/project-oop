const EPSILON = 1e-9;

function cross(a, b, c) {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

function pointOnSegment(point, start, end) {
  return Math.abs(cross(start, end, point)) <= EPSILON
    && point[0] >= Math.min(start[0], end[0]) - EPSILON
    && point[0] <= Math.max(start[0], end[0]) + EPSILON
    && point[1] >= Math.min(start[1], end[1]) - EPSILON
    && point[1] <= Math.max(start[1], end[1]) + EPSILON;
}

export function pointInPolygon(point, polygon) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i, i += 1) {
    const start = polygon[j];
    const end = polygon[i];
    if (pointOnSegment(point, start, end)) return true;
    const crosses = (start[1] > point[1]) !== (end[1] > point[1]);
    if (crosses && point[0] < ((end[0] - start[0]) * (point[1] - start[1]))
      / (end[1] - start[1]) + start[0]) {
      inside = !inside;
    }
  }
  return inside;
}

export function boxCorners(item, center = item.center) {
  const angle = (item.yaw_deg * Math.PI) / 180;
  const cosine = Math.cos(angle);
  const sine = Math.sin(angle);
  const halfLength = item.size[0] / 2;
  const halfWidth = item.size[1] / 2;
  return [
    [-halfLength, -halfWidth],
    [halfLength, -halfWidth],
    [halfLength, halfWidth],
    [-halfLength, halfWidth],
  ].map(([x, y]) => [
    center[0] + x * cosine - y * sine,
    center[1] + x * sine + y * cosine,
  ]);
}

function pointStrictlyInsideBox(point, item, center) {
  const angle = (item.yaw_deg * Math.PI) / 180;
  const cosine = Math.cos(angle);
  const sine = Math.sin(angle);
  const dx = point[0] - center[0];
  const dy = point[1] - center[1];
  const localX = dx * cosine + dy * sine;
  const localY = -dx * sine + dy * cosine;
  return Math.abs(localX) < item.size[0] / 2 - EPSILON
    && Math.abs(localY) < item.size[1] / 2 - EPSILON;
}

function segmentsCrossProperly(a, b, c, d) {
  const firstSide = cross(a, b, c);
  const secondSide = cross(a, b, d);
  const thirdSide = cross(c, d, a);
  const fourthSide = cross(c, d, b);
  return ((firstSide > EPSILON && secondSide < -EPSILON)
      || (firstSide < -EPSILON && secondSide > EPSILON))
    && ((thirdSide > EPSILON && fourthSide < -EPSILON)
      || (thirdSide < -EPSILON && fourthSide > EPSILON));
}

export function footprintInside(item, polygon, center = item.center) {
  const corners = boxCorners(item, center);
  if (!corners.every((corner) => pointInPolygon(corner, polygon))) return false;

  if (polygon.some((point) => pointStrictlyInsideBox(point, item, center))) return false;

  for (let i = 0; i < polygon.length; i += 1) {
    const start = polygon[i];
    const end = polygon[(i + 1) % polygon.length];
    for (let j = 0; j < corners.length; j += 1) {
      if (segmentsCrossProperly(start, end, corners[j], corners[(j + 1) % corners.length])) {
        return false;
      }
    }
  }
  return true;
}

function projection(polygon, axis) {
  const values = polygon.map((point) => point[0] * axis[0] + point[1] * axis[1]);
  return [Math.min(...values), Math.max(...values)];
}

function separatedOnAxes(first, second, axes) {
  return axes.some((axis) => {
    const a = projection(first, axis);
    const b = projection(second, axis);
    return a[1] < b[0] - EPSILON || b[1] < a[0] - EPSILON;
  });
}

export function boxesIntersect(first, second) {
  const firstCorners = boxCorners(first);
  const secondCorners = boxCorners(second);
  const axes = [];
  for (const corners of [firstCorners, secondCorners]) {
    for (let i = 0; i < 2; i += 1) {
      const a = corners[i];
      const b = corners[i + 1];
      const dx = b[0] - a[0];
      const dy = b[1] - a[1];
      const length = Math.hypot(dx, dy);
      axes.push([-dy / length, dx / length]);
    }
  }
  return !separatedOnAxes(firstCorners, secondCorners, axes);
}

export function distance2d(first, second) {
  return Math.hypot(second[0] - first[0], second[1] - first[1]);
}

export function polygonCentroid(polygon) {
  let areaTwice = 0;
  let x = 0;
  let y = 0;
  for (let i = 0; i < polygon.length; i += 1) {
    const a = polygon[i];
    const b = polygon[(i + 1) % polygon.length];
    const factor = a[0] * b[1] - b[0] * a[1];
    areaTwice += factor;
    x += (a[0] + b[0]) * factor;
    y += (a[1] + b[1]) * factor;
  }
  if (Math.abs(areaTwice) <= EPSILON) {
    return [
      polygon.reduce((sum, point) => sum + point[0], 0) / polygon.length,
      polygon.reduce((sum, point) => sum + point[1], 0) / polygon.length,
    ];
  }
  return [x / (3 * areaTwice), y / (3 * areaTwice)];
}

export function nearestValidCenter(item, polygon, preferred = item.center, step = 0.05) {
  if (footprintInside(item, polygon, preferred)) return [...preferred];
  const xs = polygon.map((point) => point[0]);
  const ys = polygon.map((point) => point[1]);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  let nearest = null;
  let bestDistance = Infinity;
  for (let y = minY; y <= maxY + EPSILON; y += step) {
    for (let x = minX; x <= maxX + EPSILON; x += step) {
      const candidate = [x, y];
      if (!footprintInside(item, polygon, candidate)) continue;
      const distance = (x - preferred[0]) ** 2 + (y - preferred[1]) ** 2;
      if (distance < bestDistance) {
        nearest = candidate;
        bestDistance = distance;
      }
    }
  }
  return nearest;
}
