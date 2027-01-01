import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { fetchSession, isOfflineError } from './api/client'
import { Layout } from './components/Layout'
import { ActivityPage } from './pages/ActivityPage'
import { EnergyPage } from './pages/EnergyPage'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'
import { VisitsPage } from './pages/VisitsPage'
import { WeatherPage } from './pages/WeatherPage'

/** Guardián de sesión: sin cookie no se muestra dato privado alguno (T23). */
function RequireSession({ children }: { children: React.ReactNode }) {
  const location = useLocation()
  const [state, setState] = useState<'checking' | 'ok' | 'anonymous'>('checking')

  useEffect(() => {
    fetchSession()
      .then(() => setState('ok'))
      .catch((exc) => {
        if (isOfflineError(exc)) {
          // Sin conexión no podemos verificar la sesión: mostramos el aviso
          // del layout en lugar de fingir datos.
          setState('anonymous')
          return
        }
        setState('anonymous')
      })
  }, [location.pathname])

  if (state === 'checking') {
    return <p className="p-6 text-sm text-neutral-500 dark:text-neutral-400">Comprobando sesión…</p>
  }
  if (state === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireSession>
            <Layout />
          </RequireSession>
        }
      >
        <Route path="/" element={<HomePage />} />
        <Route path="/actividad" element={<ActivityPage />} />
        <Route path="/energia" element={<EnergyPage />} />
        <Route path="/visitas" element={<VisitsPage />} />
        <Route path="/clima" element={<WeatherPage />} />
        <Route path="/informes" element={<ReportsPage />} />
        <Route path="/ajustes" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
