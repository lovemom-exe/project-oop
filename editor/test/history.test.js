import test from 'node:test';
import assert from 'node:assert/strict';
import { History } from '../src/history.js';

test('History hoàn tác và làm lại trạng thái', () => {
  const history = new History([{ x: 0 }]);
  history.record([{ x: 1 }]);
  history.record([{ x: 2 }]);
  assert.deepEqual(history.undo(), [{ x: 1 }]);
  assert.deepEqual(history.undo(), [{ x: 0 }]);
  assert.equal(history.undo(), null);
  assert.deepEqual(history.redo(), [{ x: 1 }]);
  assert.deepEqual(history.redo(), [{ x: 2 }]);
});

test('History bỏ nhánh làm lại sau khi ghi thao tác mới', () => {
  const history = new History([{ x: 0 }]);
  history.record([{ x: 1 }]);
  history.undo();
  history.record([{ x: 3 }]);
  assert.equal(history.canRedo, false);
  assert.deepEqual(history.undo(), [{ x: 0 }]);
});

test('History giữ tối đa 50 bước hoàn tác', () => {
  const history = new History([{ x: 0 }], 50);
  for (let value = 1; value <= 55; value += 1) history.record([{ x: value }]);
  let undoCount = 0;
  while (history.undo()) undoCount += 1;
  assert.equal(undoCount, 50);
  assert.deepEqual(history.redo(), [{ x: 6 }]);
});
