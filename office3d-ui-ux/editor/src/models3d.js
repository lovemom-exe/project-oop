// Mô hình nội thất 3D, vật liệu sàn kiến trúc và ảnh thu nhỏ kiểu Home Planner.
// Trong hệ cục bộ của node Three.js: trục X = dài (sx), trục Y = cao (sz), trục Z = rộng (sy).

import * as THREE from 'three';
import { getCategoryColor } from './catalog.js';

function mat(hex, roughness = 0.68, metalness = 0.08) {
  return new THREE.MeshStandardMaterial({ color: hex, roughness, metalness });
}

function addPart(group, geom, material, x, y, z, rx = 0, ry = 0, rz = 0) {
  const mesh = new THREE.Mesh(geom, material);
  mesh.position.set(x, y, z);
  if (rx || ry || rz) mesh.rotation.set(rx, ry, rz);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
}

// --- Vật liệu sàn kiến trúc (Sàn gỗ sồi, Gạch vân đá, Thảm nỉ, Bản vẽ kỹ thuật) ---

const floorTextureCache = new Map();

export function createFloorMaterial(theme = 'oak') {
  if (floorTextureCache.has(theme)) {
    return floorTextureCache.get(theme);
  }
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');

  if (theme === 'oak') {
    ctx.fillStyle = '#d9b991';
    ctx.fillRect(0, 0, 512, 512);
    const rows = 8;
    const plankH = 512 / rows;
    const tones = ['#dec09a', '#d3b086', '#dfc39e', '#cca77c', '#d7b68d'];
    for (let r = 0; r < rows; r += 1) {
      const y = r * plankH;
      const offset = (r % 2) * 128;
      for (let x = -128; x < 512; x += 256) {
        const px = x + offset;
        ctx.fillStyle = tones[(r * 3 + Math.abs(x)) % tones.length];
        ctx.fillRect(px, y, 255, plankH - 1);
        ctx.fillStyle = 'rgba(120, 78, 38, 0.08)';
        for (let g = 4; g < plankH - 4; g += 7) {
          ctx.fillRect(px + 4, y + g, 246, 1.5);
        }
        ctx.strokeStyle = 'rgba(92, 60, 30, 0.22)';
        ctx.lineWidth = 1.5;
        ctx.strokeRect(px + 0.5, y + 0.5, 255, plankH - 1);
      }
    }
  } else if (theme === 'tile') {
    ctx.fillStyle = '#edeae4';
    ctx.fillRect(0, 0, 512, 512);
    const step = 128;
    for (let y = 0; y < 512; y += step) {
      for (let x = 0; x < 512; x += step) {
        ctx.fillStyle = (x / step + y / step) % 2 === 0 ? '#f3f1ec' : '#eae6de';
        ctx.fillRect(x + 2, y + 2, step - 4, step - 4);
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.22)';
        ctx.beginPath();
        ctx.moveTo(x + 18, y + 26);
        ctx.bezierCurveTo(x + 56, y + 48, x + 72, y + 84, x + 110, y + 102);
        ctx.stroke();
      }
    }
  } else if (theme === 'carpet') {
    ctx.fillStyle = '#cfd4dc';
    ctx.fillRect(0, 0, 512, 512);
    for (let y = 0; y < 512; y += 4) {
      for (let x = 0; x < 512; x += 4) {
        const v = 198 + ((x * 17 + y * 31) % 22);
        ctx.fillStyle = `rgb(${v}, ${v + 2}, ${v + 6})`;
        ctx.fillRect(x, y, 3, 3);
      }
    }
  } else {
    ctx.fillStyle = '#eef4fb';
    ctx.fillRect(0, 0, 512, 512);
    ctx.strokeStyle = '#cfe0f5';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 512; i += 32) {
      ctx.beginPath();
      ctx.moveTo(i, 0);
      ctx.lineTo(i, 512);
      ctx.moveTo(0, i);
      ctx.lineTo(512, i);
      ctx.stroke();
    }
    ctx.strokeStyle = '#93b8e8';
    ctx.lineWidth = 2;
    ctx.strokeRect(1, 1, 510, 510);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(0.65, 0.65);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;

  const material = new THREE.MeshStandardMaterial({
    map: tex,
    roughness: theme === 'tile' ? 0.38 : theme === 'carpet' ? 0.94 : 0.65,
    metalness: theme === 'tile' ? 0.06 : 0.02,
    side: THREE.DoubleSide,
  });
  floorTextureCache.set(theme, material);
  return material;
}

