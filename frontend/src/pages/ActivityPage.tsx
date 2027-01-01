import { useCallback, useEffect, useState } from 'react'
import { ApiError, getJson, mutate } from '../api/client'
import type { ActivityDay } from '../api/types'
import { Card, EmptyState } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { exportJson, exportRowsCsv } from '../export'
import { formatDay, formatQuality, formatTriState } from '../format'

/** Actividad: calendario diario + corrección manual (F01, F02). Sin horas laborales. */
export function ActivityPage() {
  const [days, setDays] = useState<ActivityDay[]>([])
  const [missing, setMissing] = useState<string[]>([])
  const [loaded, setLoaded] = useState(false)
  const [editing, setEditing] = useState<ActivityDay | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const load = useCallback(() => {
    const params = new URLSearchParams(window.location.search)
    const key = (params.get('p') as PeriodKey | null) ?? 'mes'
    const { start, end } = periodToRange(key, params)
    getJson<{ days: ActivityDay[]; missing_days: string[] }>(
      `/api/v1/activity?start=${start}&end=${end}`,
    ).then((payload) => {
      setDays(payload.days)
      setMissing(payload.missing_days)
      setLoaded(true)
    })
  }, [])

  useEffect(load, [load])

  const save = async (day: ActivityDay, office: boolean | null, remoteWork: boolean | null) => {
    setMessage(null)
    const body: Record<string, unknown> = {}
    if (office !== null) body.office = office
    if (remoteWork !== null) body.remote_work = remoteWork
    body.expected_revision = day.revision
    try {
      await mutate(`/api/v1/activity/${day.date}`, 'PATCH', body)
      setEditing(null)
      load()
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 409) {
        setMessage('La revisión cambió mientras editabas: recargando…')
        load()
      } else {
        setMessage(exc instanceof Error ? exc.message : 'Error al guardar')
      }
    }
  }

  return (
    <div className="space-y-4">
      <PeriodSelector />
      {message && (
        <p role="alert" className="rounded-lg bg-amber-50 p-2 text-sm text-amber-800 dark:bg-amber-900/40 dark:text-amber-100">
          {message}
        </p>
      )}
      {missing.length > 0 && (
        <p className="text-sm text-neutral-500 dark:text-neutral-400">Días sin datos: {missing.join(', ')}</p>
      )}
      {loaded && days.length === 0 && <EmptyState message="Sin datos de actividad en el periodo." />}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() =>
            exportRowsCsv(
              'actividad.csv',
              ['día', 'oficina', 'teletrabajo', 'pilates', 'sesiones', 'calidad', 'revisión'],
              days.map((day) => [
                day.date,
                formatTriState(day.office),
                formatTriState(day.remote_work),
                formatTriState(day.pilates),
                day.pilates_sessions ?? '',
                formatQuality(day.quality),
                day.revision,
              ]),
            )
          }
          className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
        >
          Exportar CSV
        </button>
        <button
          type="button"
          onClick={() => exportJson('actividad.json', days)}
          className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-600"
        >
          Exportar JSON
        </button>
      </div>
      <section className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-neutral-500 dark:text-neutral-400">
            <tr>
              <th className="py-1 pr-2 font-medium">Día</th>
              <th className="py-1 pr-2 font-medium">Oficina</th>
              <th className="py-1 pr-2 font-medium">Teletrabajo</th>
              <th className="py-1 pr-2 font-medium">Pilates</th>
              <th className="py-1 pr-2 font-medium">Calidad</th>
              <th className="py-1 font-medium">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date} className="border-t border-neutral-100 dark:border-neutral-700">
                <td className="py-1.5 pr-2">{formatDay(day.date)}</td>
                <td className="py-1.5 pr-2">{formatTriState(day.office)}</td>
                <td className="py-1.5 pr-2">{formatTriState(day.remote_work)}</td>
                <td className="py-1.5 pr-2">
                  {formatTriState(day.pilates)}
                  {day.pilates_sessions ? ` (${day.pilates_sessions})` : ''}
                </td>
                <td className="py-1.5 pr-2">{formatQuality(day.quality)}</td>
                <td className="py-1.5">
                  {editing?.date === day.date ? (
                    <span className="flex flex-wrap gap-1">
                      <button
                        type="button"
                        className="rounded border border-neutral-300 px-2 py-0.5 text-xs dark:border-neutral-600"
                        onClick={() => save(day, true, null)}
                      >
                        Sí oficina
                      </button>
                      <button
                        type="button"
                        className="rounded border border-neutral-300 px-2 py-0.5 text-xs dark:border-neutral-600"
                        onClick={() => save(day, false, null)}
                      >
                        No oficina
                      </button>
                      <button
                        type="button"
                        className="rounded border border-neutral-300 px-2 py-0.5 text-xs dark:border-neutral-600"
                        onClick={() => save(day, null, true)}
                      >
                        Sí teletrabajo
                      </button>
                      <button
                        type="button"
                        className="rounded border border-neutral-300 px-2 py-0.5 text-xs dark:border-neutral-600"
                        onClick={() => setEditing(null)}
                      >
                        Cancelar
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="rounded border border-neutral-300 px-2 py-0.5 text-xs dark:border-neutral-600"
                      onClick={() => setEditing(day)}
                    >
                      Corregir{day.manual_override ? ' (manual)' : ''}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <Card title="Leyenda" quality={['derived', 'partial', 'missing']}>
        <p className="mt-2 text-sm text-neutral-600 dark:text-neutral-300">
          «desconocido» significa sin evidencia suficiente; manual prevalece y se conserva al
          recalcular. No se registran horas laborales, solo la clasificación.
        </p>
      </Card>
    </div>
  )
}
