// Dùng lại hình học sàn và danh mục nội thất của T06.
import { findSpawnCenter, nextObjectId } from '../../../office3d-ui-ux/editor/src/catalog.js';
import { footprintInside } from '../../../office3d-ui-ux/editor/src/geometry2d.js';
import { normalizeDegrees } from '../layout.js';

export function validateItem(item, room) {
  if (!item.size.every((value) => Number.isFinite(value) && value > 0) ||
      !item.center.every(Number.isFinite) || !Number.isFinite(item.yaw_deg)) {
    throw new Error('Kiểm tra lại toạ độ, góc xoay và kích thước dương.');
  }
  if (item.center[2] + item.size[2] / 2 > room.height + 1e-6 ||
      item.center[2] < item.size[2] / 2 - 1e-6 ||
      !footprintInside(item, room.floor_polygon)) {
    throw new Error('Đồ vật vượt khỏi phòng. Hãy đổi vị trí hoặc kích thước.');
  }
  return item;
}

export function duplicateItem(item, { room, objects }) {
  const copy = structuredClone(item);
  copy.id = nextObjectId(objects);
  copy.center = findSpawnCenter(copy.size, copy.yaw_deg, room, objects);
  copy.center[2] = item.center[2];
  return validateItem(copy, room);
}

export function editedItem(item, room, [x, y, angle, width, depth, height]) {
  const z = Math.max(0, item.center[2] - item.size[2] / 2) + height / 2;
  return validateItem({
    ...item, center: [x, y, z], size: [width, depth, height], yaw_deg: normalizeDegrees(angle),
  }, room);
}
