import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { getJson, logout } from '../api/client'
import { OfflineBanner } from './OfflineBanner'
import type { VisitItem } from '../api/types'
import { isoDaysAgo, todayIso } from '../format'

interface NavEntry {
  to: string
  label: string
  icon: string
  end: boolean
  more?: boolean
}

const NAV: NavEntry[] = [
  { to: '/', label: 'Inicio', icon: 'dashboard', end: true },
  { to: '/actividad', label: 'Actividad', icon: 'work_history', end: false },
  { to: '/energia', label: 'Energía', icon: 'bolt', end: false },
  { to: '/visitas', label: 'Visitas', icon: 'location_on', end: false },
  { to: '/clima', label: 'Clima', icon: 'partly_cloudy_day', end: false },
  { to: '/informes', label: 'Informes', icon: 'summarize', end: false },
  { to: '/ajustes', label: 'Ajustes', icon: 'tune', end: false },
]

const DOCK: NavEntry[] = [
  NAV[0],
  NAV[1],
  NAV[2],
  NAV[3],
  { to: '/clima', label: 'Más', icon: 'more_horiz', end: false, more: true },
]

function Icon({ name }: { name: string }) {
  return (
    <span className="material-symbols-outlined" aria-hidden="true">
      {name}
    </span>
  )
}

/** Cuenta de visitas pendientes para el badge (docs/design.md 3.1). */
function usePendingVisits(): number {
  const [count, setCount] = useState(0)
  const location = useLocation()
  useEffect(() => {
    const { start, end } = { start: isoDaysAgo(30), end: todayIso() }
    getJson<{ visits: VisitItem[] }>(
      `/api/v1/visits?status=pending&start=${start}&end=${end}&limit=100`,
    )
      .then((payload) => setCount(payload.visits.length))
      .catch(() => undefined)
  }, [location.pathname])
  return count
}

export function Layout() {
  const navigate = useNavigate()
  const location = useLocation()
  const pending = usePendingVisits()
  const [busy, setBusy] = useState(false)

  const handleLogout = async () => {
    setBusy(true)
    try {
      await logout()
    } finally {
      navigate('/login')
    }
  }

  const isMoreActive = ['/clima', '/informes', '/ajustes'].some((path) =>
    location.pathname.startsWith(path),
  )

  const sidebarLink = (item: NavEntry) => (
    <NavLink
      key={item.to}
      to={item.to}
      end={item.end}
      className={({ isActive }) =>
        `nav-item ${isActive ? 'nav-item-active ms-fill' : ''}`
      }
    >
      <Icon name={item.icon} />
      <span>{item.label}</span>
      {item.label === 'Visitas' && pending > 0 && (
        <span
          className={`ml-auto rounded-full px-2 py-0.5 font-mono text-[12px] font-medium ${
            location.pathname.startsWith('/visitas')
              ? 'bg-card text-primary'
              : 'bg-well-strong text-ink-variant'
          }`}
        >
          {pending}
        </span>
      )}
    </NavLink>
  )

  const dockLink = (item: NavEntry) => {
    const active = item.more ? isMoreActive : location.pathname === item.to
    return (
      <NavLink
        key={item.label}
        to={item.to}
        end={item.end}
        className={`dock-item ${active ? 'dock-item-active' : ''}`}
      >
        <span className={`relative ${active ? 'ms-fill' : ''}`}>
          <Icon name={item.icon} />
          {item.label === 'Visitas' && pending > 0 && (
            <span className="pill pill-primary absolute -right-4 -top-1.5 px-1.5 py-0 text-[10px] leading-[14px]">
              {pending}
            </span>
          )}
        </span>
        <span>{item.label}</span>
      </NavLink>
    )
  }

  return (
    <div className="flex min-h-screen flex-col bg-surface text-ink lg:flex-row">
      {/* Barra lateral de escritorio (docs/design.md 3.1): fija a la vista,
          el pie queda siempre visible aunque la página sea larga */}
      <aside className="hidden w-60 shrink-0 flex-col justify-between border-r border-line bg-card p-4 lg:sticky lg:top-0 lg:flex lg:h-screen lg:overflow-y-auto">
        <div>
          <div className="flex items-center gap-3 px-2 py-2">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 items-center justify-center rounded-md bg-primary font-bold text-on-primary"
            >
              PA
            </span>
            <div>
              <p className="text-[14px] font-semibold leading-tight">Personal Analytics</p>
              <p className="type-mono-sm text-ink-variant">Hub · Sevilla</p>
            </div>
          </div>
          <nav aria-label="Navegación principal" className="mt-6 flex flex-col gap-1">
            {NAV.map(sidebarLink)}
          </nav>
        </div>
        <div className="border-t border-line pt-4">
          <div className="flex items-center justify-between px-2 pb-3">
            <span className="type-mono-sm text-ink-variant">HA · 60 s</span>
            <span className="flex items-center gap-1.5 text-[12px] font-medium text-success">
              <span className="h-2 w-2 rounded-full bg-success" aria-hidden="true" />
              activo
            </span>
          </div>
          <button type="button" onClick={handleLogout} disabled={busy} className="btn btn-ghost w-full">
            <Icon name="logout" />
            Cerrar sesión
          </button>
        </div>
      </aside>

      {/* Cabecera móvil (docs/design.md 3.2) */}
      <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between border-b border-line bg-card px-4 lg:hidden">
        <div className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className="flex h-7 w-7 items-center justify-center rounded-md bg-primary text-[12px] font-bold text-on-primary"
          >
            PA
          </span>
          <p className="text-[14px] font-semibold">Personal Analytics</p>
        </div>
        <span className="flex items-center gap-1.5 text-[12px] font-medium text-success">
          <span className="h-2 w-2 rounded-full bg-success" aria-hidden="true" />
          activo
        </span>
      </header>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 p-4 pb-24 lg:p-8">
          <OfflineBanner />
          <Outlet />
        </main>
      </div>

      {/* Dock inferior móvil de 5 elementos (docs/design.md 3.2) */}
      <nav
        aria-label="Navegación móvil"
        className="fixed inset-x-0 bottom-0 z-20 grid h-16 grid-cols-5 border-t border-line bg-card lg:hidden"
      >
        {DOCK.map(dockLink)}
      </nav>
    </div>
  )
}
