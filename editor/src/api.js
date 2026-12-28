import { apiFetch } from './private-api.js';
async function requestJson(url, options = {}, fetchImpl = apiFetch) {
  const response = await fetchImpl(url, options);
  const body = await response.json().catch(() => {
    throw new Error('Không nhận được dữ liệu từ API. Hãy chạy máy chủ office3d.web.');
  });
  if (!response.ok) {
    throw new Error(body.error || body.message || `Yêu cầu thất bại (${response.status})`);
  }
  return body;
}

function jobUrl(jobId) {
  return `/api/jobs/${encodeURIComponent(jobId)}`;
}

export function jobFileUrl(jobId, filename) {
  return `${jobUrl(jobId)}/files/${encodeURIComponent(filename)}`;
}

export function createDemoJob(fetchImpl = apiFetch) {
  return requestJson('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ demo: true }),
  }, fetchImpl);
}

export function createUploadJob(files, fetchImpl = apiFetch, up) {
  const body = new FormData();
  for (const file of files) body.append('files', file, file.name);
  const url = up ? '/api/jobs?up=' + encodeURIComponent(up) : '/api/jobs';
  return requestJson(url, { method: 'POST', body }, fetchImpl);
}

export function getJob(jobId, fetchImpl = apiFetch) {
  return requestJson(jobUrl(jobId), {}, fetchImpl);
}

export function getJobLayout(jobId, fetchImpl = apiFetch) {
  return requestJson(`${jobUrl(jobId)}/layout.json`, {}, fetchImpl);
}

export function isJobPending(job) {
  return job.status === 'queued' || job.status === 'processing';
}

// Hỏi trạng thái tới khi job dừng; gọi `onUpdate` sau mỗi lần hỏi, trả về job cuối cùng.
export async function watchJob(jobId, onUpdate, { fetchImpl = apiFetch, intervalMs = 1000 } = {}) {
  for (;;) {
    const job = await getJob(jobId, fetchImpl);
    onUpdate(job);
    if (!isJobPending(job)) return job;
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

export function createPlyBatch(files, up, engine, fetchImpl = apiFetch) {
  const body = new FormData();
  for (const file of files) body.append('files', file, file.name);
  const query = new URLSearchParams({ engine, up });
  return requestJson('/api/ply-batches?' + query, {
    method: 'POST', headers: { 'X-Office3D': 'batch' }, body,
  }, fetchImpl);
}
