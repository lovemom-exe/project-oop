import { apiFetch, bindAccess, connected, privateFile, protectDownload } from './private-api.js';
import './icons.js';
import { samplePicker } from './sample-picker.js';
import { createDisclosure } from './interaction.js';
import { openBatch, openJob, savedSession } from './explore-job.js';
import { createSheet } from './sheet.js';
import { planSvg } from './plan-preview.js';
import { printPlan } from './print.js';

const local = import.meta.env.MODE === 'api' || connected;
const el = (id) => document.getElementById(id);
const menu = createDisclosure(el('export'), el('menu'));
const picker = el('open');
let current, model, pendingModel, batch;
let busy = false;
let processors;
const showSheet = createSheet(el('drawing'), () => el('viewport').hidden ? null : model);
const markSample = samplePicker(process);
const scan = el('show-scan');
const cut = el('cut');
let experimentCtl, experimentReady = false;
let experimentGeneration = 0;

async function ensureExperimentTab() {
  if (!local || experimentCtl) return;
  const generation = ++experimentGeneration;
  const { createExperimentController } = await import('./experiment.js');
  if (generation !== experimentGeneration) return;
  experimentCtl = createExperimentController(el('experiment-panel'), { fetchImpl: apiFetch });
  const caps = await experimentCtl.init();
  if (generation !== experimentGeneration) return;
  experimentReady = Boolean(caps?.available);
  el('view-experiment').hidden = !experimentReady;
}

el('guide').onclick = () => el('help').showModal();
el('formats').textContent = local ? 'PLY, JSON hoặc ZIP kết quả' : 'PLY hoặc JSON';
el('limits').textContent = local
  ? 'Mở layout.json, PLY theo mét hoặc ZIP kết quả dưới 512 MB. Video và ảnh được lưu cục bộ.'
  : 'Tệp được xử lý trong trình duyệt. Chọn JSON 0.1 tối đa 2 MB hoặc PLY theo mét tối đa ' +
    '64 MB, 1,5 triệu điểm. PLY cần có sàn, trần và bốn tường song song với các trục.';
bindAccess();
if (local) {
  picker.multiple = true;
  const engine = el('engine');
  engine.onchange = () => {
    el('formats').textContent = engine.value === 'kaggle'
      ? connected ? '1–3 PLY gửi lên Kaggle · Tệp khác gửi tới máy chủ nhóm'
        : '1–3 PLY gửi lên Kaggle · JSON, ZIP mở trên máy'
      : connected ? 'Máy chủ nhóm · PLY, JSON, ZIP, ảnh hoặc video'
        : '1–3 PLY, JSON hoặc ZIP · Dưới 512 MB';
  };
  engine.onchange();
  processors = apiFetch('/api/processors').then((response) => response.json()).then((config) => {
    if (!config.kaggle) return;
    if (!connected) engine.value = 'kaggle';
    engine.querySelector('[value=kaggle]').disabled = false;
    engine.onchange();
    el('processor').hidden = false;
    el('limits').textContent += ' Mỗi lượt Kaggle tạo một bộ dữ liệu và script riêng tư. ' +
      'Kết quả tự mở khi chạy xong. Dữ liệu vẫn nằm trong tài khoản Kaggle đã cấu hình.';
  }).catch(() => false);
  picker.accept += ',.zip,.mp4,.mov,.m4v,.avi,.mkv,.jpg,.jpeg,.png,.webp';
  el('up').add(new Option('Tự động', 'auto'));
  el('notebook').hidden = false;
  if (connected) {
    el('processor').hidden = false;
    engine.querySelector('[value=kaggle]').disabled = true;
    protectDownload(el('notebook'), message => { el('limits').textContent = message; });
    el('limits').textContent = 'Khi đăng nhập, tệp được gửi đến máy chủ nhóm. ' +
      'Chỉ chọn Kaggle nếu bạn muốn gửi PLY đến tài khoản riêng của nhóm.';
  }
}

function screen(state) {
  const viewer = state === 'viewer';
  for (const id of ['viewer', 'actions', 'views']) el(id).hidden = !viewer;
  el('home').hidden = el('guide').hidden = viewer;
  el('process').hidden = state !== 'process';
  el('upload').hidden = state !== 'upload';
  el('notice').textContent = '';
  menu(false);
}

function setView(mode) {
  pendingModel = null;
  const isPlan = mode === 'plan';
  const isModel = mode === 'model';
  const isExp = mode === 'experiment';
  if (!isExp) experimentCtl?.pause();
  el('drawing').hidden = !isPlan;
  el('sheet').hidden = el('zoom-value').hidden = !isPlan;
  el('viewport').hidden = !isModel;
  el('experiment-panel').hidden = !isExp;
  el('scan-controls').hidden = !current?.section || isExp;
  el('view-plan').setAttribute('aria-pressed', String(isPlan));
  el('view-model').setAttribute('aria-pressed', String(isModel));
  if (current && local && !isExp && savedSession(query)) {
    if (isModel) query.set('view', '3d');
    else query.delete('view');
    history.replaceState(null, '', location.pathname + '?' + query);
  }
  el('view-experiment').setAttribute('aria-pressed', String(isExp));
  el('notice').textContent = '';
  el('cut-control').hidden = !isModel || !scan.checked;
  if (isModel) {
    model.resize();
    model.start();
  } else model?.stop();
}

