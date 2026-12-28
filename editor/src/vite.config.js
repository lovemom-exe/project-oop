import { createReadStream, existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';

// Chỉ đưa bản quét S3DIS vào bản chạy thử trên máy.
export function scanSamples(base = resolve('../outputs/demo-3-phong/2-Ket-qua')) {
  const files = new Map();
  const rooms = [];
  const artifacts = ['layout.json', 'section.svg', 'floorplan.svg', 'floorplan.png',
    'scan.glb', 'scene.glb'];
  for (const number of [9, 15, 7]) {
    const id = 'office_' + number;
    const dir = resolve(base, id);
    if (!artifacts.every((key) => existsSync(resolve(dir, key)))) continue;
    const urls = {};
    for (const key of artifacts) {
      const url = '/local-samples/' + id + '/' + key;
      files.set(url, resolve(dir, key));
      urls[key] = url;
    }
    const layout = JSON.parse(readFileSync(resolve(dir, 'layout.json'), 'utf8'));
    rooms.push({ name: 'Office ' + number, layout, artifact_urls: urls });
  }
  return {
    name: 'local-scan-samples',
    config: () => ({ define: { 'import.meta.env.OFFICE_SAMPLES': JSON.stringify(rooms) } }),
    configureServer(server) {
      const types = { glb: 'model/gltf-binary', json: 'application/json',
        png: 'image/png', svg: 'image/svg+xml' };
      server.middlewares.use((req, res, next) => {
        const path = files.get(req.url);
        if (!path) return next();
        res.setHeader('Content-Type', types[path.split('.').at(-1)]);
        createReadStream(path).on('error', next).pipe(res);
      });
    },
    generateBundle() {
      for (const [url, path] of files) {
        this.emitFile({ type: 'asset', fileName: url.slice(1), source: readFileSync(path) });
      }
    },
  };
}

export default defineConfig(({ mode }) => {
  const local = mode === 'api';
  return {
    plugins: ['api', 'static', 'development'].includes(mode) ? [scanSamples()] : [],
    resolve: { dedupe: ['three'] },
    publicDir: local ? 'public' : false,
    build: {
      emptyOutDir: true,
      rolldownOptions: {
        input: ['index.html', 'src/planner/index.html', ...(local ? ['src/studio.html'] : [])],
      },
    },
  };
});
