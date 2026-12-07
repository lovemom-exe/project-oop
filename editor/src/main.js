// Nối giao diện với khung nhìn 3D, hàng đợi file và API. Logic nằm trong các module được nhập.

import { createDemoJob, createUploadJob, getJobLayout, isJobPending, watchJob } from './api.js';
import { downloadText, FileQueue } from './files.js';
import { parseLayout, roomToThree, serializeLayout, updateItemFromThree } from './layout.js';
import { renderArtifacts, renderFileList, renderInfo } from './panels.js';
import { renderPipelineStatus } from './pipeline-status.js';
import { Viewport } from './viewport.js';

const byId = (id) => document.getElementById(id);
const onClick = (id, handler) => byId(id).addEventListener('click', handler);
const errorText = (err) => String(err.message ?? err);

// --- Trạng thái ------------------------------------------------------------------------

let layout = null;
const queue = new FileQueue();
const viewport = new Viewport(byId('viewport'), {
  onSelect: refreshInfo,
  onObjectChange: moveItem,
});

const itemById = (id) => layout?.objects.find((item) => item.id === id);

// --- Hiển thị --------------------------------------------------------------------------

function showView(id) {
  for (const view of document.querySelectorAll('.view')) view.hidden = view.id !== id;
  for (const button of document.querySelectorAll('.nav-button')) {
    if (button.dataset.view === id) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  if (id === 'editor-view') requestAnimationFrame(() => viewport.resize());
}

function setProjectStatus(message) {
  byId('project-status-text').textContent = message;
}

function setNote(message) {
  byId('processing-note').textContent = message;
}

function setSceneMode(message) {
  byId('scene-mode').textContent = `${message} · có thể chỉnh sửa`;
}

function showError(err) {
  byId('error').textContent = err ? errorText(err) : '';
}

function refreshInfo() {
  renderInfo(byId('info'), layout, itemById(viewport.selectedId));
}

function refreshQueue() {
  renderFileList(byId('file-list'), queue.files);
  byId('process-files').disabled = queue.size === 0;
  setNote(queue.size ? `${queue.size} file đã chọn` : 'Chưa có dữ liệu');
}

// --- Cảnh ------------------------------------------------------------------------------

function load(data) {
  layout = data;
  viewport.load(layout);
}

function loadText(text) {
  try {
    load(parseLayout(text));
    showError(null);
    return true;
  } catch (err) {
    showError(err);
    return false;
  }
}

// Mở layout.json người dùng chọn; trả về false nếu file không hợp lệ.
async function importLayout(file) {
  if (!loadText(await file.text())) return false;
  setSceneMode('Layout đã nhập');
  renderPipelineStatus('completed');
  return true;
}

function moveItem(mesh) {
  const item = itemById(mesh.userData.id);
  updateItemFromThree(item, mesh.position.toArray(), mesh.rotation.y, layout.room);
  mesh.position.set(...roomToThree(item.center));
  refreshInfo();
}

function deleteSelected() {
  const id = viewport.removeSelected();
  if (id === null) return;
  layout.objects = layout.objects.filter((item) => item.id !== id);
  refreshInfo();
}

function setMode(mode) {
  viewport.setMode(mode);
  byId('mode-translate').setAttribute('aria-pressed', String(mode === 'translate'));
  byId('mode-rotate').setAttribute('aria-pressed', String(mode === 'rotate'));
}

function saveLayout() {
  downloadText(serializeLayout(layout), 'layout.json', 'application/json');
}

// --- Job -------------------------------------------------------------------------------

function showJob(job) {
  renderPipelineStatus(job.status);
  setProjectStatus(job.message || job.status);
  renderArtifacts(job);
  if (isJobPending(job)) setNote(job.message || 'Pipeline đang xử lý');
}

async function openJobLayout(job) {
  load(await getJobLayout(job.id));
  setSceneMode(job.mode === 'demo' ? 'Cảnh mẫu' : 'Kết quả pipeline');
  showView('editor-view');
}

async function followJob(jobId) {
  const job = await watchJob(jobId, showJob);
  if (job.status === 'completed') {
    setNote(job.message || 'Xử lý hoàn tất');
    await openJobLayout(job);
  } else if (job.status === 'requires_gpu') {
    setNote(job.message || 'Cần GPU từ xa để tiếp tục');
    setProjectStatus('Đang chờ GPU từ xa');
    showView('ingest-view');
  } else if (job.status === 'failed') {
    setNote(job.message || 'Job xử lý thất bại');
    setProjectStatus('Có lỗi khi xử lý');
  }
}

async function startDemo() {
  setNote('Đang khởi tạo cảnh mẫu');
  setProjectStatus('Đang tải cảnh demo');
  try {
    const job = await createDemoJob();
    await followJob(job.id);
  } catch (err) {
    setNote(errorText(err));
    setProjectStatus('Không kết nối được backend');
  }
}

async function uploadQueue() {
  byId('process-files').disabled = true;
  setNote('Đang tải file lên backend');
  setProjectStatus('Đang tiếp nhận dữ liệu');
  try {
    const job = await createUploadJob(queue.files);
    await followJob(job.id);
  } catch (err) {
    setNote(errorText(err));
    setProjectStatus('Không thể tiếp nhận dữ liệu');
  } finally {
    byId('process-files').disabled = queue.size === 0;
  }
}

async function processFiles() {
  if (!queue.size) return;
  const layoutFile = queue.singleLayout;
  if (!layoutFile) {
    await uploadQueue();
  } else if (await importLayout(layoutFile)) {
    setProjectStatus('Layout đã được mở');
    showView('editor-view');
  }
}

// --- Sự kiện: nhập dữ liệu ---------------------------------------------------------------

function enqueueFiles(files) {
  queue.add(files);
  refreshQueue();
}

function clearQueue() {
  queue.clear();
  byId('open').value = '';
  refreshQueue();
}

onClick('top-open', () => byId('open').click());
onClick('choose-files', () => byId('open').click());
onClick('run-demo', startDemo);
onClick('process-files', processFiles);
onClick('clear-files', clearQueue);
onClick('new-project', () => {
  clearQueue();
  renderPipelineStatus('idle');
  setProjectStatus('Sẵn sàng nhận dữ liệu');
  showView('ingest-view');
});
byId('open').addEventListener('change', (event) => enqueueFiles(event.target.files));

const dropzone = byId('dropzone');
dropzone.addEventListener('dragover', (event) => {
  event.preventDefault();
  dropzone.classList.add('is-over');
});
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('is-over'));
dropzone.addEventListener('drop', (event) => {
  event.preventDefault();
  dropzone.classList.remove('is-over');
  enqueueFiles(event.dataTransfer.files);
});
// Thả file ra ngoài vùng nhận thì trình duyệt không được mở file thay cho trang.
window.addEventListener('dragover', (event) => event.preventDefault());
window.addEventListener('drop', (event) => event.preventDefault());

