import test from 'node:test';
import assert from 'node:assert/strict';
import {
  boxesIntersect,
  footprintInside,
  pointInPolygon,
} from '../src/geometry2d.js';

const rectangle = [[0, 0], [4, 0], [4, 3], [0, 3]];
const lShape = [[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]];

function box(center, size = [2, 1], yaw_deg = 0) {
  return { center, size, yaw_deg };
}

test('điểm trong đa giác lồi và trên cạnh được nhận diện', () => {
  assert.equal(pointInPolygon([2, 1], rectangle), true);
  assert.equal(pointInPolygon([4, 1], rectangle), true);
  assert.equal(pointInPolygon([5, 1], rectangle), false);
});

test('điểm trong đa giác chữ L xử lý đúng vùng lõm và cạnh', () => {
  assert.equal(pointInPolygon([0.5, 3], lShape), true);
  assert.equal(pointInPolygon([2, 2], lShape), false);
  assert.equal(pointInPolygon([1, 2], lShape), true);
});

test('chân hộp phải nằm trong đa giác kể cả ở góc lõm chữ L', () => {
  assert.equal(footprintInside(box([0.5, 2], [0.4, 0.4]), lShape), true);
  assert.equal(footprintInside(box([2, 2], [0.4, 0.4]), lShape), false);
});

test('chân hộp chéo không thể cắt qua góc lõm phòng chữ L', () => {
  const room = [[0, 0], [5, 0], [5, 2], [2, 2], [2, 4], [0, 4]];
  const item = box([2.6, 2.6], [3.4, 0.3], -45);
  assert.equal(pointInPolygon(item.center, room), false);
  assert.equal(footprintInside(item, room), false);
});

test('hộp nằm trọn trong một nhánh chữ L và hộp chạm tường đều hợp lệ', () => {
  assert.equal(footprintInside(box([0.5, 3], [0.6, 0.4]), lShape), true);
  assert.equal(footprintInside(box([0.5, 3], [1, 0.4]), lShape), true);
});

test('SAT phân biệt rời nhau, tiếp xúc và chồng lấn', () => {
  assert.equal(boxesIntersect(box([0, 0]), box([2.1, 0])), false);
  assert.equal(boxesIntersect(box([0, 0]), box([2, 0])), true);
  assert.equal(boxesIntersect(box([0, 0]), box([1.5, 0])), true);
});

test('SAT xét đúng hình chữ nhật xoay 45 độ', () => {
  assert.equal(boxesIntersect(box([0, 0], [2, 0.2], 45), box([-0.8, 0.8], [2, 0.2])), false);
  assert.equal(boxesIntersect(box([0, 0], [2, 0.2], 45), box([0, 0], [0.2, 2])), true);
});
