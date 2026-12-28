import * as THREE from 'three';
import { roomToThree, threeToRoom } from './layout.js';
import { dimensions } from './measurements.js';
import { EditableInterior } from './planner/interior.js';
import { Viewport } from './viewport.js';

// Chỉ thay vật liệu trong trình xem, không đổi phòng hay mô hình dùng để xuất.
class PreviewInterior extends EditableInterior {
  buildRoom(room) {
    super.buildRoom(room);
    const floor = this.roomGroup.children[0];
    floor.material.map = null;
    floor.material.color.setHex(0xd6cfc4);
    for (const { mesh } of this.walls) mesh.material.color.setHex(0xfffdf4);
  }
}

export class RoomView extends Viewport {
  constructor(container) {
    super(container, { Scene: PreviewInterior, alpha: true, onSelect() {}, readOnly: true });
    this.scene.background = null;
    this.camera.fov = 32;
    this.camera.updateProjectionMatrix();
    this.orbit.maxPolarAngle = Math.PI / 2 - 0.02;
    this.orbit.enableDamping = false;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.sun = this.scene.children.find((node) => node.isDirectionalLight);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(1024, 1024);
    this.sun.shadow.normalBias = .008;
    this.sun.shadow.radius = 4;
    this.scene.add(this.sun.target);
  }

  load(layout) {
    const { width, depth } = dimensions(layout.room);
    const radius = Math.max(width, depth, layout.room.height);
    this.camera.far = radius * 100;
    this.camera.updateProjectionMatrix();
    this.orbit.maxDistance = radius * 50;
    this.orbit.minDistance = radius * .05;
    super.load(layout);
    this.sun.target.position.copy(this.orbit.target);
    this.sun.position.set(...roomToThree([-radius / 2, -radius, radius * 2]));
    this.sun.position.add(this.orbit.target);
    Object.assign(this.sun.shadow.camera, {
      left: -radius, right: radius, top: radius, bottom: -radius, far: radius * 5,
    });
    this.sun.shadow.camera.updateProjectionMatrix();
  }

  zoom(factor) {
    const offset = this.camera.position.clone().sub(this.orbit.target);
    this.camera.position.copy(this.orbit.target).addScaledVector(offset, factor);
    this.orbit.update();
  }

  beforeRender() {
    const [cx, cy] = threeToRoom(this.camera.position.toArray());
    for (const { edge, mesh, openings } of this.sceneView.walls) {
      const [x, y] = edge.start, [u, v] = edge.end;
      mesh.visible = (cx - x) * (v - y) <= (cy - y) * (u - x);
      for (const opening of openings) opening.visible = mesh.visible;
    }
  }
}
