import { defineConfig } from '@playwright/test'

/**
 * E2E de PAH (fase 5): backend + frontend reales contra la BD de pruebas
 * aislada (personal_analytics_test), sembrada con datos sintéticos.
 * Requiere el PostgreSQL desechable de compose.dev.yaml activo.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  globalSetup: './e2e/global-setup.ts',
  use: {
    baseURL: 'http://127.0.0.1:3100',
  },
  webServer: [
    {
      command:
        'DB_NAME=personal_analytics_test uv run --directory ../backend uvicorn app.main:app --port 8902',
      url: 'http://127.0.0.1:8902/health/live',
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npm run build && PAH_API_PORT=8902 PAH_UI_PORT=3100 npx vite preview --bypass-lock',
      url: 'http://127.0.0.1:3100',
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
})
