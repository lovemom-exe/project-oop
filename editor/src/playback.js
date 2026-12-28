// Chỉ hẹn bước mới sau khi máy chủ trả lời. Mỗi lần dừng vô hiệu lịch cũ.
export function createPlayback(step, delay, update, clock = globalThis) {
  let timer = null;
  let running = false;
  let generation = 0;

  function pause() {
    generation++;
    if (timer !== null) clock.clearTimeout(timer);
    timer = null;
    running = false;
    update(false);
  }

  function schedule() {
    const id = generation;
    timer = clock.setTimeout(async () => {
      if (id !== generation) return;
      timer = null;
      const more = await step();
      if (id !== generation) return;
      if (more) schedule();
      else pause();
    }, delay());
  }

  function play() {
    if (running) return;
    running = true;
    update(true);
    schedule();
  }

  function retime() {
    if (timer === null) return;
    clock.clearTimeout(timer);
    generation++;
    schedule();
  }

  return { play, pause, retime, get running() { return running; } };
}
