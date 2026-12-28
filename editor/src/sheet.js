// Bàn vẽ phóng quanh vị trí con trỏ. Thu phóng không thay đổi số đo và tệp tải về.
export function createSheet(root, getModel = () => null) {
  const image = root.querySelector('#plan-image');
  const sheet = root.querySelector('#sheet');
  const pointers = new Map();
  let x = 0, y = 0, zoom = 1;

  function draw() {
    const maxX = Math.max(0, (sheet.clientWidth + image.clientWidth * zoom) / 2 - 50);
    const maxY = Math.max(0, (sheet.clientHeight + image.clientHeight * zoom) / 2 - 50);
    x = Math.max(-maxX, Math.min(x, maxX));
    y = Math.max(-maxY, Math.min(y, maxY));
    image.style.transform = `translate(${x}px, ${y}px) scale(${zoom})`;
    root.querySelector('#zoom-value').textContent = Math.round(zoom * 100) + '%';
  }
  function change(multiplier, dx = 0, dy = 0) {
    const next = Math.min(6, Math.max(0.4, zoom * multiplier));
    x = dx + (x - dx) * next / zoom;
    y = dy + (y - dy) * next / zoom;
    zoom = next;
    draw();
  }
  function fit() {
    zoom = 1;
    x = y = 0;
    draw();
  }
  root.querySelector('#fit').onclick = () => {
    const model = getModel();
    if (model) model.frameRoom(model.frame.room);
    else fit();
  };
  function step(factor) {
    const model = getModel();
    if (model) model.zoom(1 / factor);
    else change(factor);
  }
  root.querySelector('#plus').onclick = () => step(1.25);
  root.querySelector('#minus').onclick = () => step(0.8);
  sheet.tabIndex = 0;
  sheet.setAttribute('role', 'group');
  sheet.setAttribute('aria-label',
    'Mặt bằng 2D. Dùng phím mũi tên để dịch, cộng và trừ để thu phóng, Home để vừa khung.');
  sheet.addEventListener('keydown', (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    switch (event.key) {
      case 'ArrowLeft': x -= 40; break;
      case 'ArrowRight': x += 40; break;
      case 'ArrowUp': y -= 40; break;
      case 'ArrowDown': y += 40; break;
      case '+': case '=': change(1.25); break;
      case '-': change(0.8); break;
      case 'Home': fit(); break;
      default: return;
    }
    event.preventDefault();
    draw();
  });
  sheet.addEventListener('wheel', (event) => {
    if (event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    const b = sheet.getBoundingClientRect();
    change(event.deltaY < 0 ? 1.1 : 1 / 1.1,
      event.clientX - b.left - b.width / 2, event.clientY - b.top - b.height / 2);
  }, { passive: false });
  sheet.onpointerdown = (event) => {
    if (pointers.size >= 2) return;
    sheet.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, event);
  };
  sheet.onlostpointercapture = (event) => pointers.delete(event.pointerId);
  sheet.onpointermove = (event) => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    pointers.set(event.pointerId, event);
    const other = [...pointers.values()].find((p) => p.pointerId !== event.pointerId);
    x += (event.clientX - previous.clientX) / pointers.size;
    y += (event.clientY - previous.clientY) / pointers.size;
    if (!other) return draw();
    const distance = (p) => Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY);
    const b = sheet.getBoundingClientRect();
    change(distance(event) / Math.max(1, distance(previous)),
      (event.clientX + other.clientX - b.width) / 2 - b.left,
      (event.clientY + other.clientY - b.height) / 2 - b.top);
  };
  return (url, name) => {
    for (const id of ['sheet', 'zoom', 'plan-badge']) root.querySelector('#' + id).hidden = !url;
    if (url) {
      image.src = url;
      image.alt = name;
      root.querySelector('#plan-name').textContent = name;
      fit();
    } else {
      image.removeAttribute('src');
    }
  };
}
