import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js';
import { roomBounds, roomToThree } from './layout.js';
import { SceneView } from './scene-view.js';

const CLICK_TOLERANCE_PX = 4;

// Khung nhìn 3D: renderer, camera, tay cầm chỉnh sửa và việc chọn đồ vật bằng chuột.
// Không biết gì về layout.json; báo ra ngoài qua `onSelect` và `onObjectChange`.
export class Viewport {
  constructor(container, { onSelect, onObjectChange }) {
    this.container = container;
    this.onSelect = onSelect;
    this.selected = null;

    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf3f2ee);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8d8a80, 2.0));
    const sun = new THREE.DirectionalLight(0xffffff, 1.5);
    sun.position.set(4, 8, 3);
    this.scene.add(sun);

    const aspect = window.innerWidth / window.innerHeight;
    this.camera = new THREE.PerspectiveCamera(50, aspect, 0.05, 200);
    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.enableDamping = true;

    this.transform = new TransformControls(this.camera, this.renderer.domElement);
    this.transform.setTranslationSnap(0.05);
    this.transform.setRotationSnap(THREE.MathUtils.degToRad(15));
    this.transform.addEventListener('dragging-changed', (event) => {
      this.orbit.enabled = !event.value;
    });
    this.transform.addEventListener('objectChange', () => {
      if (this.selected) onObjectChange(this.selected);
    });
    this.scene.add(this.transform.getHelper());

    this.sceneView = new SceneView(this.scene);
    this.listenForPicking();
  }

  start() {
    this.renderer.setAnimationLoop(() => {
      this.orbit.update();
      this.renderer.render(this.scene, this.camera);
    });
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.container;
    if (!width || !height) return;
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  load(layout) {
    this.select(null);
    this.sceneView.load(layout);
    this.frameRoom(layout.room);
  }

  frameRoom(room) {
    const b = roomBounds(room);
    const cx = (b.minX + b.maxX) / 2;
    const cy = (b.minY + b.maxY) / 2;
    const span = Math.max(b.maxX - b.minX, b.maxY - b.minY);
    this.orbit.target.set(...roomToThree([cx, cy, room.height / 3]));
    this.camera.position.set(
      ...roomToThree([cx - span * 0.6, cy - span * 0.9, room.height + span * 0.6]),
    );
    this.orbit.update();
  }

  // --- Chọn và sửa ----------------------------------------------------------------------

  get selectedId() {
    return this.selected?.userData.id ?? null;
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
