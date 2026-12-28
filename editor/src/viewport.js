import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { roomBounds, roomToThree } from './layout.js';
import { SceneView } from './scene-view.js';

const CLICK_TOLERANCE_PX = 4;

// Khung nhìn 3D: renderer, camera, tay cầm chỉnh sửa và việc chọn đồ vật bằng chuột.
// Không biết gì về layout.json; báo ra ngoài qua `onSelect` và `onObjectChange`.
export class Viewport {
  constructor(container, {
    onSelect, onObjectChange, Scene = SceneView, alpha = false, readOnly = false,
  }) {
    this.container = container;
    this.onSelect = onSelect;
    this.selected = null;
    this.running = false;

    try {
      const canvas = document.createElement('canvas');
      const context = canvas.getContext('webgl2', { antialias: true, alpha });
      if (!context) throw new Error();
      this.renderer = new THREE.WebGLRenderer({ canvas, context, alpha });
    } catch {
      throw new Error('Trình duyệt không hỗ trợ WebGL để hiển thị mô hình 3D.');
    }
    const width = container.clientWidth || window.innerWidth;
    const height = container.clientHeight || window.innerHeight;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height);
    this.renderer.localClippingEnabled = true;
    this.renderer.domElement.setAttribute('role', 'img');
    this.renderer.domElement.setAttribute('aria-label', 'Mô hình phòng 3D');
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf3f2ee);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8d8a80, 2.0));
    const sun = new THREE.DirectionalLight(0xffffff, 1.5);
    sun.position.set(4, 8, 3);
    this.scene.add(sun);

    const aspect = width / height;
    this.camera = new THREE.PerspectiveCamera(50, aspect, 0.05, 200);
    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;
    this.orbit.enableDamping = !reducedMotion;

    this.transform = new TransformControls(this.camera, this.renderer.domElement);
    this.transform.enabled = !readOnly;
    this.transform.setTranslationSnap(0.05);
    this.transform.setRotationSnap(THREE.MathUtils.degToRad(15));
    this.transform.addEventListener('dragging-changed', (event) => {
      this.orbit.enabled = !event.value;
    });
    this.transform.addEventListener('objectChange', () => {
      if (this.selected) onObjectChange(this.selected);
    });
    this.scene.add(this.transform.getHelper());

    this.sceneView = new Scene(this.scene);
    this.orbit.addEventListener('change', () => this.invalidate());
    this.transform.addEventListener('change', () => this.invalidate());
    if (!readOnly) this.listenForPicking();
    if (typeof ResizeObserver === 'function') {
      this.resizeObserver = new ResizeObserver(() => this.resize());
      this.resizeObserver.observe(container);
    }
  }

  start() {
    if (this.running) return;
    this.running = true;
    this.invalidate();
    this.renderer.setAnimationLoop(() => {
      this.orbit.update();
      if (!this.needsRender) return;
      this.needsRender = false;
      this.beforeRender?.();
      this.renderer.render(this.scene, this.camera);
    });
  }

  invalidate() {
    this.needsRender = true;
  }

  stop() {
    if (!this.running) return;
    this.running = false;
    this.renderer.setAnimationLoop(null);
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.container;
    if (!width || !height) return;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height);
    const previousAspect = this.camera.aspect;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (this.frame && Math.abs(this.camera.aspect - previousAspect) > 0.01) {
      this.frameRoom(this.frame.room, this.frame.overhead);
    }
    this.invalidate();
  }

  load(layout) {
    this.clearScan();
    this.select(null);
    this.sceneView.load(layout);
    this.frameRoom(layout.room);
  }

  clearScan() {
    if (this.scan) {
      this.scene.remove(this.scan);
      this.scan.geometry.dispose();
      this.scan.material.dispose();
      this.scan = null;
    }
    this.sceneView.roomGroup.visible = true;
  }

  async loadScan(url, height, isCurrent = () => true) {
    const { scene } = await new GLTFLoader().loadAsync(url);
    const points = scene.getObjectByProperty('isPoints', true);
    if (!points) throw new Error('Tệp GLB thiếu điểm quét.');
    points.material.dispose();
    // Người xem có thể đã chọn phòng khác trong lúc tải GLB.
    if (!isCurrent()) {
      points.geometry.dispose();
      return;
    }
    const colored = points.geometry.hasAttribute('color');
    this.cut = new THREE.Plane(new THREE.Vector3(...roomToThree([0, 0, -1])), height);
    points.material = new THREE.PointsMaterial({
      vertexColors: colored, color: colored ? 0xffffff : 0x527392,
      size: 0.052, sizeAttenuation: true, clippingPlanes: [this.cut],
    });
    this.scan = points;
    this.scene.add(points);
    this.showScan(true);
    return points.geometry.attributes.position.count;
  }

  showScan(visible) {
    if (!this.scan) return;
    this.scan.visible = visible;
    this.sceneView.roomGroup.visible = !visible;
    this.invalidate();
  }

  frameRoom(room, overhead = false) {
    this.frame = { room, overhead };
    const b = roomBounds(room);
    const cx = (b.minX + b.maxX) / 2;
    const cy = (b.minY + b.maxY) / 2;
    const width = b.maxX - b.minX;
    const depth = b.maxY - b.minY;
    const height = this.scan?.visible ? this.cut.constant : room.height;
    const pad = Math.max(0.05, ...room.walls.map((wall) => wall.thickness));
    const direction = overhead ? [0, -0.0001, 1] : [-0.6, -0.9, 1.08];
    const back = new THREE.Vector3(...roomToThree(direction)).normalize();
    const right = new THREE.Vector3().crossVectors(this.camera.up, back).normalize();
    const up = new THREE.Vector3().crossVectors(back, right);
    // Đưa cả tám đỉnh hộp bao vào vùng nhìn, kể cả trên màn hình dọc.
    const tangent = Math.tan(this.camera.fov * Math.PI / 360);
    let distance = 0;
    for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) {
      const offset = [x * (width / 2 + pad), y * (depth / 2 + pad), z * height / 2];
      const corner = new THREE.Vector3(...roomToThree(offset));
      const size = Math.max(Math.abs(corner.dot(right)) / this.camera.aspect,
        Math.abs(corner.dot(up)));
      distance = Math.max(distance, corner.dot(back) + size / tangent);
    }
    this.orbit.target.set(...roomToThree([cx, cy, height / 2]));
    this.camera.position.copy(this.orbit.target).addScaledVector(back, distance * 1.07);
    this.orbit.update();
  }

  // --- Chọn và sửa ----------------------------------------------------------------------

  get selectedId() {
    return this.selected?.userData.id ?? null;
  }

  selectById(id) {
    const meshes = this.sceneView.objectGroup.children;
    this.select(meshes.find((mesh) => mesh.userData.id === id) ?? null);
    this.invalidate();
  }

  select(mesh) {
    this.selected = mesh;
    if (mesh) this.transform.attach(mesh);
    else this.transform.detach();
    this.onSelect();
  }

  // Xoá mesh đang chọn và trả về id của nó, hoặc null khi chưa chọn gì.
  removeSelected() {
    const mesh = this.selected;
    if (!mesh) return null;
    this.select(null);
    this.sceneView.removeObject(mesh);
    return mesh.userData.id;
  }

  setMode(mode) {
    const translate = mode === 'translate';
    this.transform.setMode(mode);
    this.transform.showX = translate;
    this.transform.showZ = translate;
    this.transform.showY = !translate; // di chuyển trên mặt sàn; xoay quanh trục đứng
  }

  listenForPicking() {
    const canvas = this.renderer.domElement;
    let downAt = null;
    canvas.addEventListener('pointerdown', (event) => {
      downAt = [event.clientX, event.clientY];
    });
    canvas.addEventListener('pointerup', (event) => {
      // Bỏ qua khi người dùng kéo để xoay góc nhìn hoặc đang kéo tay cầm.
      if (!downAt || this.transform.dragging ||
          Math.hypot(event.clientX - downAt[0], event.clientY - downAt[1]) > CLICK_TOLERANCE_PX) {
        return;
      }
      const mesh = this.pick(event.clientX, event.clientY);
      if (mesh) this.select(mesh);
      else if (!this.transform.axis) this.select(null);
    });
  }

  pick(clientX, clientY) {
    const bounds = this.renderer.domElement.getBoundingClientRect();
    const pointer = new THREE.Vector2(
      ((clientX - bounds.left) / bounds.width) * 2 - 1,
      -((clientY - bounds.top) / bounds.height) * 2 + 1,
    );
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(pointer, this.camera);
    return raycaster.intersectObjects(this.sceneView.objectGroup.children, false)[0]?.object;
  }
}
