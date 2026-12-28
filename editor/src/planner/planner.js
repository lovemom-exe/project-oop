// Phiên làm việc giữ một phòng, lịch sử hình học và bản quét gốc riêng biệt.
import { History } from '../../../office3d-ui-ux/editor/src/history.js';
import { createCustomRoomLayout } from '../../../office3d-ui-ux/editor/src/layout.js';
import { createCatalogItem, getCategoryLabel } from '../../../office3d-ui-ux/editor/src/catalog.js';
import { findCollisions, footprintInside } from '../../../office3d-ui-ux/editor/src/geometry2d.js';
import { fillIcons } from '../icons.js';
import { roomToThree, threeToRoom, normalizeDegrees } from '../layout.js';
import { dimensions } from '../measurements.js';
import { renderArtifacts } from '../panels.js';
import { printPlan } from '../print.js';
import { renderReview, updateComparison } from '../review.js';
import { createDisclosure, showPicker } from '../interaction.js';
import { createSheet } from '../sheet.js';
import { openLocal, webJob } from '../web-job.js';
import { presets, buildCatalog, buildPresets } from './library.js';
import { duplicateItem, editedItem, validateItem } from './objects.js';
import { PlannerView } from './view.js';

const el = (id) => document.getElementById(id);
const click = (id, fn) => el(id).addEventListener('click', fn);
const pressed = (button, on) => button.setAttribute('aria-pressed', String(on));
const showSheet = createSheet(el('drawing'));
const history = new History(50);
const scroll = document.querySelector('.side-scroll');
const tabs = document.querySelectorAll('[data-panel]');
let current, view, timer;
let model = false, busy = false, dirty = false, changed = false;
let savedLayout;
let tool = 'translate';

function notify(message = '', error = false) {
  clearTimeout(timer);
  el('status').hidden = !message;
  el('status').classList.toggle('error', error);
  el('status').textContent = message;
  if (message) timer = setTimeout(() => notify(), error ? 8000 : 3000);
}

const menu = createDisclosure(el('export'), el('menu'));

async function run(label, fn) {
  if (busy) return;
  busy = true;
  notify();
  menu(false);
  document.body.classList.add('busy');
  el('busy').textContent = label;
  el('busy').hidden = false;
  try {
    await fn();
  } catch (error) {
    notify(error.message, true);
  } finally {
    busy = false;
    document.body.classList.remove('busy');
    el('busy').hidden = true;
  }
}

function panel(id) {
  for (const tab of tabs) {
    const active = tab.dataset.panel === id;
    pressed(tab, active);
    el(tab.dataset.panel).hidden = !active;
  }
  if (id === 'furnish') buildCatalog(el('catalog'), add);
  if (id === 'room') renderReview(current.layout);
  scroll.scrollTop = 0;
}

function controls() {
  const scan = Boolean(current.job.cloud);
  const showing = Boolean(view?.scan?.visible && model);
  const measuring = model && tool === 'measure';
  document.body.dataset.view = model ? 'model' : 'plan';
  el('workspace').classList.toggle('has-scan', scan);
  el('drawing').hidden = model;
  el('editor-view').hidden = !model;
  el('edit-tools').hidden = el('camera-tools').hidden = el('model-zoom').hidden = !model;
  el('layers').hidden = el('simulation').hidden = !scan;
  el('section-option').hidden = model;
  el('scan-tools').hidden = !model;
  el('slice-tools').hidden = !showing;
  const canMove = !showing && current.layout.objects.length > 0;
  el('mode-translate').hidden = el('mode-rotate').hidden = !canMove;
  el('undo').disabled = !history.canUndo;
  el('redo').disabled = !history.canRedo;
  el('hint').textContent = measuring ? 'Chọn hai điểm trên sàn để đo. Nhấn Esc để thoát.'
    : showing ? 'Bản quét gốc. Mở Nội thất để bố trí đồ trong khung phòng.'
    : model ? 'Kéo để xoay góc nhìn, cuộn để thu phóng.'
      : 'Kéo để di chuyển, cuộn để thu phóng.';
  pressed(el('view-plan'), !model);
  pressed(el('view-model'), model);
  pressed(el('scan-view'), showing);
  pressed(el('shell-view'), !showing);
  for (const mode of ['translate', 'rotate', 'measure']) {
    pressed(el('mode-' + mode), mode === tool);
  }
}

