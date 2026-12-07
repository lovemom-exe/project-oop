import assert from 'node:assert/strict';
import test from 'node:test';
import { jobFileUrl, watchJob } from '../src/api.js';

const replies = (...statuses) => async () => ({
  ok: true,
  json: async () => ({ id: 'j', status: statuses.shift() }),
});

test('watchJob polls until the job stops and reports every update', async () => {
  const seen = [];
  const job = await watchJob('j', (update) => seen.push(update.status), {
    fetchImpl: replies('queued', 'processing', 'completed'),
    intervalMs: 0,
  });
  assert.equal(job.status, 'completed');
  assert.deepEqual(seen, ['queued', 'processing', 'completed']);
});

test('watchJob does not wait for a job that needs a remote GPU', async () => {
  const job = await watchJob('j', () => {}, { fetchImpl: replies('requires_gpu'), intervalMs: 0 });
  assert.equal(job.status, 'requires_gpu');
});

test('job file URL encodes both parts', () => {
  assert.equal(jobFileUrl('a/b', 'x y.glb'), '/api/jobs/a%2Fb/files/x%20y.glb');
});