// --- Sự kiện: điều hướng và chỉnh sửa ------------------------------------------------------

document.querySelectorAll('.nav-button').forEach((button) => {
  button.addEventListener('click', () => showView(button.dataset.view));
});
onClick('editor-back', () => showView('ingest-view'));
onClick('artifact-back', () => showView('editor-view'));
onClick('show-artifacts', () => showView('artifact-view'));
onClick('mode-translate', () => setMode('translate'));
onClick('mode-rotate', () => setMode('rotate'));
onClick('delete', deleteSelected);
onClick('save', () => {
  if (layout) saveLayout();
});
onClick('download-layout', (event) => {
  event.preventDefault();
  const { url } = event.currentTarget.dataset;
  if (layout) saveLayout();
  else if (url) window.location.assign(url);
});
byId('editor-open').addEventListener('change', async (event) => {
  const file = event.target.files[0];
  if (file) await importLayout(file);
});

const SHORTCUTS = {
  g: () => setMode('translate'),
  r: () => setMode('rotate'),
  delete: deleteSelected,
  backspace: deleteSelected,
  escape: () => viewport.select(null),
};
window.addEventListener('keydown', (event) => {
  if (event.target instanceof HTMLInputElement) return;
  SHORTCUTS[event.key?.toLowerCase()]?.();
});
window.addEventListener('resize', () => viewport.resize());

// --- Khởi động ---------------------------------------------------------------------------

viewport.start();
setMode('translate');
refreshQueue();
renderPipelineStatus('idle');
fetch('./sample-layout.json')
  .then((r) => (r.ok ? r.text() : Promise.reject(new Error('không tìm thấy sample-layout.json'))))
  .then(loadText)
  .catch(showError);
