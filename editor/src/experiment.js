import { createPlayback } from './playback.js';
// Phân hệ thí nghiệm A × B trên giao diện cục bộ.
import { mountAlignmentControls } from './alignment-controls.js';

export const PAIR_COLORS = {
  A1B1: '#2563eb',
  A1B2: '#059669',
  A2B1: '#d97706',
  A2B2: '#dc2626',
};

export const PRESET_LABELS = {
  P01: 'P01 · Phòng chuẩn 5×4×2,8 m',
  P02: 'P02 · Xoay 27°',
  P03: 'P03 · Tịnh tiến (2, −3, 0) m',
  P04: 'P04 · Nhiễu Gaussian σ 1 cm',
  P05: 'P05 · 10% ngoại lai',
  P06: 'P06 · Che 30% một tường',
};

export const STATUS_LABELS = {
  ready: 'Sẵn sàng',
  running: 'Đang chạy',
  running_a: 'Đang căn góc (A)',
  running_b: 'Đang ước lượng tường (B)',
  completed: 'Hoàn tất',
  not_converged: 'Không hội tụ',
  failed: 'Lỗi',
  cancelled: 'Đã hủy',
};

const TERMINAL_STATUSES = new Set(['completed', 'not_converged', 'failed', 'cancelled']);

export const DEFAULT_CONFIG = {
  version: 1,
  preset: 'P01',
  n: 20000,
  seed: 42,
  a: 'A1',
  b: 'B1',
  step_deg: 1,
  epsilon_m: 0.001,
  max_iter: 50,
};

const CSV_COLUMNS = [
  'preset',
  'n',
  'seed',
  'a',
  'b',
  'angle_error_deg',
  'width_m',
  'depth_m',
  'edge_long_error_pct',
  'edge_short_error_pct',
  'max_edge_error_pct',
  'area_m2',
  'area_error_pct',
  'elapsed_ms',
  'iterations_a',
  'iterations_b',
  'iterations',
  'delta_m',
  'status',
];

export function createObserverHub() {
  const listeners = new Set();
  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    emit(event) {
      for (const listener of [...listeners]) listener(event);
    },
    clear() {
      listeners.clear();
    },
    size() {
      return listeners.size;
    },
  };
}

export function validateConfigJson(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('Tệp cấu hình phải là đối tượng JSON.');
  }
  if (raw.version !== 1) throw new Error('Chỉ hỗ trợ cấu hình version = 1.');
  if (typeof raw.preset !== 'string' || !Object.hasOwn(PRESET_LABELS, raw.preset)) {
    throw new Error('Preset không hợp lệ (chọn P01 đến P06).');
  }
  for (const key of ['n', 'seed', 'step_deg', 'epsilon_m', 'max_iter']) {
    const value = raw[key];
    if (typeof value !== 'number' && !(typeof value === 'string' && value.trim())) {
      throw new Error(`Tham số ${key} phải là số.`);
    }
  }
  const n = Number(raw.n);
  if (!Number.isInteger(n) || n < 100 || n > 100000) {
    throw new Error('Số điểm n phải là số nguyên từ 100 đến 100000.');
  }
  const seed = Number(raw.seed);
  if (!Number.isInteger(seed) || seed < 0 || seed > 2147483647) {
    throw new Error('Seed phải là số nguyên không âm.');
  }
  if (!['A1', 'A2'].includes(raw.a)) throw new Error('Phương pháp A phải là A1 hoặc A2.');
  if (!['B1', 'B2'].includes(raw.b)) throw new Error('Phương pháp B phải là B1 hoặc B2.');
  const step_deg = Number(raw.step_deg);
  if (!Number.isFinite(step_deg) || step_deg < 0.05 || step_deg > 45) {
    throw new Error('Bước góc phải nằm trong [0.05, 45] độ.');
  }
  const epsilon_m = Number(raw.epsilon_m);
  if (!Number.isFinite(epsilon_m) || epsilon_m <= 0 || epsilon_m > 1) {
    throw new Error('epsilon_m phải nằm trong (0, 1] mét.');
  }
  const max_iter = Number(raw.max_iter);
  if (!Number.isInteger(max_iter) || max_iter < 1 || max_iter > 500) {
    throw new Error('max_iter phải là số nguyên từ 1 đến 500.');
  }
  return { version: 1, preset: raw.preset, n, seed, a: raw.a, b: raw.b, step_deg, epsilon_m, max_iter };
}

