import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import config, { scanSamples } from '../src/vite.config.js';

test('gói phát hành không đưa dữ liệu S3DIS vào trang mẫu', () => {
  assert.equal(config({ mode: 'production' }).plugins.length, 0);
  for (const mode of ['development', 'api', 'static']) {
    assert.equal(config({ mode }).plugins[0].name, 'local-scan-samples');
  }
});

test('chỉ liệt kê phòng có đủ tệp 2D, 3D và không đóng gói PLY gốc', (t) => {
  const base = mkdtempSync(join(tmpdir(), 'office3d-samples-'));
  t.after(() => rmSync(base, { recursive: true, force: true }));
  const catalog = (plugin) => JSON.parse(plugin.config().define['import.meta.env.OFFICE_SAMPLES']);
  assert.deepEqual(catalog(scanSamples(base)), []);
  for (const number of [9, 15, 7]) {
    const dir = join(base, 'office_' + number);
    mkdirSync(dir);
    for (const key of ['floorplan.png', 'floorplan.svg', 'section.svg', 'scene.glb', 'input.ply']) {
      writeFileSync(join(dir, key), key);
    }
    writeFileSync(join(dir, 'layout.json'), JSON.stringify({ version: '0.1' }));
    if (number !== 15) writeFileSync(join(dir, 'scan.glb'), 'scan');
  }
  const plugin = scanSamples(base);
  assert.deepEqual(catalog(plugin).map((room) => room.name), ['Office 9', 'Office 7']);
  writeFileSync(join(base, 'office_15', 'scan.glb'), 'scan');
  const complete = scanSamples(base);
  const rooms = catalog(complete);
  assert.deepEqual(rooms.map((room) => room.name), ['Office 9', 'Office 15', 'Office 7']);
  const assets = [];
  complete.generateBundle.call({ emitFile: (file) => assets.push('/' + file.fileName) });
  assert.equal(assets.length, 18);
  assert.ok(!assets.some((url) => url.endsWith('.ply')));
  assert.deepEqual(assets, rooms.flatMap((room) => Object.values(room.artifact_urls)));
});
