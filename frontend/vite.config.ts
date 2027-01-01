import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Puerto 3000 (APP_BASE_URL del .env.example) y proxy al backend en :8901:
// mismo origen en desarrollo como en producción detrás del proxy (docs/deployment.md).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3000,
    strictPort: true,
    host: '127.0.0.1',
    proxy: {
      '/api': 'http://127.0.0.1:8901',
      '/health': 'http://127.0.0.1:8901',
    },
  },
  // E2E y pruebas offline contra el build de producción (assets cacheables)
  preview: {
    port: 3000,
    strictPort: true,
    host: '127.0.0.1',
    proxy: {
      '/api': 'http://127.0.0.1:8901',
      '/health': 'http://127.0.0.1:8901',
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['./src/setupTests.ts'],
  },
})
