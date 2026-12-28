// Điều phối một phiên. Chỉ hiện tệp tải xuống của bản vẽ đang mở.
import './icons.js';
import { editedItem } from './planner/objects.js';
import {
  createDemoJob, createUploadJob, getJob, getJobLayout, isJobPending, watchJob,
} from './api.js';
import { downloadText, fileKind, FileQueue } from './files.js';
import { roomToThree, serializeLayout, updateItemFromThree } from './layout.js';
import { renderArtifacts, renderFileList, renderInfo } from './panels.js';
import { renderPipelineStatus } from './pipeline-status.js';
import { printPlan } from './print.js';
import { renderReview, updateComparison } from './review.js';
import { configureModel } from './model-tools.js';
import { createDisclosure, showPicker } from './interaction.js';
import { createSheet } from './sheet.js';

const byId = (id) => document.getElementById(id);
const click = (id, handler) => byId(id).addEventListener('click', handler);
const showSheet = createSheet(byId('drawing'));
const queue = new FileQueue();
let current = null;
let previous = null;
let viewport = null;
let busy = false;
let dirty = false;

function note(message = '', error = false) {
  byId('processing-note').textContent = message;
  byId('processing-note').dataset.state = error ? 'error' : '';
}

const setMenu = createDisclosure(byId('export'), byId('menu'));

function syncLoop() {
  if (!viewport) return;
  if (!byId('editor-view').hidden && !document.hidden) {
    viewport.start();
    requestAnimationFrame(() => viewport.resize());
  } else {
    viewport.stop();
  }
}

function setView(view) {
  document.body.dataset.view = view;
  const model = view === 'model';
  byId('panel').hidden = !model;
  byId('editor-view').hidden = !model;
  byId('drawing').hidden = model;
  byId('review').hidden = view !== 'plan';
  byId('ingest-view').hidden = byId('pipeline').hidden = Boolean(current);
  byId('waiting').hidden = view !== 'waiting';
  byId('empty').hidden = view !== 'empty';
  byId('view-plan').setAttribute('aria-pressed', String(!model));
  byId('view-model').setAttribute('aria-pressed', String(model));
  byId('view-model').disabled = busy || !current;
  byId('export').disabled = busy || !current || dirty;
  byId('canvas-help').textContent = model ? 'Kéo để xoay, cuộn để thu phóng'
    : ['plan', 'sample'].includes(view) ? 'Kéo để di chuyển, cuộn để thu phóng' : '';
  setMenu(false);
  syncLoop();
}

function placeholder(title, message = '') {
  showSheet(null);
  byId('empty-title').textContent = title;
  byId('empty-note').textContent = message;
  setView('empty');
}

function setBusy(value) {
  busy = value;
  for (const id of ['run-demo', 'dropzone', 'clear-files', 'new-project', 'undo', 'return',
    'view-plan', 'view-model', 'export', 'apply', 'import-result', 'delete']) {
    byId(id).disabled = value;
  }
  byId('view-model').disabled = value || !current;
  byId('export').disabled = value || !current || dirty;
  byId('delete').disabled = value || !viewport?.selectedId;
  byId('apply').disabled = value || !byId('measured').value;
  byId('process-files').disabled = value || document.body.dataset.view === 'waiting';
  byId('process-files').setAttribute('aria-busy', String(value));
  for (const id of ['ingest-view', 'review', 'panel']) byId(id).inert = value;
  byId('viewport').inert = value;
}

function reset() {
  current = previous = null;
  document.body.classList.remove('print-ready');
  byId('print-image').src = '/api/sample.svg';
  dirty = false;
  viewport?.select(null);
  viewport?.clearScan();
  queue.clear();
  byId('file-list').replaceChildren();
  byId('open').value = '';
  byId('selection').hidden = true;
  byId('input-data').removeAttribute('href');
  byId('up').value = 'z';
  byId('ply-options').hidden = false;
  byId('process-label').textContent = 'Chọn dữ liệu';
  byId('process-files').disabled = false;
  byId('project-status-text').textContent = 'Chưa có dữ liệu';
  byId('error').textContent = '';
  byId('calibration').reset();
  byId('stats').replaceChildren();
  renderArtifacts({ artifacts: [] });
  renderPipelineStatus('idle');
  note();
  showSheet('/api/sample.svg',
    'Bản vẽ mẫu – Dữ liệu tổng hợp');
  setView('sample');
}

function displayPlan(result) {
  document.body.classList.remove('print-ready');
  current = result;
  dirty = false;
  byId('undo').hidden = !previous;
  byId('project-status-text').textContent = current.name;
  byId('source').textContent = current.name;
  renderReview(current.layout);
  renderArtifacts(current.job);
  const section = current.job.artifacts.includes('section.svg');
  byId('section-option').hidden = !section;
  byId('show-section').checked = section;
  updateSheet();
  setView('plan');
  document.querySelector('aside').scrollTop = 0;
  if (window.matchMedia('(max-width: 760px)').matches) window.scrollTo(0, 0);
}

