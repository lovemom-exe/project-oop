import assert from 'node:assert/strict';
import test from 'node:test';
import { History } from '../src/history.js';

test('History hỗ trợ hoàn tác, làm lại và giữ giới hạn 50 bước', () => {
  const hist = new History(50);
  hist.reset({ step: 0, objects: [] });
  assert.equal(hist.canUndo, false);
  assert.equal(hist.canRedo, false);

  for (let i = 1; i <= 60; i += 1) {
    hist.push({ step: i, objects: [{ id: `o${i}` }] });
  }
  assert.equal(hist.undoCount, 50);

  const prev = hist.undo();
  assert.equal(prev.step, 59);
  assert.equal(hist.canRedo, true);

  const redone = hist.redo();
  assert.equal(redone.step, 60);

  // Sửa bản sao trả về không được làm hỏng trạng thái lưu trong lịch sử.
  redone.objects.push({ id: 'mutated' });
  const check = hist.undo();
  assert.equal(check.step, 59);
  assert.equal(hist.redo().objects.length, 1);
});
