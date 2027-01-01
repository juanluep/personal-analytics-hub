import { useCallback, useEffect, useState } from 'react'
import { ApiError, getJson, mutate } from '../api/client'
import type { VisitItem } from '../api/types'
import { EmptyState } from '../components/Card'
import { VisitMap } from '../components/VisitMap'
import { exportJson, exportRowsCsv } from '../export'
import { formatDay, formatTime, isoDaysAgo, todayIso } from '../format'

const STATUSES = ['pending', 'probable', 'confirmed', 'discarded'] as const
const STATUS_LABELS: Record<string, string> = {
  pending: 'Pendientes',
  probable: 'Probables',
  confirmed: 'Confirmadas',
  discarded: 'Descartadas',
}

/** Bandeja de visitas con filtros y revisión (F03, F07). */
export function VisitsPage() {
  const [status, setStatus] = useState<(typeof STATUSES)[number]>('pending')
  const [visits, setVisits] = useState<VisitItem[]>([])
  const [selected, setSelected] = useState<VisitItem | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)

  const load = useCallback(() => {
    const { start, end } = { start: isoDaysAgo(30), end: todayIso() }
    getJson<{ visits: VisitItem[] }>(`/api/v1/visits?status=${status}&start=${start}&end=${end}&limit=100`)
      .then((payload) => {
        setVisits(payload.visits)
        setSelected((current) => payload.visits.find((v) => v.id === current?.id) ?? null)
        setLoaded(true)
      })
      .catch((exc) => setMessage(exc instanceof Error ? exc.message : 'Error'))
  }, [status])

  useEffect(load, [load])

  const review = async (visit: VisitItem, nextStatus: string, placeId?: number) => {
    setMessage(null)
    try {
      const updated = await mutate<VisitItem>(`/api/v1/visits/${visit.id}`, 'PATCH', {
        status: nextStatus,
        ...(placeId !== undefined ? { place_id: placeId } : {}),
        expected_revision: visit.revision,
      })
      setMessage(
        nextStatus === 'confirmed' ? 'Visita confirmada.' : 'Visita marcada como descartada.',
      )
      setSelected(updated)
      load()
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 409) {
        setMessage('Otra revisión la modificó antes: recargando…')
        load()
      } else {
        setMessage(exc instanceof Error ? exc.message : 'Error al revisar')
      }
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtro por estado">
        {STATUSES.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setStatus(item)}
            className={`rounded-lg border px-3 py-1.5 text-sm ${
              status === item
                ? 'border-neutral-900 bg-neutral-900 text-white dark:border-neutral-100 dark:bg-neutral-100 dark:text-neutral-900'
                : 'border-neutral-300 dark:border-neutral-600'
            }`}
          >
            {STATUS_LABELS[item]}
          </button>
        ))}
      </div>
      {message && (
        <p role="alert" className="rounded-lg bg-sky-50 p-2 text-sm text-sky-800 dark:bg-sky-900/40 dark:text-sky-100">
          {message}
        </p>
      )}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() =>
            exportRowsCsv(
              'visitas.csv',
              ['fecha', 'inicio', 'duración (min)', 'estado', 'confianza', 'revisión'],
              visits.map((visit) => [
                visit.local_date,
                visit.started_at ? formatTime(visit.started_at) : '',
                visit.duration_seconds ? Math.round(visit.duration_seconds / 60) : '',
                visit.status,
                visit.confidence,
                visit.revision,
              ]),
            )
          }
          className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
        >
          Exportar CSV
        </button>
        <button
          type="button"
          onClick={() => exportJson('visitas.json', visits)}
          className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
        >
          Exportar JSON
        </button>
      </div>
      {loaded && visits.length === 0 && (
        <EmptyState message={`Sin visitas ${STATUS_LABELS[status].toLowerCase()} en la bandeja.`} />
      )}
      <ul className="space-y-3">
        {visits.map((visit) => (
          <li
            key={visit.id}
            className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="font-medium">
                {formatDay(visit.local_date)} ·{' '}
                {visit.started_at ? formatTime(visit.started_at) : 'hora desconocida'} –{' '}
                {visit.ended_at ? formatTime(visit.ended_at) : ''}
                {visit.duration_seconds ? ` (${Math.round(visit.duration_seconds / 60)} min)` : ''}
              </p>
              <p className="text-sm text-neutral-500 dark:text-neutral-400">
                {visit.status} · confianza {visit.confidence}
                {visit.manual_override ? ' · revisada a mano' : ''}
              </p>
            </div>
            {visit.excluded_zone && (
              <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">
                Solapamiento con zona «{visit.excluded_zone}»: revisar sin descartar.
              </p>
            )}
            {visit.candidates.length > 0 && (
              <ul className="mt-2 space-y-1 text-sm">
                {visit.candidates.map((candidate) => (
                  <li key={candidate.place_id} className="flex flex-wrap justify-between gap-2">
                    <span>
                      #{candidate.rank} {candidate.name ?? `local ${candidate.place_id}`}
                      {candidate.category ? ` (${candidate.category})` : ''}
                    </span>
                    <span className="text-neutral-500 dark:text-neutral-400">
                      a {Math.round(candidate.distance_m)} m · puntuación {candidate.score}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              {visit.status !== 'confirmed' && (
                <>
                  {visit.candidates.map((candidate) => (
                    <button
                      key={`confirm-${candidate.place_id}`}
                      type="button"
                      onClick={() => review(visit, 'confirmed', candidate.place_id)}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-500"
                    >
                      Confirmar en {candidate.name ?? `local ${candidate.place_id}`}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => review(visit, 'discarded')}
                    className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
                  >
                    Descartar
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => setSelected(visit)}
                className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
              >
                Ver mapa
              </button>
            </div>
          </li>
        ))}
      </ul>
      {selected && (
        <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
          <h3 className="mb-2 text-sm font-medium text-neutral-500 dark:text-neutral-400">
            Parada del {formatDay(selected.local_date)}
          </h3>
          {selected.approx_latitude !== null && selected.approx_longitude !== null ? (
            <VisitMap visit={selected} />
          ) : (
            <EmptyState message="La precisión de esta parada ya se purgó (TTL de 7 días); se conservan fecha y duración." />
          )}
          <p className="mt-2 text-xs text-neutral-500 dark:text-neutral-400">
            El punto mostrado es aproximado y nunca se comparte fuera de este panel privado.
          </p>
        </section>
      )}
    </div>
  )
}
