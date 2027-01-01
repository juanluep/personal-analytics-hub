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

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <div className="min-h-screen bg-neutral-50 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-50">
      <header className="sticky top-0 z-10 border-b border-neutral-200 bg-white/90 backdrop-blur dark:border-neutral-700 dark:bg-neutral-800/90">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <p className="text-base font-semibold tracking-tight">Personal Analytics Hub</p>
          <button
            type="button"
            onClick={handleLogout}
            className="rounded-lg px-3 py-1.5 text-sm text-neutral-600 hover:bg-neutral-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 dark:text-neutral-300 dark:hover:bg-neutral-700"
          >
            Cerrar sesión
          </button>
        </div>
        <nav aria-label="Navegación principal" className="mx-auto max-w-5xl overflow-x-auto px-4 pb-2">
          <ul className="flex gap-1 text-sm">
            {NAV.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `whitespace-nowrap rounded-lg px-3 py-1.5 ${
                      isActive
                        ? 'bg-neutral-900 text-white dark:bg-neutral-100 dark:text-neutral-900'
                        : 'text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-700'
                    }`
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
