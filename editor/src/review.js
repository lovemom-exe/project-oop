import { calibrate, dimensions, lengthOf, scaleNote } from './measurements.js';

const byId = (id) => document.getElementById(id);
const format = (value) => value.toFixed(2);

function options(select, walls) {
  select.replaceChildren(...walls.map((wall) =>
    new Option(`${wall.id} – ${format(lengthOf(wall))} m`, wall.id)));
}

export function renderReview(layout) {
  const { room, provenance } = layout;
  const { area, width, depth, perimeter } = dimensions(room);
  const rows = [
    ['Diện tích sàn', `${format(area)} m²`],
    ['Kích thước bao', `${format(width)} × ${format(depth)} m`],
    ['Chu vi', `${format(perimeter)} m`],
    ['Chiều cao', `${format(room.height)} m`],
    ['Tường', String(room.walls.length)],
  ];
  if (provenance.n_images) rows.push(['Ảnh đã dùng', String(provenance.n_images)]);
  byId('stats').replaceChildren(...rows.flatMap(([key, value]) => {
    const term = document.createElement('dt');
    const detail = document.createElement('dd');
    term.textContent = key;
    detail.textContent = value;
    return [term, detail];
  }));
  byId('accuracy').textContent = scaleNote(layout);
  byId('accuracy').dataset.state = provenance.wall_check?.error_pct <= 3 ? 'ok' : '';
  const weak = room.walls.filter((wall) => provenance.wall_coverage?.[wall.id] < 0.6);
  byId('weak-walls').hidden = !weak.length;
  byId('weak-walls').textContent = weak.length
    ? 'Ít điểm quan sát trên tường màu cam ' + weak.map((wall) => wall.id).join(', ') +
      '. Kiểm tra các cạnh này trên ảnh gốc trước khi dùng bản vẽ.'
    : '';
  byId('calibration').reset();
  options(byId('reference'), room.walls);
  byId('reference').onchange = () => {
    options(byId('control'), room.walls.filter((wall) => wall.id !== byId('reference').value));
    byId('actual').value = '';
    updateComparison(layout);
  };
  byId('reference').onchange();
  byId('calibration').oninput = () => updateComparison(layout);
}

export function updateComparison(layout) {
  const output = byId('comparison');
  const measured = byId('measured');
  const actual = byId('actual');
  output.textContent = '';
  output.dataset.state = '';
  byId('apply').disabled = true;
  if (!measured.value) return;
  try {
    const result = calibrate(layout, byId('reference').value, measured.valueAsNumber,
      byId('control').value, actual.value ? actual.valueAsNumber : null);
    const { wall_reference: ref, wall_check: check } = result.provenance;
    let text = `Nhân tất cả kích thước với ${ref.factor.toFixed(4)}.`;
    if (check) {
      text += ` ${check.wall} sẽ dài ${format(check.length)} m, lệch ` +
        `${format(check.error_m * 100)} cm (${format(check.error_pct)}%).`;
      if (check.error_pct > 3) {
        text += ' Vượt ngưỡng 3%. Hãy kiểm tra lại đường bao và hai cạnh đã chọn.';
        output.dataset.state = 'error';
      }
    }
    output.textContent = text;
    byId('apply').disabled = false;
    return result;
  } catch (err) {
    output.textContent = err.message;
    output.dataset.state = 'error';
  }
}
