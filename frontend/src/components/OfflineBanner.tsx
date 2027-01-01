import { useEffect, useState } from 'react'

/** Aviso offline claro, sin fingir datos recientes (docs/dashboard.md). */
export function OfflineBanner() {
  const [online, setOnline] = useState(() => navigator.onLine)

  useEffect(() => {
    const goOffline = () => setOnline(false)
    const goOnline = () => setOnline(true)
    window.addEventListener('offline', goOffline)
    window.addEventListener('online', goOnline)
    return () => {
      window.removeEventListener('offline', goOffline)
      window.removeEventListener('online', goOnline)
    }
  }, [])

  if (online) return null
  return (
    <p
      data-testid="offline-banner"
      className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-700 dark:bg-amber-900/40 dark:text-amber-100"
    >
      Sin conexión: los datos mostrados pueden no estar actualizados.
    </p>
  )
}
