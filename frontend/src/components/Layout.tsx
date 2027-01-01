import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { logout } from '../api/client'
import { OfflineBanner } from './OfflineBanner'

const NAV = [
  { to: '/', label: 'Inicio', end: true },
  { to: '/actividad', label: 'Actividad', end: false },
  { to: '/energia', label: 'Energía', end: false },
  { to: '/visitas', label: 'Visitas', end: false },
  { to: '/clima', label: 'Clima', end: false },
  { to: '/informes', label: 'Informes', end: false },
  { to: '/ajustes', label: 'Ajustes', end: false },
]

export function Layout() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)

  const handleLogout = async () => {
    setBusy(true)
    try {
      await logout()
    } finally {
      navigate('/login')
    }
  }

  return (
    <div className="min-h-screen bg-[#fafafa] text-neutral-900 dark:bg-neutral-900 dark:text-neutral-50">
      <header className="sticky top-0 z-10 border-b border-neutral-200/80 bg-white/85 backdrop-blur-md dark:border-neutral-700/60 dark:bg-neutral-800/85">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="flex h-8 w-8 items-center justify-center rounded-xl bg-neutral-900 text-sm font-bold text-white dark:bg-neutral-100 dark:text-neutral-900"
            >
              PA
            </span>
            <p className="text-base font-semibold tracking-tight">Personal Analytics Hub</p>
          </div>
          <button type="button" onClick={handleLogout} disabled={busy} className="btn btn-ghost">
            Cerrar sesión
          </button>
        </div>
        <nav
          aria-label="Navegación principal"
          className="mx-auto max-w-5xl overflow-x-auto px-4 pb-2.5"
        >
          <ul className="flex gap-1">
            {NAV.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `nav-link ${isActive ? 'nav-link-active' : ''}`
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <OfflineBanner />
        <Outlet />
      </main>
    </div>
  )
}