export function parseConfigJson(text) {
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new Error('Không đọc được cú pháp JSON cấu hình.');
  }
  return validateConfigJson(parsed);
}

export function adaptExperimentView(payload) {
  if (!payload || typeof payload !== 'object') {
    return {
      id: null,
      status: 'ready',
      statusLabel: STATUS_LABELS.ready,
      stepModeLabel: 'Bước thật (iterator)',
      records: [],
      overlayLayers: [],
      previewXY: [],
      truth: null,
      historyA: [],
      historyB: [],
      error: null,
      canStep: false,
      canExport: false,
    };
  }
  const records = Array.isArray(payload.records) ? payload.records.map((rec) => {
    const key = `${rec.a}${rec.b}`;
    return {
      ...rec,
      pair: key,
      color: PAIR_COLORS[key] ?? '#334155',
      statusLabel: STATUS_LABELS[rec.status] ?? rec.status,
    };
  }) : [];
  const isValidPolygon = (poly) => Array.isArray(poly) && poly.length === 4 &&
    poly.every((p) => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
  const overlayLayers = records
    .filter((rec) => isValidPolygon(rec.overlay_polygon_xy) ||
      (Array.isArray(rec.bounds_m) && rec.bounds_m.length === 4 &&
        rec.bounds_m.every(Number.isFinite)))
    .map((rec) => {
      const hasBounds = Array.isArray(rec.bounds_m) && rec.bounds_m.length === 4 &&
        rec.bounds_m.every(Number.isFinite);
      const polygon = isValidPolygon(rec.overlay_polygon_xy)
        ? rec.overlay_polygon_xy
        : [
          [rec.bounds_m[0], rec.bounds_m[2]],
          [rec.bounds_m[1], rec.bounds_m[2]],
          [rec.bounds_m[1], rec.bounds_m[3]],
          [rec.bounds_m[0], rec.bounds_m[3]],
        ];
      return {
        pair: rec.pair,
        color: rec.color,
        bounds: hasBounds ? rec.bounds_m : null,
        polygon,
      };
    });
  const session = payload.session;
  const historyA = Array.isArray(session?.history_a) ? session.history_a : [];
  const historyB = Array.isArray(session?.history_b) ? session.history_b : [];
  if (payload.mode === 'step' && historyB.length && !overlayLayers.length) {
    const latest = historyB.at(-1);
    const key = `${payload.config?.a ?? 'A1'}${payload.config?.b ?? 'B1'}`;
    if (Array.isArray(latest.bounds_m) && latest.bounds_m.every(Number.isFinite)) {
      const [x0, x1, y0, y1] = latest.bounds_m;
      overlayLayers.push({
        pair: key,
        color: PAIR_COLORS[key] ?? '#334155',
        bounds: latest.bounds_m,
        polygon: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
      });
    }
  }
  const status = payload.status ?? 'ready';
  const stepModeLabel = payload.step_mode === 'live_iterator'
    ? 'Bước thật (iterator)'
    : 'Phát lại từ log';
  return {
    id: payload.id ?? null,
    mode: payload.mode ?? 'compare',
    status,
    statusLabel: STATUS_LABELS[status] ?? status,
    stepModeLabel,
    records,
    overlayLayers,
    previewXY: Array.isArray(payload.preview_xy) ? payload.preview_xy : [],
    truth: payload.truth ?? null,
    historyA,
    historyB,
    error: payload.error ?? null,
    canStep: payload.mode === 'step' && ['ready', 'running_a', 'running_b'].includes(status),
    canExport: records.length > 0,
  };
}

export function recordsToCsv(records) {
  const escape = (val) => {
    if (val === null || val === undefined) return '';
    if (typeof val === 'number' && !Number.isFinite(val)) return '';
    const str = String(val);
    return /[",\n\r]/.test(str) ? `"${str.replaceAll('"', '""')}"` : str;
  };
  const lines = [CSV_COLUMNS.join(',')];
  for (const row of records) {
    lines.push(CSV_COLUMNS.map((col) => escape(row[col])).join(','));
  }
  return lines.join('\n') + '\n';
}

export function buildOverlaySvg(view) {
  const W = 720;
  const H = 460;
  const pad = 42;
  const legendW = 164;
  const plotW = W - pad * 2 - legendW;
  const plotH = H - pad * 2;
  const xs = [];
  const ys = [];
  for (const [x, y] of view.previewXY ?? []) {
    if (Number.isFinite(x) && Number.isFinite(y)) {
      xs.push(x);
      ys.push(y);
    }
  }
  for (const layer of view.overlayLayers ?? []) {
    if (Array.isArray(layer.polygon)) {
      for (const [x, y] of layer.polygon) {
        if (Number.isFinite(x) && Number.isFinite(y)) {
          xs.push(x);
          ys.push(y);
        }
      }
    } else if (Array.isArray(layer.bounds)) {
      xs.push(layer.bounds[0], layer.bounds[1]);
      ys.push(layer.bounds[2], layer.bounds[3]);
    }
  }
  if (!xs.length || !ys.length) {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
      <rect width="100%" height="100%" fill="#ffffff"/>
      <text x="${W / 2}" y="${H / 2}" text-anchor="middle" fill="#64748b" font-family="system-ui,sans-serif" font-size="14">Chưa có dữ liệu đường bao</text>
    </svg>`;
  }
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = Math.max(0.5, maxX - minX);
  const spanY = Math.max(0.5, maxY - minY);
  const scale = Math.min(plotW / spanX, plotH / spanY) * 0.92;
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  const originX = pad + plotW / 2;
  const originY = pad + plotH / 2;
  const tx = (x) => (originX + (x - cx) * scale).toFixed(2);
  const ty = (y) => (originY - (y - cy) * scale).toFixed(2);

  // Cùng phép chiếu và cùng thang mét cho lưới, điểm và đường bao.
  const grid = [];
  const spacing = 10 ** Math.floor(Math.log10(55 / scale));
  const interval = [1, 2, 5, 10].map(n => n * spacing).find(n => n * scale >= 55);
  const digits = Math.max(0, -Math.floor(Math.log10(interval)));
  const right = pad + plotW;
  const bottom = pad + plotH;
  for (const axis of ['x', 'y']) {
    const isX = axis === 'x';
    const center = isX ? cx : cy;
    const half = (isX ? plotW : plotH) / (2 * scale);
    const start = Math.ceil((center - half) / interval);
    const end = Math.floor((center + half) / interval);
    for (let tick = 0; tick < 20 && start + tick <= end; tick++) {
      const k = start + tick;
      const v = k * interval;
      const line = isX ? `M${tx(v)} ${pad}V${bottom}` : `M${pad} ${ty(v)}H${right}`;
      const x = isX ? tx(v) : pad - 7;
      const y = isX ? bottom + 17 : Number(ty(v)) + 4;
      grid.push(`<path d="${line}" stroke="${k ? '#dce4ef' : '#94a3b8'}"/>`,
        `<text x="${x}" y="${y}" text-anchor="${isX ? 'middle' : 'end'}">${v.toFixed(digits)}</text>`);
    }
  }
  const dots = (view.previewXY ?? []).map(([x, y]) =>
    `<circle cx="${tx(x)}" cy="${ty(y)}" r="1.2" fill="#94a3b8" fill-opacity="0.45"/>`
  ).join('');

  const rects = (view.overlayLayers ?? []).map((layer, index) => {
    const dash = index % 2 === 1 ? ' stroke-dasharray="7 4"' : '';
    const poly = Array.isArray(layer.polygon) && layer.polygon.length === 4
      ? layer.polygon
      : [
        [layer.bounds[0], layer.bounds[2]],
        [layer.bounds[1], layer.bounds[2]],
        [layer.bounds[1], layer.bounds[3]],
        [layer.bounds[0], layer.bounds[3]],
      ];
    const pts = poly.map(([x, y]) => `${tx(x)},${ty(y)}`).join(' ');
    return `<polygon points="${pts}" fill="none" stroke="${layer.color}" stroke-width="2.4"${dash}/>`;
  }).join('');

  const legendX = W - legendW + 14;
  const legendItems = [
    { label: 'Điểm mẫu (đã căn)', color: '#94a3b8', dot: true },
    ...(view.overlayLayers ?? []).map((layer) => ({
      label: layer.bounds
        ? `${layer.pair}: ${(Math.abs(layer.bounds[1] - layer.bounds[0])).toFixed(2)}×${(Math.abs(layer.bounds[3] - layer.bounds[2])).toFixed(2)} m`
        : layer.pair,
      color: layer.color,
      dot: false,
    })),
  ];
  const legendSvg = legendItems.map((item, idx) => {
    const ly = pad + 26 + idx * 24;
    const mark = item.dot
      ? `<circle cx="${legendX + 8}" cy="${ly - 4}" r="3.5" fill="${item.color}"/>`
      : `<line x1="${legendX}" y1="${ly - 4}" x2="${legendX + 16}" y2="${ly - 4}" stroke="${item.color}" stroke-width="2.8"/>`;
    return `${mark}<text x="${legendX + 24}" y="${ly}" font-family="system-ui,sans-serif" font-size="12" fill="#1e293b">${item.label}</text>`;
  }).join('');

  const title = view.truth
    ? `Đáp án: ${Number(view.truth.width_m).toFixed(2)}×${Number(view.truth.depth_m).toFixed(2)} m (${Number(view.truth.area_m2).toFixed(2)} m²)`
    : 'Đường bao ước lượng chồng lớp';

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
    <rect width="100%" height="100%" fill="#ffffff"/>
    <text x="${pad}" y="24" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="#141c30">${title}</text>
    <rect x="${pad}" y="${pad}" width="${plotW}" height="${plotH}" fill="#f8fafc" stroke="#e2e6f0" stroke-width="1"/>
    <g font-family="system-ui,sans-serif" fill="#475569" font-size="12">
      ${grid.join('')}
      <text x="${originX}" y="${H - 6}" text-anchor="middle">X (m)</text>
      <text x="5" y="${pad - 8}">Y (m)</text>
    </g>
    ${dots}
    ${rects}
    <line x1="${W - legendW}" y1="${pad}" x2="${W - legendW}" y2="${H - pad}" stroke="#e2e6f0" stroke-width="1"/>
    <text x="${legendX}" y="${pad + 4}" font-family="system-ui,sans-serif" font-size="12" font-weight="600" fill="#475569">Chú giải</text>
    ${legendSvg}
  </svg>`;
}

export function mountAlignmentSelector(root, initial, onChange) {
  return mountAlignmentControls(root, onChange, { method: initial.a, step_deg: initial.step_deg });
}

function fmt(val, digits = 2) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—';
  return Number(val).toFixed(digits);
}

// Giữ đủ chữ số để phân biệt sai số nhỏ của hai bộ ước lượng tường.
function fmtError(value) {
  if (value > 0 && value < 0.0001) return '<0.0001';
  return fmt(value, value > 0 && value < 0.1 ? 4 : 2);
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function svgStringToPngBlob(svgText) {
  const img = new Image();
  const svgBlob = new Blob([svgText], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(svgBlob);
  try {
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = reject;
      img.src = url;
    });
    const canvas = document.createElement('canvas');
    canvas.width = img.naturalWidth || 720;
    canvas.height = img.naturalHeight || 460;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0);
    return await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function createExperimentController(panel, { fetchImpl = fetch } = {}) {
  const hub = createObserverHub();
  const q = (id) => panel.querySelector('#' + id);
  let capabilities = null;
  let config = { ...DEFAULT_CONFIG };
  let activeId = null;
  let activeStatus = null;
  let runToken = 0;
  let stepping = false;
  let abortController = null;
  let pollTimer = null;
  let cleanupAlign = null;
  let currentView = adaptExperimentView(null);
  let initialized = false;
  let lifecycle = 0;
  let loadId = 0;
  let detachLog = null;
  const eventLog = [];
  const playButton = q('exp-play');
  const speed = q('exp-speed');
  const playback = createPlayback(stepNext, () => Number(speed.value), refreshControls);
  let creating = false;

  function refreshControls(running = playback.running) {
    q('exp-step-next').disabled = stepping || running || !currentView.canStep;
    if (!playButton) return;
    playButton.disabled = creating || (stepping && !running);
    playButton.textContent = running ? 'Tạm dừng'
      : currentView.canStep ? 'Tiếp tục' : 'Chạy tự động';
    playButton.ariaPressed = String(running);
  }

  function pause() {
    if (!playback.running) return;
    playback.pause();
    setStatus(stepping ? 'Đang hoàn tất bước hiện tại…' : 'Đã tạm dừng.');
  }

  async function togglePlayback() {
    if (playback.running) return pause();
    if (stepping || creating) return;
    if (!currentView.canStep) return start('step', true);
    playback.play();
    setStatus('Đang chạy tự động…');
  }

  function setStatus(text, isError = false) {
    const el = q('exp-status');
    if (!el) return;
    el.textContent = text;
    el.dataset.state = isError ? 'error' : 'normal';
  }

  function appendLog(event) {
    const timeStr = new Date().toLocaleTimeString('vi-VN', { hour12: false });
    let detail = event.type;
    if (event.subsystem === 'A' && event.step) {
      detail = `A bước ${event.step.k}: góc ${(event.step.theta_rad * 180 / Math.PI).toFixed(2)}°, cost ${fmt(event.step.cost, 4)}`;
    } else if (event.subsystem === 'B' && event.step) {
      const d = event.step.delta_m === null ? '—' : `${fmt(event.step.delta_m, 4)} m`;
      detail = `B bước ${event.step.k}: Δ ${d}`;
    } else if (event.message) {
      detail = event.message;
    }
    eventLog.unshift(`${timeStr} [${event.subsystem}] ${detail}`);
    if (eventLog.length > 24) eventLog.length = 24;
    const list = q('exp-log');
    if (list) {
      list.replaceChildren(...eventLog.map((line) => {
        const li = document.createElement('li');
        li.textContent = line;
        return li;
      }));
    }
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  function cancelInFlight() {
    runToken += 1;
    stopPolling();
    abortController?.abort();
    abortController = null;
  }

  function cancelIfActive(id, status) {
    if (!id || TERMINAL_STATUSES.has(status)) return;
    fetchImpl(`/api/experiments/${encodeURIComponent(id)}/cancel`, { method: 'POST' })
      .catch(() => console.warn('Không xác nhận được việc hủy phiên thí nghiệm.'));
  }

  function render(view) {
    currentView = view;
    if (activeId && view.id === activeId) activeStatus = view.status;
    q('exp-step-mode').textContent = view.stepModeLabel;
    refreshControls();
    q('exp-export-csv').disabled = !view.canExport;
    q('exp-export-png').disabled = !view.overlayLayers.length;

    const overlayBox = q('exp-overlay');
    overlayBox.innerHTML = buildOverlaySvg(view);

    const caption = q('exp-caption');
    const preset = view.records[0]?.preset;
    if (caption) {
      caption.textContent = preset
        ? `Kết quả ${preset} trên dữ liệu tổng hợp (m, m²)`
        : 'Kết quả trên dữ liệu tổng hợp (m, m²)';
    }
    const tbody = q('exp-results-body');
    tbody.replaceChildren(...view.records.map((rec) => {
      const tr = document.createElement('tr');
      const cells = [
        rec.pair,
        fmtError(rec.angle_error_deg),
        fmt(rec.edge_long_m, 3),
        fmt(rec.edge_short_m, 3),
        fmtError(rec.max_edge_error_pct),
        fmt(rec.area_m2, 3),
        fmtError(rec.area_error_pct),
        fmt(rec.elapsed_ms, 1),
        String(rec.iterations ?? '—'),
        rec.delta_m === null || rec.delta_m === undefined ? '—' : fmt(rec.delta_m, 4),
        rec.statusLabel,
      ];
      cells.forEach((value, idx) => {
        const td = document.createElement('td');
        td.textContent = value;
        if (idx === 0) {
          td.style.borderLeft = `4px solid ${rec.color}`;
          td.style.fontWeight = '600';
        }
        tr.append(td);
      });
      return tr;
    }));

    q('exp-hist-a').textContent = view.historyA.length
      ? `A (${view.historyA.length} bước): góc cuối ${fmt(view.historyA.at(-1).theta_rad * 180 / Math.PI, 2)}°, cost ${fmt(view.historyA.at(-1).cost, 4)}`
      : 'A: chưa có bước';
    q('exp-hist-b').textContent = view.historyB.length
      ? `B (${view.historyB.length} bước): Δ cuối ${view.historyB.at(-1).delta_m === null ? '— (B1 một bước)' : fmt(view.historyB.at(-1).delta_m, 4) + ' m'}`
      : 'B: chưa có bước';
  }

  function syncFormFromConfig() {
    q('exp-preset').value = config.preset;
    q('exp-n').value = String(config.n);
    q('exp-seed').value = String(config.seed);
    q('exp-b').value = config.b;
    q('exp-epsilon').value = String(config.epsilon_m);
    q('exp-max-iter').value = String(config.max_iter);
    cleanupAlign?.();
    cleanupAlign = mountAlignmentSelector(q('exp-align-root'), config, (state) => {
      config = { ...config, a: state.method, step_deg: state.step_deg };
    });
  }

  function readConfigFromForm() {
    return validateConfigJson({
      version: 1,
      preset: q('exp-preset').value,
      n: Number(q('exp-n').value),
      seed: q('exp-seed').value,
      a: config.a,
      b: q('exp-b').value,
      step_deg: config.step_deg,
      epsilon_m: Number(q('exp-epsilon').value),
      max_iter: Number(q('exp-max-iter').value),
    });
  }

  async function apiJson(url, options = {}, token = runToken, { returnWhenStale = false, abortable = true } = {}) {
    let signal;
    if (abortable) {
      abortController?.abort();
      const controller = new AbortController();
      abortController = controller;
      signal = controller.signal;
    }
    const response = await fetchImpl(url, signal ? { ...options, signal } : options);
    const data = await response.json().catch(() => {
      throw new Error('Phản hồi API thí nghiệm không hợp lệ.');
    });
    if (token !== runToken) return returnWhenStale ? data : null;
    if (!response.ok) throw new Error(data.error || `Lỗi API (${response.status})`);
    return data;
  }

  function emitStepProgress(prev, next) {
    if (next.historyA.length > prev.historyA.length) {
      hub.emit({ subsystem: 'A', type: 'step', step: next.historyA.at(-1) });
    }
    if (next.historyB.length > prev.historyB.length) {
      hub.emit({ subsystem: 'B', type: 'step', step: next.historyB.at(-1) });
    }
  }

  async function pollUntilDone(expId, token) {
    if (token !== runToken) return;
    try {
      const data = await apiJson(`/api/experiments/${encodeURIComponent(expId)}`, {}, token);
      if (!data || token !== runToken) return;
      const view = adaptExperimentView(data);
      emitStepProgress(currentView, view);
      render(view);
      setStatus(view.error ? view.error : view.statusLabel, Boolean(view.error));
      if (view.status === 'running' || view.status === 'running_a' || view.status === 'running_b') {
        pollTimer = setTimeout(() => pollUntilDone(expId, token), 250);
      } else {
        hub.emit({ subsystem: 'session', type: view.status, message: view.statusLabel });
      }
    } catch (error) {
      if (error.name === 'AbortError' || token !== runToken) return;
      setStatus(error.message, true);
    }
  }

  async function start(mode, autoplay = false) {
    let nextCfg;
    try {
      nextCfg = readConfigFromForm();
    } catch (error) {
      setStatus(error.message, true);
      return;
    }
    clearSession();
    const token = runToken;
    config = nextCfg;
    creating = true;
    refreshControls();
    setStatus(mode === 'compare' ? 'Đang chạy 4 cặp A1B1 đến A2B2…' : 'Đang khởi tạo phiên từng bước…');
    hub.emit({ subsystem: 'session', type: 'started', message: `Bắt đầu ${mode} trên ${config.preset}` });
    try {
      // Tách kiểm tra stale UI khỏi việc thu hồi tài nguyên server: không abort POST tạo phiên
      // để luôn nhận được ID và gửi /cancel nếu người dùng đã Reset hoặc chạy phiên mới.
      const data = await apiJson(
        '/api/experiments',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode, config }),
        },
        token,
        { returnWhenStale: true, abortable: false },
      );
      if (token !== runToken) {
        if (data?.id) cancelIfActive(data.id, data.status);
        return;
      }
      if (!data) return;
      activeId = data.id;
      activeStatus = data.status ?? null;
      const view = adaptExperimentView(data);
      render(view);
      setStatus(view.statusLabel);
      if (autoplay && view.canStep && !panel.hidden) playback.play();
      if (mode === 'compare' && view.status === 'running') {
        pollTimer = setTimeout(() => pollUntilDone(activeId, token), 180);
      }
    } catch (error) {
      if (error.name === 'AbortError' || token !== runToken) return;
      setStatus(error.message, true);
      hub.emit({ subsystem: 'session', type: 'failed', message: error.message });
    } finally {
      if (token === runToken) {
        creating = false;
        refreshControls();
      }
    }
  }

  async function stepNext() {
    if (!activeId || stepping || !currentView.canStep) return false;
    const automatic = playback.running;
    stepping = true;
    const targetId = activeId;
    const token = runToken;
    refreshControls();
    try {
      const data = await apiJson(`/api/experiments/${encodeURIComponent(targetId)}/step`, {
        method: 'POST',
      }, token);
      if (!data || token !== runToken) return;
      const view = adaptExperimentView(data);
      emitStepProgress(currentView, view);
      render(view);
      const paused = automatic && !playback.running && view.canStep;
      setStatus(view.error || (paused ? 'Đã tạm dừng.' : view.statusLabel), Boolean(view.error));
      return view.canStep && !view.error;
    } catch (error) {
      if (error.name === 'AbortError' || token !== runToken) return;
      setStatus(error.message, true);
      return false;
    } finally {
      if (token === runToken) {
        stepping = false;
        refreshControls();
      }
    }
  }

  function clearSession() {
    creating = false;
    playback.pause();
    const idToCancel = activeId;
    const statusToCancel = activeStatus;
    activeId = null;
    activeStatus = null;
    stepping = false;
    cancelInFlight();
    render(adaptExperimentView(null));
    eventLog.length = 0;
    q('exp-log')?.replaceChildren();
    cancelIfActive(idToCancel, statusToCancel);
  }

  function reset() {
    clearSession();
    setStatus('Đã đặt lại phiên thí nghiệm.');
    hub.emit({ subsystem: 'session', type: 'cancelled', message: 'Đã đặt lại' });
  }

  async function init() {
    if (initialized) return capabilities;
    initialized = true;
    const generation = ++lifecycle;
    let data;
    try {
      const res = await fetchImpl('/api/experiments/capabilities');
      if (res.ok) data = await res.json();
    } catch {
      data = null;
    }
    if (generation !== lifecycle) return null;
    capabilities = data ?? null;
    if (!capabilities?.available) {
      setStatus(capabilities?.reason || 'Phân hệ A chưa sẵn sàng trên máy chủ.', true);
      return capabilities;
    }
    detachLog = hub.subscribe(appendLog);
    q('exp-run-compare').onclick = () => start('compare');
    q('exp-run-step').onclick = () => start('step');
    q('exp-step-next').onclick = () => stepNext();
    if (playButton) playButton.onclick = togglePlayback;
    if (speed) speed.onchange = playback.retime;
    q('exp-reset').onclick = () => reset();
    q('exp-export-csv').onclick = () => {
      if (!currentView.records.length) return;
      const csv = recordsToCsv(currentView.records);
      downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), `experiment-${config.preset}.csv`);
    };
    q('exp-export-png').onclick = async () => {
      if (!currentView.overlayLayers.length) return;
      const blob = await svgStringToPngBlob(buildOverlaySvg(currentView));
      if (blob) downloadBlob(blob, `experiment-${config.preset}.png`);
    };
    q('exp-save-config').onclick = () => {
      try {
        const cfg = readConfigFromForm();
        downloadBlob(
          new Blob([JSON.stringify(cfg, null, 2) + '\n'], { type: 'application/json' }),
          `config-${cfg.preset}.json`,
        );
      } catch (error) {
        setStatus(error.message, true);
      }
    };
    q('exp-load-config').onclick = () => q('exp-config-file').click();
    q('exp-config-file').onchange = async (event) => {
      const file = event.target.files?.[0];
      event.target.value = '';
      if (!file) return;
      const request = ++loadId;
      const token = runToken;
      let loaded;
      try {
        const text = await file.text();
        if (token !== runToken || request !== loadId) return;
        loaded = parseConfigJson(text);
      } catch (error) {
        if (token === runToken && request === loadId) setStatus(error.message, true);
        return;
      }
      clearSession();
      config = loaded;
      syncFormFromConfig();
      setStatus(`Đã nạp cấu hình ${config.preset} (seed ${config.seed}).`);
    };
    syncFormFromConfig();
    render(adaptExperimentView(null));
    setStatus('Chọn preset P01–P06 để chạy thí nghiệm.');
    return capabilities;
  }

  function detach() {
    if (!initialized) return;
    if (cleanupAlign) {
      try {
        config = readConfigFromForm();
      } catch {
        // Giữ cấu hình hợp lệ gần nhất nếu người dùng còn nhập dở.
      }
    }
    lifecycle += 1;
    capabilities = null;
    clearSession();
    for (const id of ['run-compare', 'run-step', 'step-next', 'reset', 'export-csv',
      'export-png', 'save-config', 'load-config']) {
      q('exp-' + id).onclick = null;
    }
    if (playButton) playButton.onclick = null;
    if (speed) speed.onchange = null;
    q('exp-config-file').onchange = null;
    cleanupAlign?.();
    cleanupAlign = null;
    detachLog?.();
    detachLog = null;
    hub.clear();
    initialized = false;
  }

  return { init, detach, reset, pause, hub, getState: () => ({ activeId, config, view: currentView }) };
}