function identity() {
  const { width, depth, area } = dimensions(current.layout.room);
  const values = [
    ['area', area.toFixed(2) + ' m²'],
    ['ruler', width.toFixed(2) + ' × ' + depth.toFixed(2) + ' m'],
    ['height', 'Cao ' + current.layout.room.height.toFixed(2) + ' m'],
  ];
  el('title').textContent = el('title').title = current.name;
  el('kind').textContent = current.kind + (changed ? ' *' : '');
  el('metrics').innerHTML = values.map(([icon, value]) =>
    `<span><i data-icon="${icon}"></i>${value}</span>`).join('');
  fillIcons(el('metrics'));
  const count = current.job.cloud?.position.count;
  el('point-count').textContent = count ? count.toLocaleString('vi-VN') + ' điểm quét' : '';
  Array.from(el('presets').children).forEach((button, i) => pressed(button, i === current.preset));
}

async function refreshJob() {
  if (dirty) {
    const next = await webJob(current.layout, current.job.cloud);
    current.job.release();
    current.job = next;
    dirty = false;
  }
}

function downloads() {
  renderArtifacts(current.job);
  el('download-layout').href = current.job.artifact_urls['layout.json'];
  if (current.job.cloud && current.layout.objects.length) {
    el('glb-note').textContent = 'Bố trí nội thất GLB';
  }
}

function sheet() {
  current.drawing = el('show-section').checked ? 'section.svg' : 'floorplan.svg';
  showSheet(current.job.artifact_urls[current.drawing], current.name);
}

async function plan() {
  await refreshJob();
  view?.stop();
  model = false;
  controls();
  sheet();
}

function camera(top = false) {
  view.frameRoom(current.layout.room, top);
  pressed(el('overhead'), top);
  pressed(el('perspective'), !top);
}

function toggleScan(show) {
  if (!view.scan) return;
  view.showScan(show);
  if (show && !el('furnish').hidden) panel('room');
  controls();
  camera();
}

function mode(next) {
  tool = next;
  view.measuring = next === 'measure';
  view.resetMeasure();
  if (view.measuring) view.select(null);
  else {
    view.setMode(tool);
  }
  controls();
}

function syncLoop() {
  if (!view) return;
  if (model && !document.hidden) view.start();
  else view.stop();
}

async function renderModel(showScan = !current.layout.objects.length) {
  model = true;
  controls();
  try {
    view ??= new PlannerView(el('viewport'), {
      onSelect: selection, onObjectChange: move, onCommit: commit,
    });
    view.resize();
    view.load(current.layout);
    mode('translate');
    if (current.job.cloud) {
      await refreshJob();
      const slider = el('slice');
      slider.max = Math.ceil((current.layout.room.height + 0.1) * 100) / 100;
      slider.value = current.layout.provenance.cut_height_m;
      await view.loadScan(current.job.artifact_urls['scan.glb'], slider.valueAsNumber);
      view.scan.material.size = 0.083;
      slider.oninput();
      view.showScan(showScan);
    }
    collisions();
    camera();
    controls();
    syncLoop();
  } catch (error) {
    await plan();
    throw new Error('Không mở được 3D. ' + error.message);
  }
}

function discard() {
  return !changed || window.confirm('Thay đổi chưa lưu sẽ mất. Bạn muốn mở phòng khác?');
}

async function replace(job, name, kind, preset) {
  current?.job.release();
  current = { job, name, kind, preset, layout: job.layout };
  el('print-image').src = el('plan-image').src = job.artifact_urls['floorplan.svg'];
  history.reset(current.layout);
  savedLayout = JSON.stringify(current.layout);
  dirty = changed = false;
  document.body.classList.remove('print-ready');
  view?.select(null);
  view?.clearScan();
  el('show-section').checked = Boolean(job.cloud);
  el('furnish').hidden = true;
  identity();
  panel(preset != null ? 'sources' : 'room');
  if (kind === 'PLY' || kind === 'JSON') await plan();
  else await renderModel();
  if (matchMedia('(max-width:760px)').matches) window.scrollTo(0, 0);
}

function preset(index) {
  if (!discard()) return;
  const [name, data] = presets[index];
  run('Đang mở phòng mẫu…', async () => {
    const layout = structuredClone(data);
    layout.provenance.source = 'synthetic_' + index;
    await replace(await webJob(layout), name, 'Mẫu', index);
  });
}

