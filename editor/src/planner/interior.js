// Cùng hình học cho nội thất tương tác và mô hình GLB tải về.
import * as THREE from 'three';
import { createFurnitureNode, createFloorMaterial } from
  '../../../office3d-ui-ux/editor/src/models3d.js';
import { roomToThree } from '../layout.js';
import { SceneView } from '../scene-view.js';

export class Interior extends SceneView {
  constructor(scene, interactive = false) {
    super(scene);
    this.interactive = interactive;
  }

  buildObject(item) {
    const model = createFurnitureNode(item);
    const node = this.interactive ? model : model.getObjectByName('detail');
    node.name = item.id;
    node.position.set(...roomToThree(item.center));
    node.rotation.y = THREE.MathUtils.degToRad(item.yaw_deg);
    this.objectGroup.add(node);
  }

  buildRoom(room) {
    super.buildRoom(room);
    if (!this.interactive) return;
    const [floor, ...parts] = this.roomGroup.children;
    floor.material.dispose();
    floor.material = createFloorMaterial('oak').clone();
    floor.receiveShadow = true;
    const wall = parts[0].material;
    wall.transparent = false;
    wall.opacity = 1;
    wall.depthWrite = true;
    wall.color.setHex(0xf4f6f8);
    this.walls = room.walls.map((edge, i) => {
      const mesh = parts[i];
      mesh.receiveShadow = true;
      const trim = new THREE.Mesh(
        new THREE.BoxGeometry(mesh.geometry.parameters.width, 0.065, edge.thickness + 0.023),
        new THREE.MeshStandardMaterial({ color: 0x8794a3 }),
      );
      trim.position.copy(mesh.position);
      trim.position.y = 0.0325;
      trim.rotation.copy(mesh.rotation);
      this.roomGroup.add(trim);
      const openings = [];
      room.openings.forEach((opening, index) => {
        if (opening.wall !== edge.id) return;
        const panel = parts[room.walls.length + index];
        openings.push(panel);
        if (opening.type !== 'window') return;
        panel.material.color.setHex(0xb7dcf5);
        panel.material.emissive.setHex(0x394f60);
        const frame = new THREE.MeshStandardMaterial({ color: 0xffffff });
        const { width: w, height: h } = opening;
        for (const [x, y, width, height] of [
          [-w/2, 0, .055, h], [w/2, 0, .055, h], [0, 0, .035, h],
          [0, h/2, w + .06, .05], [0, -h/2, w + .06, .07],
        ]) {
          const rail = new THREE.Mesh(new THREE.BoxGeometry(width, height, .08), frame);
          rail.position.set(x, y, 0);
          panel.add(rail);
        }
      });
      return { edge, mesh, openings };
    });
  }
}

export class EditableInterior extends Interior {
  constructor(scene) {
    super(scene, true);
  }
}