// Tạo nhãn kích thước tường nổi 3D (ví dụ "5.20 m") kiểu Home Planner.
export function createDimensionSprite(text) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 72;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'rgba(22, 32, 46, 0.86)';
  ctx.beginPath();
  ctx.roundRect(14, 10, 228, 52, 26);
  ctx.fill();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.35)';
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.fillStyle = '#ffffff';
  ctx.font = '700 26px Inter, Segoe UI, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 128, 37);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }),
  );
  sprite.scale.set(0.76, 0.21, 1);
  return sprite;
}

// --- Mô hình nội thất 3D phong cách Home Planner ---

function buildDesk(group, sx, sy, sz) {
  const topThick = Math.min(0.036, sz * 0.06);
  const legW = Math.min(0.04, sx * 0.05, sy * 0.07);
  const oak = mat(0xdab88b, 0.52, 0.04);
  const frame = mat(0x273244, 0.42, 0.45);
  const white = mat(0xf8fafc, 0.5, 0.08);
  const screenDark = mat(0x0f172a, 0.25, 0.35);
  const screenGlow = mat(0x38bdf8, 0.35, 0.1);

  const tableSurfaceY = -sz / 2 + Math.min(0.74, sz * 0.94);
  const legH = tableSurfaceY + sz / 2 - topThick / 2;
  addPart(group, new THREE.BoxGeometry(sx, topThick, sy), oak, 0, tableSurfaceY, 0);

  const ox = sx / 2 - legW * 1.3;
  const oz = sy / 2 - legW * 1.3;
  for (const lx of [-ox, ox]) {
    for (const lz of [-oz, oz]) {
      addPart(
        group,
        new THREE.BoxGeometry(legW, legH, legW),
        frame,
        lx,
        -sz / 2 + legH / 2,
        lz,
      );
    }
  }
  // Hộc ngăn kéo bên phải dưới gầm bàn.
  const drawerW = Math.min(0.36, sx * 0.28);
  const drawerH = legH * 0.72;
  addPart(
    group,
    new THREE.BoxGeometry(drawerW, drawerH, sy * 0.78),
    white,
    ox - drawerW / 2 - 0.02,
    tableSurfaceY - topThick / 2 - drawerH / 2,
    0,
  );
  // Phụ kiện mặt bàn kiểu Home Planner: tấm lót, bàn phím, màn hình mỏng.
  const surfaceTop = tableSurfaceY + topThick / 2;
  addPart(
    group,
    new THREE.BoxGeometry(sx * 0.46, 0.004, sy * 0.38),
    frame,
    -sx * 0.06,
    surfaceTop + 0.003,
    -sy * 0.12,
  );
  addPart(
    group,
    new THREE.BoxGeometry(sx * 0.26, 0.01, sy * 0.14),
    white,
    -sx * 0.06,
    surfaceTop + 0.008,
    -sy * 0.14,
  );
  // Chân đế + Màn hình máy tính siêu mỏng đặt lùi phía sau.
  const monW = Math.min(0.54, sx * 0.42);
  const monH = Math.min(0.31, sz * 0.4);
  addPart(
    group,
    new THREE.BoxGeometry(0.14, 0.01, 0.12),
    frame,
    -sx * 0.06,
    surfaceTop + 0.006,
    sy * 0.24,
  );
  addPart(
    group,
    new THREE.BoxGeometry(0.03, 0.11, 0.025),
    frame,
    -sx * 0.06,
    surfaceTop + 0.06,
    sy * 0.26,
  );
  addPart(
    group,
    new THREE.BoxGeometry(monW, monH, 0.02),
    screenDark,
    -sx * 0.06,
    surfaceTop + 0.09 + monH / 2,
    sy * 0.24,
  );
  addPart(
    group,
    new THREE.BoxGeometry(monW * 0.93, monH * 0.88, 0.006),
    screenGlow,
    -sx * 0.06,
    surfaceTop + 0.09 + monH / 2,
    sy * 0.228,
  );
}

