import { useCallback, useEffect, useState } from 'react'
import { ApiError, getJson, mutate } from '../api/client'
import type { PlaceItem, VisitItem } from '../api/types'
import { EmptyState, PageHeader } from '../components/Card'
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
const CATEGORIES = ['', 'restaurant', 'cafe', 'bar', 'pub', 'fast_food']
const CATEGORY_LABELS: Record<string, string> = {
  '': '(sin categoría)',
  restaurant: 'Restaurante',
  cafe: 'Cafetería',
  bar: 'Bar',
  pub: 'Pub',
  fast_food: 'Comida rápida',
}

/** Bandeja de visitas con revisión y catálogo de locales (F03, F07). */
export function VisitsPage() {
  const [status, setStatus] = useState<(typeof STATUSES)[number]>('pending')
  const [visits, setVisits] = useState<VisitItem[]>([])
  const [places, setPlaces] = useState<PlaceItem[]>([])
  const [selected, setSelected] = useState<VisitItem | null>(null)
  const [creatingFor, setCreatingFor] = useState<number | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [form, setForm] = useState({ name: '', category: '', latitude: '', longitude: '' })

  const load = useCallback(() => {
    const { start, end } = { start: isoDaysAgo(30), end: todayIso() }
    getJson<{ visits: VisitItem[] }>(
      `/api/v1/visits?status=${status}&start=${start}&end=${end}&limit=100`,
    )
      .then((payload) => {
        setVisits(payload.visits)
        setSelected((current) => payload.visits.find((v) => v.id === current?.id) ?? null)
        setLoaded(true)
      })
      .catch((exc) => setMessage(exc instanceof Error ? exc.message : 'Error'))
    getJson<{ places: PlaceItem[] }>('/api/v1/places')
      .then((payload) => setPlaces(payload.places))
      .catch(() => undefined)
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
      setMessage(nextStatus === 'confirmed' ? 'Visita confirmada.' : 'Visita descartada.')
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

  /** F07: crear local privado y confirmar la visita en él. */
  const createAndConfirm = async (visit: VisitItem) => {
    if (!form.name.trim()) {
      setMessage('Ponle un nombre al local antes de confirmar.')
      return
    }
    setMessage(null)
    try {
      const place = await mutate<PlaceItem>('/api/v1/places', 'POST', {
        name: form.name.trim(),
        category: form.category || null,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
      })
      await review(visit, 'confirmed', place.id)
      setCreatingFor(null)
      setForm({ name: '', category: '', latitude: '', longitude: '' })
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 409) {
        setMessage('Otra revisión la modificó antes: recargando…')
        load()
      } else {
        setMessage(exc instanceof Error ? exc.message : 'Error al crear el local')
      }
    }
  }

  const startCreating = (visit: VisitItem) => {
    setCreatingFor(visit.id)
    setForm({
      name: '',
      category: '',
      latitude: visit.approx_latitude !== null ? String(visit.approx_latitude) : '',
      longitude: visit.approx_longitude !== null ? String(visit.approx_longitude) : '',
    })
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Visitas"
        description="Revisa las paradas, confirma el local o descarta. Lo que confirmas alimenta el conteo de F03."
      />
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtro por estado">
        {STATUSES.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setStatus(item)}
            className={`chip ${status === item ? 'chip-active' : ''}`}
          >
            {STATUS_LABELS[item]}
          </button>
        ))}
      </div>
      {message && (
        <p
          role="alert"
          className="rounded-xl bg-sky-50 p-3 text-sm text-sky-800 dark:bg-sky-900/40 dark:text-sky-100"
        >
          {message}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn btn-ghost"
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
        >
          Exportar CSV
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => exportJson('visitas.json', visits)}>
          Exportar JSON
        </button>
      </div>
      {loaded && visits.length === 0 && (
        <EmptyState message={`Sin visitas ${STATUS_LABELS[status].toLowerCase()} en los últimos 30 días.`} />
      )}
      <ul className="space-y-4">
        {visits.map((visit) => (
          <li key={visit.id} className="pah-card p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-base font-semibold tracking-tight">
                {formatDay(visit.local_date)} ·{' '}
                {visit.started_at ? formatTime(visit.started_at) : 'hora desconocida'}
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
              <ul className="mt-3 space-y-1.5 text-sm">
                {visit.candidates.map((candidate) => (
                  <li key={candidate.place_id} className="flex flex-wrap justify-between gap-2">
                    <span>
                      <span className="mr-1 text-neutral-400">#{candidate.rank}</span>
                      {candidate.name ?? `local ${candidate.place_id}`}
                      {candidate.category ? ` (${CATEGORY_LABELS[candidate.category] ?? candidate.category})` : ''}
                    </span>
                    <span className="text-neutral-500 dark:text-neutral-400">
                      a {Math.round(candidate.distance_m)} m · puntuación {candidate.score}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {creatingFor === visit.id ? (
              <form
                className="mt-4 grid grid-cols-1 gap-3 rounded-xl bg-neutral-50 p-4 dark:bg-neutral-900/60 sm:grid-cols-2"
                onSubmit={(event) => {
                  event.preventDefault()
                  createAndConfirm(visit)
                }}
              >
                <div className="sm:col-span-2">
                  <label className="label" htmlFor={`name-${visit.id}`}>
                    Nombre del local
                  </label>
                  <input
                    id={`name-${visit.id}`}
                    className="input mt-1"
                    value={form.name}
                    onChange={(event) => setForm({ ...form, name: event.target.value })}
                    placeholder="p. ej. Bar Manolete"
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor={`category-${visit.id}`}>
                    Categoría
                  </label>
                  <select
                    id={`category-${visit.id}`}
                    className="input mt-1"
                    value={form.category}
                    onChange={(event) => setForm({ ...form, category: event.target.value })}
                  >
                    {CATEGORIES.map((category) => (
                      <option key={category} value={category}>
                        {CATEGORY_LABELS[category]}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="label" htmlFor={`lat-${visit.id}`}>
                      Latitud
                    </label>
                    <input
                      id={`lat-${visit.id}`}
                      className="input mt-1"
                      value={form.latitude}
                      onChange={(event) => setForm({ ...form, latitude: event.target.value })}
                      inputMode="decimal"
                    />
                  </div>
                  <div>
                    <label className="label" htmlFor={`lon-${visit.id}`}>
                      Longitud
                    </label>
                    <input
                      id={`lon-${visit.id}`}
                      className="input mt-1"
                      value={form.longitude}
                      onChange={(event) => setForm({ ...form, longitude: event.target.value })}
                      inputMode="decimal"
                    />
                  </div>
                </div>
                <p className="text-xs text-neutral-500 dark:text-neutral-400 sm:col-span-2">
                  Las coordenadas vienen del punto aproximado de la parada: edítalas si conoces la
                  ubicación exacta del local. Nunca se comparten fuera de este panel.
                </p>
                <div className="flex gap-2 sm:col-span-2">
                  <button type="submit" className="btn btn-confirm">
                    Crear local y confirmar visita
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => setCreatingFor(null)}
                  >
                    Cancelar
                  </button>
                </div>
              </form>
            ) : (
              <div className="mt-4 flex flex-wrap gap-2">
                {visit.status !== 'confirmed' && (
                  <>
                    {visit.candidates.map((candidate) => (
                      <button
                        key={`confirm-${candidate.place_id}`}
                        type="button"
                        className="btn btn-confirm"
                        onClick={() => review(visit, 'confirmed', candidate.place_id)}
                      >
                        Confirmar en {candidate.name ?? `local ${candidate.place_id}`}
                      </button>
                    ))}
                    <button type="button" className="btn btn-primary" onClick={() => startCreating(visit)}>
                      Crear local y confirmar…
                    </button>
                    <button type="button" className="btn btn-ghost" onClick={() => review(visit, 'discarded')}>
                      Descartar
                    </button>
                  </>
                )}
                <button type="button" className="btn btn-ghost" onClick={() => setSelected(visit)}>
                  Ver en el mapa
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {selected && (
        <section className="pah-card p-5">
          <h3 className="pah-card-title mb-3">
            Parada del {formatDay(selected.local_date)} y locales cercanos
          </h3>
          {selected.approx_latitude !== null && selected.approx_longitude !== null ? (
            <VisitMap visit={selected} places={places} />
          ) : (
            <EmptyState message="La precisión de esta parada ya se purgó (TTL de 7 días); se conservan fecha y duración." />
          )}
          <p className="mt-2 text-xs text-neutral-500 dark:text-neutral-400">
            Punto azul: parada con su círculo de precisión. Puntos verdes: locales de tu catálogo.
            Atribución de teselas © OpenStreetMap contributors.
          </p>
        </section>
      )}
      <section className="pah-card p-5">
        <h3 className="pah-card-title">Catálogo de locales ({places.length})</h3>
        {places.length === 0 ? (
          <EmptyState message="Tu catálogo está vacío: crea locales al confirmar visitas y reaparecerán como candidatos en paradas futuras." />
        ) : (
          <table className="pah-table mt-3">
            <thead>
              <tr>
                <th className="py-2 pr-3 font-semibold">Nombre</th>
                <th className="py-2 pr-3 font-semibold">Categoría</th>
                <th className="py-2 font-semibold">Coordenadas</th>
              </tr>
            </thead>
            <tbody>
              {places.map((place) => (
                <tr key={place.id}>
                  <td className="py-2.5 pr-3 font-medium">{place.name}</td>
                  <td className="py-2.5 pr-3">
                    {place.category ? (CATEGORY_LABELS[place.category] ?? place.category) : '—'}
                  </td>
                  <td className="py-2.5 text-neutral-500 dark:text-neutral-400">
                    {place.latitude !== null && place.longitude !== null
                      ? `${place.latitude.toFixed(4)}, ${place.longitude.toFixed(4)}`
                      : 'sin coordenadas'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
