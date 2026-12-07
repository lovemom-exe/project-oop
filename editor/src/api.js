async function requestJson(url, options = {}, fetchImpl = fetch) {
  const response = await fetchImpl(url, options);
  const body = await response.json();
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

export function createDemoJob(fetchImpl = fetch) {
  return requestJson('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ demo: true }),
  }, fetchImpl);
}

export function createUploadJob(files, fetchImpl = fetch) {
  const body = new FormData();
  for (const file of files) body.append('files', file, file.name);
  return requestJson('/api/jobs', { method: 'POST', body }, fetchImpl);
}

export function getJob(jobId, fetchImpl = fetch) {
  return requestJson(jobUrl(jobId), {}, fetchImpl);
}

export function getJobLayout(jobId, fetchImpl = fetch) {
  return requestJson(`${jobUrl(jobId)}/layout.json`, {}, fetchImpl);
}

export function isJobPending(job) {
  return job.status === 'queued' || job.status === 'processing';
}

// Hỏi trạng thái tới khi job dừng; gọi `onUpdate` sau mỗi lần hỏi, trả về job cuối cùng.
export async function watchJob(jobId, onUpdate, { fetchImpl = fetch, intervalMs = 1000 } = {}) {
  for (;;) {
    const job = await getJob(jobId, fetchImpl);
    onUpdate(job);
    if (!isJobPending(job)) return job;
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}
