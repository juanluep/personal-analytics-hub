import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson } from '../api/client'
import type { WeatherDay } from '../api/types'
import { Chart } from '../components/Chart'
import { Card, EmptyState, InsetWell, KpiCard, PageHeader } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatNumber } from '../format'

/** Clima: telemetría con procedencia observación/reanálisis (F06). */
export function WeatherPage() {
  const [days, setDays] = useState<WeatherDay[]>([])
  const [missing, setMissing] = useState<string[]>([])
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const key = (params.get('p') as PeriodKey | null) ?? 'mes'
    const { start, end } = periodToRange(key, params)
    getJson<{ days: WeatherDay[]; missing_days: string[] }>(`/api/v1/weather?start=${start}&end=${end}`)
      .then((payload) => {
        setDays(payload.days)
        setMissing(payload.missing_days)
        setLoaded(true)
      })
  }, [])

  const observed = days.filter((day) => day.weather?.dataset === 'station_observation').length
  const reanalysis = days.filter(
    (day) => day.weather && day.weather.dataset !== 'station_observation',
  ).length

  const tempsOption = useMemo<EChartsOption>(() => {
    return {
      color: ['#00288E', '#BA1A1A', '#1E40AF'],
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 12 } },
      grid: { left: 40, right: 16, top: 24, bottom: 48 },
      xAxis: {
        type: 'category',
        data: days.map((day) => day.date.slice(5)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#C4C5D5' } },
      },
      yAxis: { type: 'value', name: '°C', splitLine: { lineStyle: { color: '#C4C5D5', opacity: 0.5 } } },
      series: [
        { name: 'Media', type: 'line', smooth: true, showSymbol: false, data: days.map((day) => day.weather?.mean_c ?? null) },
        { name: 'Máxima', type: 'line', smooth: true, showSymbol: false, data: days.map((day) => day.weather?.max_c ?? null) },
        { name: 'Mínima', type: 'line', smooth: true, showSymbol: false, data: days.map((day) => day.weather?.min_c ?? null) },
      ],
    }
  }, [days])

  const last = [...days].reverse().find((day) => day.weather)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Clima"
        description="Sevilla · Estación (cuando AEMET se active) y Open-Meteo como reanálisis etiquetado."
        actions={<PeriodSelector />}
      />

      {/* Fila 1: 4 KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Temperatura media"
          value={formatNumber(last?.weather?.mean_c ?? null, 1, '°C')}
          icon="device_thermostat"
          accent="primary"
          className="text-[28px]!"
        />
        <KpiCard
          label="Máxima / mínima"
          value={`${last?.weather?.max_c?.toFixed(1) ?? '—'} / ${last?.weather?.min_c?.toFixed(1) ?? '—'}`}
          icon="thermostat"
          className="text-[28px]!"
        />
        <KpiCard
          label="Lluvia acumulada"
          value={formatNumber(
            days.reduce((total, day) => total + (day.weather?.precipitation_mm ?? 0), 0),
            1,
            'mm',
          )}
          icon="water_drop"
          className="text-[28px]!"
        />
        <KpiCard
          label="Horas de sol"
          value={formatNumber(last?.weather?.sunshine_hours ?? null, 1, 'h')}
          icon="wb_sunny"
          accent="solar"
          className="text-[28px]!"
        />
      </div>

      {/* Fila 2: evolución (7 cols) + fuentes y calidad (5 cols) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card title="Evolución de temperatura" icon="monitoring" className="lg:col-span-7">
          {days.some((day) => day.weather) ? (
            <Chart option={tempsOption} height={260} />
          ) : (
            <EmptyState message="Sin datos meteorológicos en el periodo." />
          )}
        </Card>
        <Card title="Fuentes y calidad" icon="verified" className="lg:col-span-5">
          <InsetWell className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Observación de estación (AEMET)</span>
              <span className="pill pill-neutral">{observed} días</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Reanálisis Open-Meteo</span>
              <span className="pill pill-warn">{reanalysis} días</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Días sin datos</span>
              <span className="pill pill-missing">{missing.length} días</span>
            </div>
          </InsetWell>
          <p className="type-note text-ink-variant">
            El reanálisis es estimación de modelo, nunca medida de estación: se etiqueta siempre
            como tal y la observación tiene preferencia en las cifras (F06).
          </p>
        </Card>
      </div>

      {/* Fila 3: tabla diaria */}
      <Card title="Histórico diario" icon="table_chart" className="overflow-x-auto">
        <table className="table-standard min-w-[640px]">
          <thead>
            <tr>
              <th>Día</th>
              <th className="text-right">Mín (°C)</th>
              <th className="text-right">Máx (°C)</th>
              <th className="text-right">Lluvia (mm)</th>
              <th className="text-right">Sol (h)</th>
              <th>Fuente</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date}>
                <td className="type-mono">{day.date}</td>
                <td className="cell-numeric">{day.weather?.min_c !== undefined ? day.weather?.min_c?.toFixed(1) ?? '—' : '—'}</td>
                <td className="cell-numeric">{day.weather?.max_c !== undefined ? day.weather?.max_c?.toFixed(1) ?? '—' : '—'}</td>
                <td className="cell-numeric">{day.weather?.precipitation_mm !== undefined ? day.weather?.precipitation_mm?.toFixed(1) ?? '—' : '—'}</td>
                <td className="cell-numeric">{day.weather?.sunshine_hours !== undefined ? day.weather?.sunshine_hours?.toFixed(1) ?? '—' : '—'}</td>
                <td>
                  {day.weather ? (
                    <span className={`pill ${day.weather.dataset === 'station_observation' ? 'pill-ok' : 'pill-warn'}`}>
                      {day.weather.provider}
                    </span>
                  ) : (
                    <span className="pill pill-missing">missing</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {loaded && days.every((day) => !day.weather) && (
          <EmptyState message="Sin datos meteorológicos." />
        )}
      </Card>
    </div>
  )
}
