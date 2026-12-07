// Vẽ các vùng thông tin của giao diện từ dữ liệu; không giữ trạng thái.

import { jobFileUrl } from './api.js';
import { fileKind, readableSize } from './files.js';
import { roomBounds } from './layout.js';

function element(tag, text, className = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

export function renderFileList(container, files) {
  if (!files.length) {
    container.replaceChildren(element('div', 'Chưa có file trong dự án.', 'file-empty'));
    return;
  }
  container.replaceChildren(...files.map((file) => {
    const row = element('div', '', 'file-row');
    row.append(
      element('span', fileKind(file.name), 'file-kind'),
      element('span', file.name, 'file-name'),
      element('span', readableSize(file.size), 'file-meta'),
    );
    return row;
  }));
}

const fmt = (value) => value.toFixed(2);

// Các dòng [nhãn, giá trị] của bảng thông tin phòng và đồ vật đang chọn.
export function infoRows(layout, item) {
  const b = roomBounds(layout.room);
  const rows = [
    ['Phòng (m)', `${fmt(b.maxX - b.minX)} × ${fmt(b.maxY - b.minY)} × ${fmt(layout.room.height)}`],
    ['Đồ vật', String(layout.objects.length)],
  ];
  if (item) {
    rows.push(
      ['Đang chọn', `${item.id} · ${item.category}`],
      ['Kích thước (m)', item.size.map(fmt).join(' × ')],
      ['Tâm x, y (m)', `${fmt(item.center[0])}, ${fmt(item.center[1])}`],
      ['Góc xoay', `${item.yaw_deg.toFixed(0)}°`],
    );
  }
  return rows;
}

export function renderInfo(container, layout, item) {
  const rows = layout ? infoRows(layout, item) : [];
  container.replaceChildren(
    ...rows.flatMap(([label, value]) => [element('dt', label), element('dd', value)]),
  );
}

function renderArtifactLink(link, job, filename) {
  const available = job.artifacts.includes(filename);
  link.href = available ? jobFileUrl(job.id, filename) : '#';
  link.setAttribute('aria-disabled', String(!available));
}

export function renderArtifacts(job, root = document) {
  const available = job.artifacts.includes('layout.json');
  root.getElementById('download-layout').dataset.url =
    available ? jobFileUrl(job.id, 'layout.json') : '';
  renderArtifactLink(root.getElementById('floorplan-note'), job, 'floorplan.svg');
  renderArtifactLink(root.getElementById('glb-note'), job, 'scene.glb');
}