function buildChair(group, sx, sy, sz) {
  const seatY = -sz * 0.06;
  const seatThick = Math.min(0.065, sz * 0.08);
  const cushion = mat(0xe07a38, 0.78, 0.02);
  const dark = mat(0x1e293b, 0.42, 0.45);
  const chrome = mat(0xcbd5e1, 0.25, 0.75);

  addPart(group, new THREE.BoxGeometry(sx * 0.82, seatThick, sy * 0.8), cushion, 0, seatY, -0.02);
  const backH = sz / 2 - seatY - seatThick / 2;
  addPart(
    group,
    new THREE.BoxGeometry(sx * 0.76, Math.max(0.18, backH * 0.92), 0.05),
    cushion,
    0,
    seatY + seatThick / 2 + backH * 0.48,
    sy * 0.35,
    0.08,
  );
  // Tay vịn hai bên.
  for (const side of [-1, 1]) {
    const ax = side * sx * 0.42;
    addPart(group, new THREE.BoxGeometry(0.03, 0.17, 0.03), dark, ax, seatY + 0.09, 0.02);
    addPart(group, new THREE.BoxGeometry(0.055, 0.022, sy * 0.46), dark, ax, seatY + 0.18, 0.02);
  }
  // Trụ thuỷ lực và chân sao 5 cánh có bánh xe.
  const stemH = Math.max(0.12, seatY + sz / 2 - 0.06);
  addPart(
    group,
    new THREE.CylinderGeometry(0.026, 0.028, stemH, 12),
    chrome,
    0,
    -sz / 2 + 0.06 + stemH / 2,
    0,
  );
  const starR = Math.min(sx, sy) * 0.44;
  for (let k = 0; k < 5; k += 1) {
    const ang = (k * 2 * Math.PI) / 5;
    addPart(
      group,
      new THREE.BoxGeometry(starR, 0.022, 0.032),
      dark,
      (Math.cos(ang) * starR) / 2,
      -sz / 2 + 0.045,
      (Math.sin(ang) * starR) / 2,
      0,
      -ang,
      0,
    );
    addPart(
      group,
      new THREE.SphereGeometry(0.024, 8, 8),
      dark,
      Math.cos(ang) * starR * 0.92,
      -sz / 2 + 0.024,
      Math.sin(ang) * starR * 0.92,
    );
  }
}

function buildCabinet(group, sx, sy, sz) {
  const oak = mat(0xc89f72, 0.58, 0.04);
  const front = mat(0xf1f5f9, 0.52, 0.08);
  const brass = mat(0xb48a4e, 0.32, 0.68);

  const plinthH = 0.07;
  addPart(
    group,
    new THREE.BoxGeometry(sx * 0.92, plinthH, sy * 0.92),
    mat(0x334155, 0.6, 0.2),
    0,
    -sz / 2 + plinthH / 2,
    0,
  );
  const bodyH = sz - plinthH;
  addPart(group, new THREE.BoxGeometry(sx, bodyH, sy), oak, 0, plinthH / 2, 0);
  // Hai cánh tủ trắng kem mặt trước (-Z).
  const doorW = (sy - 0.04) / 2;
  for (const sign of [-1, 1]) {
    addPart(
      group,
      new THREE.BoxGeometry(0.016, bodyH - 0.05, doorW - 0.012),
      front,
      -sx / 2 - 0.005,
      plinthH / 2,
      sign * (doorW / 2 + 0.004),
    );
    addPart(
      group,
      new THREE.BoxGeometry(0.022, 0.18, 0.018),
      brass,
      -sx / 2 - 0.018,
      plinthH / 2 + 0.04,
      sign * 0.06,
    );
  }
}

function buildBookshelf(group, sx, sy, sz) {
  const wood = mat(0xb6895b, 0.62, 0.04);
  const backMat = mat(0xe7dfd3, 0.8, 0.02);
  const bookColors = [0x2563eb, 0xd97706, 0x0f766e, 0xdc2626, 0x7c3aed, 0x475569];
  const t = Math.min(0.028, sx * 0.1, sy * 0.05);

  addPart(group, new THREE.BoxGeometry(0.014, sz, sy), backMat, sx / 2 - 0.008, 0, 0);
  addPart(group, new THREE.BoxGeometry(sx, sz, t), wood, 0, 0, -sy / 2 + t / 2);
  addPart(group, new THREE.BoxGeometry(sx, sz, t), wood, 0, 0, sy / 2 - t / 2);

  const levels = 4;
  const spanH = (sz - t) / levels;
  for (let i = 0; i <= levels; i += 1) {
    const y = -sz / 2 + t / 2 + i * spanH;
    addPart(group, new THREE.BoxGeometry(sx, t, sy), wood, 0, y, 0);
    if (i < levels) {
      const bookH = spanH * 0.68;
      let zCursor = -sy / 2 + t + 0.05;
      let bIdx = i * 2;
      while (zCursor < sy * 0.22) {
        const bw = 0.032 + (bIdx % 3) * 0.012;
        const bh = bookH * (0.82 + (bIdx % 3) * 0.08);
        addPart(
          group,
          new THREE.BoxGeometry(sx * 0.68, bh, bw),
          mat(bookColors[bIdx % bookColors.length], 0.72, 0.04),
          -sx * 0.05,
          y + t / 2 + bh / 2,
          zCursor,
        );
        zCursor += bw + 0.008;
        bIdx += 1;
      }
    }
  }
}

