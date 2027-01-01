import { useCallback, useEffect, useState } from 'react'
import { ApiError, getJson, mutate } from '../api/client'
import type { PlaceItem, VisitItem } from '../api/types'
import { Card, EmptyState, KpiCard, PageHeader } from '../components/Card'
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

/** Visitas: bandeja con revisión y catálogo de locales (F03, F07). */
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
    getJson<{ visits: VisitItem[] }>(`/api/v1/visits?status=${status}&start=${start}&end=${end}&limit=100`)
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

  const pendingCount = status === 'pending' ? visits.length : undefined

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Visitas"
        description={
          pendingCount !== undefined
            ? `${pendingCount} pendientes de revisar`
            : 'Seguimiento de lugares visitados'
        }
        actions={
          <div className="seg" role="group" aria-label="Filtro por estado">
            {STATUSES.map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setStatus(item)}
                aria-pressed={status === item}
                className={`seg-button ${status === item ? 'seg-active' : ''}`}
              >
                {STATUS_LABELS[item]}
              </button>
            ))}
          </div>
        }
      />
      {message && <p role="alert" className="pill pill-warn px-3 py-1.5">{message}</p>}

      {/* Fila 1: 3 KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiCard label="Visitas del periodo" value={`${visits.length}`} icon="location_on" className="text-[28px]!" />
        <KpiCard
          label="Lugares frecuentes"
          value={`${places.length}`}
          detail="locales en tu catálogo"
          icon="storefront"
          accent="success"
          className="text-[28px]!"
        />
        <KpiCard
          label="Pendientes de revisar"
          value={`${pendingCount ?? visits.filter((v) => v.status === 'pending').length}`}
          icon="pending_actions"
          accent="primary"
          className="text-[28px]!"
        />
      </div>

      {/* Fila 2: listado de visitas detectadas */}
      <Card title="Visitas detectadas" icon="list" className="overflow-x-auto">
        <div className="mb-3 flex flex-wrap gap-2">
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
            <span className="material-symbols-outlined" aria-hidden="true">download</span>
            Exportar CSV
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => exportJson('visitas.json', visits)}>
            <span className="material-symbols-outlined" aria-hidden="true">code</span>
            Exportar JSON
          </button>
        </div>
        {loaded && visits.length === 0 && (
          <EmptyState message={`Sin visitas ${STATUS_LABELS[status].toLowerCase()} en los últimos 30 días.`} />
        )}
        <ul className="flex flex-col gap-4">
          {visits.map((visit) => (
            <li key={visit.id} className="rounded-[12px] border border-line">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-4 py-3">
                <p className="type-title">
                  {formatDay(visit.local_date)} ·{' '}
                  <span className="type-mono">
                    {visit.started_at ? formatTime(visit.started_at) : '—'}
                    {visit.duration_seconds ? ` (${Math.round(visit.duration_seconds / 60)} min)` : ''}
                  </span>
                </p>
                <span className="flex items-center gap-2">
                  <span
                    className={`pill ${
                      visit.status === 'confirmed'
                        ? 'pill-ok'
                        : visit.status === 'discarded'
                          ? 'pill-missing'
                          : 'pill-warn'
                    }`}
                  >
                    {visit.status}
                  </span>
                  <span className="pill pill-neutral">confianza {visit.confidence}</span>
                </span>
              </div>
              <div className="flex flex-col gap-3 px-4 py-3">
                {visit.excluded_zone && (
                  <p className="type-note text-on-warning-container">
                    Solapamiento con zona «{visit.excluded_zone}»: revisar sin descartar.
                  </p>
                )}
                {visit.candidates.length > 0 && (
                  <ul className="flex flex-col gap-1">
                    {visit.candidates.map((candidate) => (
                      <li key={candidate.place_id} className="flex flex-wrap justify-between gap-2 text-[14px]">
                        <span>
                          <span className="type-mono-sm mr-1.5 text-ink-variant">#{candidate.rank}</span>
                          {candidate.name ?? `local ${candidate.place_id}`}
                          {candidate.category ? ` · ${CATEGORY_LABELS[candidate.category] ?? candidate.category}` : ''}
                        </span>
                        <span className="type-mono text-ink-variant">
                          {Math.round(candidate.distance_m)} m · {candidate.score}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                {creatingFor === visit.id ? (
                  <form
                    className="inset-well grid grid-cols-1 gap-3 sm:grid-cols-2"
                    onSubmit={(event) => {
                      event.preventDefault()
                      createAndConfirm(visit)
                    }}
                  >
                    <div className="sm:col-span-2">
                      <label className="label" htmlFor={`name-${visit.id}`}>Nombre del local</label>
                      <input
                        id={`name-${visit.id}`}
                        className="input"
                        value={form.name}
                        onChange={(event) => setForm({ ...form, name: event.target.value })}
                        placeholder="p. ej. Bar Manolete"
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor={`category-${visit.id}`}>Categoría</label>
                      <select
                        id={`category-${visit.id}`}
                        className="input"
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
                        <label className="label" htmlFor={`lat-${visit.id}`}>Latitud</label>
                        <input
                          id={`lat-${visit.id}`}
                          className="input type-mono"
                          value={form.latitude}
                          onChange={(event) => setForm({ ...form, latitude: event.target.value })}
                          inputMode="decimal"
                        />
                      </div>
                      <div>
                        <label className="label" htmlFor={`lon-${visit.id}`}>Longitud</label>
                        <input
                          id={`lon-${visit.id}`}
                          className="input type-mono"
                          value={form.longitude}
                          onChange={(event) => setForm({ ...form, longitude: event.target.value })}
                          inputMode="decimal"
                        />
                      </div>
                    </div>
                    <p className="type-note text-ink-variant sm:col-span-2">
                      Coordenadas del punto aproximado de la parada: edítalas si conoces la ubicación
                      exacta. Nunca se comparten fuera de este panel.
                    </p>
                    <div className="flex gap-2 sm:col-span-2">
                      <button type="submit" className="btn btn-confirm">
                        Crear local y confirmar
                      </button>
                      <button type="button" className="btn btn-ghost" onClick={() => setCreatingFor(null)}>
                        Cancelar
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="flex flex-wrap gap-2">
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
                    {visit.id_edit_url && (
                      <a
                        href={visit.id_edit_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-ghost"
                      >
                        <span className="material-symbols-outlined" aria-hidden="true">edit</span>
                        Editar en OpenStreetMap
                      </a>
                    )}
                  </div>
                )}
              </div>
            </li>
          ))}
        </ul>
      </Card>

      {/* Mapa de la parada seleccionada */}
      {selected && (
        <Card title={`Parada del ${formatDay(selected.local_date)} y locales cercanos`} icon="map">
          {selected.approx_latitude !== null && selected.approx_longitude !== null ? (
            <VisitMap visit={selected} places={places} />
          ) : (
            <EmptyState message="La precisión de esta parada ya se purgó (TTL de 7 días); se conservan fecha y duración." />
          )}
          <p className="type-note text-ink-variant">
            Punto azul: parada con círculo de precisión. Puntos verdes: locales de tu catálogo.
            Teselas © OpenStreetMap contributors.
          </p>
        </Card>
      )}

      {/* Catálogo de locales */}
      <Card title={`Catálogo de locales (${places.length})`} icon="storefront" className="overflow-x-auto">
        {places.length === 0 ? (
          <EmptyState message="Tu catálogo está vacío: crea locales al confirmar visitas y reaparecerán como candidatos en paradas futuras." />
        ) : (
          <table className="table-standard">
            <thead>
              <tr>
                <th>Nombre</th>
                <th>Categoría</th>
                <th className="text-right">Coordenadas</th>
              </tr>
            </thead>
            <tbody>
              {places.map((place) => (
                <tr key={place.id}>
                  <td className="font-medium">{place.name}</td>
                  <td>{place.category ? (CATEGORY_LABELS[place.category] ?? place.category) : '—'}</td>
                  <td className="cell-numeric">
                    {place.latitude !== null && place.longitude !== null
                      ? `${place.latitude.toFixed(4)}, ${place.longitude.toFixed(4)}`
                      : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
