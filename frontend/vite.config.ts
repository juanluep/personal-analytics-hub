import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Puerto 3000 (APP_BASE_URL del .env.example) y proxy al backend.
// PAH_API_PORT permite apuntar a otra instancia (los E2E usan la 8902 para
// no chocar con la API local del panel, que vive en 8901).
const backendPort = process.env.PAH_API_PORT ?? '8901'
const proxyTarget = `http://127.0.0.1:${backendPort}`
const uiPort = Number(process.env.PAH_UI_PORT ?? 3000)
const proxy = {
  '/api': proxyTarget,
  '/health': proxyTarget,
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: uiPort,
    strictPort: true,
    host: '127.0.0.1',
    proxy,
  },
  // E2E y pruebas offline contra el build de producción (assets cacheables)
  preview: {
    port: uiPort,
    strictPort: true,
    host: '127.0.0.1',
    proxy,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['./src/setupTests.ts'],
  },
})
