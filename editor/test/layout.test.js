import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  clampToRoom,
  normalizeDegrees,
  parseLayout,
  roomBounds,
  roomToThree,
  serializeLayout,
  threeToRoom,
  updateItemFromThree,
} from '../src/layout.js';

const sampleText = readFileSync(new URL('../public/sample-layout.json', import.meta.url), 'utf8');

test('room coordinates map to Y up and round-trip without changing units', () => {
  assert.deepEqual(roomToThree([1.25, -2.5, 0.75]), [1.25, 0.75, 2.5]);
  assert.deepEqual(threeToRoom([1.25, 0.75, 2.5]), [1.25, -2.5, 0.75]);
  for (const item of parseLayout(sampleText).objects) {
    assert.deepEqual(threeToRoom(roomToThree(item.center)), item.center);
  }
});

test('parseLayout rejects unsupported versions, units, axes and missing floors', () => {
  for (const patch of [{ version: '0.2' }, { units: 'cm' }, { up_axis: 'y' }]) {
    assert.throws(() => parseLayout(JSON.stringify({ ...JSON.parse(sampleText), ...patch })));
  }
  const layout = JSON.parse(sampleText);
  layout.room.floor_polygon = [[0, 0], [1, 0]];
  assert.throws(() => parseLayout(JSON.stringify(layout)), /ít hơn 3 đỉnh/);
  assert.throws(() => parseLayout('{'), SyntaxError);
});

test('room bounds include negative coordinates and clamp rotated footprints', () => {
  const room = { floor_polygon: [[-1, -2], [5, -2], [5, 4], [-1, 4]] };
  assert.deepEqual(roomBounds(room), { minX: -1, maxX: 5, minY: -2, maxY: 4 });
  const item = { center: [10, -10, 0.5], size: [2, 1, 1], yaw_deg: 90 };
  assert.equal(clampToRoom(item, room), item);
  assert.deepEqual(item.center, [4.5, -1, 0.5]);
});

test('transform updates keep height, normalize yaw and clamp in room coordinates', () => {
  const { room, objects } = parseLayout(sampleText);
  const item = objects[0];
  const result = updateItemFromThree(item, [10, 99, 10], (450 * Math.PI) / 180, room);
  assert.equal(result, item);
  assert.ok(Math.abs(item.center[0] - 4.85) < 1e-12);
  assert.ok(Math.abs(item.center[1] - 0.7) < 1e-12);
  assert.equal(item.center[2], 0.375);
  assert.equal(item.yaw_deg, 90);
  updateItemFromThree(item, [2, 99, -2], (-30.126 * Math.PI) / 180, room);
  assert.deepEqual(item.center, [2, 2, 0.375]);
  assert.equal(item.yaw_deg, -30.13);
});

test('yaw normalization preserves the existing interval', () => {
  for (const [input, expected] of [[0, 0], [180, 180], [-180, 180], [540, 180], [270, -90]]) {
    assert.equal(normalizeDegrees(input), expected);
  }
});

test('serialization preserves schema and metadata after object edits', () => {
  const layout = parseLayout(sampleText);
  const added = { ...structuredClone(layout.objects[0]), id: 'o6', confidence: 1 };
  layout.objects.push(added);
  layout.objects = layout.objects.filter((item) => item.id !== 'o0');
  updateItemFromThree(added, [2, 0.375, -2], Math.PI / 4, layout.room);
  added.size = [1.2, 0.6, 0.8];
  added.center[2] = 0.4;
  const text = serializeLayout(layout);
  const restored = parseLayout(text);
  assert.ok(text.endsWith('\n'));
  assert.deepEqual(restored, layout);
  assert.equal(restored.version, '0.1');
  assert.equal(restored.units, 'meter');
  assert.equal(restored.up_axis, 'z');
  assert.equal(new Set(restored.objects.map((item) => item.id)).size, restored.objects.length);
});
