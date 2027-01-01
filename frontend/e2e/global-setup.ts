import { execSync } from 'node:child_process'

/** Semilla de la BD de pruebas antes de levantar los servidores E2E. */
export default function globalSetup(): void {
  execSync('uv run --directory ../backend python scripts/seed_e2e.py', {
    stdio: 'inherit',
  })
}
