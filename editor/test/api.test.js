import assert from 'node:assert/strict';
import test from 'node:test';
import { createDemoJob, createUploadJob, getJob, getJobLayout } from '../src/api.js';

function response(body, ok = true, status = 200) {
  return { ok, status, json: async () => body };
}

test('demo job sends an explicit demo request', async () => {
  let request;
  const result = await createDemoJob(async (url, options) => {
    request = { url, options };
    return response({ id: 'demo-1', status: 'completed' });
  });
  assert.equal(request.url, '/api/jobs');
  assert.equal(request.options.method, 'POST');
  assert.deepEqual(JSON.parse(request.options.body), { demo: true });
  assert.equal(result.id, 'demo-1');
});

test('uploads preserve each file in multipart form data', async () => {
  let request;
  const files = [new File(['video'], 'room.mp4'), new File(['image'], 'frame.jpg')];
  await createUploadJob(files, async (url, options) => {
    request = { url, options };
    return response({ id: 'job-1', status: 'requires_gpu' });
  });
  assert.equal(request.url, '/api/jobs');
  assert.equal(request.options.method, 'POST');
  assert.ok(request.options.body instanceof FormData);
  assert.deepEqual(request.options.body.getAll('files').map((file) => file.name), [
    'room.mp4',
    'frame.jpg',
  ]);
});

test('job and layout URLs encode the job identifier', async () => {
  const calls = [];
  const fetchImpl = async (url) => {
    calls.push(url);
    return response({ id: 'a/b', version: '0.1' });
  };
  await getJob('a/b', fetchImpl);
  await getJobLayout('a/b', fetchImpl);
  assert.deepEqual(calls, ['/api/jobs/a%2Fb', '/api/jobs/a%2Fb/layout.json']);
});

test('API errors expose the server message', async () => {
  await assert.rejects(
    createDemoJob(async () => response({ error: 'bad input' }, false, 400)),
    /bad input/,
  );
});
