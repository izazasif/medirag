import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// /api/* is forwarded to FastAPI on :8000, so no CORS setup is needed in dev.
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
