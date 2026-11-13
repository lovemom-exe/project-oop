import test from 'node:test';
import assert from 'node:assert/strict';
import { clampToRoom, serializeLayout } from '../src/layout.js';
import { footprintInside, nearestValidCenter } from '../src/geometry2d.js';

const room = {
  floor_polygon: [[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]],
};

function sampleItem(id = 'o0') {
  return {
    id,
    category: 'desk',
    center: [2, 2, 0.3],
    size: [0.4, 0.4, 0.6],
    yaw_deg: 0,
    asset: null,
    confidence: 1,
  };
}

test('đồ vật rời vùng chữ L trở về vị trí hợp lệ gần nhất đã lưu', () => {
  const item = sampleItem();
  clampToRoom(item, room, [0.5, 2]);
  assert.deepEqual(item.center, [0.5, 2, 0.3]);
  assert.equal(footprintInside(item, room.floor_polygon), true);
});

test('clamp dùng tâm hợp lệ gần nhất khi tâm trước đó ở góc lõm chữ L', () => {
  const item = sampleItem();
  const preferred = [2, 2];
  const nearest = nearestValidCenter(item, room.floor_polygon, preferred);
  assert.ok(nearest);
  assert.equal(footprintInside(item, room.floor_polygon, nearest), true);

  clampToRoom(item, room, preferred);
  assert.deepEqual(item.center.slice(0, 2), nearest);
  assert.equal(footprintInside(item, room.floor_polygon), true);
});

test('tuần tự hoá giữ schema 0.1 và từ chối id đồ vật trùng', () => {
  const data = {
    version: '0.1',
    units: 'meter',
    up_axis: 'z',
    room: {
      height: 2.7,
      floor_polygon: [[0, 0], [4, 0], [4, 3], [0, 3]],
      walls: [],
      openings: [],
    },
    objects: [sampleItem('o0')],
    provenance: { source: 'test' },
  };
  const changed = structuredClone(data);
  changed.objects.push(sampleItem('o1'));
  changed.objects[1].center[0] = 1.25;
  changed.objects[1].size[0] = 1.2;
  changed.objects = changed.objects.filter((item) => item.id !== 'o0');
  const serialized = JSON.parse(serializeLayout(changed));
  assert.equal(serialized.version, '0.1');
  assert.equal(serialized.units, 'meter');
  assert.equal(serialized.up_axis, 'z');
  assert.deepEqual(serialized.objects.map((item) => item.id), ['o1']);
  assert.equal(serialized.objects[0].center[0], 1.25);
  assert.equal(serialized.objects[0].confidence, 1);
  assert.throws(() => serializeLayout({ ...data, objects: [sampleItem(), sampleItem()] }), /trùng/);
});
