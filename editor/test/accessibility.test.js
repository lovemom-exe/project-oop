import test from 'node:test';
import assert from 'node:assert/strict';
import { createDisclosure } from '../src/interaction.js';
import { createSheet } from '../src/sheet.js';
import { parseLayout } from '../src/layout.js';

function dispatch(target, type, properties) {
  const event = Object.assign(new Event(type, { cancelable: true }), properties);
  target.dispatchEvent(event);
  return event.defaultPrevented;
}

function control() {
  return Object.assign(new EventTarget(), {
    clientWidth: 400, clientHeight: 300, style: {},
    setAttribute(name, value) { this[name] = value; },
    contains(other) { return other === this; },
    focus() { this.hasFocus = true; },
  });
}

test('Esc closes the export links and returns focus without affecting the next Esc', () => {
  const button = control();
  const panel = control();
  panel.id = 'downloads';
  button.ownerDocument = new EventTarget();
  const open = createDisclosure(button, panel);
  assert.equal(button['aria-controls'], 'downloads');
  assert.equal(button['aria-expanded'], 'false');
  open(true);
  assert.equal(button['aria-expanded'], 'true');
  assert.equal(dispatch(button.ownerDocument, 'keydown', { key: 'Escape' }), true);
  assert.ok(panel.hidden && button.hasFocus);
  assert.equal(dispatch(button.ownerDocument, 'keydown', { key: 'Escape' }), false);
});

test('Keyboard pan and zoom preserve browser shortcuts and Home restores the view', () => {
  const nodes = {};
  const querySelector = (selector) => nodes[selector] ??= control();
  const show = createSheet({ querySelector });
  show('file.svg', 'Mặt bằng');
  const sheet = nodes['#sheet'];
  const key = (key, ctrlKey = false) => dispatch(sheet, 'keydown', { key, ctrlKey });
  assert.equal(sheet.tabIndex, 0);
  assert.equal(key('+', true), false);
  assert.equal(nodes['#zoom-value'].textContent, '100%');
  assert.ok(key('+') && key('ArrowRight'));
  assert.equal(nodes['#plan-image'].style.transform, 'translate(40px, 0px) scale(1.25)');
  assert.equal(key('Tab'), false);
  assert.ok(key('Home'));
  assert.equal(nodes['#plan-image'].style.transform, 'translate(0px, 0px) scale(1)');
  assert.equal(dispatch(sheet, 'wheel', { ctrlKey: true }), false);
});

test('Invalid JSON gives a readable error before opening the editor', () => {
  assert.throws(() => parseLayout('{'), SyntaxError);
  assert.throws(() => parseLayout('null'), /bố trí phòng/);
  const base = { version: '0.1', units: 'meter', up_axis: 'z' };
  assert.throws(() => parseLayout(JSON.stringify(base)), /đa giác sàn/);
});
