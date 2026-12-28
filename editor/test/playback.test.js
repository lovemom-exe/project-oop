import assert from 'node:assert/strict';
import test from 'node:test';
import { createPlayback } from '../src/playback.js';
import { buildOverlaySvg } from '../src/experiment.js';

function setup(step) {
  const tasks = new Map();
  let id = 0;
  const clock = {
    setTimeout(fn, delay) { tasks.set(++id, { fn, delay }); return id; },
    clearTimeout(key) { tasks.delete(key); },
  };
  let delay = 500;
  const player = createPlayback(step, () => delay, () => {}, clock);
  return {
    player, tasks,
    speed(ms) { delay = ms; player.retime(); },
    tick() {
      const [key, task] = tasks.entries().next().value;
      tasks.delete(key);
      return task.fn();
    },
  };
}

test('Chạy hai lần chỉ hẹn một bước và dừng khi hết dữ liệu', async () => {
  const { player, tasks, tick } = setup(async () => false);
  player.play();
  player.play();
  assert.equal(tasks.size, 1);
  await tick();
  assert.equal(player.running, false);
  assert.equal(tasks.size, 0);
});

test('Tạm dừng rồi tiếp tục từ bước kế tiếp', async () => {
  let n = 0;
  const { player, tasks, tick } = setup(async () => ++n < 3);
  player.play();
  await tick();
  player.pause();
  assert.equal(tasks.size, 0);
  player.play();
  await tick();
  assert.equal(n, 2);
});

test('Đổi tốc độ thay lịch cũ, không nhân đôi số bước', () => {
  const { player, tasks, speed } = setup(async () => true);
  player.play();
  speed(125);
  assert.deepEqual([...tasks.values()].map(t => t.delay), [125]);
});

test('Phản hồi muộn sau đặt lại không khởi động phiên cũ', async () => {
  let finish;
  const { player, tasks, tick } = setup(() => new Promise(resolve => { finish = resolve; }));
  player.play();
  const pending = tick();
  player.pause();
  player.play();
  finish(false);
  await pending;
  assert.equal(player.running, true);
  assert.equal(tasks.size, 1);
});

test('Chờ máy chủ trả lời trước khi hẹn tiếp kể cả khi thay tốc độ', async () => {
  let finish;
  const { player, tasks, tick, speed } = setup(() => new Promise(resolve => { finish = resolve; }));
  player.play();
  const pending = tick();
  speed(250);
  assert.equal(tasks.size, 0);
  finish(true);
  await pending;
  assert.equal([...tasks.values()][0].delay, 250);
});

test('Lưới theo mét hiển thị được cả phòng dịch khỏi gốc', () => {
  const svg = buildOverlaySvg({ previewXY: [[2, -3], [7, 1]], overlayLayers: [] });
  assert.match(svg, />X \(m\)</);
  assert.match(svg, />Y \(m\)</);
  assert.match(svg, />-2</);
  assert.doesNotMatch(svg, /NaN|Infinity/);
});
