import { privateFile, connected } from './private-api.js';
import { dimensions, scaleNote } from './measurements.js';

// Chọn tỉ lệ chuẩn lớn nhất vừa vùng vẽ A4, kể cả đường dóng và chú thích của SVG.
export function paperSize(width, height, pixelsPerMeter) {
  if (![width, height, pixelsPerMeter].every((n) => Number.isFinite(n) && n > 0)) {
    throw new Error('Thiếu kích thước hoặc tỉ lệ SVG.');
  }
  const denominator = [20, 25, 50, 75, 100, 150, 200, 250, 500, 1000].find((scale) => {
    const mm = 1000 / (pixelsPerMeter * scale);
    return width * mm <= 180 && height * mm <= 195;
  });
  if (!denominator) throw new Error('Bản vẽ quá lớn để in A4. Hãy tải SVG.');
  return { denominator, widthMm: width * 1000 / (pixelsPerMeter * denominator) };
}

export async function printPlan({ job, layout, name, drawing = 'floorplan.svg' }) {
  const url = await privateFile(job.artifact_urls[drawing]);
  if (connected) setTimeout(() => URL.revokeObjectURL(url), 60000);
  const response = await fetch(url);
  if (!response.ok) throw new Error('Không lấy được bản vẽ để in.');
  const svg = new DOMParser().parseFromString(await response.text(), 'image/svg+xml');
  const attr = (key) => Number(svg.documentElement.getAttribute(key));
  const size = paperSize(attr('width'), attr('height'), attr('data-pixels-per-meter'));
  const el = (key) => document.getElementById('print-' + key);
  const { area, perimeter } = dimensions(layout.room);
  el('image').src = url;
  el('image').style.width = size.widthMm + 'mm';
  await el('image').decode();
  el('id').textContent = layout.provenance.input || name;
  el('area').textContent = area.toFixed(2) + ' m²';
  el('perimeter').textContent = perimeter.toFixed(2) + ' m';
  el('height').textContent = layout.room.height.toFixed(2) + ' m';
  el('scale').textContent = '1 : ' + size.denominator;
  el('note').textContent = scaleNote(layout) + ' In ở 100% và kiểm tra thước tỉ lệ trên hình.';
  document.body.classList.add('print-ready');
  window.print();
}
