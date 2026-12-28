import { roomBounds } from './layout.js';
import { dimensions, lengthOf } from './measurements.js';

// Ký hiệu trên bản xem nhanh. Kích thước và góc đặt lấy từ hộp bao gốc.
function symbol(item, pixel, ppm) {
  const [x, y] = pixel(item.center);
  const [w, h] = item.size.map((n) => n * ppm);
  let detail = '';
  switch (item.category) {
    case 'desk':
      detail = 'M24 12H76V20H24ZM32 54H68V73H32ZM76 54h7v15h-7Z';
      break;
    case 'sofa':
      detail = 'M9 93V26H91V93M50 26V93';
      break;
    case 'chair':
      detail = 'M5 68Q50 91 95 68M10 79Q50 101 90 79';
      break;
    case 'cabinet':
    case 'bookshelf':
      detail = 'M0 33H100M0 66H100';
      break;
  }
  const radius = item.category === 'chair' ? 26 : 5;
  const shape = item.category === 'plant'
    ? `<circle cx="50" cy="50" r="42"/>` + [0, 60, 120, 180, 240, 300].map((a) =>
      `<path transform="rotate(${a} 50 50)" d="M50 50Q22 25 50 0Q78 25 50 50"/>`).join('')
    : `<rect width="100" height="100" rx="${radius}"/>` +
      (detail ? `<path d="${detail}" fill="#dce4ee"/>` : '');
  return `<g transform="translate(${x} ${y}) rotate(${-item.yaw_deg})
    scale(${w / 100} ${h / 100}) translate(-50 -50)">${shape}</g>`;
}

function aperture(opening, ppm, thickness) {
  const width = opening.width * ppm;
  const gap = `<rect x="0" y="-1" width="${width}" height="${thickness + 2}" fill="white"/>`;
  const frame = opening.type === 'door'
    ? `<path d="M0 0V${-width}A${width} ${width} 0 0 1 ${width} 0" stroke="#64748b"/>
       <path d="M0 0V${-width}" stroke-width="4"/>`
    : `<path d="M0 0H${width}v${thickness}H0ZM0 ${thickness / 2}H${width}"
         stroke="#5675ad" fill="#e4edff"/>`;
  return `<g transform="translate(${opening.offset * ppm} 0)">${gap}
    <g fill="none" stroke="#252931" stroke-width="2">${frame}</g></g>`;
}

function edge(wall, openings, pixel, ppm) {
  const [x, y] = pixel(wall.start), [u, v] = pixel(wall.end);
  const angle = Math.atan2(v - y, u - x) * 180 / Math.PI;
  const flip = angle > 90 || angle <= -90 ? 180 : 0;
  const length = lengthOf(wall), w = length * ppm;
  const t = wall.thickness * ppm;
  const line = t + 52;
  const size = Math.min(27, w / 4);
  const transform = `translate(${x} ${y}) rotate(${angle})`;
  const body = `<rect transform="${transform}" x="${-t}" width="${w + 2 * t}" height="${t}"
    fill="#292c32"/>`;
  const detail = `<g transform="${transform}">
    ${openings.map((o) => aperture(o, ppm, t)).join('')}
    <g transform="translate(0 ${line})">
      <path d="M0 -42V12M${w} -42V12M0 0H${w}" stroke="#9298a2" stroke-width="1.6"/>
      <path d="M-6 6l12 -12M${w - 6} 6l12 -12" stroke="#292c32" stroke-width="3"/>
      <g transform="translate(${w / 2} 0) rotate(${flip})">
        <g class="${w > 220 ? 'dimension' : ''}">
        <rect x="${-size * 1.9}" y="-17" width="${size * 3.8}" height="34" fill="#fafaf9"/>
        <text font-size="${size}" y="${size * .34}" fill="#292c32"
          text-anchor="middle">${length.toFixed(2)} m</text>
        </g>
      </g>
    </g>
  </g>`;
  return { body, detail };
}

export function planSvg({ room, objects }) {
  const { minX, maxY } = roomBounds(room);
  const { width, depth } = dimensions(room);
  const ppm = 900 / Math.max(width, depth);
  const pad = Math.max(...room.walls.map((w) => w.thickness)) * ppm + 88;
  const pixel = ([x, y]) => [(x - minX) * ppm + pad, (maxY - y) * ppm + pad];
  const points = room.floor_polygon.map(pixel).join(' ');
  const walls = room.walls.map((wall) => {
    const openings = room.openings.filter((o) => o.wall === wall.id);
    return edge(wall, openings, pixel, ppm);
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" font-family="system-ui,sans-serif"
    viewBox="0 0 ${width * ppm + 2 * pad} ${depth * ppm + 2 * pad}">
    <style>@media (max-width: 560px) { .dimension { transform: scale(1.35) } }</style>
    ${walls.map((wall) => wall.body).join('')}
    <polygon points="${points}" fill="white"/>
    <g stroke="#77859a" stroke-width="2.5" fill="#f1f4f8" stroke-linejoin="round">
      ${objects.map((item) => symbol(item, pixel, ppm)).join('')}
    </g>
    ${walls.map((wall) => wall.detail).join('')}
  </svg>`;
}
