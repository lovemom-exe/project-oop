import { getCategoryLabel } from '../../office3d-ui-ux/editor/src/catalog.js';

// Giữ thứ tự Tab tự nhiên của các liên kết trong danh sách xuất tệp.
export function createDisclosure(trigger, panel) {
  const root = trigger.ownerDocument;
  trigger.setAttribute('aria-controls', panel.id);
  function setOpen(open) {
    panel.hidden = !open;
    trigger.setAttribute('aria-expanded', String(open));
  }
  setOpen(false);
  root.addEventListener('keydown', (event) => {
    if (panel.hidden || event.key !== 'Escape') return;
    event.preventDefault();
    event.stopPropagation();
    setOpen(false);
    trigger.focus();
  });
  root.addEventListener('focusin', ({ target }) => {
    if (!panel.hidden && !trigger.contains(target) && !panel.contains(target)) setOpen(false);
  });
  root.addEventListener('click', ({ target }) => {
    if (panel.hidden || trigger.contains(target)) return;
    setOpen(false);
    if (panel.contains(target)) trigger.focus();
  });
  return setOpen;
}

// Giữ nguyên danh sách khi chỉ di chuyển vật trong khung 3D.
export function showPicker(picker, objects, selectedId) {
  picker.parentElement.hidden = objects.length === 0;
  const labels = objects.map((item) => getCategoryLabel(item.category) + ' (' + item.id + ')');
  if (picker.options.length !== objects.length + 1 ||
      objects.some(({ id }, i) => picker.options[i + 1].value !== id ||
        picker.options[i + 1].text !== labels[i])) {
    picker.replaceChildren(new Option('Chưa chọn', ''),
      ...objects.map((item, i) => new Option(labels[i], item.id)));
  }
  picker.value = selectedId ?? '';
}
