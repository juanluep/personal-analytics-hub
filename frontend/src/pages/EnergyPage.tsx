import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson, isOfflineError } from '../api/client'
import type { ClimateDay, EnergyDay, PowerPoint } from '../api/types'
import { Chart } from '../components/Chart'
import { EmptyState, PageHeader, QualityBadge } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatSeconds } from '../format'

const PALETTE = ['#f59e0b', '#0284c7', '#059669', '#7c3aed', '#dc2626']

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
      itemStyle: { borderRadius: [4, 4, 0, 0] },
      data: days.map((day) => metricOf(day, key)?.value ?? null),
    }))
    return {
      color: PALETTE,
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8 },
      grid: { left: 48, right: 16, top: 24, bottom: 48 },
      xAxis: { type: 'category', data: labels, axisTick: { show: false } },
      yAxis: { type: 'value', name: 'kWh', splitLine: { lineStyle: { opacity: 0.25 } } },
      series,
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days])

  const powerOption = useMemo<EChartsOption>(() => {
    const series = power?.series ?? []
    const labels = series.map((point) => point.t.slice(11, 16))
    return {
      color: PALETTE,
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8 },
      grid: { left: 56, right: 16, top: 24, bottom: 48 },
      xAxis: { type: 'category', data: labels, axisTick: { show: false } },
      yAxis: { type: 'value', name: 'W', splitLine: { lineStyle: { opacity: 0.25 } } },
      series: [
        { name: 'Solar', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.solar_w) },
        { name: 'Importación', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.import_w) },
        { name: 'Exportación', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.export_w) },
        { name: 'Hogar', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.home_w) },
      ],
    }
  }, [power])

  const lastWithEnergy = [...days].reverse().find((day) => day.metrics.length > 0)
  const pct = lastWithEnergy
    ? metricOf(lastWithEnergy, 'self_consumption_pct')?.value ?? null
    : null

  return (
    <div className="space-y-5">
      <PageHeader
        title="Energía"
        description="Potencia instantánea, energía diaria y balance solar/red/casa. El compresor no se valida aún."
      />
      <PeriodSelector />
      {error && <EmptyState message={error} />}
      {power?.now && (
        <section className="pah-card p-5">
          <h3 className="pah-card-title">Potencia instantánea</h3>
          <p className="pah-card-value !text-lg">
            Hogar {power.now.home_w} W · Solar {power.now.solar_w} W ·{' '}
            {power.now.import_w > 0
              ? `importando ${power.now.import_w} W`
              : `exportando ${power.now.export_w} W`}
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
      <section className="pah-card p-5">
        <h3 className="pah-card-title">Energía diaria</h3>
        {days.some((day) => day.metrics.length > 0) ? (
          <Chart option={energyOption} />
        ) : (
          <EmptyState message="Sin datos de energía." />
        )}
      </section>
      {lastWithEnergy && pct !== null && (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="pah-card p-5">
            <h3 className="pah-card-title">Autoconsumo</h3>
            <p className="pah-card-value">{pct.toFixed(2)} %</p>
            <QualityBadge quality={metricOf(lastWithEnergy, 'self_consumption_pct')?.quality ?? []} />
          </div>
          <div className="pah-card p-5">
            <h3 className="pah-card-title">Climatización</h3>
            <ul className="mt-2 space-y-1.5 text-sm">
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
