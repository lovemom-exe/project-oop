// Danh mục nội thất văn phòng chuẩn (đơn vị mét: [dài x, rộng y, cao z]).

import { boxesOverlapSAT, footprintInside, nearestValidCenter, polygonCentroid } from './geometry2d.js';

export const CATALOG = [
  {
    category: 'desk',
    label: 'Bàn làm việc',
    subtitle: 'Gỗ sồi + Màn hình',
    group: 'work',
    size: [1.4, 0.7, 0.75],
    color: 0x4e79a7,
    badge: 'BLV',
  },
  {
    category: 'chair',
    label: 'Ghế công thái học',
    subtitle: 'Xoay 360° có tay vịn',
    group: 'seating',
    size: [0.58, 0.58, 0.9],
    color: 0xf28e2b,
    badge: 'GX',
  },
  {
    category: 'table',
    label: 'Bàn họp điều hành',
    subtitle: 'Mặt gỗ 6–8 người',
    group: 'work',
    size: [2.2, 1.05, 0.75],
    color: 0xedc948,
    badge: 'BH',
  },
  {
    category: 'sofa',
    label: 'Sofa Bắc Âu',
    subtitle: '3 chỗ kèm gối tựa',
    group: 'seating',
    size: [1.9, 0.85, 0.8],
    color: 0x2c7a7b,
    badge: 'SF',
  },
  {
    category: 'cabinet',
    label: 'Tủ hồ sơ cao',
    subtitle: '2 cánh gỗ & trắng kem',
    group: 'storage',
    size: [0.5, 0.95, 1.8],
    color: 0x59a14f,
    badge: 'THS',
  },
  {
    category: 'bookshelf',
    label: 'Kệ sách 4 tầng',
    subtitle: 'Khung gỗ sồi mở',
    group: 'storage',
    size: [0.35, 1.1, 1.65],
    color: 0xb07aa1,
    badge: 'KS',
  },
  {
    category: 'plant',
    label: 'Cây xanh nội thất',
    subtitle: 'Chậu gốm Terracotta',
    group: 'decor',
    size: [0.45, 0.45, 1.15],
    color: 0x2f855a,
    badge: 'CC',
  },
  {
    category: 'whiteboard',
    label: 'Bảng từ di động',
    subtitle: 'Khung nhôm có khay bút',
    group: 'decor',
    size: [0.45, 1.4, 1.75],
    color: 0x6b8cae,
    badge: 'BT',
  },
];

const PALETTE = [0x4e79a7, 0xf28e2b, 0xe15759, 0x76b7b2, 0x59a14f, 0xedc948, 0xb07aa1, 0xff9da7];

export function getCatalogEntry(category) {
  return CATALOG.find((c) => c.category === category) ?? null;
}

export function getCategoryLabel(category) {
  return getCatalogEntry(category)?.label ?? category;
}

export function getCategoryColor(category) {
  const entry = getCatalogEntry(category);
  if (entry) return entry.color;
  let h = 0;
  for (const ch of category) h = (h * 31 + ch.codePointAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

// Sinh mã id duy nhất dạng `o<n>` không trùng với bất kỳ đồ vật nào hiện có.
export function nextObjectId(objects) {
  const used = new Set(objects.map((o) => o.id));
  let idx = 0;
  while (used.has(`o${idx}`)) idx += 1;
  return `o${idx}`;
}

// Tìm vị trí đặt đồ mới trong phòng gần trọng tâm sàn nhất và ưu tiên không chồng lên đồ khác.
export function findSpawnCenter(size, yawDeg, room, existingObjects = []) {
  const z = Math.round((size[2] / 2) * 10000) / 10000;
  const [cx, cy] = polygonCentroid(room.floor_polygon);
  const base = {
    id: '__probe__',
    category: 'desk',
    center: [cx, cy, z],
    size: [...size],
    yaw_deg: yawDeg,
    asset: null,
    confidence: 1,
  };
  const start = nearestValidCenter(base, room.floor_polygon);

  const isFree = (x, y) => {
    const candidate = { ...base, center: [x, y, z] };
    if (!footprintInside(candidate, room.floor_polygon)) return false;
    return !existingObjects.some((other) => boxesOverlapSAT(candidate, other));
  };

  if (isFree(start[0], start[1])) {
    return [Math.round(start[0] * 100) / 100, Math.round(start[1] * 100) / 100, z];
  }

  for (const r of [0.35, 0.7, 1.05, 1.4, 1.8, 2.3, 2.9]) {
    const steps = 20;
    for (let k = 0; k < steps; k += 1) {
      const ang = (2 * Math.PI * k) / steps;
      const x = Math.round((start[0] + Math.cos(ang) * r) * 100) / 100;
      const y = Math.round((start[1] + Math.sin(ang) * r) * 100) / 100;
      if (isFree(x, y)) return [x, y, z];
    }
  }

  return [Math.round(start[0] * 100) / 100, Math.round(start[1] * 100) / 100, z];
}

export function createCatalogItem(category, room, existingObjects = []) {
  const entry = getCatalogEntry(category);
  if (!entry) throw new Error(`loại đồ vật không có trong danh mục: ${category}`);
  const size = [...entry.size];
  const center = findSpawnCenter(size, 0, room, existingObjects);
  return {
    id: nextObjectId(existingObjects),
    category: entry.category,
    center,
    size,
    yaw_deg: 0,
    asset: null,
    confidence: 1.0,
  };
}
