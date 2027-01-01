/* Service worker de PAH (fase 5, docs/dashboard.md).
 *
 * Reglas de privacidad (T25):
 * - NUNCA intercepta ni cachea /api/* ni /health: las respuestas privadas
 *   (sesión, ubicaciones, informes) no deben quedar en caché del navegador.
 * - Precache mínimo del shell; el resto de estáticos usa
 *   stale-while-revalidate con actualización en segundo plano.
 * - Sin conexión, la propia aplicación muestra el aviso; el SW no fabrica
 *   datos recientes.
 */

const VERSION = 'pah-v1'
const SHELL_CACHE = `${VERSION}-shell`
const ASSET_CACHE = `${VERSION}-assets`
const SHELL = ['/', '/index.html', '/manifest.webmanifest']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => !key.startsWith(VERSION)).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)

  // Privado: red únicamente. Nunca se cachean respuestas con sesión o datos.
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/health')) {
    return
  }

  if (event.request.method !== 'GET' || url.origin !== self.location.origin) {
    return
  }

  // Shell y navegación: red primero, caché como respaldo (aviso offline de la app)
  if (event.request.mode === 'navigate' || SHELL.includes(url.pathname)) {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          const copy = response.clone()
          caches.open(SHELL_CACHE).then((cache) => cache.put(url.pathname === '/' ? '/' : event.request, copy))
          return response
        })
        .catch(() => caches.match('/index.html')),
    )
    return
  }

  // Estáticos públicos versionados: stale-while-revalidate
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const refresh = fetch(event.request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone()
            caches.open(ASSET_CACHE).then((cache) => cache.put(event.request, copy))
          }
          return response
        })
        .catch(() => cached)
      return cached ?? refresh
    }),
  )
})
