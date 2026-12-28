import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { roomToThree } from '../src/layout.js';
import { Viewport } from '../src/viewport.js';

for (const aspect of [0.55, 1, 1.5, 2.2]) {
  test(`camera fits all corners on screen at aspect ${aspect}`, () => {
    const camera = new THREE.PerspectiveCamera(50, aspect, 0.05, 200);
    const orbit = {
      target: new THREE.Vector3(),
      update() {
        camera.lookAt(this.target);
        camera.updateMatrixWorld();
      },
    };
    const room = {
      height: 2.71,
      floor_polygon: [[1, -2], [4.3, -2], [4.3, 1.86], [1, 1.86]],
      walls: [{ thickness: 0.1 }],
    };
    for (const overhead of [false, true]) {
      Viewport.prototype.frameRoom.call({ camera, orbit }, room, overhead);
      for (const point of room.floor_polygon) for (const z of [0, room.height]) {
        const pixel = new THREE.Vector3(...roomToThree([...point, z])).project(camera);
        assert.ok(Math.max(Math.abs(pixel.x), Math.abs(pixel.y)) < 1);
      }
    }
  });
}

test('a scan can be hidden and discarded without leaking into another room', () => {
  const scan = new THREE.Points();
  let disposed = 0;
  const scene = new THREE.Scene();
  scene.add(scan);
  scan.geometry.addEventListener('dispose', () => disposed++);
  scan.material.addEventListener('dispose', () => disposed++);
  const view = Object.assign(Object.create(Viewport.prototype), {
    scene, scan, sceneView: { roomGroup: new THREE.Group() },
  });
  view.showScan(true);
  assert.equal(view.sceneView.roomGroup.visible, false);
  view.showScan(false);
  assert.equal(scan.visible, false);
  view.clearScan();
  assert.equal(scene.children.length, 0);
  assert.equal(disposed, 2);
  assert.equal(view.sceneView.roomGroup.visible, true);
});