function updateSheet() {
  current.drawing = byId('show-section').checked ? 'section.svg' : 'floorplan.svg';
  byId('print-image').src = current.job.artifact_urls[current.drawing];
  showSheet(current.job.artifact_urls[current.drawing], current.name);
}
byId('show-section').onchange = updateSheet;

async function process(request, name, revision = false) {
  if (busy) return;
  setBusy(true);
  note(revision ? 'Đang cập nhật bản vẽ…' : 'Đang tiếp nhận dữ liệu…');
  if (!revision) placeholder('Đang xử lý dữ liệu…');
  try {
    let job = await request();
    if (isJobPending(job)) job = await watchJob(job.id, renderPipelineStatus);
    renderPipelineStatus(job);
    if (job.status === 'requires_gpu') {
      byId('project-status-text').textContent = 'Chờ kết quả Kaggle';
      byId('input-data').href = job.input_url;
      byId('input-data').download = job.input_url.split('/').pop();
      setView('waiting');
      note('Cần chạy notebook trên Kaggle hoặc Colab.');
      byId('waiting').focus();
      return;
    }
    if (job.status !== 'completed') throw new Error(job.message || 'Dựng mặt bằng thất bại.');
    const layout = await getJobLayout(job.id);
    previous = revision && !dirty ? current : null;
    note();
    displayPlan({ job, layout, name: name ?? job.files[0]?.original_name ?? 'Bản vẽ' });
    queue.clear();
  } catch (error) {
    if (!revision) {
      placeholder('Chưa tạo được bản vẽ', 'Kiểm tra dữ liệu và thử lại.');
      byId('project-status-text').textContent = 'Cần kiểm tra đầu vào';
    }
    note(error.message, true);
  } finally {
    setBusy(false);
  }
}

function revise(layout) {
  const file = new File([serializeLayout(layout)], 'layout.json', { type: 'application/json' });
  return process(() => createUploadJob([file]), current.name, true);
}

function enqueue(files) {
  if (busy || current || !files.length) return;
  if (document.body.dataset.view === 'waiting') reset();
  queue.add(files);
  const selected = queue.files;
  const kind = fileKind(selected[0].name);
  const total = selected.reduce((sum, file) => sum + file.size, 0);
  let error = '';
  if (total >= 512 * 1024 ** 2) error = 'Tệp quá lớn. Hãy dùng trực tiếp trên Kaggle.';
  else if (kind === 'KHÁC') error = 'Định dạng tệp chưa được hỗ trợ.';
  else if (queue.size > 1 && selected.some((file) => fileKind(file.name) !== 'ẢNH')) {
    error = 'Chọn riêng một video, ZIP, PLY, JSON hoặc một nhóm ảnh.';
  } else if (kind === 'ẢNH' && queue.size === 1) {
    error = 'Hãy thêm ảnh từ góc khác. Tái tạo cần ít nhất hai ảnh chồng lấn.';
  }
  renderFileList(byId('file-list'), selected);
  renderPipelineStatus('idle');
  byId('selection').hidden = false;
  byId('ply-options').hidden = kind !== 'PLY';
  byId('process-label').textContent = ['ẢNH', 'VIDEO'].includes(kind) ? 'Chuẩn bị cho Kaggle'
    : ['ZIP', 'JSON'].includes(kind) ? 'Mở tệp' : 'Dựng mặt bằng';
  byId('process-files').disabled = Boolean(error);
  byId('project-status-text').textContent = selected[0].name;
  placeholder('Chờ xử lý', 'Bản vẽ sẽ hiển thị tại đây khi đã có dữ liệu hình học.');
  note(error, Boolean(error));
  if (!error && kind === 'PLY') {
    const up = byId('up').value;
    process(() => createUploadJob(selected, fetch, up), selected[0].name);
  }
}

click('process-files', () => {
  if (!queue.size) return byId('open').click();
  const files = queue.files;
  const up = fileKind(files[0].name) === 'PLY' ? byId('up').value : undefined;
  process(() => createUploadJob(files, fetch, up), files[0].name);
});
click('run-demo', () => process(() => createDemoJob(), 'Bản mẫu – Phòng làm việc'));
click('new-project', () => {
  if (!dirty || window.confirm('Bạn muốn bỏ các chỉnh sửa chưa cập nhật để mở dự án mới?')) reset();
});
click('clear-files', reset);
click('dropzone', () => byId('open').click());
click('import-result', () => byId('open').click());
byId('open').onchange = (event) => {
  enqueue(Array.from(event.target.files));
  event.target.value = '';
};
window.addEventListener('dragover', (event) => {
  event.preventDefault();
  if (!current) byId('dropzone').classList.add('is-over');
});
window.addEventListener('dragleave', () => byId('dropzone').classList.remove('is-over'));
window.addEventListener('drop', (event) => {
  event.preventDefault();
  byId('dropzone').classList.remove('is-over');
  const files = event.dataTransfer.files;
  if (current && !busy && !dirty && !previous && files.length === 1 &&
      fileKind(files[0].name) === 'PLY') {
    const up = byId('up').value;
    reset();
    byId('up').value = up;
  }
  if (!current) enqueue(files);
});

