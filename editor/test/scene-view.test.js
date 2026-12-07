import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as THREE from 'three';
import { parseLayout } from '../src/layout.js';
import { SceneView } from '../src/scene-view.js';

const sampleText = readFileSync(new URL('../public/sample-layout.json', import.meta.url), 'utf8');
const sampleLayout = () => parseLayout(sampleText);

function assertVector(actual, expected, tolerance = 1e-6) {
  assert.equal(actual.length, expected.length);
  actual.forEach((value, index) => {
    assert.ok(Math.abs(value - expected[index]) <= tolerance, `${actual} != ${expected}`);
  });
}

function trackDisposal(roots) {
  const counts = new Map();
  for (const root of roots) {
    root.traverse((node) => {
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      for (const resource of [node.geometry, ...materials]) {
        if (!resource || counts.has(resource)) continue;
        counts.set(resource, 0);
        resource.addEventListener('dispose', () => counts.set(resource, counts.get(resource) + 1));
      }
    });
  }
  return counts;
}

test('loading builds floor, walls and independent object meshes without changing layout', () => {
  const scene = new THREE.Scene();
  const view = new SceneView(scene);
  const layout = sampleLayout();
  const original = structuredClone(layout);
  view.load(layout);
  assert.deepEqual(scene.children, [view.roomGroup, view.objectGroup]);
  assert.equal(view.roomGroup.children.length, 5);
  assert.equal(view.objectGroup.children.length, 6);
  assert.deepEqual(layout, original);

  const [floor, firstWall] = view.roomGroup.children;
  floor.geometry.computeBoundingBox();
  assertVector(floor.geometry.boundingBox.min.toArray(), [0, 0, -3.8]);
  assertVector(floor.geometry.boundingBox.max.toArray(), [5.2, 0, 0]);
  const normals = floor.geometry.getAttribute('normal');
  for (let index = 0; index < normals.count; index += 1) {
    assertVector([normals.getX(index), normals.getY(index), normals.getZ(index)], [0, 1, 0]);
  }
  assertVector(firstWall.position.toArray(), [2.6, 1.35, 0.05]);
  assert.equal(firstWall.material.opacity, 0.45);

  const desk = view.objectGroup.children[0];
  const chair = view.objectGroup.children[3];
  assert.equal(desk.userData.id, 'o0');
  assertVector(desk.position.toArray(), [1.2, 0.375, -0.6]);
  assert.equal(desk.geometry.parameters.width, 1.4);
  assert.equal(desk.geometry.parameters.height, 0.75);
  assert.equal(desk.geometry.parameters.depth, 0.7);
  assert.ok(Math.abs(chair.rotation.y - (165 * Math.PI) / 180) < 1e-12);
  assert.equal(desk.children[0].isLineSegments, true);
  assert.equal(desk.material.color.getHex(), view.objectGroup.children[2].material.color.getHex());
  assert.notEqual(desk.material, view.objectGroup.children[2].material);
});

test('openings retain positions, heights, wall orientation and colors', () => {
  const layout = sampleLayout();
  layout.room.openings = [
    { id: 'd0', type: 'door', wall: 'w0', offset: 1.1, width: 0.9, height: 2.05, sill: 0 },
    { id: 'v0', type: 'window', wall: 'w1', offset: 0.4, width: 0.8, height: 1, sill: 1 },
  ];
  const view = new SceneView(new THREE.Scene());
  view.load(layout);
  const [door, window] = view.roomGroup.children.slice(5);
  assertVector(door.position.toArray(), [1.55, 1.025, -0.01]);
  assertVector(window.position.toArray(), [5.19, 1.5, -0.8]);
  assert.equal(door.rotation.y, 0);
  assert.equal(window.rotation.y, Math.PI / 2);
  assert.equal(door.material.color.getHex(), 0x966e46);
  assert.equal(window.material.color.getHex(), 0x8cbee6);
});

test('deleting an object disposes its mesh and outline while preserving other objects', () => {
  const view = new SceneView(new THREE.Scene());
  view.load(sampleLayout());
  const [removed, retained] = view.objectGroup.children;
  const removedCounts = trackDisposal([removed]);
  const retainedCounts = trackDisposal([retained]);
  assert.equal(removedCounts.size, 4);
  view.removeObject(removed);
  assert.equal(removed.parent, null);
  assert.equal(removed.children.length, 0);
  assert.equal(view.objectGroup.children.length, 5);
  assert.deepEqual([...removedCounts.values()], [1, 1, 1, 1]);
  assert.ok([...retainedCounts.values()].every((count) => count === 0));
});

test('reloading disposes all old resources once, including shared wall material', () => {
  const view = new SceneView(new THREE.Scene());
  const layout = sampleLayout();
  view.load(layout);
  const oldMeshes = [...view.objectGroup.children];
  const wallMaterial = view.roomGroup.children[1].material;
  assert.equal(wallMaterial, view.roomGroup.children[2].material);
  const counts = trackDisposal([view.roomGroup, view.objectGroup]);
  view.load(layout);
  assert.ok([...counts.values()].every((count) => count === 1));
  assert.equal(counts.get(wallMaterial), 1);
  assert.ok(oldMeshes.every((mesh) => mesh.parent === null));
  assert.equal(view.roomGroup.children.length, 5);
  assert.equal(view.objectGroup.children.length, 6);
  assert.ok(view.objectGroup.children.every((mesh) => !oldMeshes.includes(mesh)));
});

test('disposal handles nested nodes, arrays of materials and repeated references', () => {
  const view = new SceneView(new THREE.Scene());
  const geometry = new THREE.BoxGeometry();
  const first = new THREE.MeshStandardMaterial();
  const second = new THREE.MeshStandardMaterial();
  const mesh = new THREE.Mesh(geometry, [first, second, first]);
  const group = new THREE.Group();
  group.add(new THREE.Mesh(geometry, first));
  mesh.add(group);
  view.objectGroup.add(mesh);
  const counts = trackDisposal([mesh]);
  view.removeObject(mesh);
  assert.equal(counts.size, 3);
  assert.ok([...counts.values()].every((count) => count === 1));
  assert.equal(view.objectGroup.children.length, 0);
});
