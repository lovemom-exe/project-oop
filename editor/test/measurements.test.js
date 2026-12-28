import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { calibrate, dimensions, lengthOf, scaleNote } from '../src/measurements.js';

const sample = JSON.parse(readFileSync(new URL('../public/sample-layout.json', import.meta.url)));
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, `${a} ≠ ${b}`);

test('diện tích phòng chữ L tính theo đường bao', () => {
  const geometry = dimensions({
    floor_polygon: [[0, 0], [5.2, 0], [5.2, 2], [2.4, 2], [2.4, 3.8], [0, 3.8]],
    walls: [],
  });
  close(geometry.area, 14.72);
  close(geometry.width, 5.2);
  close(geometry.depth, 3.8);
});

test('tỉ lệ tác động đến cửa, phòng, đồ vật và giữ bản gốc', () => {
  const input = structuredClone(sample);
  input.room.openings.push({
    id: 'd0', type: 'door', wall: 'w0', offset: 1, width: 0.8, height: 2.1, sill: 0,
  });
  const result = calibrate(input, 'w0', 10.4, 'w1', 8);
  close(lengthOf(result.room.walls[1]), 7.6);
  close(result.room.height, 5.4);
  close(dimensions(result.room).area, 4 * 19.76);
  close(result.room.openings[0].offset, 2);
  close(result.room.openings[0].width, 1.6);
  close(result.objects[0].size[0], 2.8);
  close(result.objects[0].center[1], 1.2);
  close(result.provenance.wall_check.error_pct, 5);
  assert.equal(result.provenance.metric_scale_verified, false);
  assert.match(scaleNote(result), /vượt ngưỡng/);
  close(input.room.height, 2.7);
  assert.deepEqual(input.objects, sample.objects);
  const again = calibrate(result, 'w0', 5.2);
  assert.equal(again.provenance.wall_check, undefined);
  close(again.provenance.scale_factor, 1);
});

test('không dùng tường chuẩn để tự xác nhận độ chính xác', () => {
  assert.throws(() => calibrate(sample, 'w0', 5, 'w0', 5), /khác/);
  for (const value of [0, NaN, Infinity, -1]) {
    assert.throws(() => calibrate(sample, 'w0', value));
  }
});

test('tỉ lệ in dùng mm và không phụ thuộc mức phóng giao diện', async () => {
  const { paperSize } = await import('../src/print.js');
  const size = paperSize(844, 759, 120);
  assert.equal(size.denominator, 50);
  close(120 * size.widthMm / 844, 20);
  assert.equal(paperSize(1100, 800, 120).denominator, 75);
  assert.throws(() => paperSize(844, 759, 0));
});
