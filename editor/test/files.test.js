import assert from 'node:assert/strict';
import test from 'node:test';
import { FileQueue, fileKind, readableSize } from '../src/files.js';

const file = (name, size = 1, lastModified = 0) => ({ name, size, lastModified });

test('file kinds follow the extension, ignoring case', () => {
  assert.equal(fileKind('phong.MP4'), 'VIDEO');
  assert.equal(fileKind('a.b.jpeg'), 'ẢNH');
  assert.equal(fileKind('anh.zip'), 'ZIP');
  assert.equal(fileKind('cloud.ply'), 'PLY');
  assert.equal(fileKind('layout.json'), 'JSON');
});

test('readable size never shows 0 KB and switches to MB at 1 MiB', () => {
  assert.equal(readableSize(0), '1 KB');
  assert.equal(readableSize(1024 * 1024 - 1), '1024 KB');
  assert.equal(readableSize(1024 * 1024), '1.0 MB');
});

test('queue drops exact duplicates, keeps order and clears', () => {
  const queue = new FileQueue();
  queue.add([file('a.mp4'), file('b.jpg')]);
  queue.add([file('a.mp4'), file('a.mp4', 2)]);
  assert.deepEqual(queue.files.map((f) => [f.name, f.size]), [['a.mp4', 1], ['b.jpg', 1], ['a.mp4', 2]]);
  queue.clear();
  assert.equal(queue.size, 0);
});

test('only a lone JSON file is opened locally', () => {
  const queue = new FileQueue();
  assert.equal(queue.singleLayout, null);
  queue.add([file('Layout.JSON')]);
  assert.equal(queue.singleLayout.name, 'Layout.JSON');
  queue.add([file('a.ply')]);
  assert.equal(queue.singleLayout, null);
});
