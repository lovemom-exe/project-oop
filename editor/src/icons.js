// Biểu tượng nét đơn, dùng chung cho thanh công cụ và bảng nhập.
const paths = {
  folder: 'M2 19V5a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v2H6L2 20h17l3-10',
  cloud: 'M7 18a5 5 0 0 1-1-10 7 7 0 0 1 13 1 4.6 4.6 0 0 1-1 9M12 22V10m-4 4 4-4 4 4',
  chair: 'M5 11V6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v5M3 10v7h18v-7M3 14h18M6 17v4m12-4v4',
  settings: 'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zM13 10h4v4h-4zM7 16h4v4H7z',
  shield: 'm12 2 9 4v6q-1 7-9 10-8-3-9-10V6zM8 12l3 3 5-6',
  check: 'm4 13 5 5L20 6',
  undo: 'M9 5 3 11l6 6M3 11h12q6 0 6 8',
  redo: 'm15 5 6 6-6 6m6-6H9q-6 0-6 8',
  move: 'M12 2v20M2 12h20M9 5l3-3 3 3m-6 14 3 3 3-3M5 9l-3 3 3 3m14-6 3 3-3 3',
  rotate: 'M3 4v6h6M3 10a9 9 0 1 1 1 7',
  copy: 'M9 9h12v12H9zM5 15H3V3h12v2',
  trash: 'M3 6h18m-13 0V3h8v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
  area: 'M3 3h18v18H3zM8 8h4m-4 0v4m8 4v-4m0 4h-4M8 8l8 8',
  height: 'M4 3h16M4 21h16M12 6v12M9 9l3-3 3 3m-6 6 3 3 3-3',
  upload: 'M12 16V3m-5 5 5-5 5 5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
  download: 'M12 3v13m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3',
  paper: 'M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h5',
  files: 'M7 3h13v14H7zM4 7v14h12',
  plus: 'M5 12h14M12 5v14',
  minus: 'M5 12h14',
  close: 'M6 6l12 12M18 6 6 18',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  down: 'M6 9l6 6 6-6',
  layout: 'M3 3h18v18H3zM3 13h7V3m5 10h6m-7 3v5',
  cube: 'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5m-9 5v10',
  fit: 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
  ruler: 'M3 15 15 3l6 6L9 21zM7 11l3 3m0-6 2 2m1-5 3 3',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2.2q-2 1-2 2.8m0 3v.1',
  book: 'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
};

export function fillIcons(root) {
  for (const i of root.querySelectorAll('[data-icon]')) {
    i.setAttribute('aria-hidden', 'true');
    i.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
      stroke-linecap="round" stroke-linejoin="round"><path d="${paths[i.dataset.icon]}"/></svg>`;
  }
}
fillIcons(document);
