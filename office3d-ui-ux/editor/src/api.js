// Giao tiếp với REST API `/api/...` của máy chủ Python; tự chuyển sang chế độ trình duyệt khi offline.

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      ...(options.body && !(options.body instanceof FormData) && !(options.body instanceof Blob)
        ? { 'Content-Type': 'application/json' }
        : {}),
      ...(options.headers ?? {}),
    },
  });
  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { error: text };
    }
  }
  if (!response.ok) {
    throw new Error(payload?.error || `Lỗi máy chủ (${response.status})`);
  }
  return payload;
}

export const api = {
  async health() {
    try {
      return await requestJson('/api/health');
    } catch {
      return { ok: false, offline: true };
    }
  },

  listScenes() {
    return requestJson('/api/scenes');
  },

  createScene(name) {
    return requestJson('/api/scenes', {
      method: 'POST',
      body: JSON.stringify({ name }),
    });
  },

  deleteScene(sceneId) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}`, {
      method: 'DELETE',
    });
  },

  async uploadFiles(sceneId, files, { clearFrames = false } = {}) {
    const results = [];
    for (let i = 0; i < files.length; i += 1) {
      const file = files[i];
      const qs = clearFrames && i === 0 ? '?clear_frames=1' : '';
      const res = await requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/upload${qs}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/octet-stream',
          'X-Filename': encodeURIComponent(file.name),
        },
        body: file,
      });
      results.push(res);
    }
    return results.at(-1) ?? null;
  },

  extractFrames(sceneId, params) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/frames`, {
      method: 'POST',
      body: JSON.stringify(params),
    });
  },

  deleteVideo(sceneId, { clearFrames = false } = {}) {
    const qs = clearFrames ? '?clear_frames=1' : '';
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/video${qs}`, {
      method: 'DELETE',
    });
  },

  deleteFrames(sceneId) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/frames`, {
      method: 'DELETE',
    });
  },

  scanMarkers(sceneId) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/detect-markers`, {
      method: 'POST',
    });
  },

  generateSynthetic(sceneId, params) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/synth`, {
      method: 'POST',
      body: JSON.stringify(params),
    });
  },

  buildScene(sceneId, layoutMode = 'box') {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/build`, {
      method: 'POST',
      body: JSON.stringify({ layout: layoutMode }),
    });
  },

  reconstructScene(sceneId, params = {}) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/reconstruct`, {
      method: 'POST',
      body: JSON.stringify(params),
    });
  },

  getLayout(sceneId) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/layout`);
  },

  saveLayout(sceneId, layout) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/layout`, {
      method: 'PUT',
      body: JSON.stringify(layout),
    });
  },

  getPointCloud(sceneId, maxPoints = 12000) {
    return requestJson(
      `/api/scenes/${encodeURIComponent(sceneId)}/pointcloud?max_points=${maxPoints}`,
    );
  },

  evaluateScene(sceneId) {
    return requestJson(`/api/scenes/${encodeURIComponent(sceneId)}/evaluate`, {
      method: 'POST',
    });
  },

  markerUrl(markerId, sideMm = 150, dpi = 300) {
    return `/api/markers/${markerId}.png?side_mm=${sideMm}&dpi=${dpi}`;
  },
};