byId('calibration').onsubmit = (event) => {
  event.preventDefault();
  const updated = updateComparison(current.layout);
  if (updated) revise(updated);
};
click('undo', () => {
  const original = previous;
  previous = null;
  note();
  displayPlan(original);
});
click('export', () => setMenu(byId('menu').hidden));
const saveLayout = () => {
  if (current) downloadText(serializeLayout(current.layout), 'layout.json', 'application/json');
};
click('download-layout', (event) => {
  event.preventDefault();
  saveLayout();
});
click('save', saveLayout);
click('print', async () => {
  if (!current || busy || dirty) return;
  setBusy(true);
  try {
    await printPlan(current);
  } catch (error) {
    note(error.message, true);
  } finally {
    setBusy(false);
  }
});
for (const id of ['guide', 'help', 'kit']) {
  click(id, async () => {
    byId('help-dialog').showModal();
    const result = await fetch('/api/kaggle/wheel').catch(() => null);
    byId('wheel').hidden = !result?.ok;
    byId('build-wheel').hidden = Boolean(result?.ok);
  });
}

// Chỉ tải WebGL khi mở 3D. Thay đổi phải được xuất lại trước khi tải các tệp dẫn xuất.
const selected = () => current?.layout.objects.find((item) => item.id === viewport?.selectedId);
const positionFields = ['position-x', 'position-y', 'yaw'].map(byId);
byId('object-picker').onchange = (event) => viewport.selectById(event.target.value);
byId('placement').onsubmit = (event) => {
  event.preventDefault();
  const item = selected();
  if (!item || busy) return;
  try {
    const values = positionFields.map((field) => field.valueAsNumber);
    Object.assign(item, editedItem(item, current.layout.room, [...values, ...item.size]));
    viewport.selected.position.set(...roomToThree(item.center));
    viewport.selected.rotation.y = item.yaw_deg * Math.PI / 180;
    viewport.invalidate();
    markDirty();
  } catch (error) {
    note(error.message, true);
  }
};
function refreshInfo() {
  const item = selected();
  showPicker(byId('object-picker'), current?.layout.objects ?? [], item?.id);
  byId('placement').hidden = !item;
  if (item) {
    const values = [item.center[0], item.center[1], item.yaw_deg];
    positionFields.forEach((field, i) => { field.value = +values[i].toFixed(5); });
  }
  renderInfo(byId('info'), current?.layout, item);
  byId('delete').disabled = !item;
}
function markDirty() {
  document.body.classList.remove('print-ready');
  if (!dirty || byId('processing-note').dataset.state === 'error') {
    note('Cập nhật mặt bằng 2D để xuất lại các tệp.');
  }
  dirty = true;
  byId('export').disabled = true;
  refreshInfo();
}
function moveItem(mesh) {
  const item = selected();
  if (!item) return;
  updateItemFromThree(item, mesh.position.toArray(), mesh.rotation.y, current.layout.room);
  mesh.position.set(...roomToThree(item.center));
  markDirty();
}
function deleteSelected() {
  const id = viewport?.removeSelected();
  if (id == null) return;
  current.layout.objects = current.layout.objects.filter((item) => item.id !== id);
  markDirty();
}
function mode(value) {
  viewport?.setMode(value);
  for (const key of ['translate', 'rotate']) {
    byId('mode-' + key).setAttribute('aria-pressed', String(key === value));
  }
}
click('view-model', async () => {
  if (!current || busy || document.body.dataset.view === 'model') return;
  setBusy(true);
  try {
    const { Viewport } = await import('./viewport.js');
    setView('model');
    viewport ??= new Viewport(byId('viewport'), {
      onSelect: refreshInfo, onObjectChange: moveItem,
    });
    viewport.resize();
    viewport.load(current.layout);
    await configureModel(viewport, current);
    mode('translate');
    syncLoop();
    note();
  } catch (error) {
    setView('plan');
    note(error.message, true);
  } finally {
    setBusy(false);
  }
});
function returnToPlan() {
  if (!current || busy) return;
  if (dirty) revise(current.layout);
  else setView('plan');
}
click('view-plan', returnToPlan);
click('return', returnToPlan);
click('mode-translate', () => mode('translate'));
click('mode-rotate', () => mode('rotate'));
click('delete', deleteSelected);
window.addEventListener('keydown', (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey ||
      event.target.matches('input,select,textarea')) return;
  if (busy || byId('help-dialog').open || byId('editor-view').hidden) return;
  const action = {
    g: () => mode('translate'), r: () => mode('rotate'), escape: () => viewport.select(null),
    delete: deleteSelected, backspace: deleteSelected,
  };
  action[event.key.toLowerCase()]?.();
});
window.addEventListener('resize', () => viewport?.resize());
document.addEventListener('visibilitychange', syncLoop);
byId('plan-image').onerror = () => {
  placeholder('Không tải được bản vẽ', 'Hãy mở giao diện qua máy chủ office3d.web.');
};
reset();
const query = new URLSearchParams(location.search);
const saved = query.get('job');
if (/^[a-f0-9]{16}$/.test(saved)) {
  process(() => getJob(saved)).then(() => {
    if (current && query.get('view') === '3d') byId('view-model').click();
  });
}
