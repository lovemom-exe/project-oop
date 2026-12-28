// Bộ xử lý tệp cục bộ cho bản web tĩnh. Tạo các tệp tải về trong bộ nhớ trình duyệt.
import * as THREE from 'three';
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js';
import { parseLayout, roomToThree, serializeLayout } from './layout.js';
import { dimensions, lengthOf } from './measurements.js';
import { Interior } from './planner/interior.js';
import { drawPlan } from './web-plan.js';
import { scanRoom } from './web-scan.js';

function validate(layout) {
  const { room, objects } = layout;
  const number = (v) => Number.isFinite(v) && Math.abs(v) < 100000;
  const coords = (p, n) => Array.isArray(p) && p.length === n && p.every(number);
  if (room.floor_polygon.length > 256 || !room.floor_polygon.every((p) => coords(p, 2)) ||
    !number(room.height) || room.height <= 0 || !Array.isArray(room.walls) ||
    room.walls.length < 3 || room.walls.length > 256 || !room.walls.every((wall) =>
      typeof wall.id === 'string' && coords(wall.start, 2) && coords(wall.end, 2) &&
      lengthOf(wall) > 0 && number(wall.thickness)) || !(dimensions(room).area > 0) ||
    !Array.isArray(room.openings) || room.openings.length > 512 ||
    !room.openings.every((o) => room.walls.some((wall) => wall.id === o.wall) &&
      [o.width, o.height, o.sill, o.offset].every(number)) ||
    !Array.isArray(objects) || objects.length > 500 || !objects.every((o) =>
      typeof o.id === 'string' && typeof o.category === 'string' && coords(o.center, 3) &&
      coords(o.size, 3) && o.size.every((n) => n > 0) && number(o.yaw_deg))) {
    throw new Error('Hình học trong layout.json không hợp lệ hoặc vượt giới hạn bản web.');
  }
  layout.provenance ??= {};
}

// Giữ màu của điểm cao nhất dưới mặt cắt tại mỗi pixel, kể cả sau hiệu chỉnh tỉ lệ.
function project(layout, { position, color }) {
  const { width, depth } = dimensions(layout.room);
  const { cut_height_m: cut, scale_factor: scale = 1 } = layout.provenance;
  const ppm = 900 / Math.max(width, depth);
  const canvas = document.createElement('canvas');
  const w = canvas.width = Math.ceil(width * ppm), h = canvas.height = Math.ceil(depth * ppm);
  const ctx = canvas.getContext('2d');
  const image = ctx.createImageData(w, h);
  const top = new Float32Array(w * h).fill(-Infinity);
  const rgb = new THREE.Color();
  const radius = Math.min(6, Math.max(1, Math.round(ppm * 0.011)));
  for (let i = 0; i < position.count; i++) {
    const z = position.getZ(i) * scale;
    if (z > cut || z < -0.08 * scale) continue;
    const x = Math.floor(position.getX(i) * scale * ppm);
    const y = Math.floor((depth - position.getY(i) * scale) * ppm);
    if (color) rgb.fromBufferAttribute(color, i).convertLinearToSRGB();
    else rgb.setRGB(0.35, 0.52, 0.7).multiplyScalar(1.2 - z / (2 * cut));
    for (let v = Math.max(0, y - radius); v <= Math.min(h - 1, y + radius); v++) {
      for (let u = Math.max(0, x - radius); u <= Math.min(w - 1, x + radius); u++) {
        const j = v * w + u;
        if (top[j] >= z) continue;
        top[j] = z;
        image.data[j * 4] = rgb.r * 255;
        image.data[j * 4 + 1] = rgb.g * 255;
        image.data[j * 4 + 2] = rgb.b * 255;
        image.data[j * 4 + 3] = 255;
      }
    }
  }
  ctx.putImageData(image, 0, 0);
  return canvas.toDataURL();
}

function scanScene({ position, color }, scale = 1) {
  const geometry = new THREE.BufferGeometry();
  const vertices = new THREE.BufferAttribute(new Float32Array(position.count * 3), 3);
  for (let i = 0; i < position.count; i++) {
    const xyz = [position.getX(i) * scale, position.getY(i) * scale, position.getZ(i) * scale];
    vertices.setXYZ(i, ...roomToThree(xyz));
  }
  geometry.setAttribute('position', vertices);
  if (color) geometry.setAttribute('color', color);
  const scene = new THREE.Scene();
  scene.add(new THREE.Points(geometry, new THREE.PointsMaterial({ vertexColors: !!color })));
  return scene;
}

async function glb(scene) {
  const buffer = await new GLTFExporter().parseAsync(scene, { binary: true });
  return new Blob([buffer], { type: 'model/gltf-binary' });
}

async function rasterize(url) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  canvas.getContext('2d').drawImage(image, 0, 0);
  return new Promise((resolve) => canvas.toBlob(resolve));
}

export async function webJob(layout, cloud) {
  validate(layout);
  const urls = {};
  const svg = (text) => URL.createObjectURL(new Blob([text], { type: 'image/svg+xml' }));
  try {
    urls['layout.json'] = URL.createObjectURL(new Blob([serializeLayout(layout)],
      { type: 'application/json' }));
    urls['floorplan.svg'] = svg(drawPlan(layout));
    urls['floorplan.png'] = URL.createObjectURL(await rasterize(urls['floorplan.svg']));
    if (cloud) {
      urls['section.svg'] = svg(drawPlan(layout, project(layout, cloud)));
      const scan = scanScene(cloud, layout.provenance.scale_factor);
      urls['scan.glb'] = URL.createObjectURL(await glb(scan));
    }
    return {
      layout, cloud, artifact_urls: urls,
      get artifacts() { return Object.keys(urls); },
      async prepareExport() {
        if (urls['scene.glb']) return;
        const scene = new THREE.Scene();
        new Interior(scene).load(layout);
        urls['scene.glb'] = URL.createObjectURL(await glb(scene));
      },
      release: () => Object.values(urls).forEach((url) => URL.revokeObjectURL(url)),
    };
  } catch (error) {
    Object.values(urls).forEach((url) => URL.revokeObjectURL(url));
    throw error;
  }
}

export async function openLocal(file, up) {
  if (file.size > 64 * 1024 ** 2) throw new Error('Bản web hỗ trợ tệp tối đa 64 MB.');
  if (/\.ply$/i.test(file.name)) {
    const { layout, cloud } = scanRoom(await file.arrayBuffer(), up);
    return webJob(layout, cloud);
  }
  if (/\.json$/i.test(file.name) && file.size <= 2 * 1024 ** 2) {
    return webJob(parseLayout(await file.text()));
  }
  throw new Error('Chọn một bản quét PLY hoặc layout.json dưới 2 MB.');
}
