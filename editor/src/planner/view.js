import * as THREE from 'three';
import { updateFurnitureAppearance } from '../../../office3d-ui-ux/editor/src/models3d.js';
import { roomToThree, threeToRoom, roomBounds } from '../layout.js';
import { lengthOf } from '../measurements.js';
import { Viewport } from '../viewport.js';
import { EditableInterior } from './interior.js';

const byId = (key) => document.getElementById(key);
const vector = (xyz) => new THREE.Vector3(...roomToThree(xyz));

export class PlannerView extends Viewport {
  constructor(container, handlers) {
    super(container, { ...handlers, Scene: EditableInterior, alpha: true });
    this.camera.fov = 32;
    this.camera.far = 500;
    this.camera.updateProjectionMatrix();
    this.orbit.maxPolarAngle = Math.PI / 2 - 0.03;
    this.orbit.enableDamping = false;
    this.scene.background = null;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.sun = this.scene.children.find((node) => node.isDirectionalLight);
    this.sun.castShadow = true;
    this.sun.intensity = 1.75;
    this.sun.shadow.mapSize.set(1024, 1024);
    this.sun.shadow.normalBias = 0.013;
    this.sun.shadow.radius = 3;
    this.scene.add(this.sun.target);
    this.transform.setSize(0.75);
    this.transform.addEventListener('mouseUp', handlers.onCommit);
    this.measure = [];
    this.collisions = new Set();
  }

  load(layout) {
    this.layout = layout;
    this.resetMeasure();
    super.load(layout);
    const b = roomBounds(layout.room);
    const radius = Math.max(b.maxX - b.minX, b.maxY - b.minY, layout.room.height);
    const x = (b.maxX + b.minX) / 2, y = (b.maxY + b.minY) / 2;
    this.sun.position.copy(vector([x - radius / 2, y - radius, radius * 2]));
    this.sun.target.position.copy(vector([x, y, 0]));
    Object.assign(this.sun.shadow.camera, {
      left: -radius, right: radius, top: radius, bottom: -radius, far: radius * 5,
    });
    this.sun.shadow.camera.updateProjectionMatrix();
  }

  updateObjects(objects, id) {
    this.select(null);
    for (const child of [...this.sceneView.objectGroup.children]) {
      this.sceneView.removeObject(child);
    }
    for (const item of objects) this.sceneView.buildObject(item);
    this.selectById(id);
    this.invalidate();
  }

  highlight(ids) {
    this.collisions = ids;
    for (const node of this.sceneView.objectGroup.children) {
      updateFurnitureAppearance(node, {
        detailed: true, isSelected: node === this.selected, isColliding: ids.has(node.userData.id),
      });
    }
    this.invalidate();
  }

  showScan(visible) {
    super.showScan(visible);
    this.sceneView.objectGroup.visible = !visible;
    if (visible) this.select(null);
    this.invalidate();
  }

  clearScan() {
    super.clearScan();
    this.sceneView.objectGroup.visible = true;
  }

  pick(x, y) {
    const bounds = this.renderer.domElement.getBoundingClientRect();
    const ray = new THREE.Raycaster();
    ray.setFromCamera({
      x: 2 * (x - bounds.left) / bounds.width - 1,
      y: 1 - 2 * (y - bounds.top) / bounds.height,
    }, this.camera);
    if (this.measuring) {
      const floor = this.sceneView.roomGroup.children[0];
      const point = ray.intersectObject(floor, false)[0]?.point;
      if (point) {
        if (this.measure.length === 2) this.resetMeasure();
        this.measure.push(point);
        this.invalidate();
      }
      return null;
    }
    if (this.scan?.visible) return null;
    const group = this.sceneView.objectGroup;
    let node = ray.intersectObjects(group.children, true)[0]?.object;
    while (node && node.parent !== group) node = node.parent;
    return node;
  }

  resetMeasure() {
    this.measure = [];
    this.invalidate();
  }

  zoom(factor) {
    const offset = this.camera.position.clone().sub(this.orbit.target);
    offset.setLength(THREE.MathUtils.clamp(offset.length() * factor, 0.5, 300));
    this.camera.position.copy(this.orbit.target).add(offset);
    this.orbit.update();
  }

  // Chỉ hạ tường chắn phía trước trong khung nhìn. Tệp tải giữ đủ bốn tường.
  beforeRender() {
    if (!this.layout) return;
    this.camera.updateMatrixWorld();
    const [cx, cy] = threeToRoom(this.camera.position.toArray());
    const { clientWidth: width, clientHeight: height } = this.container;
    const project = (point) => {
      const p = point.clone().project(this.camera);
      return [(1 + p.x) * width / 2, (1 - p.y) * height / 2];
    };
    const labels = [];
    const top = this.orbit.getPolarAngle() < .1;
    const cut = (edge) => {
      const [x, y] = edge.start, [u, v] = edge.end;
      return (cx - x) * (v - y) - (cy - y) * (u - x) > 0;
    };
    for (const { edge, mesh, openings } of this.sceneView.walls) {
      const front = cut(edge);
      mesh.visible = !front;
      for (const opening of openings) opening.visible = !front;
      if (this.measuring || this.scan?.visible || (!front && !top)) continue;
      const [x, y] = project(vector([...edge.start, 0]));
      const [u, v] = project(vector([...edge.end, 0]));
      const length = Math.hypot(u - x, v - y);
      if (length < 95) continue;
      const dx = (y - v) / length, dy = (u - x) / length;
      const distance = width < 550 ? 18 : 27;
      const a = x + distance * dx, b = y + distance * dy;
      const c = u + distance * dx, d = v + distance * dy;
      const mx = (a + c) / 2, my = (b + d) / 2;
      if (mx < 34 || mx > width - 34 || my < 10 || my > height + 4) continue;
      labels.push(`<line x1="${a}" y1="${b}" x2="${c}" y2="${d}"/>
        <line x1="${a-5*dx}" y1="${b-5*dy}" x2="${a+5*dx}" y2="${b+5*dy}"/>
        <line x1="${c-5*dx}" y1="${d-5*dy}" x2="${c+5*dx}" y2="${d+5*dy}"/>
        <rect x="${mx-32}" y="${my-12}" width="64" height="24" rx="5"/>
        <text x="${mx}" y="${my+4.5}" text-anchor="middle">${lengthOf(edge).toFixed(2)} m</text>`);
    }
    const label = byId('measure-label');
    label.hidden = !this.measure.length;
    if (this.measure.length) {
      const [p, q] = this.measure, [x, y] = project(p), [u, v] = project(q ?? p);
      labels.push(`<path d="M${x} ${y} L${u} ${v}" stroke="#145ce0" stroke-width="3"/>
        <circle cx="${x}" cy="${y}" r="5" fill="#145ce0"/>
        <circle cx="${u}" cy="${v}" r="5" fill="#145ce0"/>`);
      label.textContent = q ? p.distanceTo(q).toFixed(2) + ' m' : 'Chọn điểm thứ hai';
      label.style.left = (x + u) / 2 + 'px';
      label.style.top = (y + v) / 2 + 'px';
    }
    byId('dimensions').innerHTML = labels.join('');
  }
}
