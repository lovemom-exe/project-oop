import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEFAULT_CONFIG,
  adaptExperimentView,
  buildOverlaySvg,
  createExperimentController,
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

test('buildOverlaySvg vẽ đúng polygon xoay khác góc từ overlay_polygon_xy', () => {
  const view = adaptExperimentView({
    status: 'completed',
    preview_xy: [[2, -3], [7, 1]],
    records: [
      {
        a: 'A1',
        b: 'B1',
        bounds_m: [2, 7, -3, 1],
        overlay_polygon_xy: [[2, -3], [7, -3], [7, 1], [2, 1]],
        status: 'completed',
      },
      {
        a: 'A2',
        b: 'B1',
        bounds_m: [2, 7, -3, 1],
        overlay_polygon_xy: [[2.08, -2.95], [7.08, -2.82], [6.97, 1.18], [1.97, 1.05]],
        status: 'completed',
      },
    ],
  });
  const svg = buildOverlaySvg(view);
  assert.equal(svg.match(/<polygon /g)?.length, 2);
  assert.doesNotMatch(svg, /NaN|Infinity|undefined|·/);
});

test('controller khóa nút Step khi đang gửi và hủy phiên cũ khi start() phiên mới', async () => {
  const elements = new Map();
  const makeEl = (id, init = {}) => {
    const node = {
      id,
      value: '',
      textContent: '',
      innerHTML: '',
      disabled: false,
      dataset: {},
      children: [],
      replaceChildren(...items) { this.children = items; },
      appendChild(item) { this.children.push(item); return item; },
      append(...items) { this.children.push(...items); },
      addEventListener() {},
      removeEventListener() {},
      setAttribute() {},
      add() {},
      ...init,
    };
    elements.set(id, node);
    return node;
  };
  const defaults = {
    'exp-preset': { value: 'P01' },
    'exp-n': { value: '20000' },
    'exp-seed': { value: '42' },
    'exp-b': { value: 'B1' },
    'exp-epsilon': { value: '0.001' },
    'exp-max-iter': { value: '50' },
  };
  for (const id of [
    'exp-status', 'exp-step-mode', 'exp-step-next', 'exp-export-csv', 'exp-export-png',
    'exp-overlay', 'exp-results-body', 'exp-hist-a', 'exp-hist-b', 'exp-log',
    'exp-preset', 'exp-n', 'exp-seed', 'exp-b', 'exp-epsilon', 'exp-max-iter',
    'exp-align-root', 'exp-run-compare', 'exp-run-step', 'exp-reset',
    'exp-save-config', 'exp-load-config', 'exp-config-file',
  ]) {
    makeEl(id, defaults[id] ?? {});
  }
  const panel = { querySelector: (sel) => elements.get(sel.replace(/^#/, '')) };
  const prevDoc = globalThis.document;
  const prevOption = globalThis.Option;
  globalThis.document = {
    createElement: (tag) => makeEl(`__${tag}_${Math.random()}`),
  };
  globalThis.Option = function Option(text, value) {
    return { text, value };
  };
  try {
    const calls = [];
    let resolveStep;
    let createCount = 0;
    const fakeFetch = async (url, options = {}) => {
      calls.push([options.method ?? 'GET', url]);
      if (url === '/api/experiments/capabilities') {
        return Response.json({ available: true });
      }
      if (options.method === 'POST' && url === '/api/experiments') {
        createCount += 1;
        const id = `exp-${createCount}`;
        return Response.json({
          id,
          mode: 'step',
          status: 'ready',
          step_mode: 'live_iterator',
          config: { ...DEFAULT_CONFIG },
          records: [],
          session: { history_a: [], history_b: [] },
        });
      }
      if (url.endsWith('/step')) {
        return new Promise((resolve) => {
          resolveStep = () => resolve(Response.json({
            id: 'exp-1',
            mode: 'step',
            status: 'running_a',
            step_mode: 'live_iterator',
            config: { ...DEFAULT_CONFIG },
            records: [],
            session: {
              history_a: [{ k: 1, theta_rad: 0.1, cost: 0.2, done: false }],
              history_b: [],
            },
          }));
        });
      }
      if (url.endsWith('/cancel')) {
        return Response.json({ status: 'cancelled' });
      }
      return Response.json({ error: 'unexpected' }, { status: 404 });
    };

    const ctl = createExperimentController(panel, { fetchImpl: fakeFetch });
    await ctl.init();
    await elements.get('exp-run-step').onclick();
    assert.equal(elements.get('exp-step-next').disabled, false);

    // Gửi 2 lần Step gần như đồng thời: chỉ 1 request thực được gửi, nút bị disable ngay
    const p1 = elements.get('exp-step-next').onclick();
    assert.equal(elements.get('exp-step-next').disabled, true);
    const p2 = elements.get('exp-step-next').onclick();
    assert.equal(calls.filter(([, u]) => u.endsWith('/step')).length, 1);

    // Start phiên mới khi phiên 1 đang chạy: phải gửi /cancel cho exp-1 và bỏ qua phản hồi cũ
    await elements.get('exp-run-step').onclick();
    assert.ok(calls.some(([m, u]) => m === 'POST' && u === '/api/experiments/exp-1/cancel'));
    resolveStep();
    await Promise.all([p1, p2]);
    assert.equal(ctl.getState().activeId, 'exp-2');
    assert.equal(ctl.getState().view.historyA.length, 0);
  } finally {
    globalThis.document = prevDoc;
    globalThis.Option = prevOption;
  }
});

test('late POST trả ID sau khi Reset hoặc start phiên mới đều phải gửi /cancel và không ghi đè UI', async () => {
  const elements = new Map();
  const makeEl = (id, init = {}) => {
    const node = {
      id,
      value: '',
      textContent: '',
      innerHTML: '',
      disabled: false,
      dataset: {},
      children: [],
      replaceChildren(...items) { this.children = items; },
      appendChild(item) { this.children.push(item); return item; },
      append(...items) { this.children.push(...items); },
      addEventListener() {},
      removeEventListener() {},
      setAttribute() {},
      add() {},
      ...init,
    };
    elements.set(id, node);
    return node;
  };
  const defaults = {
    'exp-preset': { value: 'P01' },
    'exp-n': { value: '20000' },
    'exp-seed': { value: '42' },
    'exp-b': { value: 'B1' },
    'exp-epsilon': { value: '0.001' },
    'exp-max-iter': { value: '50' },
  };
  for (const id of [
    'exp-status', 'exp-step-mode', 'exp-step-next', 'exp-export-csv', 'exp-export-png',
    'exp-overlay', 'exp-results-body', 'exp-hist-a', 'exp-hist-b', 'exp-log',
    'exp-preset', 'exp-n', 'exp-seed', 'exp-b', 'exp-epsilon', 'exp-max-iter',
    'exp-align-root', 'exp-run-compare', 'exp-run-step', 'exp-reset',
    'exp-save-config', 'exp-load-config', 'exp-config-file',
  ]) {
    makeEl(id, defaults[id] ?? {});
  }
  const panel = { querySelector: (sel) => elements.get(sel.replace(/^#/, '')) };
  const prevDoc = globalThis.document;
  const prevOption = globalThis.Option;
  globalThis.document = {
    createElement: (tag) => makeEl(`__${tag}_${Math.random()}`),
  };
  globalThis.Option = function Option(text, value) {
    return { text, value };
  };

  try {
    const cancelledIds = [];
    const postResolvers = [];
    let nextId = 0;
    const fakeFetch = async (url, options = {}) => {
      if (url === '/api/experiments/capabilities') {
        return Response.json({ available: true });
      }
      if (options.method === 'POST' && url === '/api/experiments') {
        nextId += 1;
        const id = `late-${nextId}`;
        if (nextId <= 2) {
          return new Promise((resolve) => {
            postResolvers.push(() => resolve(Response.json({
              id,
              mode: 'step',
              status: 'ready',
              step_mode: 'live_iterator',
              config: { ...DEFAULT_CONFIG },
              records: [],
              session: { history_a: [], history_b: [] },
            })));
          });
        }
        return Response.json({
          id,
          mode: 'step',
          status: 'ready',
          step_mode: 'live_iterator',
          config: { ...DEFAULT_CONFIG },
          records: [],
          session: { history_a: [], history_b: [] },
        });
      }
      if (options.method === 'POST' && url.endsWith('/cancel')) {
        cancelledIds.push(url.split('/')[3]);
        return Response.json({ status: 'cancelled' });
      }
      return Response.json({ error: 'unexpected' }, { status: 404 });
    };

    const ctl = createExperimentController(panel, { fetchImpl: fakeFetch });
    await ctl.init();

    // Kịch bản A: người dùng bấm Reset trong khi POST late-1 chưa trả về
    const pLate1 = elements.get('exp-run-step').onclick();
    await elements.get('exp-reset').onclick();
    postResolvers[0]();
    await pLate1;
    assert.ok(cancelledIds.includes('late-1'));
    assert.equal(ctl.getState().activeId, null);

    // Kịch bản B: người dùng chạy phiên mới (late-3) trong khi POST late-2 chưa trả về
    const pLate2 = elements.get('exp-run-step').onclick();
    await elements.get('exp-run-step').onclick();
    assert.equal(ctl.getState().activeId, 'late-3');
    postResolvers[1]();
    await pLate2;
    assert.ok(cancelledIds.includes('late-2'));
    assert.equal(ctl.getState().activeId, 'late-3');
  } finally {
    globalThis.document = prevDoc;
    globalThis.Option = prevOption;
  }
});

test('controller không gửi /cancel không cần thiết cho phiên đã hoàn thành khi Reset hoặc start mới', async () => {
  const elements = new Map();
  const makeEl = (id, init = {}) => {
    const node = {
      id,
      value: '',
      textContent: '',
      innerHTML: '',
      disabled: false,
      dataset: {},
      children: [],
      replaceChildren(...items) { this.children = items; },
      appendChild(item) { this.children.push(item); return item; },
      append(...items) { this.children.push(...items); },
      addEventListener() {},
      removeEventListener() {},
      setAttribute() {},
      add() {},
      ...init,
    };
    elements.set(id, node);
    return node;
  };
  const defaults = {
    'exp-preset': { value: 'P01' },
    'exp-n': { value: '20000' },
    'exp-seed': { value: '42' },
    'exp-b': { value: 'B1' },
    'exp-epsilon': { value: '0.001' },
    'exp-max-iter': { value: '50' },
  };
  for (const id of [
    'exp-status', 'exp-step-mode', 'exp-step-next', 'exp-export-csv', 'exp-export-png',
    'exp-overlay', 'exp-results-body', 'exp-hist-a', 'exp-hist-b', 'exp-log',
    'exp-preset', 'exp-n', 'exp-seed', 'exp-b', 'exp-epsilon', 'exp-max-iter',
    'exp-align-root', 'exp-run-compare', 'exp-run-step', 'exp-reset',
    'exp-save-config', 'exp-load-config', 'exp-config-file',
  ]) {
    makeEl(id, defaults[id] ?? {});
  }
  const panel = { querySelector: (sel) => elements.get(sel.replace(/^#/, '')) };
  const prevDoc = globalThis.document;
  const prevOption = globalThis.Option;
  globalThis.document = {
    createElement: (tag) => makeEl(`__${tag}_${Math.random()}`),
  };
  globalThis.Option = function Option(text, value) {
    return { text, value };
  };

  try {
    const cancelCalls = [];
    let count = 0;
    const fakeFetch = async (url, options = {}) => {
      if (url === '/api/experiments/capabilities') {
        return Response.json({ available: true });
      }
      if (options.method === 'POST' && url === '/api/experiments') {
        count += 1;
        return Response.json({
          id: `done-${count}`,
          mode: 'compare',
          status: 'completed',
          step_mode: 'live_iterator',
          config: { ...DEFAULT_CONFIG },
          records: [{ a: 'A1', b: 'B1', bounds_m: [0, 5, 0, 4], status: 'completed' }],
        });
      }
      if (options.method === 'POST' && url.endsWith('/cancel')) {
        cancelCalls.push(url);
        return Response.json({ status: 'completed' });
      }
      return Response.json({ error: 'unexpected' }, { status: 404 });
    };

    const ctl = createExperimentController(panel, { fetchImpl: fakeFetch });
    await ctl.init();
    await elements.get('exp-run-compare').onclick();
    assert.equal(ctl.getState().view.status, 'completed');

    // start phiên mới và Reset sau khi phiên đã completed -> không gửi /cancel thừa
    await elements.get('exp-run-compare').onclick();
    await elements.get('exp-reset').onclick();
    assert.deepEqual(cancelCalls, []);
  } finally {
    globalThis.document = prevDoc;
    globalThis.Option = prevOption;
  }
});

test('nạp, chạy và lưu JSON tùy chỉnh, bỏ qua tệp đọc xong sau Reset', async (t) => {
  const elements = new Map();
  const panel = {
    querySelector(key) {
      if (!elements.has(key)) {
        elements.set(key, {
          dataset: {},
          replaceChildren(...children) { this.children = children; },
        });
      }
      return elements.get(key);
    },
  };
  const el = (id) => panel.querySelector('#exp-' + id);
  const previous = globalThis.document;
  t.after(() => {
    if (previous === undefined) delete globalThis.document;
    else globalThis.document = previous;
  });
  let saved;
  globalThis.document = {
    createElement(tag) {
      return Object.assign(new EventTarget(), {
        style: {},
        children: [],
        appendChild(node) { this.children.push(node); },
        append(...nodes) { this.children.push(...nodes); },
        click() {
          if (tag === 'a') saved = fetch(this.href).then((response) => response.json());
        },
      });
    },
  };
  let submitted;
  const ctl = createExperimentController(panel, {
    fetchImpl: async (url, options) => {
      if (url.endsWith('/capabilities')) return Response.json({ available: true });
      submitted = JSON.parse(options.body).config;
      return Response.json({
        id: 'done', status: 'completed', mode: 'compare',
        records: [{
          preset: submitted.preset, a: 'A2', b: 'B2', status: 'completed',
          bounds_m: [0, 5, 0, 4], angle_error_deg: 0,
          max_edge_error_pct: 0.000612, area_error_pct: 0.00001,
        }],
      });
    },
  });
  await ctl.init();
  const load = (text) => el('config-file').onchange({ target: { files: [{ text }] } });
  const config = {
    version: 1, preset: 'P06', n: 3210, seed: 0, a: 'A2', b: 'B2',
    step_deg: 0.25, epsilon_m: 0.00003, max_iter: 12,
  };
  await load(() => JSON.stringify(config));
  const step = el('align-root').children[0].children[1].children[1];
  assert.equal(step.value, '0.25');
  assert.equal(step.children.at(-1).value, '0.25');
  await el('run-compare').onclick();
  assert.deepEqual(submitted, config);
  const cells = el('results-body').children[0].children;
  assert.equal(cells[1].textContent, '0.00');
  assert.equal(cells[4].textContent, '0.0006');
  assert.equal(cells[6].textContent, '<0.0001');
  assert.match(el('caption').textContent, /P06/);
  el('save-config').onclick();
  el('preset').value = 'P01';
  const restored = await saved;
  assert.deepEqual(restored, config);
  await load(() => JSON.stringify(restored));
  assert.equal(el('preset').value, 'P06');
  assert.equal(ctl.getState().activeId, null);
  assert.equal(el('results-body').children.length, 0);
  assert.equal(el('export-csv').disabled, true);
  ctl.detach();
  await ctl.init();
  assert.deepEqual(ctl.getState().config, config);
  assert.equal(ctl.hub.size(), 1);
  await load(() => JSON.stringify({ ...config, step_deg: false }));
  assert.match(el('status').textContent, /phải là số/);
  let finish;
  const pending = load(() => new Promise((resolve) => { finish = resolve; }));
  ctl.reset();
  finish(JSON.stringify(DEFAULT_CONFIG));
  await pending;
  assert.deepEqual(ctl.getState().config, config);
  assert.match(el('status').textContent, /Đã đặt lại/);
  ctl.detach();
  assert.equal(ctl.hub.size(), 0);
  assert.equal(el('run-step').onclick, null);
});
