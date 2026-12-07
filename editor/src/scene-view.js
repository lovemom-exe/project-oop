import * as THREE from 'three';
import { roomToThree } from './layout.js';

const PALETTE = [0x4e79a7, 0xf28e2b, 0xe15759, 0x76b7b2, 0x59a14f, 0xedc948, 0xb07aa1, 0xff9da7];

function categoryColor(name) {
  let hash = 0;
  for (const character of name) hash = (hash * 31 + character.codePointAt(0)) >>> 0;
  return PALETTE[hash % PALETTE.length];
}

function disposeTree(root) {
  // Tài nguyên dùng chung chỉ được giải phóng một lần, kể cả material dạng mảng.
  const resources = new Set();
  root.traverse((node) => {
    if (node.geometry) resources.add(node.geometry);
    const materials = Array.isArray(node.material) ? node.material : [node.material];
    for (const material of materials) {
      if (material) resources.add(material);
    }
  });
  for (const resource of resources) resource.dispose();
  root.clear();
}

// Sở hữu hình học và material của phòng, đồ vật; không phụ thuộc DOM hay WebGLRenderer.
export class SceneView {
  constructor(scene) {
    this.roomGroup = new THREE.Group();
    this.objectGroup = new THREE.Group();
    scene.add(this.roomGroup, this.objectGroup);
  }

  load(layout) {
    disposeTree(this.roomGroup);
    disposeTree(this.objectGroup);
    this.buildRoom(layout.room);
    for (const item of layout.objects) this.buildObject(item);
  }

  removeObject(mesh) {
    this.objectGroup.remove(mesh);
    disposeTree(mesh);
  }

  buildRoom(room) {
    const shape = new THREE.Shape(room.floor_polygon.map(([x, y]) => new THREE.Vector2(x, y)));
    const floorGeometry = new THREE.ShapeGeometry(shape);
    const positions = floorGeometry.getAttribute('position');
    for (let index = 0; index < positions.count; index += 1) {
      positions.setXYZ(index, ...roomToThree([positions.getX(index), positions.getY(index), 0]));
    }
    floorGeometry.computeVertexNormals();
    this.roomGroup.add(new THREE.Mesh(
      floorGeometry,
      new THREE.MeshStandardMaterial({ color: 0xcdc8be, side: THREE.DoubleSide }),
    ));

    const wallMaterial = new THREE.MeshStandardMaterial({
      color: 0xebebe6,
      transparent: true,
      opacity: 0.45,
      depthWrite: false,
    });
    const walls = new Map();
    for (const wall of room.walls) {
      walls.set(wall.id, wall);
      const dx = wall.end[0] - wall.start[0];
      const dy = wall.end[1] - wall.start[1];
      const length = Math.hypot(dx, dy);
      // Phía ngoài của đa giác sàn ngược chiều kim đồng hồ.
      const outward = [dy / length, -dx / length];
      const midpoint = [
        (wall.start[0] + wall.end[0]) / 2 + (outward[0] * wall.thickness) / 2,
        (wall.start[1] + wall.end[1]) / 2 + (outward[1] * wall.thickness) / 2,
      ];
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(length + 2 * wall.thickness, room.height, wall.thickness),
        wallMaterial,
      );
      mesh.position.set(...roomToThree([...midpoint, room.height / 2]));
      mesh.rotation.y = Math.atan2(dy, dx);
      this.roomGroup.add(mesh);
    }

    for (const opening of room.openings) {
      const wall = walls.get(opening.wall);
      if (!wall) continue;
      const dx = wall.end[0] - wall.start[0];
      const dy = wall.end[1] - wall.start[1];
      const length = Math.hypot(dx, dy);
      const offset = opening.offset + opening.width / 2;
      const center = [
        wall.start[0] + (dx / length) * offset - (dy / length) * 0.01,
        wall.start[1] + (dy / length) * offset + (dx / length) * 0.01,
        opening.sill + opening.height / 2,
      ];
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(opening.width, opening.height, 0.02),
        new THREE.MeshStandardMaterial({ color: opening.type === 'door' ? 0x966e46 : 0x8cbee6 }),
      );
      mesh.position.set(...roomToThree(center));
      mesh.rotation.y = Math.atan2(dy, dx);
      this.roomGroup.add(mesh);
    }
  }

  buildObject(item) {
    const [length, width, height] = item.size;
    const geometry = new THREE.BoxGeometry(length, height, width);
    const mesh = new THREE.Mesh(
      geometry,
      new THREE.MeshStandardMaterial({ color: categoryColor(item.category), roughness: 0.8 }),
    );
    mesh.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(geometry),
      new THREE.LineBasicMaterial({ color: 0x333333 }),
    ));
    mesh.position.set(...roomToThree(item.center));
    mesh.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
    mesh.userData.id = item.id;
    this.objectGroup.add(mesh);
  }
}
