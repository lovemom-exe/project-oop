// Hàng đợi file người dùng đã chọn và cách hiển thị chúng.

const KINDS = {
  VIDEO: ['mp4', 'mov', 'm4v', 'avi', 'mkv'],
  'ẢNH': ['jpg', 'jpeg', 'png', 'webp'],
  ZIP: ['zip'],
  PLY: ['ply'],
};

export function fileKind(name) {
  const extension = name.split('.').pop().toLowerCase();
  const match = Object.entries(KINDS).find(([, extensions]) => extensions.includes(extension));
  return match ? match[0] : 'JSON';
}

export function readableSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export class FileQueue {
  #files = new Map();

  get files() {
    return [...this.#files.values()];
  }

  get size() {
    return this.#files.size;
  }

  // File trùng tên, kích thước và thời điểm sửa chỉ giữ một bản.
  add(files) {
    for (const file of files) {
      this.#files.set(`${file.name}:${file.size}:${file.lastModified}`, file);
    }
  }

  clear() {
    this.#files.clear();
  }

  // layout.json đứng một mình thì mở ngay trong trình duyệt, không cần backend.
  get singleLayout() {
    const [first] = this.files;
    return this.size === 1 && first.name.toLowerCase().endsWith('.json') ? first : null;
  }
}

export function downloadText(text, filename, contentType) {
  const url = URL.createObjectURL(new Blob([text], { type: contentType }));
  const link = Object.assign(document.createElement('a'), { href: url, download: filename });
  link.click();
  URL.revokeObjectURL(url);
}
