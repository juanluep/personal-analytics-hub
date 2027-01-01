import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson, isOfflineError } from '../api/client'
import type { ClimateDay, EnergyDay, PowerPoint } from '../api/types'
import { Chart } from '../components/Chart'
import { Card, EmptyState, InsetWell, KpiCard, PageHeader, QualityPill } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatNumber, formatSeconds } from '../format'

const PALETTE = { solar: '#D97706', primary: '#00288E', success: '#006A61', neutral: '#757684' }

/** Energía: potencia instantánea, curva solar/red y desglose de flujo (F05). */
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
  const totals = useMemo(() => {
    const sum = (key: string) =>
      days.reduce((total, day) => total + (metricOf(day, key)?.value ?? 0), 0)
    return {
      production: sum('production_kwh'),
      home: sum('home_kwh'),
      selfConsumedPct:
        metricOf(days.at(-1) ?? ({ date: '', metrics: [] } as EnergyDay), 'self_consumption_pct')?.value ?? null,
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days])

  const powerOption = useMemo<EChartsOption>(() => {
    const series = power?.series ?? []
    return {
      color: [PALETTE.solar, PALETTE.primary, PALETTE.success, PALETTE.neutral],
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 12 } },
      grid: { left: 56, right: 16, top: 24, bottom: 48 },
      xAxis: {
        type: 'category',
        data: series.map((point) => point.t.slice(11, 16)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#C4C5D5' } },
      },
      yAxis: { type: 'value', name: 'W', splitLine: { lineStyle: { color: '#C4C5D5', opacity: 0.5 } } },
      series: [
        { name: 'Solar', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.solar_w) },
        { name: 'Importación', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.import_w) },
        { name: 'Exportación', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.export_w) },
        { name: 'Hogar', type: 'line', smooth: true, showSymbol: false, data: series.map((p) => p.home_w) },
      ],
    }
  }, [power])

  const dailyOption = useMemo<EChartsOption>(() => {
    return {
      color: [PALETTE.solar, PALETTE.primary, PALETTE.success],
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 12 } },
      grid: { left: 48, right: 16, top: 24, bottom: 48 },
      xAxis: {
        type: 'category',
        data: days.map((day) => day.date.slice(5)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#C4C5D5' } },
      },
      yAxis: { type: 'value', name: 'kWh', splitLine: { lineStyle: { color: '#C4C5D5', opacity: 0.5 } } },
      series: [
        {
          name: 'Solar',
          type: 'bar',
          itemStyle: { borderRadius: [4, 4, 0, 0] },
          data: days.map((day) => metricOf(day, 'production_kwh')?.value ?? null),
        },
        {
          name: 'Consumo',
          type: 'bar',
          itemStyle: { borderRadius: [4, 4, 0, 0] },
          data: days.map((day) => metricOf(day, 'home_kwh')?.value ?? null),
        },
        {
          name: 'Exportación',
          type: 'bar',
          itemStyle: { borderRadius: [4, 4, 0, 0] },
          data: days.map((day) => metricOf(day, 'export_kwh')?.value ?? null),
        },
      ],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days])

  const flowScale = Math.max(
    totals.production,
    days.reduce((total, day) => total + (metricOf(day, 'import_kwh')?.value ?? 0), 0),
    days.reduce((total, day) => total + (metricOf(day, 'export_kwh')?.value ?? 0), 0),
    1,
  )
  const flowRow = (label: string, value: number, color: string) => (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between">
        <span className="type-body text-ink-variant">{label}</span>
        <span className="type-mono">{formatNumber(value, 2, 'kWh')}</span>
      </div>
      <div className="h-2 rounded-full bg-well-strong">
        <div
          className="h-2 rounded-full"
          style={{ width: `${Math.min(100, (value / flowScale) * 100)}%`, backgroundColor: color }}
          aria-hidden="true"
        />
      </div>
    </div>
  )

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Energía"
        description="Solar, red y consumo. El compresor no se valida aún (F04)."
        actions={<PeriodSelector />}
      />
      {error && <EmptyState message={error} />}

      {/* Fila 1: 4 KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Potencia instantánea"
          value={power?.now ? `${power.now.home_w}` : '—'}
          detail={
            power?.now
              ? `W en hogar · solar ${power.now.solar_w} W · ${
                  power.now.import_w > 0 ? `importando ${power.now.import_w} W` : `exportando ${power.now.export_w} W`
                }`
              : 'sin muestras recientes'
          }
          icon="bolt"
          accent="primary"
          className="text-[28px]!"
        />
        <KpiCard
          label="Producción solar"
          value={formatNumber(totals.production, 2, 'kWh')}
          detail="acumulado del periodo"
          icon="solar_power"
          accent="solar"
          className="text-[28px]!"
        />
        <KpiCard
          label="Consumo total"
          value={formatNumber(totals.home, 2, 'kWh')}
          detail="hogar en el periodo"
          icon="home"
          accent="primary"
          className="text-[28px]!"
        />
        <KpiCard
          label="Autoconsumo"
          value={formatNumber(totals.selfConsumedPct, 2, '%')}
          detail="último día con datos"
          icon="recycling"
          accent="success"
          className="text-[28px]!"
        />
      </div>

      {/* Fila 2: curva (8 cols) + desglose de flujo (4 cols) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card title="Curva de potencia (2 h)" icon="monitoring" className="lg:col-span-8">
          {power && power.series.length > 1 ? (
            <Chart option={powerOption} height={260} />
          ) : (
            <EmptyState message="Sin muestras suficientes de potencia instantánea." />
          )}
        </Card>
        <Card title="Desglose de flujo" icon="swap_vert" className="lg:col-span-4">
          <InsetWell className="flex flex-col gap-4">
            {flowRow(
              'Importación de red',
              days.reduce((total, day) => total + (metricOf(day, 'import_kwh')?.value ?? 0), 0),
              PALETTE.primary,
            )}
            {flowRow(
              'Exportación',
              days.reduce((total, day) => total + (metricOf(day, 'export_kwh')?.value ?? 0), 0),
              PALETTE.success,
            )}
            {flowRow('Producción solar', totals.production, PALETTE.solar)}
          </InsetWell>
          <div className="flex flex-col gap-2">
            <span className="type-subtitle">Climatización por equipo</span>
            {Array.from(
              climate
                .flatMap((day) => day.equipments)
                .reduce<Map<string, number>>((map, item) => {
                  map.set(item.key, (map.get(item.key) ?? 0) + (item.on_seconds ?? 0))
                  return map
                }, new Map<string, number>())
                .entries(),
            ).map(([key, seconds]) => (
              <div key={key} className="flex items-baseline justify-between">
                <span className="type-body capitalize text-ink-variant">{key}</span>
                <span className="type-mono">{formatSeconds(seconds)}</span>
              </div>
            ))}
          </div>
          <QualityPill quality={metricOf(days.at(-1) ?? ({ date: '', metrics: [] } as EnergyDay), 'production_kwh')?.quality ?? ['missing']} />
        </Card>
      </div>

      {/* Serie diaria en barras */}
      <Card title="Serie diaria" icon="bar_chart">
        {days.some((day) => day.metrics.length > 0) ? (
          <Chart option={dailyOption} height={240} />
        ) : (
          <EmptyState message="Sin datos de energía en el periodo." />
        )}
      </Card>

      {/* Fila 3: serie diaria en tabla */}
      <Card title="Serie diaria de energía" icon="table_chart" className="overflow-x-auto">
        <table className="table-standard min-w-[640px]">
          <thead>
            <tr>
              <th>Fecha</th>
              <th className="text-right">Solar (kWh)</th>
              <th className="text-right">Consumo (kWh)</th>
              <th className="text-right">Red (kWh)</th>
              <th className="text-right">Autoconsumo (%)</th>
              <th>Calidad</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => {
              const production = metricOf(day, 'production_kwh')
              const home = metricOf(day, 'home_kwh')
              const gridImport = metricOf(day, 'import_kwh')
              const pct = metricOf(day, 'self_consumption_pct')
              return (
                <tr key={day.date}>
                  <td className="type-mono">{day.date}</td>
                  <td className="cell-numeric">{production?.value !== undefined ? production.value?.toFixed(2) : '—'}</td>
                  <td className="cell-numeric">{home?.value !== undefined ? home.value?.toFixed(2) : '—'}</td>
                  <td className="cell-numeric">{gridImport?.value !== undefined ? gridImport.value?.toFixed(2) : '—'}</td>
                  <td className="cell-numeric">{pct?.value !== undefined ? pct.value?.toFixed(2) : '—'}</td>
                  <td>
                    {day.metrics.length > 0 ? (
                      <span className={`pill ${(production?.quality ?? []).includes('missing') ? 'pill-missing' : 'pill-ok'}`}>
                        {(production?.quality ?? ['ok']).join(' · ')}
                      </span>
                    ) : (
                      <span className="pill pill-missing">missing</span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {days.length === 0 && <EmptyState message="Sin datos de energía en el periodo." />}
      </Card>
      <p className="type-note text-ink-variant">
        Las cifras ausentes se muestran como «—»: nunca se presentan como cero (F05).
      </p>
    </div>
  )
}
