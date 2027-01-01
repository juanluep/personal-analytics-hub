import { expect, test } from '@playwright/test'

/**
 * E2E de PAH (fase 5): T23 (sin sesión no hay datos), bandeja y T25
 * (offline sin datos privados en caché).
 */

const USERNAME = 'juanlu'
const PASSWORD = 'correcto-caballo-13'

test('T23: sin sesión no se muestra ningún dato privado', async ({ page }) => {
  await page.goto('/')
  // El guardián redirige al login: la URL acaba en /login
  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByRole('form', { name: 'Iniciar sesión' })).toBeVisible()
  // Nada de contenido privado en el DOM
  const body = await page.textContent('body')
  expect(body).not.toContain('Confirmadas')
  expect(body).not.toContain('kWh')
})

test('login y bandeja de visitas funcionan de extremo a extremo', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login/)

  await page.getByLabel('Usuario').fill(USERNAME)
  await page.getByLabel('Contraseña').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()

  // Tras el login, el panel carga con datos sembrados
  await expect(page.getByText('Personal Analytics')).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible()

  // Bandeja de visitas: filtro pendientes vacío; confirmadas con datos sembrados
  await page.getByRole('link', { name: 'Visitas' }).click()
  await expect(page.getByText(/Sin visitas pendientes/i)).toBeVisible()
  await page.getByRole('button', { name: 'Confirmadas' }).click()
  await expect(page.getByText(/12:44/i).or(page.getByText(/Sin visitas confirmadas/i))).toBeVisible()
})

test('T25: offline muestra aviso y ninguna respuesta privada queda en caché', async ({ page, context }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login/)
  await page.getByLabel('Usuario').fill(USERNAME)
  await page.getByLabel('Contraseña').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible()

  // Espera al service worker activo
  const swReady = await page.evaluate(async () => {
    if (!('serviceWorker' in navigator)) return 'unsupported'
    const registration = await navigator.serviceWorker.ready
    return registration.active ? 'active' : 'none'
  })
  expect(['active', 'unsupported']).toContain(swReady)

  // Recarga en línea: ahora el SW controla la página y cachea los assets
  // públicos (stale-while-revalidate). Sin este paso no hay PWA offline real.
  await page.reload()
  await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible()

  // Inspección de cachés: ninguna entrada privada de /api ni /health
  const cacheReport = await page.evaluate(async () => {
    const names = await caches.keys()
    const offending: string[] = []
    for (const name of names) {
      const cache = await caches.open(name)
      for (const request of await cache.keys()) {
        if (request.url.includes('/api/') || request.url.includes('/health')) {
          offending.push(request.url)
        }
      }
    }
    return { names, offending }
  })
  expect(cacheReport.offending).toEqual([])

  // Sin conexión: aviso claro, nunca datos ficticios
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByTestId('offline-banner')).toBeVisible()
  await context.setOffline(false)
})
