// Khóa nhóm chỉ dùng lúc đăng nhập. Mỗi tab giữ một phiên có hạn dùng.
const enabled = import.meta.env?.MODE === 'production' &&
  location.origin === 'https://project-oop.vercel.app';
const storageKey = 'office3d.session';
const session = enabled && JSON.parse(sessionStorage.getItem(storageKey) || 'null');
export const connected = Boolean(session && session.until > Date.now());
const el = id => document.getElementById(id);

export async function apiFetch(path, options = {}) {
  if (!connected) return fetch(path, options);
  if (typeof path !== 'string' || !path.startsWith('/api/')) {
    throw new Error('Đường dẫn API không hợp lệ.');
  }
  // Chia nhỏ yêu cầu multipart để chuyển cả bản quét lớn qua proxy.
  if (options.body instanceof FormData) {
    const chunkSize = 3 * 1024 * 1024;
    const multipart = new Response(options.body);
    const payload = await multipart.blob();
    if (payload.size > chunkSize) {
      const id = crypto.randomUUID();
      const headers = new Headers(options.headers);
      headers.set('X-Upload-Type', multipart.headers.get('Content-Type'));
      for (let offset = 0; offset < payload.size; offset += chunkSize) {
        headers.set('X-Upload-Part', id + ' ' + offset + '/' + payload.size);
        const part = 1 + offset / chunkSize;
        el('stage').textContent = `Đang gửi phần ${part}/${Math.ceil(payload.size / chunkSize)}…`;
        const body = payload.slice(offset, offset + chunkSize, 'application/octet-stream');
        const response = await apiFetch(path, { ...options, headers, body });
        if (!response.ok || offset + chunkSize >= payload.size) return response;
      }
    }
  }
  const headers = new Headers(options.headers);
  headers.set('Authorization', 'Bearer ' + session.token);
  const res = await fetch(path, {
    ...options, headers, credentials: 'omit', redirect: 'error', referrerPolicy: 'origin',
  });
  if (res.status === 401) {
    sessionStorage.removeItem(storageKey);
    el('access').showModal();
    throw new Error('Phiên đã hết hạn. Vui lòng đăng nhập lại.');
  }
  return res;
}

export function bindAccess() {
  if (!enabled) return;
  const button = el('access-toggle');
  const dialog = el('access');
  const form = el('access-form');
  const field = el('access-key');
  const status = el('access-status');
  button.hidden = false;
  if (connected) {
    button.textContent = 'Đăng xuất';
    el('engine').querySelector('[value="local"]').textContent = 'Máy chủ Python';
    el('formats').textContent = 'Máy chủ nhóm · PLY, JSON, ZIP, ảnh hoặc video';
  }
  button.onclick = async () => {
    if (!connected) return dialog.showModal();
    button.disabled = true;
    try {
      await apiFetch('/api/logout', { method: 'POST', signal: AbortSignal.timeout(5000) });
    } finally {
      sessionStorage.removeItem(storageKey);
      location.replace('/');
    }
  };
  el('access-close').onclick = () => dialog.close();
  dialog.onclose = () => { field.value = ''; status.textContent = ''; };
  form.onsubmit = async event => {
    event.preventDefault();
    const body = field.value.trim();
    field.value = '';
    el('access-submit').disabled = true;
    status.textContent = 'Đang kết nối…';
    try {
      const res = await fetch('/api/login', {
        method: 'POST', body, credentials: 'omit', redirect: 'error',
        referrerPolicy: 'origin', signal: AbortSignal.timeout(15000),
      });
      const data = await res.json();
      if (!res.ok || !data.token) {
        status.textContent = data.error || 'Không đăng nhập được.';
        return;
      }
      sessionStorage.setItem(storageKey, JSON.stringify({
        token: data.token, until: Date.now() + data.ttl * 1000,
      }));
      location.reload();
    } catch {
      status.textContent = 'Không kết nối được máy chủ. Bạn vẫn có thể xem phòng trên trình duyệt.';
    } finally {
      el('access-submit').disabled = false;
    }
  };
  if (!connected && /[?&](job|rooms)=/.test(location.search)) dialog.showModal();
}

export async function privateFile(url) {
  if (!connected || !url?.startsWith('/api/')) return url;
  const res = await apiFetch(url);
  if (!res.ok) throw new Error('Không tải được tệp của phiên.');
  return URL.createObjectURL(await res.blob());
}

export function protectDownload(link, onError) {
  const path = link.getAttribute('href');
  if (connected && path?.startsWith('/api/')) {
    link.removeAttribute('href');
    link.href = '#';
    link.onclick = async event => {
      event.preventDefault();
      try {
        const href = await privateFile(path);
        Object.assign(document.createElement('a'), { href, download: link.download }).click();
        setTimeout(() => URL.revokeObjectURL(href), 30000);
      } catch (error) {
        onError(error.message);
      }
    };
  }
  return link;
}
