import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { inputKind, openJob, savedSession } from '../src/explore-job.js';
import { planSvg } from '../src/plan-preview.js';

const file = (name) => new File(['example'], name);

test('phân biệt tệp mở trực tiếp, ZIP cục bộ và nhóm ảnh', () => {
  for (const local of [true, false]) {
    assert.equal(inputKind([file('room.PLY')], local), 'PLY');
    assert.equal(inputKind([file('layout.json')], local), 'JSON');
    assert.throws(() => inputKind([file('a.png'), file('b.json')], local), /một tệp/);
    assert.throws(() => inputKind([file('a.csv')], local), /Định dạng/);
  }
  assert.equal(inputKind([file('result.zip')], true), 'ZIP');
  assert.throws(() => inputKind([file('result.zip')], false), /giải nén/);
  assert.throws(() => inputKind([{ name: 'big.ply', size: 512 * 1024 ** 2 }], true), /512/);
});

test('bản tĩnh không tạo kết quả thay thế video hay ảnh', async () => {
  for (const files of [[file('test.mp4')], [file('a.jpg'), file('b.png')]]) {
    const job = await openJob({ files, local: false }, () => {});
    assert.deepEqual(job, { status: 'requires_gpu' });
  }
});

test('tự gửi đúng trục PLY, chỉ đọc hình học sau khi API hoàn tất', async (t) => {
  const requests = [];
  const replies = [
    { status: 'completed', id: 'abc' }, { version: '0.1' },
    { status: 'requires_gpu', input_url: '/video.mp4' },
    { status: 'failed', message: 'ZIP không hợp lệ' },
  ];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    requests.push([url, options.body?.get('files')?.name]);
    return Response.json(replies.shift());
  });
  const open = (name) => openJob({ files: [file(name)], up: 'y', local: true }, () => {});
  assert.equal((await open('room.ply')).layout.version, '0.1');
  assert.equal((await open('video.mp4')).status, 'requires_gpu');
  await assert.rejects(open('bad.zip'), /ZIP không hợp lệ/);
  assert.deepEqual(requests, [
    ['/api/jobs?up=y', 'room.ply'], ['/api/jobs/abc/layout.json', undefined],
    ['/api/jobs', 'video.mp4'], ['/api/jobs', 'bad.zip'],
  ]);
});

test('vẽ ký hiệu cửa và cửa sổ từ phòng mẫu, không sửa dữ liệu', () => {
  const path = new URL('../../office3d-ui-ux/editor/public/sample-cowork-layout.json',
    import.meta.url);
  const layout = JSON.parse(readFileSync(path, 'utf8'));
  const original = structuredClone(layout);
  const svg = planSvg(layout);
  assert.deepEqual(layout, original);
  assert.equal(svg.match(/A[\d.]+ [\d.]+ 0 0 1/g)?.length, 1);
  assert.equal(svg.match(/fill="#e4edff"/g)?.length, 2);
  assert.doesNotMatch(svg, /NaN|undefined|Infinity/);
});

const python = fileURLToPath(new URL('../../.venv/bin/python', import.meta.url));
test('sáu cạnh phòng chữ L tổng hợp sai lệch tối đa 5 mm khi ghi số đo', {
  skip: !existsSync(python) && 'Cần .venv để chạy office3d.synth',
}, () => {
  const program = `
import json
from office3d.synth import make_l_shaped_room
print(json.dumps(make_l_shaped_room()[1].to_dict()))
`;
  const svg = planSvg(JSON.parse(execFileSync(python, ['-c', program])));
  const labels = Array.from(svg.matchAll(/>([\d.]+) m<\/text>/g), (m) => Number(m[1]));
  const expected = [5.2, 2, 2.8, 1.8, 2.4, 3.8];
  assert.equal(labels.length, 6);
  labels.forEach((n, i) => assert.ok(Math.abs(n - expected[i]) <= 0.005));
});

test('gửi cả ba PLY trong một lượt và chỉ mở kết quả từ các job đã hoàn tất', async (t) => {
  const { openBatch } = await import('../src/explore-job.js');
  const files = ['a.ply', 'b.PLY', 'c.ply'].map(file);
  assert.throws(() => inputKind([...files, file('d.ply')], true), /3 tệp/);
  assert.throws(() => inputKind(files, false), /một tệp/);
  const ids = ['first', 'bad', 'last'];
  let submissions = 0;
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    if (options.method === 'POST') {
      assert.equal(url, '/api/ply-batches?engine=kaggle&up=z');
      assert.equal(options.headers['X-Office3D'], 'batch');
      assert.deepEqual(options.body.getAll('files').map((f) => f.name), files.map((f) => f.name));
      submissions++;
      return Response.json({ ids });
    }
    const id = url.split('/')[3];
    if (url.endsWith('/layout.json')) {
      assert.notEqual(id, 'bad');
      return Response.json({ id });
    }
    return Response.json({ id, status: id === 'bad' ? 'failed' : 'completed',
      files: [{ original_name: files[ids.indexOf(id)].name }] });
  });
  let saved;
  const result = await openBatch({ files, engine: 'kaggle', up: 'z' }, () => {}, (v) => saved = v);
  assert.deepEqual(result.rooms.map((room) => room.layout.id), ['first', 'last']);
  assert.deepEqual(result.failed, ['b.PLY']);
  assert.deepEqual(await openBatch({ ids: saved }, () => {}), result);
  assert.equal(submissions, 1);
});

test('khôi phục 3D từ mã phòng và giữ tương thích liên kết job', () => {
  const first = '0123456789abcdef';
  const second = 'fedcba9876543210';
  const read = (search) => savedSession(new URLSearchParams(search));
  assert.deepEqual(read('rooms=' + first + '&view=3d'), { saved: [first], model: true });
  assert.deepEqual(read('rooms=' + first + ',' + second), { saved: [first, second], model: false });
  assert.deepEqual(read('job=' + first + '&view=3d'), { saved: first, model: true });
  assert.equal(read('rooms=bad&view=3d'), null);
  assert.equal(read('rooms=' + Array(4).fill(first).join(',')), null);
});
