import { useNavigate, useSearchParams } from 'react-router-dom'

/** Selector de periodo: hoy/ayer/semana/mes/rango (docs/dashboard.md). */
export type PeriodKey = 'hoy' | 'ayer' | 'semana' | 'mes' | 'rango'

const LABELS: Record<PeriodKey, string> = {
  hoy: 'Hoy',
  ayer: 'Ayer',
  semana: 'Semana',
  mes: 'Mes',
  rango: 'Rango',
}

function isoAdd(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 10)
}

export function periodToRange(key: PeriodKey, params: URLSearchParams): { start: string; end: string } {
  const start = params.get('start') ?? ''
  const end = params.get('end') ?? ''
  switch (key) {
    case 'hoy':
      return { start: isoAdd(0), end: isoAdd(0) }
    case 'ayer':
      return { start: isoAdd(-1), end: isoAdd(-1) }
    case 'semana':
      return { start: isoAdd(-6), end: isoAdd(0) }
    case 'mes':
      return { start: isoAdd(-29), end: isoAdd(0) }
    case 'rango':
      return { start: start || isoAdd(-6), end: end || isoAdd(0) }
  }
}

export function PeriodSelector() {
  const navigate = useNavigate()
  const [params] = useSearchParams()

  const select = (key: PeriodKey) => {
    const { start, end } = periodToRange(key, params)
    navigate(`?p=${key}&start=${start}&end=${end}`)
  }

  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Selector de periodo">
      {(Object.keys(LABELS) as PeriodKey[]).map((key) => (
        <button
          key={key}
          type="button"
          onClick={() => select(key)}
          className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm hover:bg-neutral-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 dark:border-neutral-600 dark:hover:bg-neutral-700"
        >
          {LABELS[key]}
        </button>
      ))}
    </div>
  )
}
