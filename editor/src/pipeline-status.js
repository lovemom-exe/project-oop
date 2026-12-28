// Tiến trình 5 bước hiển thị ở cột trái, suy từ trạng thái job của backend.

export const STAGES = ['survey', 'reconstruct', 'layout', 'review', 'export'];

// Trạng thái job -> số bước đã xong. Trạng thái khác (idle, queued, failed) chưa xong bước nào.
const COMPLETED_STAGES = { requires_gpu: 1, processing: 1, completed: STAGES.length };

export function pipelineProgress(status) {
  const completed = COMPLETED_STAGES[status] ?? 0;
  const current = status === 'requires_gpu' ? 'requires_gpu' : 'active';
  return {
    percent: Math.round((completed / STAGES.length) * 100),
    states: STAGES.map((_, index) => {
      if (index < completed) return 'done';
      return index === completed ? current : 'pending';
    }),
  };
}

export function renderPipelineStatus(status, root = document) {
  const states = status?.stages
    ? STAGES.map((id) => status.stages.find((stage) => stage.id === id)?.state ?? 'pending')
    : pipelineProgress(status).states;
  const percent = Math.round(100 * states.filter((s) => s === 'done').length / STAGES.length);
  STAGES.forEach((stage, index) => {
    root.querySelector(`[data-stage="${stage}"]`).dataset.state = states[index];
  });
  root.getElementById('progress-percent').textContent = `${percent}%`;
  root.getElementById('progress-value').style.width = `${percent}%`;
}
