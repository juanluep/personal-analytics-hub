/** Formateadores es-ES (docs/dashboard.md). */

const dateFormatter = new Intl.DateTimeFormat('es-ES', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})

const timeFormatter = new Intl.DateTimeFormat('es-ES', {
  hour: '2-digit',
  minute: '2-digit',
})

export function formatDay(isoDate: string): string {
  // Las fechas civiles llegan como YYYY-MM-DD: sin conversión de zona
  const parts = isoDate.split('-').map(Number)
  if (parts.length !== 3 || parts.some((part) => Number.isNaN(part))) {
    return '—'
  }
  const [year, month, day] = parts
  return dateFormatter.format(new Date(year, month - 1, day, 12))
}

export function formatTime(isoInstant: string): string {
  const parsed = new Date(isoInstant)
  if (Number.isNaN(parsed.getTime())) return '—'
  return timeFormatter.format(parsed)
}

export function formatNumber(value: number | null, decimals = 2, unit = ''): string {
  if (value === null || value === undefined) return '—'
  const formatted = new Intl.NumberFormat('es-ES', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value)
  return unit ? `${formatted} ${unit}` : formatted
}

export function formatSeconds(totalSeconds: number | null): string {
  if (totalSeconds === null || totalSeconds === undefined) return '—'
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  if (hours === 0) return `${minutes} min`
  return `${hours} h ${minutes.toString().padStart(2, '0')} min`
}

export function formatQuality(quality: string[]): string {
  const labels: Record<string, string> = {
    derived: 'derivado',
    estimated: 'estimado',
    observed: 'medido',
    provisional: 'provisional',
    partial: 'parcial',
    missing: 'sin datos',
    invalid: 'inválido',
    corrected: 'corregido',
  }
  return quality.map((flag) => labels[flag] ?? flag).join(' · ')
}

export function formatTriState(value: boolean | null): string {
  if (value === null) return 'desconocido'
  return value ? 'sí' : 'no'
}

export function todayIso(): string {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().slice(0, 10)
}

export function isoDaysAgo(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() - days)
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 10)
}
