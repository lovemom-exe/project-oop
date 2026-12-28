// Dùng chung hệ mét cho đường bao, thước in và lớp điểm quét.
import { roomBounds } from './layout.js';
import { dimensions, lengthOf } from './measurements.js';

const fixed = (n) => n.toFixed(2);
const safe = (text) => String(text).replace(/[<>&"']/g, '').slice(0, 30);

function wallLabel(wall, pixel) {
  const [x, y] = pixel(wall.start), [u, v] = pixel(wall.end);
  const distance = Math.hypot(u - x, v - y);
  const angle = Math.atan2(v - y, u - x) * 180 / Math.PI;
  const flip = angle > 90 || angle <= -90 ? 180 : 0;
  const middle = distance / 2;
  return `<g transform="translate(${x} ${y}) rotate(${angle})">
    <path d="M0 10V56M${distance} 10V56M0 45H${distance}"
      fill="none" stroke="#6a8cab" stroke-width="1.5"/>
    <path d="M-6 51L6 39M${distance-6} 51l12 -12" stroke="#173969" stroke-width="3"/>
    <g transform="translate(${middle} 45) rotate(${flip})">
      <rect x="-84" y="-18" width="168" height="36" rx="4" fill="white"/>
      <text y="8" font-size="23" font-weight="bold" text-anchor="middle" fill="#173969">
        <tspan fill="#2465cd">${safe(wall.id)}</tspan> · ${fixed(lengthOf(wall))} m
      </text>
    </g></g>`;
}

export function drawPlan(layout, image = null) {
  const { room, provenance } = layout;
  const { area, width, depth } = dimensions(room);
  const { minX, maxY } = roomBounds(room);
  const ppm = 900 / Math.max(width, depth);
  const w = width * ppm, h = depth * ppm;
  const pageW = Math.ceil(Math.max(w + 200, 720)), pageH = Math.ceil(h + 300);
  const pixel = ([x, y]) => [(x - minX) * ppm, (maxY - y) * ppm];
  const points = room.floor_polygon.map((p) => pixel(p).join(',')).join(' ');
  const span = [0.1, 0.25, 0.5, 1, 2, 5, 10].findLast((n) => n * ppm <= 250) ?? 0.1;
  const title = image ? 'MẶT CẮT  ·  ' + fixed(provenance.cut_height_m) + ' m' : 'MẶT BẰNG';
  const furniture = (image ? [] : layout.objects).map((item) => {
    const [x, y] = pixel(item.center);
    const [a, b] = item.size.map((n) => n * ppm);
    const angle = -item.yaw_deg;
    return `<g transform="translate(${x} ${y}) rotate(${angle})">
      <rect x="${-a/2}" y="${-b/2}" width="${a}" height="${b}"
        rx="4" fill="#d6e7fc" stroke="#5079a7" stroke-width="2"/>
      <text transform="rotate(${-angle})" y="6" text-anchor="middle" fill="#26476e"
        font-size="17">${safe(item.id)}</text>
    </g>`;
  }).join('');
  const openings = room.openings.map((opening) => {
    const wall = room.walls.find((wall) => wall.id === opening.wall);
    const [x, y] = pixel(wall.start), [u, v] = pixel(wall.end);
    const angle = Math.atan2(v - y, u - x) * 180 / Math.PI;
    const color = opening.type === 'door' ? '#cf8034' : '#4faddf';
    return `<path transform="translate(${x} ${y}) rotate(${angle})"
      d="M${opening.offset * ppm} 0h${opening.width * ppm}" stroke="${color}" stroke-width="12"/>`;
  }).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${pageW}" height="${pageH}"
    viewBox="0 0 ${pageW} ${pageH}" data-pixels-per-meter="${ppm}" font-family="Arial,sans-serif">
    <rect width="100%" height="100%" fill="#fff"/>
    <g fill="#173452" font-size="23" font-weight="bold">
      <text x="36" y="48">${title}</text>
      <text x="${pageW - 36}" y="48" text-anchor="end">${fixed(area)} m²</text>
    </g>
    <path d="M36 70H${pageW-36}M36 ${pageH-70}H${pageW-36}" stroke="#c8d5e4" stroke-width="2"/>
    <g transform="translate(${(pageW - w)/2} 150)">
      <polygon points="${points}" fill="#f3f7fb"/>
      ${image ? `<image href="${image}" width="${w}" height="${h}" preserveAspectRatio="none"/>` : ''}
      ${furniture}
      <polygon points="${points}" fill="none" stroke="#213953" stroke-width="11"/>
      ${openings}
      ${room.walls.map((wall) => wallLabel(wall, pixel)).join('')}
    </g>
    <g transform="translate(36 ${pageH - 32})" font-size="20" fill="#173452">
      <path d="M0 -9V9M0 0H${span*ppm}M${span*ppm} -9V9" stroke="#173452" stroke-width="4"/>
      <text x="${span*ppm + 15}" y="6">${span} m</text>
      <text x="${pageW-72}" y="6" text-anchor="end">Cao ${fixed(room.height)} m · Office3D</text>
    </g>
  </svg>`;
}