function setModel(active) {
  setView(active ? 'model' : 'plan');
}

function reset(keepBatch = false) {
  if (busy) return;
  experimentGeneration += 1;
  experimentCtl?.detach();
  experimentCtl = null;
  experimentReady = false;
  el('view-experiment').hidden = true;
  setModel(false);
  model?.clearScan();
  el('scan-controls').hidden = true;
  markSample(null);
  screen('upload');
  showSheet(null);
  el('print-image').removeAttribute('src');
  document.body.classList.remove('print-ready');
  el('downloads').replaceChildren();
  if (connected && current?.section) URL.revokeObjectURL(current.section);
  current?.job.release?.();
  if (current) URL.revokeObjectURL(current.preview);
  current = null;
  if (!keepBatch) batch = null;
  if (!keepBatch && (query.has('job') || query.has('rooms'))) {
    query.delete('rooms');
    query.delete('job');
    query.delete('view');
    history.replaceState(null, '', location.pathname + (query.size ? '?' + query : ''));
  }
  el('dropzone').focus({ preventScroll: true });
}

function stage(message) {
  el('stage').textContent = message;
}

function recover(message, gpu = false) {
  stage(message);
  el('progress').hidden = true;
  el('recovery').hidden = false;
  el('resume-tip').hidden = true;
  el('retry').textContent = local && savedSession(query)
    ? 'Kiểm tra lại phiên' : gpu ? 'Mở kết quả' : 'Thử lại';
  el('retry').focus();
}

async function process(files, saved, demo) {
  if (busy || (current && !demo) || (!files.length && !saved && !demo)) return;
  const keep3D = current && !el('viewport').hidden;
  if (current || files.length && query.has('rooms')) reset(Boolean(demo && batch));
  busy = true;
  screen('process');
  el('progress').hidden = false;
  el('resume-tip').hidden = !Array.isArray(saved);
  el('input-data').hidden = el('recovery').hidden = true;
  const name = demo?.name ?? files[0]?.name;
  el('filename').textContent = files.length > 1 ? files.length + ' tệp' : name ?? 'Phiên đã lưu';
  el('batch-files').hidden = files.length < 2;
  el('batch-files').textContent = files.map((file) => file.name).join(' · ');
  stage('Đang đọc dữ liệu…');
  el('process').focus();
  let job, preview, section;
  try {
    const up = el('up').value;
    const ids = Array.isArray(saved) ? saved : null;
    if (local && (ids || /\.ply$/i.test(files[0]?.name))) {
      if (!ids) await processors;
      batch = await openBatch({ files, ids, up, engine: el('engine').value }, stage, (keys) => {
        el('resume-tip').hidden = false;
        query.set('rooms', keys.join(','));
        history.replaceState(null, '', location.pathname + '?' + query);
      });
      job = batch.rooms[0];
    } else {
      job = demo?.artifact_urls ? demo : await openJob({ local, files, saved, up }, stage);
    }
    if (job.status === 'requires_gpu') {
      if (job.input_url) {
        const link = el('input-data');
        link.hidden = false;
        link.href = job.input_url;
        link.download = job.input_url.split('/').pop();
        protectDownload(link, stage);
      }
      recover('Cần GPU để tái tạo từ video hoặc nhiều ảnh chồng lấn. ' +
        'Chạy notebook Office3D trên Kaggle hoặc Colab, sau đó mở layout.json.', true);
      return;
    }
    stage('Đang vẽ mặt bằng…');
    const layout = job.layout;
    preview = URL.createObjectURL(new Blob([planSvg(layout)], { type: 'image/svg+xml' }));
    const title = job.name ?? name ?? job.files[0]?.original_name ?? 'Phòng mẫu';
    section = await privateFile(job.artifact_urls?.['section.svg']);
    showSheet(section ?? preview, title);
    await el('plan-image').decode();
    current = { job, layout, name: title, preview, section };
    markSample(batch ? job : demo, batch?.rooms);
    scan.checked = Boolean(section);
    el('scan-controls').hidden = !section;
    if (section) {
      cut.max = layout.room.height;
      cut.value = layout.provenance.cut_height_m;
      showLevel();
    }
    el('scale').textContent = [
      job.mode === 'ply_kaggle' && 'Kaggle',
      layout.provenance?.metric_scale_verified === false && 'Tỉ lệ chưa kiểm chứng',
      batch?.failed.length && 'Lỗi dựng phòng ' + batch.failed.join(', '),
    ].filter(Boolean).join(' · ');
    screen('viewer');
    setModel(false);
    ensureExperimentTab();
    el('view-plan').focus({ preventScroll: true });
  } catch (error) {
    if (connected && section) URL.revokeObjectURL(section);
    job?.release?.();
    if (preview) URL.revokeObjectURL(preview);
    recover(error instanceof TypeError
      ? 'Không thể đọc dữ liệu. Kiểm tra tệp và kết nối rồi thử lại.' : error.message);
  } finally {
    busy = false;
  }
  if (keep3D && current) el('view-model').click();
}