function buildSofa(group, sx, sy, sz) {
  const teal = mat(0x2c7a7b, 0.86, 0.02);
  const tealLight = mat(0x389393, 0.84, 0.02);
  const pillowWarm = mat(0xeab308, 0.82, 0.02);
  const pillowCream = mat(0xfef3c7, 0.85, 0.02);
  const oakLeg = mat(0xa47551, 0.6, 0.05);

  const legH = Math.min(0.11, sz * 0.14);
  for (const lx of [-sx * 0.44, sx * 0.44]) {
    for (const lz of [-sy * 0.4, sy * 0.4]) {
      addPart(group, new THREE.CylinderGeometry(0.025, 0.016, legH, 10), oakLeg, lx, -sz / 2 + legH / 2, lz);
    }
  }
  const armW = Math.min(0.16, sx * 0.1);
  const baseH = sz * 0.28;
  const baseY = -sz / 2 + legH + baseH / 2;
  addPart(group, new THREE.BoxGeometry(sx, baseH, sy * 0.94), teal, 0, baseY, 0);

  // Ba đệm ngồi tách múi.
  const innerW = sx - armW * 2;
  const seatCount = sx > 1.5 ? 3 : 2;
  const cw = (innerW - 0.02 * (seatCount - 1)) / seatCount;
  for (let i = 0; i < seatCount; i += 1) {
    const cx = -innerW / 2 + cw / 2 + i * (cw + 0.02);
    addPart(
      group,
      new THREE.BoxGeometry(cw, sz * 0.14, sy * 0.72),
      tealLight,
      cx,
      baseY + baseH / 2 + sz * 0.06,
      -sy * 0.06,
    );
    addPart(
      group,
      new THREE.BoxGeometry(cw * 0.96, sz * 0.42, sy * 0.22),
      tealLight,
      cx,
      baseY + baseH / 2 + sz * 0.28,
      sy * 0.31,
      -0.1,
    );
  }
  // Tay vịn + gối tựa trang trí.
  for (const sign of [-1, 1]) {
    addPart(
      group,
      new THREE.BoxGeometry(armW, sz * 0.5, sy * 0.94),
      teal,
      sign * (sx / 2 - armW / 2),
      -sz / 2 + legH + sz * 0.25,
      0,
    );
  }
  addPart(
    group,
    new THREE.BoxGeometry(0.28, 0.26, 0.1),
    pillowWarm,
    -innerW * 0.34,
    baseY + baseH / 2 + 0.2,
    sy * 0.14,
    -0.18,
    0.22,
    0.08,
  );
  addPart(
    group,
    new THREE.BoxGeometry(0.26, 0.25, 0.1),
    pillowCream,
    innerW * 0.34,
    baseY + baseH / 2 + 0.19,
    sy * 0.14,
    -0.18,
    -0.22,
    -0.08,
  );
}

function buildTable(group, sx, sy, sz) {
  const topThick = Math.min(0.045, sz * 0.07);
  const walnut = mat(0xc79a6b, 0.48, 0.05);
  const inlay = mat(0x1e293b, 0.38, 0.45);
  addPart(group, new THREE.BoxGeometry(sx, topThick, sy), walnut, 0, sz / 2 - topThick / 2, 0);
  // Hộp ổ cắm điện âm giữa mặt bàn họp.
  addPart(
    group,
    new THREE.BoxGeometry(sx * 0.28, 0.008, sy * 0.14),
    inlay,
    0,
    sz / 2 + 0.002,
    0,
  );
  const legH = sz - topThick;
  for (const px of [-sx * 0.32, sx * 0.32]) {
    addPart(group, new THREE.BoxGeometry(0.07, legH, sy * 0.58), inlay, px, -topThick / 2, 0);
  }
}

