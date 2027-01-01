import { useEffect, useState } from 'react'
import { getJson, isOfflineError } from '../api/client'
import type { DashboardDay } from '../api/types'
import { Card, EmptyState, QualityBadge } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatDay, formatNumber, formatQuality, formatSeconds, formatTriState } from '../format'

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
    <div className="space-y-4">
      <PeriodSelector />
      {error && <EmptyState message={error} />}
      {loaded && !error && days.length === 0 && <EmptyState message="Sin datos en el periodo seleccionado." />}
      {missing.length > 0 && (
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Días sin datos: {missing.join(', ')}
        </p>
      )}
      {last && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Card
            title={`Trabajo · ${formatDay(last.date)}`}
            value={`Oficina ${formatTriState(last.activity.office)} · Teletrabajo ${formatTriState(last.activity.remote_work)}`}
            detail={`Pilates: ${formatTriState(last.activity.pilates)} (${last.activity.pilates_sessions ?? 0} sesiones)`}
          >
            <QualityBadge quality={last.activity.quality} />
          </Card>
          <Card
            title="Climatización"
            value={formatSeconds(last.climate.any_on_seconds)}
            detail={`Horas-equipo: ${formatSeconds(last.climate.equipment_seconds)} · Energía: ${formatNumber(last.climate.energy_kwh, 2, 'kWh')}`}
          >
            <QualityBadge quality={last.climate.quality} />
          </Card>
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
      <section className="overflow-x-auto">
        <h2 className="mb-2 text-sm font-medium text-neutral-500 dark:text-neutral-400">Serie diaria</h2>
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="text-neutral-500 dark:text-neutral-400">
            <tr>
              <th className="py-1 pr-2 font-medium">Día</th>
              <th className="py-1 pr-2 font-medium">Trabajo</th>
              <th className="py-1 pr-2 font-medium">Visitas</th>
              <th className="py-1 pr-2 font-medium">Clima casa</th>
              <th className="py-1 pr-2 font-medium">Producción</th>
              <th className="py-1 font-medium">Calidad</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date} className="border-t border-neutral-100 dark:border-neutral-700">
                <td className="py-1.5 pr-2">{formatDay(day.date)}</td>
                <td className="py-1.5 pr-2">
                  {day.activity.office === null && day.activity.remote_work === null
                    ? 'desconocido'
                    : [
                        day.activity.office ? 'oficina' : null,
                        day.activity.remote_work ? 'teletrabajo' : null,
                      ]
                        .filter(Boolean)
                        .join(' + ') || 'sin actividad observada'}
                </td>
                <td className="py-1.5 pr-2">{day.visits.confirmed ?? 0}</td>
                <td className="py-1.5 pr-2">{formatSeconds(day.climate.any_on_seconds)}</td>
                <td className="py-1.5 pr-2">{formatNumber(day.energy?.production_kwh ?? null, 2, 'kWh')}</td>
                <td className="py-1.5">{formatQuality(day.activity.quality)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
