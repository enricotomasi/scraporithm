import { defineConfig } from 'vite';

const backend = process.env.SCRAP_BACKEND ?? 'http://127.0.0.1:8765';
export default defineConfig({
  server: {
    port: 3000,
    strictPort: true,
    proxy: {
      '/api': { target: backend },
      '/ws': { target: backend, ws: true }
    }
  }
});
