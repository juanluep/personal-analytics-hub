import { useEffect, useState } from 'react'
import { getJson, isOfflineError } from '../api/client'
import type { DashboardDay } from '../api/types'
import { Card, EmptyState, PageHeader, QualityBadge } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatDay, formatNumber, formatSeconds, formatTriState } from '../format'

export function HomePage() {
  const [days, setDays] = useState<DashboardDay[]>([])
  const [missing, setMissing] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const key = (params.get('p') as PeriodKey | null) ?? 'semana'
    const { start, end } = periodToRange(key, params)
    getJson<{ days: DashboardDay[]; missing_days: string[] }>(
      `/api/v1/dashboard?start=${start}&end=${end}`,
    )
      .then((payload) => {
        setDays(payload.days)
        setMissing(payload.missing_days)
        setLoaded(true)
      })
      .catch((exc) => {
        if (isOfflineError(exc)) setError('Sin conexión con el servidor.')
        else setError(exc instanceof Error ? exc.message : 'Error')
        setLoaded(true)
      })
  }, [])

  const last = [...days].reverse().find((day) => day.energy || day.activity.office !== null)

  return (
    <div className="space-y-5">
      <PageHeader
        title="Inicio"
        description="Resumen del periodo: trabajo, Pilates, climatización, energía, clima y visitas."
      />
      <PeriodSelector />
      {error && <EmptyState message={error} />}
      {loaded && !error && days.length === 0 && <EmptyState message="Sin datos en el periodo seleccionado." />}
      {missing.length > 0 && (
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Días sin datos: {missing.join(', ')}
        </p>
      )}
      {last && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Card
            title={`Trabajo · ${formatDay(last.date)}`}
            value={`Oficina: ${formatTriState(last.activity.office)} · Teletrabajo: ${formatTriState(last.activity.remote_work)}`}
            detail={`Pilates: ${formatTriState(last.activity.pilates)} (${last.activity.pilates_sessions ?? 0} sesiones)`}
            quality={last.activity.quality}
          />
          <Card
            title="Climatización"
            value={formatSeconds(last.climate.any_on_seconds)}
            detail={`Horas-equipo: ${formatSeconds(last.climate.equipment_seconds)} · Energía: ${formatNumber(last.climate.energy_kwh, 2, 'kWh')}`}
            quality={last.climate.quality}
          />
          <Card
            title="Energía del día"
            value={formatNumber(last.energy?.production_kwh ?? null, 2, 'kWh producidos')}
            detail={
              last.energy
                ? `Consumo ${formatNumber(last.energy.home_kwh, 2, 'kWh')} · Importación ${formatNumber(last.energy.import_kwh, 2, 'kWh')} · Exportación ${formatNumber(last.energy.export_kwh, 2, 'kWh')}`
                : 'Sin datos de energía'
            }
          />
          <Card
            title="Meteorología (Sevilla)"
            value={formatNumber(last.weather.mean_c, 1, '°C de media')}
            detail={
              last.weather.dataset
                ? `Fuente: ${last.weather.source} (${last.weather.dataset === 'station_observation' ? 'estación' : 'reanálisis'})`
                : 'Sin datos meteorológicos'
            }
          />
          <Card
            title="Visitas"
            value={`${last.visits.confirmed ?? 0} confirmadas`}
            detail={`Pendientes: ${last.visits.pending ?? 0} · Locales únicos: ${last.visits.unique_places ?? 0}`}
          />
        </div>
      )}
      <section className="pah-card overflow-x-auto p-5">
        <h2 className="pah-card-title mb-3">Serie diaria</h2>
        <table className="pah-table">
          <thead>
            <tr>
              <th>Día</th>
              <th>Trabajo</th>
              <th>Visitas</th>
              <th>Clima casa</th>
              <th>Producción</th>
              <th>Calidad</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date}>
                <td className="font-medium">{formatDay(day.date)}</td>
                <td>
                  {day.activity.office === null && day.activity.remote_work === null
                    ? 'desconocido'
                    : [
                        day.activity.office ? 'oficina' : null,
                        day.activity.remote_work ? 'teletrabajo' : null,
                      ]
                        .filter(Boolean)
                        .join(' + ') || 'sin actividad observada'}
                </td>
                <td>{day.visits.confirmed ?? 0}</td>
                <td>{formatSeconds(day.climate.any_on_seconds)}</td>
                <td>{formatNumber(day.energy?.production_kwh ?? null, 2, 'kWh')}</td>
                <td className="text-neutral-500 dark:text-neutral-400">{day.activity.quality.join(' · ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {days.length > 0 && <QualityBadge quality={days[0].climate.quality} />}
      </section>
    </div>
  )
}
