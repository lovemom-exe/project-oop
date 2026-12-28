// Một giao diện tại tên miền gốc. Liên kết Studio cũ vẫn mở đúng ứng dụng.
import { build } from 'vite';
import { resolve } from 'node:path';
import { mkdir, rename, writeFile } from 'node:fs/promises';

const base = '../outputs/production';
const output = base + '/deploy/.vercel/output';
const target = output + '/static';
await mkdir(output, { recursive: true });
try {
  await rename(target, base + '/static-' + Date.now());
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
// Biên dịch riêng để gói phát hành không chứa bản quét cục bộ.
await build({
  mode: 'production',
  configFile: 'src/vite.config.js',
  build: { outDir: resolve(target) },
});

const policy = [
  "default-src 'self'", "connect-src 'self' blob:", "img-src 'self' data: blob:",
  "style-src 'self' 'unsafe-inline'", "object-src 'none'", "base-uri 'none'",
  "frame-ancestors 'none'", "form-action 'none'",
].join('; ');
const routes = [
  { src: '/studio/?', status: 307, headers: { Location: '/' } },
  { src: '/(.*)', headers: { 'Content-Security-Policy': policy }, continue: true },
  { handle: 'filesystem' },
];
await writeFile(output + '/config.json', JSON.stringify({ version: 3, routes }, null, 2));
