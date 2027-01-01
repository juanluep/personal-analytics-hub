import { useNavigate, useSearchParams } from 'react-router-dom'

/** Control segmentado de periodo (docs/design.md 4.4). */
export type PeriodKey = 'hoy' | 'semana' | 'mes' | 'rango'

const LABELS: Record<PeriodKey, string> = {
  hoy: 'Hoy',
  semana: '7 días',
  mes: '30 días',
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
  const current = (params.get('p') as PeriodKey | null) ?? 'semana'

  const select = (key: PeriodKey) => {
    const { start, end } = periodToRange(key, params)
    navigate(`?p=${key}&start=${start}&end=${end}`)
  }

  return (
    <div className="seg" role="group" aria-label="Selector de periodo">
      {(Object.keys(LABELS) as PeriodKey[]).map((key) => (
        <button
          key={key}
          type="button"
          onClick={() => select(key)}
          aria-pressed={current === key}
          className={`seg-button ${current === key ? 'seg-active' : ''}`}
        >
          {LABELS[key]}
        </button>
      ))}
    </div>
  )
}
