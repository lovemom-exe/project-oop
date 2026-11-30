import { defineConfig } from 'vite';

// Chuyển tiếp /api sang máy chủ Python khi chạy thử trên máy phát triển.
export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
