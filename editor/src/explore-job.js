import { apiFetch } from './private-api.js';
// Chọn đường xử lý trước khi gửi dữ liệu, kể cả khi kéo thả ngoài hộp chọn tệp.
import { fileKind } from './files.js';
import {
  createPlyBatch, createUploadJob, getJob, getJobLayout, isJobPending, watchJob,
} from './api.js';

// Khôi phục phiên từ URL mà không gửi lại tệp hoặc tạo lượt Kaggle mới.
export function savedSession(query) {
  const rooms = query.get('rooms');
  const job = query.get('job');
  const model = query.get('view') === '3d';
  if (/^[a-f0-9]{16}(,[a-f0-9]{16}){0,2}$/.test(rooms)) {
    return { saved: rooms.split(','), model };
  }
  if (/^[a-f0-9]{16}$/.test(job)) return { saved: job, model };
  return null;
}

export function inputKind(files, local) {
  const kind = fileKind(files[0].name);
  const batch = local && files.every((file) => fileKind(file.name) === 'PLY');
  if (batch && files.length > 3) throw new Error('Mỗi lượt chọn tối đa 3 tệp PLY.');
  if (!batch && files.length > 1 && files.some((file) => fileKind(file.name) !== 'ẢNH')) {
    throw new Error('Chọn một tệp hoặc một nhóm ảnh của cùng một phòng.');
  }
  if (kind === 'KHÁC') throw new Error('Định dạng chưa hỗ trợ. Hãy chọn PLY hoặc JSON.');
  if (local && files.reduce((sum, file) => sum + file.size, 0) >= 512 * 1024 ** 2) {
    throw new Error('Tổng dung lượng phải dưới 512 MB.');
  }
  if (!local && kind === 'ZIP') {
    throw new Error('Hãy giải nén và chọn layout.json. Bản cục bộ mở được ZIP kết quả.');
  }
  return kind;
}

export async function openJob({ files, saved, local, up }, stage) {
  const kind = saved ? 'saved' : inputKind(files, local);
  if (kind === 'PLY' && files.length > 1) throw new Error('Hãy mở theo nhóm PLY.');
  const gpu = kind === 'ẢNH' || kind === 'VIDEO';
  if (gpu && !local) return { status: 'requires_gpu' };
  stage({
    saved: 'Đang mở lại phiên làm việc…',
    PLY: 'Đang đọc điểm quét và dựng mặt bằng…',
    JSON: 'Đang kiểm tra bố trí phòng…',
    ZIP: 'Đang kiểm tra gói kết quả…',
  }[kind] ?? 'Đang lưu dữ liệu trên máy cục bộ…');
  if (!local) {
    const { openLocal } = await import('./web-job.js');
    return openLocal(files[0], up);
  }
  let job = saved ? await getJob(saved)
    : await createUploadJob(files, apiFetch, kind === 'PLY' ? up : undefined);
  if (isJobPending(job)) job = await watchJob(job.id, (state) => stage(state.message));
  if (job.status === 'requires_gpu') return job;
  if (job.status !== 'completed') throw new Error(job.message || 'Không dựng được mặt bằng.');
  stage('Đang tải hình học của phòng…');
  job.layout = await getJobLayout(job.id);
  return job;
}

// Lưu mã phiên ngay sau khi nhận tệp để tải lại trang mà không gửi lần nữa.
export async function openBatch({ files, ids, up, engine }, stage, onCreated) {
  if (!ids) {
    if (inputKind(files, true) !== 'PLY') throw new Error('Cần chọn tệp PLY.');
    stage('Đang tiếp nhận ' + files.length + ' tệp PLY…');
    ({ ids } = await createPlyBatch(files, up, engine));
    onCreated(ids);
  }
  const jobs = await Promise.all(ids.map((id) => watchJob(id, (job) => {
    if (job.status === 'processing') stage(job.message);
  })));
  const complete = jobs.filter((job) => job.status === 'completed');
  if (!complete.length) throw new Error(jobs[0].message || 'Không dựng được phòng.');
  stage('Đang mở kết quả 2D và 3D…');
  const rooms = await Promise.all(complete.map(async (job) => ({
    ...job, name: job.files[0].original_name, layout: await getJobLayout(job.id),
  })));
  const failed = jobs.filter((job) => job.status !== 'completed');
  return { rooms, failed: failed.map((job) => job.files[0].original_name) };
}