function buildPlant(group, sx, sy, sz) {
  const r = Math.min(sx, sy) / 2;
  const potH = sz * 0.34;
  const potMat = mat(0xd48c6a, 0.72, 0.04);
  const soilMat = mat(0x3f2e21, 0.95, 0.0);
  const stemMat = mat(0x6b4f35, 0.85, 0.02);
  const leafDark = mat(0x1f6f4a, 0.74, 0.02);
  const leafBright = mat(0x349865, 0.72, 0.02);

  addPart(
    group,
    new THREE.CylinderGeometry(r * 0.74, r * 0.56, potH, 20),
    potMat,
    0,
    -sz / 2 + potH / 2,
    0,
  );
  addPart(
    group,
    new THREE.CylinderGeometry(r * 0.68, r * 0.68, 0.02, 18),
    soilMat,
    0,
    -sz / 2 + potH - 0.005,
    0,
  );
  const trunkH = (sz - potH) * 0.52;
  addPart(
    group,
    new THREE.CylinderGeometry(0.025, 0.038, trunkH, 10),
    stemMat,
    0,
    -sz / 2 + potH + trunkH / 2,
    0,
  );
  const crownBase = -sz / 2 + potH + trunkH * 0.72;
  addPart(group, new THREE.SphereGeometry(r * 0.72, 16, 14), leafDark, 0, crownBase + r * 0.25, 0);
  addPart(group, new THREE.SphereGeometry(r * 0.52, 14, 12), leafBright, -r * 0.34, crownBase, r * 0.18);
  addPart(group, new THREE.SphereGeometry(r * 0.5, 14, 12), leafBright, r * 0.34, crownBase + 0.06, -r * 0.2);
  addPart(group, new THREE.SphereGeometry(r * 0.45, 14, 12), leafDark, 0.06, crownBase + r * 0.55, 0.12);
}

function buildWhiteboard(group, sx, sy, sz) {
  const frame = mat(0x475569, 0.42, 0.45);
  const board = mat(0xffffff, 0.18, 0.08);
  addPart(group, new THREE.BoxGeometry(0.036, sz * 0.56, sy * 0.94), board, 0, sz * 0.15, 0);
  // Khay bút và giấy ghi chú màu trên bảng.
  addPart(group, new THREE.BoxGeometry(0.08, 0.02, sy * 0.5), frame, -0.03, -sz * 0.13, 0);
  addPart(group, new THREE.BoxGeometry(0.008, 0.12, 0.12), mat(0xfef08a, 0.7, 0), -0.022, sz * 0.24, -sy * 0.22);
  addPart(group, new THREE.BoxGeometry(0.008, 0.12, 0.12), mat(0x93c5fd, 0.7, 0), -0.022, sz * 0.24, -sy * 0.05);
  addPart(group, new THREE.BoxGeometry(0.008, 0.12, 0.12), mat(0xfca5a5, 0.7, 0), -0.022, sz * 0.08, -sy * 0.22);

  addPart(group, new THREE.BoxGeometry(sx * 0.85, 0.032, 0.055), frame, 0, -sz / 2 + 0.02, -sy * 0.42);
  addPart(group, new THREE.BoxGeometry(sx * 0.85, 0.032, 0.055), frame, 0, -sz / 2 + 0.02, sy * 0.42);
  addPart(group, new THREE.BoxGeometry(0.032, sz * 0.92, 0.032), frame, 0, -0.02, -sy * 0.42);
  addPart(group, new THREE.BoxGeometry(0.032, sz * 0.92, 0.032), frame, 0, -0.02, sy * 0.42);
}

