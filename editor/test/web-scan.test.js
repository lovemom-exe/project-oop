import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { roomToThree } from '../src/layout.js';
import { drawPlan } from '../src/web-plan.js';
import { scanRoom } from '../src/web-scan.js';

const python = fileURLToPath(new URL('../../.venv/bin/python', import.meta.url));
const synth = { skip: !existsSync(python) && 'Cần .venv để chạy office3d.synth' };

function binary(points) {
  const header = Buffer.from([
    'ply', 'format binary_little_endian 1.0', 'element vertex ' + points.length / 3,
    'property float x', 'property float y', 'property float z', 'end_header', '',
  ].join('\n'));
  const data = Buffer.concat([header, new Uint8Array(points.buffer)]);
  return data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength);
}

function synthetic(shape) {
  const program = `
import sys
from office3d.synth import make_synthetic_room, make_l_shaped_room, SyntheticRoomSpec
c, _ = ${shape}
sys.stdout.buffer.write(c.points.astype("<f4").tobytes())
`;
  const data = execFileSync(python, ['-c', program], { maxBuffer: 8000000 });
  return new Float32Array(data.buffer.slice(data.byteOffset, data.byteOffset + data.length));
}

test('phòng tổng hợp có đồ đạc, nhiễu 5 mm, sai số mỗi chiều dưới 1%', synth, () => {
  for (let i = 0; i < 5; i++) {
    const points = synthetic(`make_synthetic_room(SyntheticRoomSpec(seed=${i}))`);
    const up = i % 2 ? 'y' : 'z';
    for (let j = 0; j < points.length; j += 3) {
      const p = [points[j] + 6, points[j+1] - 11, points[j+2] + 0.4];
      points.set(up === 'y' ? roomToThree(p) : p, j);
    }
    const { layout, cloud } = scanRoom(binary(points), up);
    const [width, depth] = layout.room.floor_polygon[2];
    assert.ok(Math.abs(width / 5.2 - 1) < 0.01);
    assert.ok(Math.abs(depth / 3.8 - 1) < 0.01);
    assert.ok(Math.abs(layout.room.height / 2.7 - 1) < 0.01);
    assert.equal(layout.provenance.metric_scale_verified, false);
    assert.equal(cloud.position.count, points.length / 3);
    assert.equal(layout.room.walls.length, 4);
    assert.match(drawPlan(layout), /5\.20 m/);
  }
});

test('không vẽ khung chữ nhật cho phòng chữ L tổng hợp', synth, () => {
  assert.throws(() => scanRoom(binary(synthetic('make_l_shaped_room()'))), /bốn tường/);
});

test('từ chối PLY rỗng, dữ liệu phẳng và số lượng đỉnh vượt giới hạn', () => {
  assert.throws(() => scanRoom(new ArrayBuffer(0)), /PLY/);
  assert.throws(() => scanRoom(binary(new Float32Array(1600 * 3))), /bốn tường/);
  const text = 'ply\nformat ascii 1.0\nelement vertex 9999999999\nend_header\n';
  assert.throws(() => scanRoom(new TextEncoder().encode(text).buffer), /PLY/);
});