function open(files) {
  if (!files.length || busy) return;
  if (files.length !== 1 || !/\.(ply|json)$/i.test(files[0].name)) {
    return notify('Chọn một PLY hoặc layout.json. Ảnh và video cần tái tạo trên GPU trước.', true);
  }
  if (!discard()) return;
  const [file] = files;
  run('Đang đọc ' + file.name + '…', async () => {
    const job = await openLocal(file, el('up').value);
    await replace(job, file.name, job.cloud ? 'PLY' : 'JSON');
  });
}

function collisions() {
  const pairs = findCollisions(current.layout.objects);
  view?.highlight(new Set(pairs.flatMap(({ a, b }) => [a, b])));
  el('conflicts').textContent = pairs.length
    ? `Chồng lấn ${pairs.length} cặp. ${pairs[0].a} và ${pairs[0].b} giao nhau ` +
      (pairs[0].depth * 100).toFixed(1) + ' cm.' : '';
}

const fields = ['X (m)', 'Y (m)', 'Góc (°)', 'Dài (m)', 'Rộng (m)', 'Cao (m)'];
el('numbers').innerHTML = fields.map((label) =>
  `<label>${label}<input required type="number" step="any"></label>`).join('');
const inputs = Array.from(el('numbers').querySelectorAll('input'));
const selected = () => current.layout.objects.find((o) => o.id === view?.selectedId);

el('object-picker').onchange = (event) => {
  if (busy) return;
  if (view.measuring) mode('translate');
  view.selectById(event.target.value);
};

function selection() {
  const item = selected();
  showPicker(el('object-picker'), current.layout.objects, item?.id);
  el('selection').hidden = !item;
  if (item) {
    if (el('furnish').hidden) panel('furnish');
    el('selected-name').textContent = getCategoryLabel(item.category) + ' (' + item.id + ')';
    const values = [item.center[0], item.center[1], item.yaw_deg, ...item.size];
    inputs.forEach((input, i) => { input.value = +values[i].toFixed(5); });
  }
  view?.highlight(view.collisions);
}

function commit() {
  if (!history.push(current.layout)) return;
  dirty = true;
  changed = JSON.stringify(current.layout) !== savedLayout;
  identity();
  collisions();
  controls();
  document.body.classList.remove('print-ready');
}

function move(mesh) {
  const item = selected();
  if (!item) return;
  const [x, y] = threeToRoom(mesh.position.toArray());
  const moved = { ...item, center: [x, y, item.center[2]],
    yaw_deg: normalizeDegrees(mesh.rotation.y * 180 / Math.PI) };
  if (footprintInside(moved, current.layout.room.floor_polygon)) Object.assign(item, moved);
  mesh.position.set(...roomToThree(item.center));
  mesh.rotation.y = item.yaw_deg * Math.PI / 180;
  selection();
  collisions();
}

function update(objects, id) {
  current.layout.objects = objects;
  if (current.job.cloud) el('show-section').checked = false;
  view.updateObjects(objects, id);
  commit();
  scroll.scrollTop = 0;
}

function add(category) {
  try {
    const { objects, room } = current.layout;
    const item = category ? validateItem(createCatalogItem(category, room, objects), room)
      : duplicateItem(selected(), current.layout);
    mode('translate');
    update([...objects, item], item.id);
  } catch (error) {
    notify(error.message, true);
  }
}

function remove() {
  if (selected()) update(current.layout.objects.filter((o) => o.id !== view.selectedId));
}

function restore(action) {
  if (busy) return;
  const next = history[action]();
  if (!next) return;
  run('Đang cập nhật…', async () => {
    const sameRoom = JSON.stringify(current.layout.room) === JSON.stringify(next.room);
    current.layout = next;
    document.body.classList.remove('print-ready');
    dirty = true;
    changed = JSON.stringify(current.layout) !== savedLayout;
    identity();
    controls();
    if (!el('room').hidden) renderReview(next);
    if (!model) await plan();
    else if (sameRoom) {
      view.layout = next;
      view.updateObjects(next.objects, view.selectedId);
      collisions();
    } else await renderModel(view.scan?.visible);
  });
}