export function createFurnitureNode(item, { detailed = true } = {}) {
  const [sx, sy, sz] = item.size;
  const color = getCategoryColor(item.category);
  const root = new THREE.Group();
  root.name = `${item.id}_${item.category}`;
  root.userData.id = item.id;

  const boxGeom = new THREE.BoxGeometry(sx, sz, sy);
  const boxMesh = new THREE.Mesh(
    boxGeom,
    new THREE.MeshStandardMaterial({
      color,
      roughness: 0.74,
      metalness: 0.05,
      transparent: detailed,
      opacity: detailed ? 0.0 : 0.9,
      depthWrite: !detailed,
    }),
  );
  boxMesh.castShadow = !detailed;
  boxMesh.receiveShadow = !detailed;
  boxMesh.name = 'hitbox';
  root.add(boxMesh);

  const detailGroup = new THREE.Group();
  detailGroup.name = 'detail';
  detailGroup.visible = detailed;
  if (item.category === 'desk') buildDesk(detailGroup, sx, sy, sz);
  else if (item.category === 'chair') buildChair(detailGroup, sx, sy, sz);
  else if (item.category === 'cabinet') buildCabinet(detailGroup, sx, sy, sz);
  else if (item.category === 'bookshelf') buildBookshelf(detailGroup, sx, sy, sz);
  else if (item.category === 'sofa') buildSofa(detailGroup, sx, sy, sz);
  else if (item.category === 'table') buildTable(detailGroup, sx, sy, sz);
  else if (item.category === 'plant') buildPlant(detailGroup, sx, sy, sz);
  else if (item.category === 'whiteboard') buildWhiteboard(detailGroup, sx, sy, sz);
  else {
    addPart(detailGroup, new THREE.BoxGeometry(sx, sz, sy), mat(color, 0.74, 0.06), 0, 0, 0);
  }
  root.add(detailGroup);

  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(boxGeom),
    new THREE.LineBasicMaterial({
      color: 0x1e293b,
      transparent: true,
      opacity: detailed ? 0.0 : 0.75,
    }),
  );
  edges.name = 'outline';
  root.add(edges);

  root.userData.boxMesh = boxMesh;
  root.userData.detailGroup = detailGroup;
  root.userData.outline = edges;
  return root;
}

export function updateFurnitureAppearance(node, { detailed, isSelected, isColliding }) {
  const { boxMesh, detailGroup, outline } = node.userData;
  if (!boxMesh || !detailGroup || !outline) return;
  detailGroup.visible = detailed;
  boxMesh.material.transparent = detailed;
  boxMesh.material.opacity = detailed ? 0.0 : 0.9;
  boxMesh.material.depthWrite = !detailed;

  if (isColliding) {
    outline.material.color.setHex(0xdc2626);
    outline.material.opacity = 1.0;
  } else if (isSelected) {
    outline.material.color.setHex(0x0f766e);
    outline.material.opacity = 0.96;
  } else {
    outline.material.color.setHex(0x334155);
    outline.material.opacity = detailed ? 0.0 : 0.7;
  }
}

// Kết xuất ảnh thu nhỏ 3D Studio thực tế cho từng món đồ trong danh mục Home Planner.
export function generateCatalogThumbnails(catalogEntries) {
  const thumbs = new Map();
  let thumbRenderer = null;
  try {
    thumbRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    thumbRenderer.setSize(220, 150);
    thumbRenderer.setPixelRatio(1);
  } catch {
    return thumbs;
  }

  const miniScene = new THREE.Scene();
  miniScene.add(new THREE.HemisphereLight(0xffffff, 0xd6d3cd, 2.2));
  const key = new THREE.DirectionalLight(0xfffbeb, 1.8);
  key.position.set(3, 5, 4);
  miniScene.add(key);

  const pedestal = new THREE.Mesh(
    new THREE.CylinderGeometry(1.3, 1.35, 0.04, 32),
    new THREE.MeshStandardMaterial({ color: 0xf3efe6, roughness: 0.9 }),
  );
  miniScene.add(pedestal);

  const cam = new THREE.PerspectiveCamera(34, 220 / 150, 0.05, 30);

  for (const entry of catalogEntries) {
    const item = {
      id: 'thumb',
      category: entry.category,
      center: [0, 0, entry.size[2] / 2],
      size: entry.size,
      yaw_deg: entry.category === 'cabinet' ? 90 : entry.category === 'whiteboard' ? 75 : -25,
    };
    const node = createFurnitureNode(item, { detailed: true });
    node.position.set(0, entry.size[2] / 2, 0);
    node.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
    const maxDim = Math.max(...entry.size);
    pedestal.scale.setScalar(maxDim * 0.62);
    pedestal.position.y = -0.02;
    miniScene.add(node);

    const dist = maxDim * 1.95;
    cam.position.set(dist * 0.82, entry.size[2] * 0.82 + dist * 0.42, dist * 0.88);
    cam.lookAt(0, entry.size[2] * 0.44, 0);
    thumbRenderer.render(miniScene, cam);
    thumbs.set(entry.category, thumbRenderer.domElement.toDataURL('image/png'));

    miniScene.remove(node);
    node.traverse((o) => {
      o.geometry?.dispose?.();
      o.material?.dispose?.();
    });
  }

  pedestal.geometry.dispose();
  pedestal.material.dispose();
  thumbRenderer.dispose();
  return thumbs;
}
