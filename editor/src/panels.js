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
    container.replaceChildren(element('div', 'Chưa có file nào được chọn.', 'file-empty'));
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
    ['Đồ vật đã tách', String(layout.objects.length)],
  ];
  if (item) {
    rows.push(
      ['Đang chọn', `${item.id} (${item.category})`],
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

function artifactUrl(job, filename) {
  return job.artifact_urls?.[filename] ?? jobFileUrl(job.id, filename);
}

function renderArtifactLink(link, job, filename, availableText = 'Tải xuống') {
  if (!link) return;
  const available = job.artifacts.includes(filename);
  link.href = available ? artifactUrl(job, filename) : '#';
  link.setAttribute('aria-disabled', String(!available));
  if (available) {
    link.setAttribute('download', filename);
    link.textContent = availableText;
  } else {
    link.removeAttribute('download');
    link.textContent = 'Chờ chạy pipeline';
  }
}

export function renderArtifacts(job, root = document) {
  const available = job.artifacts.includes('layout.json');
  const downloadLayout = root.getElementById('download-layout');
  if (downloadLayout) {
    downloadLayout.dataset.url = available ? artifactUrl(job, 'layout.json') : '';
  }
  const scan = root.getElementById('scan-note');
  const hasScan = job.artifacts.includes('scan.glb');
  if (scan) {
    scan.hidden = !hasScan;
    renderArtifactLink(scan, job, 'scan.glb', 'Bản quét GLB');
  }
  renderArtifactLink(root.getElementById('glb-note'), job, 'scene.glb',
    hasScan ? 'Khung phòng GLB' : 'Tải GLB');
  renderArtifactLink(root.getElementById('floorplan-note'), job, 'floorplan.svg', 'Tải SVG');
  const section = root.getElementById('section-note');
  if (section) {
    section.hidden = !job.artifacts.includes('section.svg');
    renderArtifactLink(section, job, 'section.svg', 'Mặt cắt màu SVG');
  }
  const pngLink = root.getElementById('floorplan-png-note');
  if (pngLink) {
    const hasPng = job.artifacts.includes('floorplan.png');
    pngLink.hidden = !hasPng;
    renderArtifactLink(pngLink, job, 'floorplan.png', 'Tải PNG');
  }
}
