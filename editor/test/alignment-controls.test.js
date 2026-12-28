import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ALIGNMENT_METHODS,
  STEP_DEG_OPTIONS,
  mountAlignmentControls,
} from '../src/alignment-controls.js';

function createFakeDomRoot() {
  const makeNode = (tag) => {
    const children = [];
    const attrs = {};
    return Object.assign(new EventTarget(), {
      tagName: tag.toUpperCase(),
      className: '',
      name: '',
      value: '',
      textContent: '',
      selected: false,
      children,
      parentNode: null,
      ownerDocument: null,
      setAttribute(name, val) {
        attrs[name] = String(val);
      },
      getAttribute(name) {
        return attrs[name] ?? null;
      },
      appendChild(child) {
        child.parentNode = this;
        children.push(child);
        return child;
      },
      removeChild(child) {
        const idx = children.indexOf(child);
        if (idx >= 0) {
          children.splice(idx, 1);
          child.parentNode = null;
        }
        return child;
      },
      remove() {
        this.parentNode?.removeChild(this);
      },
      querySelectByName(targetName) {
        const stack = [...children];
        while (stack.length > 0) {
          const cur = stack.shift();
          if (cur.tagName === 'SELECT' && cur.name === targetName) return cur;
          if (cur.children) stack.push(...cur.children);
        }
        return null;
      },
    });
  };

  const doc = {
    createElement(tag) {
      const node = makeNode(tag);
      node.ownerDocument = doc;
      return node;
    },
  };
  const root = doc.createElement('div');
  return root;
}

test('mountAlignmentControls phát cấu hình mặc định {method:"A1",step_deg:1} ngay khi gắn', () => {
  const root = createFakeDomRoot();
  const events = [];
  const cleanup = mountAlignmentControls(root, (cfg) => events.push(cfg));

  assert.equal(events.length, 1);
  assert.deepEqual(events[0], { method: 'A1', step_deg: 1 });

  const methodSelect = root.querySelectByName('a');
  const stepSelect = root.querySelectByName('step_deg');
  assert.ok(methodSelect && stepSelect);
  assert.equal(methodSelect.id, 'exp-a');
  assert.equal(stepSelect.id, 'exp-step-deg');
  assert.deepEqual(
    methodSelect.children.map((o) => o.value),
    ALIGNMENT_METHODS.map((m) => m.value),
  );
  assert.deepEqual(
    stepSelect.children.map((o) => Number(o.value)),
    [...STEP_DEG_OPTIONS],
  );
  cleanup();
});

test('đổi lựa chọn A1/A2 và bước góc 4°, 2°, 1°, 0.5° gọi onChange với kiểu số hữu hạn', () => {
  const root = createFakeDomRoot();
  const events = [];
  const cleanup = mountAlignmentControls(root, (cfg) => events.push(cfg));
  const methodSelect = root.querySelectByName('a');
  const stepSelect = root.querySelectByName('step_deg');

  methodSelect.value = 'A2';
  methodSelect.dispatchEvent(new Event('change'));

  for (const step of [4, 2, 0.5]) {
    stepSelect.value = String(step);
    stepSelect.dispatchEvent(new Event('change'));
  }

  assert.deepEqual(events, [
    { method: 'A1', step_deg: 1 },
    { method: 'A2', step_deg: 1 },
    { method: 'A2', step_deg: 4 },
    { method: 'A2', step_deg: 2 },
    { method: 'A2', step_deg: 0.5 },
  ]);
  cleanup();
});

test('chặn giá trị method hoặc step_deg bất hợp lệ và khôi phục lựa chọn an toàn trước đó', () => {
  const root = createFakeDomRoot();
  const events = [];
  const cleanup = mountAlignmentControls(root, (cfg) => events.push(cfg));
  const methodSelect = root.querySelectByName('a');
  const stepSelect = root.querySelectByName('step_deg');

  methodSelect.value = 'UNKNOWN';
  methodSelect.dispatchEvent(new Event('change'));
  assert.equal(methodSelect.value, 'A1');

  stepSelect.value = '-5';
  stepSelect.dispatchEvent(new Event('change'));
  assert.equal(stepSelect.value, '1');

  stepSelect.value = 'NaN';
  stepSelect.dispatchEvent(new Event('change'));
  assert.equal(stepSelect.value, '1');

  assert.equal(events.length, 1);
  cleanup();
});

test('hàm dọn listener gỡ sạch sự kiện và phần tử DOM, an toàn khi gọi lặp lại', () => {
  const root = createFakeDomRoot();
  const events = [];
  const cleanup = mountAlignmentControls(root, (cfg) => events.push(cfg));
  const methodSelect = root.querySelectByName('a');
  const stepSelect = root.querySelectByName('step_deg');
  assert.equal(root.children.length, 1);

  cleanup();
  cleanup();
  assert.equal(root.children.length, 0);

  methodSelect.value = 'A2';
  methodSelect.dispatchEvent(new Event('change'));
  stepSelect.value = '0.5';
  stepSelect.dispatchEvent(new Event('change'));
  assert.equal(events.length, 1);
});

test('từ chối tham số root hoặc onChange không hợp lệ bằng TypeError rõ ràng', () => {
  assert.throws(() => mountAlignmentControls(null, () => {}), TypeError);
  assert.throws(() => mountAlignmentControls(createFakeDomRoot(), null), TypeError);
});
