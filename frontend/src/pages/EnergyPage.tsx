import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson, isOfflineError } from '../api/client'
import type { ClimateDay, EnergyDay, PowerPoint } from '../api/types'
import { Chart } from '../components/Chart'
import { EmptyState, QualityBadge } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatSeconds } from '../format'

/** Energía: líneas de potencia W, barras diarias kWh y desglose (F05). */
export function EnergyPage() {
  const [days, setDays] = useState<EnergyDay[]>([])
  const [climate, setClimate] = useState<ClimateDay[]>([])
  const [power, setPower] = useState<{ now: PowerPoint | null; series: PowerPoint[] } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const key = (params.get('p') as PeriodKey | null) ?? 'semana'
    const { start, end } = periodToRange(key, params)
    getJson<{ days: EnergyDay[] }>(`/api/v1/energy?start=${start}&end=${end}`)
      .then((payload) => setDays(payload.days))
      .catch((exc) => setError(exc instanceof Error ? exc.message : 'Error'))
    getJson<{ days: ClimateDay[] }>(`/api/v1/climate?start=${start}&end=${end}`)
      .then((payload) => setClimate(payload.days))
      .catch(() => undefined)
    getJson<{ now: PowerPoint | null; series: PowerPoint[] }>('/api/v1/power?minutes=120')
      .then(setPower)
      .catch((exc) => {
        if (!isOfflineError(exc)) console.warn('sin potencia', exc)
      })
  }, [])

  const metricOf = (day: EnergyDay, key: string) => day.metrics.find((m) => m.key === key)

  const energyOption = useMemo<EChartsOption>(() => {
    const labels = days.map((day) => day.date.slice(5))
    const series: EChartsOption['series'] = [
      'production_kwh',
      'import_kwh',
      'export_kwh',
      'home_kwh',
    ].map((key, index) => ({
      name: ['Producción', 'Importación', 'Exportación', 'Consumo'][index],
      type: 'bar',
      data: days.map((day) => metricOf(day, key)?.value ?? null),
    }))
    return {
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0 },
      grid: { left: 48, right: 16, top: 16, bottom: 48 },
      xAxis: { type: 'category', data: labels },
      yAxis: { type: 'value', name: 'kWh' },
      series,
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days])

  const powerOption = useMemo<EChartsOption>(() => {
    const series = power?.series ?? []
    const labels = series.map((point) => point.t.slice(11, 16))
    return {
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0 },
      grid: { left: 56, right: 16, top: 16, bottom: 48 },
      xAxis: { type: 'category', data: labels },
      yAxis: { type: 'value', name: 'W' },
      series: [
        { name: 'Solar', type: 'line', showSymbol: false, data: series.map((p) => p.solar_w) },
        { name: 'Importación', type: 'line', showSymbol: false, data: series.map((p) => p.import_w) },
        { name: 'Exportación', type: 'line', showSymbol: false, data: series.map((p) => p.export_w) },
        { name: 'Hogar', type: 'line', showSymbol: false, data: series.map((p) => p.home_w) },
      ],
    }
  }, [power])

  const lastWithEnergy = [...days].reverse().find((day) => day.metrics.length > 0)
  const pct = lastWithEnergy
    ? metricOf(lastWithEnergy, 'self_consumption_pct')?.value ?? null
    : null

  return (
    <div className="space-y-6">
      <PeriodSelector />
      {error && <EmptyState message={error} />}
      {power?.now && (
        <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
          <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Potencia instantánea</h3>
          <p className="mt-1 text-lg font-semibold">
            Hogar {power.now.home_w} W · Solar {power.now.solar_w} W · Red{' '}
            {power.now.import_w > 0 ? `importando ${power.now.import_w} W` : `exportando ${power.now.export_w} W`}
          </p>
          {power.series.length > 1 ? (
            <Chart option={powerOption} />
          ) : (
            <p className="mt-2 text-sm text-neutral-500 dark:text-neutral-400">
              Sin suficientes muestras recientes para la gráfica.
            </p>
          )}
        </section>
      )}
      <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
        <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Energía diaria</h3>
        {days.some((day) => day.metrics.length > 0) ? <Chart option={energyOption} /> : <EmptyState message="Sin datos de energía." />}
      </section>
      {lastWithEnergy && pct !== null && (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
            <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Autoconsumo</h3>
            <p className="mt-1 text-2xl font-semibold">{pct.toFixed(2)} %</p>
            <QualityBadge quality={metricOf(lastWithEnergy, 'self_consumption_pct')?.quality ?? []} />
          </div>
          <div className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
            <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Climatización</h3>
            <ul className="mt-1 space-y-1 text-sm">
              {Array.from(
                climate
                  .flatMap((day) => day.equipments)
                  .reduce<Map<string, number>>((map, item) => {
                    map.set(item.key, (map.get(item.key) ?? 0) + (item.on_seconds ?? 0))
                    return map
                  }, new Map<string, number>())
                  .entries(),
              ).map(([key, seconds]) => (
                <li key={key} className="flex justify-between gap-2">
                  <span className="capitalize">{key}</span>
                  <span>{formatSeconds(seconds)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-neutral-500 dark:text-neutral-400">
              Tiempo de compresor no disponible hasta validación física.
            </p>
          </div>
        </section>
      )}
    </div>
  )
}
