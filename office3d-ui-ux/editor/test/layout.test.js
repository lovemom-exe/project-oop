import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createCatalogItem, nextObjectId } from '../src/catalog.js';
import { footprintInside } from '../src/geometry2d.js';
import {
  SCHEMA_VERSION,
  clampToRoom,
  createCustomRoomLayout,
  parseLayout,
  roomToThree,
  serializeLayout,
  threeToRoom,
} from '../src/layout.js';

test('Chu trình thêm, xoá, sửa số và tuần tự hoá giữ nguyên lược đồ 0.1', () => {
  const raw = readFileSync(new URL('../public/sample-l-layout.json', import.meta.url), 'utf8');
  const data = parseLayout(raw);
  assert.equal(data.version, SCHEMA_VERSION);

  // Xoá một đồ vật rồi thêm hai món mới từ danh mục: id không trùng.
  data.objects = data.objects.filter((o) => o.id !== 'o1');
  const added1 = createCatalogItem('desk', data.room, data.objects);
  assert.equal(added1.id, 'o1');
  data.objects.push(added1);

  const added2 = createCatalogItem('plant', data.room, data.objects);
  assert.equal(added2.id, nextObjectId(data.objects));
  data.objects.push(added2);

  // Sửa thông số và ép giữ trong phòng chữ L.
  added1.center = [4.9, 3.6, added1.size[2] / 2];
  clampToRoom(added1, data.room);
  assert.equal(footprintInside(added1, data.room.floor_polygon), true);

  const text = serializeLayout(data);
  const reloaded = parseLayout(text);
  assert.equal(reloaded.version, '0.1');
  assert.equal(reloaded.units, 'meter');
  assert.equal(reloaded.up_axis, 'z');
  const ids = new Set(reloaded.objects.map((o) => o.id));
  assert.equal(ids.size, reloaded.objects.length);

  // Kiểm quy đổi trục Z-up <-> Y-up là song ánh.
  const p = [1.25, 3.4, 0.75];
  const roundtrip = threeToRoom(roomToThree(p));
  assert.ok(Math.hypot(p[0] - roundtrip[0], p[1] - roundtrip[1], p[2] - roundtrip[2]) < 1e-9);
});

test('Tất cả 4 mẫu phòng thiết kế sẵn đều hợp lệ lược đồ 0.1', () => {
  for (const name of [
    'sample-layout.json',
    'sample-l-layout.json',
    'sample-meeting-layout.json',
    'sample-cowork-layout.json',
  ]) {
    const raw = readFileSync(new URL(`../public/${name}`, import.meta.url), 'utf8');
    const parsed = parseLayout(raw);
    assert.equal(parsed.version, SCHEMA_VERSION);
    assert.ok(parsed.objects.length >= 6);
  }
});

test('createCustomRoomLayout tạo đúng phòng chữ nhật và chữ L với kích thước tuỳ chọn', () => {
  const rect = createCustomRoomLayout({ shape: 'rect', width: 8.4, depth: 5.6, height: 3.1 });
  assert.equal(rect.room.walls.length, 4);
  assert.equal(rect.room.height, 3.1);
  assert.ok(rect.room.openings.length >= 1);
  assert.equal(parseLayout(serializeLayout(rect)).room.height, 3.1);

  const lRoom = createCustomRoomLayout({
    shape: 'l_shape',
    width: 7.2,
    depth: 5.4,
    height: 2.9,
    cutX: 4.0,
    cutY: 2.6,
  });
  assert.equal(lRoom.room.floor_polygon.length, 6);
  assert.equal(parseLayout(serializeLayout(lRoom)).room.walls.length, 6);
});
