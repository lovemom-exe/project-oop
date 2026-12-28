import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEFAULT_CONFIG,
  adaptExperimentView,
  buildOverlaySvg,
  createObserverHub,
  parseConfigJson,
  recordsToCsv,
  validateConfigJson,
} from '../src/experiment.js';

test('validateConfigJson chấp nhận cấu hình v1 hợp lệ và từ chối giá trị vượt ngưỡng', () => {
  const valid = parseConfigJson(JSON.stringify(DEFAULT_CONFIG));
  assert.deepEqual(valid, DEFAULT_CONFIG);
  assert.throws(() => validateConfigJson({ ...DEFAULT_CONFIG, version: 2 }), /version/);
  assert.throws(() => validateConfigJson({ ...DEFAULT_CONFIG, preset: 'P99' }), /Preset/);
  assert.throws(() => validateConfigJson({ ...DEFAULT_CONFIG, n: 500000 }), /100000/);
  assert.throws(() => validateConfigJson({ ...DEFAULT_CONFIG, max_iter: 0 }), /max_iter/);
  assert.throws(() => validateConfigJson({ ...DEFAULT_CONFIG, epsilon_m: -0.1 }), /epsilon_m/);
  assert.throws(() => parseConfigJson('{not-json'), /cú pháp JSON/);
});

test('adaptExperimentView ánh xạ đầy đủ dữ liệu API, trạng thái và chế độ iterator thật', () => {
  const payload = {
    id: 'exp123',
    mode: 'compare',
    status: 'completed',
    step_mode: 'live_iterator',
    preview_xy: [[0, 0], [5, 0], [5, 4], [0, 4]],
    truth: { width_m: 5, depth_m: 4, area_m2: 20, rotation_deg: 0 },
    records: [
      {
        preset: 'P01',
        n: 20000,
        seed: 42,
        a: 'A1',
        b: 'B1',
        angle_error_deg: 0.1,
        edge_long_m: 5.01,
        edge_short_m: 3.99,
        max_edge_error_pct: 0.25,
        area_m2: 19.99,
        area_error_pct: 0.05,
        elapsed_ms: 12.3,
        iterations: 2,
        delta_m: null,
        bounds_m: [0, 5.01, 0, 3.99],
        status: 'completed',
      },
    ],
  };
  const view = adaptExperimentView(payload);
  assert.equal(view.stepModeLabel, 'Bước thật (iterator)');
  assert.equal(view.records[0].pair, 'A1B1');
  assert.equal(view.records[0].statusLabel, 'Hoàn tất');
  assert.equal(view.overlayLayers.length, 1);
  assert.equal(view.canExport, true);
});

test('buildOverlaySvg xuất SVG có chú giải và không chứa NaN/Infinity', () => {
  const view = adaptExperimentView({
    status: 'completed',
    step_mode: 'live_iterator',
    preview_xy: [[0, 0], [5, 4], [2.5, 2]],
    truth: { width_m: 5, depth_m: 4, area_m2: 20 },
    records: [
      { a: 'A1', b: 'B1', bounds_m: [0, 5, 0, 4], status: 'completed' },
      { a: 'A2', b: 'B2', bounds_m: [0.01, 4.99, 0.02, 4.01], status: 'completed' },
    ],
  });
  const svg = buildOverlaySvg(view);
  assert.match(svg, /Chú giải/);
  assert.match(svg, /A1B1/);
  assert.match(svg, /A2B2/);
  assert.doesNotMatch(svg, /NaN|Infinity|undefined|·/);
});

test('recordsToCsv giữ số đo thực, để trống delta null và loại bỏ NaN', () => {
  const csv = recordsToCsv([
    {
      preset: 'P02',
      n: 1000,
      seed: 42,
      a: 'A1',
      b: 'B1',
      angle_error_deg: 0.2,
      width_m: 5.0,
      depth_m: 4.0,
      edge_long_error_pct: 0.0,
      edge_short_error_pct: 0.0,
      max_edge_error_pct: 0.0,
      area_m2: 20.0,
      area_error_pct: Number.NaN,
      elapsed_ms: 4.5,
      iterations_a: 1,
      iterations_b: 1,
      iterations: 2,
      delta_m: null,
      status: 'completed',
    },
  ]);
  const lines = csv.trim().split('\n');
  assert.equal(lines.length, 2);
  assert.match(lines[0], /^preset,n,seed,a,b,/);
  assert.doesNotMatch(lines[1], /NaN|null|undefined/);
  assert.match(lines[1], /,completed$/);
});

test('createObserverHub nhận sự kiện cho cả A và B và tháo listener sạch sẽ', () => {
  const hub = createObserverHub();
  const seen = [];
  const off = hub.subscribe((ev) => seen.push(ev.subsystem));
  hub.emit({ subsystem: 'A', type: 'step' });
  hub.emit({ subsystem: 'B', type: 'step' });
  assert.equal(hub.size(), 1);
  off();
  assert.equal(hub.size(), 0);
  hub.emit({ subsystem: 'A', type: 'step' });
  assert.deepEqual(seen, ['A', 'B']);
});

test('bộ lọc view bỏ qua dữ liệu lỗi không hữu hạn cho lớp chồng', () => {
  const view = adaptExperimentView({
    status: 'failed',
    records: [
      { a: 'A1', b: 'B2', bounds_m: [0, Number.NaN, 0, 4], status: 'failed' },
    ],
  });
  assert.equal(view.overlayLayers.length, 0);
});
