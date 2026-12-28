// Điều khiển chọn thuật toán căn trục (A1/A2) và bước góc cho góc nhìn Thí nghiệm.

export const ALIGNMENT_METHODS = Object.freeze([
  Object.freeze({ value: 'A1', label: 'A1 · Quét hộp bao thô–tinh' }),
  Object.freeze({ value: 'A2', label: 'A2 · Bỏ phiếu cặp điểm tường' }),
]);

export const STEP_DEG_OPTIONS = Object.freeze([4, 2, 1, 0.5]);

const VALID_METHODS = new Set(ALIGNMENT_METHODS.map((item) => item.value));
const DEFAULT_STATE = Object.freeze({ method: 'A1', step_deg: 1 });

function createFallbackElement(tagName) {
  const children = [];
  const attrs = new Map();
  return Object.assign(new EventTarget(), {
    tagName: String(tagName).toUpperCase(),
    className: '',
    name: '',
    value: '',
    textContent: '',
    dataset: {},
    children,
    parentNode: null,
    setAttribute(key, val) {
      attrs.set(key, String(val));
      this[key] = String(val);
    },
    getAttribute(key) {
      return attrs.get(key) ?? null;
    },
    appendChild(child) {
      child.parentNode = this;
      children.push(child);
      if (this.tagName === 'SELECT' && child.selected) {
        this.value = child.value;
      }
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
      if (this.parentNode && typeof this.parentNode.removeChild === 'function') {
        this.parentNode.removeChild(this);
      }
    },
  });
}

function makeElement(doc, tagName) {
  if (doc && typeof doc.createElement === 'function') {
    return doc.createElement(tagName);
  }
  return createFallbackElement(tagName);
}

export function mountAlignmentControls(root, onChange, initial = DEFAULT_STATE) {
  if (!root || typeof root !== 'object') {
    throw new TypeError('Cần cung cấp phần tử root hợp lệ để gắn điều khiển căn trục.');
  }
  if (typeof onChange !== 'function') {
    throw new TypeError('Tham số onChange phải là một hàm callback.');
  }

  const { method, step_deg } = initial;
  if (!VALID_METHODS.has(method) || !Number.isFinite(step_deg) ||
      step_deg < 0.05 || step_deg > 45) {
    throw new RangeError('Cần chọn A1 hoặc A2 và bước góc từ 0.05 đến 45 độ.');
  }

  const doc = root.ownerDocument ?? globalThis.document ?? null;
  const container = makeElement(doc, 'div');
  container.className = 'alignment-controls';
  if (container.style) container.style.display = 'contents';
  container.setAttribute?.('data-role', 'alignment-controls');

  const methodField = makeElement(doc, 'label');
  methodField.className = 'alignment-field';
  const methodTitle = makeElement(doc, 'span');
  methodTitle.textContent = 'Phương pháp căn trục (A)';
  const methodSelect = makeElement(doc, 'select');
  methodSelect.id = 'exp-a';
  methodSelect.name = 'a';
  methodSelect.setAttribute?.('aria-label', 'Phương pháp căn trục (A)');
  methodSelect.setAttribute?.('data-control', 'method');

  for (const item of ALIGNMENT_METHODS) {
    const opt = makeElement(doc, 'option');
    opt.value = item.value;
    opt.textContent = item.label;
    if (item.value === method) {
      opt.selected = true;
    }
    methodSelect.appendChild(opt);
  }
  methodSelect.value = method;
  methodField.appendChild(methodTitle);
  methodField.appendChild(methodSelect);

  const stepField = makeElement(doc, 'label');
  stepField.className = 'alignment-field';
  const stepTitle = makeElement(doc, 'span');
  stepTitle.textContent = 'Bước góc (°)';
  const stepSelect = makeElement(doc, 'select');
  stepSelect.id = 'exp-step-deg';
  stepSelect.name = 'step_deg';
  stepSelect.setAttribute?.('aria-label', 'Bước góc (độ)');
  stepSelect.setAttribute?.('data-control', 'step_deg');

  const steps = STEP_DEG_OPTIONS.includes(step_deg)
    ? STEP_DEG_OPTIONS : [...STEP_DEG_OPTIONS, step_deg];
  for (const deg of steps) {
    const opt = makeElement(doc, 'option');
    opt.value = String(deg);
    opt.textContent = `${deg}°`;
    if (deg === step_deg) {
      opt.selected = true;
    }
    stepSelect.appendChild(opt);
  }
  stepSelect.value = String(step_deg);
  stepField.appendChild(stepTitle);
  stepField.appendChild(stepSelect);

  container.appendChild(methodField);
  container.appendChild(stepField);
  if (typeof root.replaceChildren === 'function') {
    root.replaceChildren(container);
  } else if (typeof root.appendChild === 'function') {
    root.appendChild(container);
  }

  let currentState = { method, step_deg };
  let disposed = false;

  const handleControlChange = () => {
    if (disposed) return;
    const candidateMethod = methodSelect.value;
    const candidateStep = Number(stepSelect.value);
    const validMethod = VALID_METHODS.has(candidateMethod);
    const validStep =
      Number.isFinite(candidateStep) && candidateStep >= 0.05 && candidateStep <= 45;

    if (!validMethod) {
      methodSelect.value = currentState.method;
    }
    if (!validStep) {
      stepSelect.value = String(currentState.step_deg);
    }
    if (!validMethod || !validStep) {
      return;
    }

    currentState = { method: candidateMethod, step_deg: candidateStep };
    onChange({ method: currentState.method, step_deg: currentState.step_deg });
  };

  methodSelect.addEventListener('change', handleControlChange);
  stepSelect.addEventListener('change', handleControlChange);

  // Đồng bộ lần đầu với lựa chọn đang hiển thị.
  onChange({ method: currentState.method, step_deg: currentState.step_deg });

  return function cleanupAlignmentControls() {
    if (disposed) return;
    disposed = true;
    methodSelect.removeEventListener('change', handleControlChange);
    stepSelect.removeEventListener('change', handleControlChange);
    if (typeof container.remove === 'function') {
      container.remove();
    } else if (typeof root.removeChild === 'function') {
      root.removeChild(container);
    }
  };
}
