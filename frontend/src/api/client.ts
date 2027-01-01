/**
 * Cliente de la API v1 con sesión de cookie y token CSRF.
 * Sin tokens de HA en el navegador (docs/architecture.md).
 */

import type { SessionInfo } from './types'

export class ApiError extends Error {
  code: string
  status: number
  details: Record<string, unknown>

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

let csrfToken: string | null = null

export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

export function currentCsrfToken(): string | null {
  return csrfToken
}

export async function login(username: string, password: string): Promise<SessionInfo> {
  const response = await fetch('/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  const payload = await response.json()
  if (!response.ok) {
    throw new ApiError(response.status, payload.code ?? 'error', payload.message ?? 'Error')
  }
  csrfToken = payload.csrf_token as string
  return fetchSession()
}

export async function fetchSession(): Promise<SessionInfo> {
  const response = await fetch('/api/v1/auth/session')
  if (!response.ok) {
    throw new ApiError(response.status, 'unauthenticated', 'Sin sesión')
  }
  const payload = (await response.json()) as SessionInfo
  csrfToken = payload.csrf_token
  return payload
}

export async function logout(): Promise<void> {
  if (!csrfToken) return
  await fetch('/api/v1/auth/logout', {
    method: 'POST',
    headers: { 'X-CSRF-Token': csrfToken },
  })
  csrfToken = null
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...init, credentials: 'same-origin' })
  if (response.status === 401) {
    throw new ApiError(401, 'unauthenticated', 'Sin sesión')
  }
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new ApiError(
      response.status,
      payload.code ?? 'error',
      payload.message ?? `Error ${response.status}`,
      payload.details ?? {},
    )
  }
  return payload as T
}

export function getJson<T>(path: string): Promise<T> {
  return request<T>(path)
}

export function mutate<T>(path: string, method: 'POST' | 'PATCH', body: unknown): Promise<T> {
  if (!csrfToken) {
    throw new ApiError(0, 'csrf_required', 'Falta el token CSRF; inicia sesión de nuevo')
  }
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
    body: JSON.stringify(body),
  })
}

export function isOfflineError(error: unknown): boolean {
  return error instanceof TypeError && error.message.includes('fetch')
}
