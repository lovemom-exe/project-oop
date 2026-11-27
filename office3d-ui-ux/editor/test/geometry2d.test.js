import assert from 'node:assert/strict';
import test from 'node:test';
import {
  boxesOverlapSAT,
  distance2D,
  findCollisions,
  footprintInside,
  nearestValidCenter,
  pointInPolygon,
} from '../src/geometry2d.js';

const RECT = [
  [0, 0],
  [5, 0],
  [5, 4],
  [0, 4],
];

const L_ROOM = [
  [0, 0],
  [5, 0],
  [5, 2],
  [2, 2],
  [2, 4],
  [0, 4],
];

test('pointInPolygon xử lý đúng phòng lồi, phòng lõm chữ L và điểm trên cạnh', () => {
  assert.equal(pointInPolygon([2.5, 2.0], RECT), true);
  assert.equal(pointInPolygon([0.0, 2.0], RECT), true);
  assert.equal(pointInPolygon([5.1, 2.0], RECT), false);

  // Phần khuyết của chữ L nằm ngoài phòng, hai nhánh và cạnh biên nằm trong phòng.
  assert.equal(pointInPolygon([1.0, 3.0], L_ROOM), true);
  assert.equal(pointInPolygon([4.0, 1.0], L_ROOM), true);
  assert.equal(pointInPolygon([2.0, 2.0], L_ROOM), true);
  assert.equal(pointInPolygon([3.2, 3.0], L_ROOM), false);
});

test('footprintInside chặn hộp đặt chéo vắt qua góc lõm chữ L', () => {
  // Ca kiểm chứng từ review T03: 4 góc thuộc 2 nhánh nhưng thân bàn đi qua vùng ngoài phòng.
  const diagonalAcrossNotch = {
    center: [2.6, 2.6, 0.375],
    size: [3.4, 0.3, 0.75],
    yaw_deg: -45,
  };
  assert.equal(footprintInside(diagonalAcrossNotch, L_ROOM), false);

  // Hộp nằm trọn trong một nhánh của phòng chữ L.
  const insideLowerWing = {
    center: [3.5, 1.0, 0.375],
    size: [1.4, 0.7, 0.75],
    yaw_deg: 0,
  };
  assert.equal(footprintInside(insideLowerWing, L_ROOM), true);

  // Hộp kê sát tường và sát góc lõm vẫn hợp lệ.
  const flushWall = {
    center: [0.7, 0.35, 0.375],
    size: [1.4, 0.7, 0.75],
    yaw_deg: 0,
  };
  assert.equal(footprintInside(flushWall, L_ROOM), true);

  const flushConcaveEdge = {
    center: [1.3, 2.6, 0.375],
    size: [1.4, 0.7, 0.75],
    yaw_deg: 0,
  };
  assert.equal(footprintInside(flushConcaveEdge, L_ROOM), true);

  // Bàn tràn qua biên lõm y = 2 ở nhánh phải.
  const crossingNotchEdge = {
    center: [3.5, 1.8, 0.375],
    size: [1.4, 0.7, 0.75],
    yaw_deg: 0,
  };
  assert.equal(footprintInside(crossingNotchEdge, L_ROOM), false);
});

test('nearestValidCenter kéo hộp chéo ở góc lõm về vị trí hợp lệ trong phòng chữ L', () => {
  const item = {
    center: [2.6, 2.6, 0.375],
    size: [3.4, 0.3, 0.75],
    yaw_deg: -45,
  };
  const [nx, ny] = nearestValidCenter(item, L_ROOM);
  assert.equal(footprintInside({ ...item, center: [nx, ny, 0.375] }, L_ROOM), true);
});

test('SAT phát hiện đúng tách rời, chạm biên, chồng nhau và xoay 45 độ', () => {
  const a = { id: 'o0', category: 'desk', center: [1.0, 1.0, 0.4], size: [1.0, 1.0, 0.8], yaw_deg: 0 };
  const apart = { id: 'o1', category: 'desk', center: [3.5, 1.0, 0.4], size: [1.0, 1.0, 0.8], yaw_deg: 0 };
  const touching = { id: 'o2', category: 'desk', center: [2.0, 1.0, 0.4], size: [1.0, 1.0, 0.8], yaw_deg: 0 };
  const overlapping = { id: 'o3', category: 'chair', center: [1.7, 1.0, 0.4], size: [1.0, 1.0, 0.8], yaw_deg: 0 };
  const rotatedNear = {
    id: 'o4',
    category: 'chair',
    center: [1.95, 1.95, 0.4],
    size: [1.0, 1.0, 0.8],
    yaw_deg: 45,
  };
  const rotatedHit = {
    id: 'o5',
    category: 'chair',
    center: [1.75, 1.75, 0.4],
    size: [1.0, 1.0, 0.8],
    yaw_deg: 45,
  };

  assert.equal(boxesOverlapSAT(a, apart), false);
  assert.equal(boxesOverlapSAT(a, touching), false);
  assert.equal(boxesOverlapSAT(a, overlapping), true);
  assert.equal(boxesOverlapSAT(a, rotatedNear), false);
  assert.equal(boxesOverlapSAT(a, rotatedHit), true);

  const pairs = findCollisions([a, apart, overlapping]);
  assert.equal(pairs.length, 1);
  assert.equal(pairs[0].a, 'o0');
  assert.equal(pairs[0].b, 'o3');
  assert.ok(Math.abs(distance2D([0, 0], [3, 4]) - 5) < 1e-9);
});
