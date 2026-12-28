import { apiFetch, connected } from './private-api.js';
import cowork from '../../office3d-ui-ux/editor/public/sample-cowork-layout.json';
import { dimensions } from './measurements.js';
import { planSvg } from './plan-preview.js';

const scans = import.meta.env.OFFICE_SAMPLES ?? [];
const example = { name: 'Văn phòng mẫu', layout: { ...cowork, objects: [] } };

export function samplePicker(open) {
  const dialog = document.getElementById('samples');
  const list = document.getElementById('sample-list');
  const trigger = document.getElementById('run-demo');
  const change = document.getElementById('switch-sample');
  function select(room) {
    if (room === example) {
      const file = new File([JSON.stringify(example.layout)], 'sample-cowork.json');
      open([file], null, room);
    } else {
      open([], null, room);
    }
  }
  let examples = scans.length ? scans : [example];
  let choices = examples, selected;
  if (connected) {
    trigger.onclick = async () => {
      trigger.disabled = true;
      try {
        const response = await apiFetch('/api/samples');
        if (!response.ok) throw new Error();
        const rooms = await response.json();
        if (!rooms.length) throw new Error();
        examples = choices = rooms;
        list.replaceChildren();
        show();
      } catch {
        trigger.textContent = 'Không tải được phòng mẫu · Thử lại';
      } finally {
        trigger.disabled = false;
      }
    };
  } else if (!scans.length) {
    trigger.removeAttribute('aria-haspopup');
    trigger.onclick = () => select(example);
  } else {
    trigger.onclick = show;
  }

  function show() {
    if (!list.children.length) {
      for (const room of choices) {
        const button = document.createElement('button');
        if (selected === room) button.setAttribute('aria-current', 'true');
        const img = document.createElement('img');
        img.alt = '';
        img.src = (connected ? null : room.artifact_urls?.['section.svg']) ??
          'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(planSvg(room.layout));
        const title = document.createElement('strong');
        title.textContent = room.name;
        const detail = document.createElement('span');
        const area = dimensions(room.layout.room).area.toLocaleString('vi-VN', {
          minimumFractionDigits: 2, maximumFractionDigits: 2,
        });
        const points = room.layout.provenance?.scan_points;
        detail.textContent = area + ' m² · ' +
          (points ? points.toLocaleString('vi-VN') + ' điểm' : 'Mặt bằng');
        button.append(img, title, detail);
        button.onclick = () => {
          dialog.close();
          if (!button.hasAttribute('aria-current')) select(room);
        };
        list.append(button);
      }
    }
    dialog.showModal();
  }
  change.onclick = show;
  return (active, rooms) => {
    selected = active;
    const next = rooms ?? examples;
    if (choices !== next) {
      list.replaceChildren();
      choices = next;
    }
    document.getElementById('samples-title').textContent = rooms
      ? 'Phòng vừa xử lý' : 'Chọn phòng mẫu';
    document.getElementById('sample-note').hidden = Boolean(rooms);
    change.setAttribute('aria-label', rooms ? 'Đổi phòng' : 'Đổi phòng mẫu');
    change.title = change.getAttribute('aria-label');
    change.hidden = !active || choices.length < 2;
    [...list.children].forEach((button, i) => {
      if (choices[i] === active) button.setAttribute('aria-current', 'true');
      else button.removeAttribute('aria-current');
    });
  };
}
