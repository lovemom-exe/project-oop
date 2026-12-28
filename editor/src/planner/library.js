import cowork from '../../../office3d-ui-ux/editor/public/sample-cowork-layout.json';
import meeting from '../../../office3d-ui-ux/editor/public/sample-meeting-layout.json';
import office from '../../../office3d-ui-ux/editor/public/sample-layout.json';
import corner from '../../../office3d-ui-ux/editor/public/sample-l-layout.json';
import { CATALOG } from '../../../office3d-ui-ux/editor/src/catalog.js';
import { generateCatalogThumbnails } from '../../../office3d-ui-ux/editor/src/models3d.js';
import { dimensions } from '../measurements.js';
import { fillIcons } from '../icons.js';

const corrected = structuredClone(office);
corrected.objects.find((item) => item.id === 'o3').center[1] = 1.4;
export const presets = [
  ['Văn phòng mở', cowork], ['Phòng họp', meeting],
  ['Phòng làm việc', corrected], ['Văn phòng chữ L', corner],
];

function thumbnail({ room, objects }) {
  const { width, depth } = dimensions(room);
  const polygon = room.floor_polygon.map(([x, y]) => [x, depth-y].join(',')).join(' ');
  const items = objects.map(({ center: [x, y], size: [w, d], yaw_deg }) =>
    `<rect width="${w}" height="${d}" x="${-w/2}" y="${-d/2}" rx=".07"
      transform="translate(${x} ${depth-y}) rotate(${-yaw_deg})"/>`);
  return `<svg viewBox="-.2 -.2 ${width+.4} ${depth+.4}" aria-hidden="true">
    <polygon points="${polygon}" stroke="currentColor" stroke-width=".17" fill="white"/>
    <g fill="currentColor" opacity=".72">${items.join('')}</g></svg>`;
}

export function buildPresets(target, open) {
  presets.forEach(([name, data], index) => {
    const { area } = dimensions(data.room);
    const button = document.createElement('button');
    button.innerHTML = thumbnail(data) + `<span>${name}
      <small>${area.toFixed(2)} m²</small></span><i data-icon="check"></i>`;
    button.onclick = () => open(index);
    target.append(button);
  });
  fillIcons(target);
}

export function buildCatalog(target, add) {
  if (target.childElementCount) return;
  const thumbs = generateCatalogThumbnails(CATALOG);
  for (const entry of CATALOG) {
    const button = document.createElement('button');
    button.title = entry.size.join(' × ') + ' m';
    button.dataset.category = entry.category;
    if (thumbs.has(entry.category)) {
      const image = new Image();
      image.alt = '';
      image.src = thumbs.get(entry.category);
      button.append(image);
    }
    button.append(entry.label);
    button.onclick = () => add(entry.category);
    target.append(button);
  }
}
