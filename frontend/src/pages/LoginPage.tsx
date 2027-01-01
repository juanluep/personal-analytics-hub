import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { login } from '../api/client'
import { OfflineBanner } from '../components/OfflineBanner'

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(username, password)
      const next = (location.state as { from?: string } | null)?.from ?? '/'
      navigate(next, { replace: true })
    } catch (exc) {
      const message = exc instanceof Error ? exc.message : 'Error de conexión'
      setError(message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface px-4">
      <form
        onSubmit={submit}
        className="card-outlined w-full max-w-sm gap-4 !p-6"
        aria-label="Iniciar sesión"
      >
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-10 w-10 items-center justify-center rounded-md bg-primary font-bold text-on-primary"
          >
            PA
          </span>
          <div>
            <h1 className="type-section">Personal Analytics</h1>
            <p className="type-mono-sm text-ink-variant">Hub · Sevilla</p>
          </div>
        </div>
        <p className="type-body text-ink-variant">Panel privado. Introduce tu usuario y contraseña.</p>
        <OfflineBanner />
        <div>
          <label className="label" htmlFor="username">
            Usuario
          </label>
          <input
            id="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            className="input"
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="password">
            Contraseña
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="input"
            required
          />
        </div>
        {error && (
          <p role="alert" className="pill pill-missing px-3 py-1.5">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy} className="btn btn-primary w-full">
          {busy ? 'Entrando…' : 'Entrar'}
        </button>
      </form>
    </div>
  )
}
