import test from 'node:test';
import assert from 'node:assert/strict';
import { parseLayout, serializeLayout } from '../src/layout.js';
import { dimensions } from '../src/measurements.js';
import { duplicateItem, editedItem, validateItem } from '../src/planner/objects.js';
import { createCustomRoomLayout } from '../../office3d-ui-ux/editor/src/layout.js';
import { createCatalogItem } from '../../office3d-ui-ux/editor/src/catalog.js';
import { History } from '../../office3d-ui-ux/editor/src/history.js';
import {
  boxesOverlapSAT, pointInPolygon, findCollisions,
} from '../../office3d-ui-ux/editor/src/geometry2d.js';

test('giữ cả chân đồ trong đa giác, kể cả góc lõm', () => {
  const { room } = createCustomRoomLayout({ shape: 'l_shape', width: 6, depth: 4 });
  assert.equal(pointInPolygon([6, 1], room.floor_polygon), true);
  assert.equal(pointInPolygon([5, 3], room.floor_polygon), false);
  assert.equal(pointInPolygon([5, 1], room.floor_polygon), true);
  assert.ok(Math.abs(dimensions(room).area - 18.6) < 0.001);
  const item = createCatalogItem('desk', room);
  assert.throws(() => editedItem(item, room, [3, 2, 0, 1.4, 0.7, 0.75]), /vượt/);
  assert.throws(() => editedItem(item, room, [1, 1, 0, -1, 1, 1]), /dương/);
  assert.throws(() => editedItem(item, room, [1, 1, 0, 1, 1, 6]), /vượt/);
});

test('chân hộp quay, chạm hoặc chồng lấn', () => {
  const { room } = createCustomRoomLayout();
  const a = editedItem(createCatalogItem('desk', room), room, [1, 1, 0, 1, 1, 1]);
  const other = (x, angle) => editedItem(a, room, [x, 1, angle, 1, 1, 1]);
  assert.equal(boxesOverlapSAT(a, other(2.1, 0)), false);
  assert.equal(boxesOverlapSAT(a, other(2, 0)), false);
  assert.equal(boxesOverlapSAT(a, other(1.8, 0)), true);
  assert.equal(boxesOverlapSAT(a, other(2.1, 45)), true);
});

test('xuất đúng lược đồ sau khi nhân bản và sửa vị trí', () => {
  const layout = createCustomRoomLayout();
  const item = createCatalogItem('desk', layout.room);
  layout.objects.push(item);
  const copy = duplicateItem(item, layout);
  layout.objects.push(validateItem(copy, layout.room));
  assert.equal(findCollisions(layout.objects).length, 0);
  assert.notEqual(copy.id, item.id);
  layout.objects.shift();
  layout.objects[0] = editedItem(copy, layout.room, [2, 2, 390, 1.2, 1, 1]);
  const saved = parseLayout(serializeLayout(layout));
  assert.equal(saved.version, '0.1');
  assert.equal(saved.objects[0].yaw_deg, 30);
  assert.deepEqual(saved.objects[0].center, [2, 2, 0.5]);
});

test('hoàn tác 50 bước và bỏ nhánh làm lại khi sửa tiếp', () => {
  const history = new History();
  history.reset({ n: 0 });
  for (let n = 1; n <= 60; n++) history.push({ n });
  assert.equal(history.undoCount, 50);
  assert.equal(history.undo().n, 59);
  assert.equal(history.redo().n, 60);
  while (history.canUndo) history.undo();
  assert.equal(history.present.n, 10);
  history.push({ n: 70 });
  assert.equal(history.canRedo, false);
});