el('dropzone').onclick = () => picker.click();
el('retry').onclick = () => {
  const session = local && savedSession(query);
  if (session) location.reload();
  else picker.click();
};
el('new-project').onclick = el('back').onclick = () => reset();
picker.onchange = () => {
  process([...picker.files]);
  picker.value = '';
};
window.ondragover = (event) => {
  event.preventDefault();
  if (!busy && !current) el('dropzone').classList.add('over');
};
window.ondragleave = (event) => {
  if (!event.relatedTarget) el('dropzone').classList.remove('over');
};
window.ondrop = (event) => {
  event.preventDefault();
  el('dropzone').classList.remove('over');
  if (!document.querySelector('dialog[open]')) process([...event.dataTransfer.files]);
};

function showLevel() {
  el('level').textContent = cut.valueAsNumber.toFixed(2).replace('.', ',') + ' m';
}
cut.oninput = () => {
  showLevel();
  model.cut.constant = cut.valueAsNumber;
  model.invalidate();
};
scan.onchange = () => {
  el('plan-image').src = scan.checked ? current.section : current.preview;
  el('cut-control').hidden = el('viewport').hidden || !scan.checked;
  if (model?.scan) {
    model.showScan(scan.checked);
    model.frameRoom(current.layout.room);
  }
};

el('view-plan').onclick = () => setModel(false);
el('view-experiment').onclick = () => {
  if (experimentReady) setView('experiment');
};
el('view-model').onclick = async () => {
  if (!el('viewport').hidden || busy || pendingModel) return;
  const target = current;
  const request = pendingModel = {};
  const valid = () => pendingModel === request;
  el('notice').textContent = 'Đang mở mô hình…';
  try {
    const { RoomView } = await import('./room-view.js');
    if (!valid()) return;
    model ??= new RoomView(el('viewport'));
    if (model.frame?.room !== target.layout.room) model.load(target.layout);
    if (target.section && !model.scan) {
      const url = await privateFile(target.job.artifact_urls['scan.glb']);
      try {
        await model.loadScan(url, cut.valueAsNumber, valid);
      } finally {
        if (connected) URL.revokeObjectURL(url);
      }
      if (!valid()) return;
      model.showScan(scan.checked);
      model.frameRoom(target.layout.room);
    }
    setModel(true);
  } catch {
    if (!valid()) return;
    setModel(false);
    el('notice').textContent = 'Không mở được 3D. Hãy kiểm tra hỗ trợ WebGL 2 của trình duyệt.';
  }
};

const exports = {
  'floorplan.svg': 'Mặt bằng SVG', 'floorplan.png': 'Mặt bằng PNG',
  'layout.json': 'Bố trí JSON', 'scene.glb': 'Mô hình GLB',
  'section.svg': 'Mặt cắt màu SVG', 'scan.glb': 'Điểm quét GLB',
};
el('export').onclick = async () => {
  if (!el('menu').hidden) return menu(false);
  el('export').focus();
  const target = current;
  try {
    if (target.job.prepareExport) {
      target.preparing ??= target.job.prepareExport();
      await target.preparing;
      if (current !== target) return target.job.release();
    }
    if (current !== target || document.activeElement !== el('export')) return;
    const urls = target.job.artifact_urls;
    el('downloads').replaceChildren(...Object.keys(exports).filter((key) => urls[key])
      .map((key) => Object.assign(document.createElement('a'), {
        href: urls[key], download: key, textContent: exports[key],
      })));
    for (const link of el('downloads').children) {
      protectDownload(link, message => { el('notice').textContent = message; });
    }
    menu(true);
  } catch {
    target.preparing = null;
    if (current === target) el('notice').textContent = 'Không chuẩn bị được tệp tải xuống.';
  }
};
el('print').onclick = async () => {
  busy = true;
  try {
    await printPlan({
      ...current,
      drawing: current.section && scan.checked ? 'section.svg' : 'floorplan.svg',
    });
  } catch (error) {
    el('notice').textContent = error.message;
  } finally {
    busy = false;
  }
};

const query = new URLSearchParams(location.search);
const session = local && savedSession(query);
if (session) {
  process([], session.saved).then(() => {
    if (current && session.model) el('view-model').click();
  });
}
