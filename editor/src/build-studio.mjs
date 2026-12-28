import { build } from 'vite';
import { resolve } from 'node:path';

const local = process.argv.includes('--local');
await build({
  configFile: 'src/vite.config.js',
  mode: local ? 'api' : 'static',
  build: { outDir: resolve(local ? 'dist' : '../outputs/production/studio') },
});
