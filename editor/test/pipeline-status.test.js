import assert from 'node:assert/strict';
import test from 'node:test';
import { pipelineProgress } from '../src/pipeline-status.js';

test('job without progress keeps the first stage active', () => {
  for (const status of ['idle', 'queued', 'failed']) {
    assert.deepEqual(pipelineProgress(status), {
      percent: 0,
      states: ['active', 'pending', 'pending', 'pending', 'pending'],
    });
  }
});

test('processing and waiting for GPU stop at reconstruction', () => {
  assert.deepEqual(pipelineProgress('processing'), {
    percent: 20,
    states: ['done', 'active', 'pending', 'pending', 'pending'],
  });
  assert.equal(pipelineProgress('requires_gpu').states[1], 'requires_gpu');
});

test('completed job marks every stage done', () => {
  assert.deepEqual(pipelineProgress('completed'), { percent: 100, states: Array(5).fill('done') });
});