el('properties').onsubmit = (event) => {
  event.preventDefault();
  try {
    const item = selected();
    const values = inputs.map((input) => input.valueAsNumber);
    const edited = editedItem(item, current.layout.room, values);
    update(current.layout.objects.map((o) => o === item ? edited : o), item.id);
    notify('Đã cập nhật đồ vật.');
  } catch (error) {
    notify(error.message, true);
  }
};
el('calibration').onsubmit = (event) => {
  event.preventDefault();
  const next = updateComparison(current.layout);
  if (!next) return;
  if (current.job.cloud) next.provenance.cut_height_m *= next.provenance.wall_reference.factor;
  run('Đang cập nhật tỉ lệ…', async () => {
    const job = await webJob(next, current.job.cloud);
    current.job.release();
    Object.assign(current, { layout: next, job });
    commit();
    dirty = false;
    renderReview(next);
    await plan();
  });
};
el('room-form').onsubmit = (event) => {
  event.preventDefault();
  const fields = Object.fromEntries(new FormData(event.target));
  if (!discard()) return;
  el('create').close();
  run('Đang dựng phòng…', async () => {
    const layout = createCustomRoomLayout({ ...fields, withOpenings: !!fields.doors });
    await replace(await webJob(layout), fields.name.trim() || 'Phòng mới', 'Tự tạo');
  });
};

for (const tab of tabs) {
  tab.onclick = () => run('Đang mở công cụ…', async () => {
    const id = tab.dataset.panel;
    if (id === 'furnish') {
      if (!model) await renderModel(false);
      if (view.scan?.visible) toggleScan(false);
      mode('translate');
    } else view?.select(null);
    panel(id);
  });
}
click('new-project', () => el('create').showModal());
click('help', () => el('help-dialog').showModal());
for (const close of document.querySelectorAll('.close')) {
  close.onclick = () => close.parentNode.close();
}
for (const id of ['dropzone', 'open-file']) click(id, () => el('open').click());
el('open').onchange = (event) => {
  open([...event.target.files]);
  event.target.value = '';
};
window.addEventListener('dragover', (event) => {
  event.preventDefault();
  if (!busy) el('drop-overlay').hidden = false;
});
window.addEventListener('dragleave', (e) => {
  if (!e.relatedTarget) el('drop-overlay').hidden = true;
});
window.addEventListener('drop', (event) => {
  event.preventDefault();
  el('drop-overlay').hidden = true;
  open([...event.dataTransfer.files]);
});
click('view-plan', () => {
  if (model) run('Đang dựng mặt bằng…', async () => {
    view.select(null);
    if (!el('furnish').hidden) panel('room');
    await plan();
  });
});
click('view-model', () => {
  if (!model) run('Đang mở mô hình…', () => renderModel());
});
el('show-section').onchange = sheet;
click('scan-view', () => toggleScan(true));
click('shell-view', () => toggleScan(false));
el('slice').oninput = () => {
  const height = el('slice').valueAsNumber;
  view.cut.constant = height;
  el('slice-label').value = height.toFixed(2) + ' m';
  view.invalidate();
};
click('perspective', () => camera());
click('overhead', () => camera(true));
click('center', () => camera());
click('in', () => view.zoom(0.8));
click('out', () => view.zoom(1.25));
for (const id of ['translate', 'rotate', 'measure']) click('mode-' + id, () => mode(id));
click('deselect', () => view.select(null));
click('duplicate', () => add());
click('delete', remove);
click('undo', () => restore('undo'));
click('redo', () => restore('redo'));
click('download-layout', () => {
  savedLayout = JSON.stringify(current.layout);
  changed = false;
  identity();
});
click('export', () => {
  if (!el('menu').hidden) return menu(false);
  el('export').focus({ preventScroll: true });
  run('Đang chuẩn bị tệp…', async () => {
    await refreshJob();
    await current.job.prepareExport();
    downloads();
    if (document.activeElement === el('export')) menu(true);
  });
});
click('print', () => run('Đang chuẩn bị in…', async () => {
  await printPlan({ ...current, drawing: model ? 'floorplan.svg' : current.drawing });
}));
window.addEventListener('keydown', (event) => {
  if (busy || document.querySelector('dialog[open]') ||
      event.target.matches('input,select,textarea')) return;
  const key = event.key.toLowerCase();
  if (key === 'escape') {
    if (model) {
      view.select(null);
      if (view.measuring) mode('translate');
    }
  }
  if (event.metaKey || event.ctrlKey) {
    if (key === 'z') {
      event.preventDefault();
      restore(event.shiftKey ? 'redo' : 'undo');
    } else if (key === 'd' && model && selected()) {
      event.preventDefault();
      add();
    }
    return;
  }
  if (!model) return;
  const next = { g: 'translate', r: 'rotate', m: 'measure' }[key];
  if (next && !el('mode-' + next).hidden) mode(next);
  if (['delete', 'backspace'].includes(key)) remove();
});
document.addEventListener('visibilitychange', syncLoop);
buildPresets(el('presets'), preset);
preset(0);
