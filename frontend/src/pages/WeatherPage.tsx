import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson } from '../api/client'
import type { WeatherDay } from '../api/types'
import { Chart } from '../components/Chart'
import { EmptyState } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatNumber } from '../format'

/** Meteorología: series con procedencia observación/reanálisis (F06). */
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

  const tempsOption = useMemo<EChartsOption>(() => {
    const labels = days.map((day) => day.date.slice(5))
    return {
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0 },
      grid: { left: 40, right: 16, top: 16, bottom: 48 },
      xAxis: { type: 'category', data: labels },
      yAxis: { type: 'value', name: '°C' },
      series: [
        { name: 'Media', type: 'line', data: days.map((day) => day.weather?.mean_c ?? null) },
        { name: 'Máxima', type: 'line', data: days.map((day) => day.weather?.max_c ?? null) },
        { name: 'Mínima', type: 'line', data: days.map((day) => day.weather?.min_c ?? null) },
      ],
    }
  }, [days])

  const rainOption = useMemo<EChartsOption>(() => {
    const labels = days.map((day) => day.date.slice(5))
    return {
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 16, top: 16, bottom: 24 },
      xAxis: { type: 'category', data: labels },
      yAxis: { type: 'value', name: 'mm' },
      series: [
        { name: 'Lluvia', type: 'bar', data: days.map((day) => day.weather?.precipitation_mm ?? null) },
      ],
    }
  }, [days])

  const observed = days.filter((day) => day.weather?.dataset === 'station_observation').length
  const reanalysis = days.filter(
    (day) => day.weather && day.weather.dataset !== 'station_observation',
  ).length

  return (
    <div className="space-y-6">
      <PeriodSelector />
      <p className="text-sm text-neutral-500 dark:text-neutral-400">
        Fuente preferente: estación ({observed} días) frente a reanálisis ({reanalysis} días).
        El reanálisis es estimación de modelo, nunca medida de estación.
        {missing.length > 0 && ` Días sin datos: ${missing.join(', ')}.`}
      </p>
      {loaded && days.every((day) => !day.weather) && <EmptyState message="Sin datos meteorológicos." />}
      <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
        <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Temperaturas</h3>
        <Chart option={tempsOption} />
      </section>
      <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-neutral-700 dark:bg-neutral-800">
        <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">Lluvia</h3>
        <Chart option={rainOption} />
      </section>
      <section className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="text-neutral-500 dark:text-neutral-400">
            <tr>
              <th className="py-1 pr-2 font-medium">Día</th>
              <th className="py-1 pr-2 font-medium">Media</th>
              <th className="py-1 pr-2 font-medium">Máx/Mín</th>
              <th className="py-1 pr-2 font-medium">Lluvia</th>
              <th className="py-1 pr-2 font-medium">Sol</th>
              <th className="py-1 font-medium">Fuente</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date} className="border-t border-neutral-100 dark:border-neutral-700">
                <td className="py-1.5 pr-2">{day.date}</td>
                <td className="py-1.5 pr-2">{formatNumber(day.weather?.mean_c ?? null, 1, '°C')}</td>
                <td className="py-1.5 pr-2">
                  {formatNumber(day.weather?.max_c ?? null, 1)} / {formatNumber(day.weather?.min_c ?? null, 1)}
                </td>
                <td className="py-1.5 pr-2">{formatNumber(day.weather?.precipitation_mm ?? null, 1, 'mm')}</td>
                <td className="py-1.5 pr-2">{formatNumber(day.weather?.sunshine_hours ?? null, 1, 'h')}</td>
                <td className="py-1.5">
                  {day.weather
                    ? `${day.weather.provider} (${day.weather.dataset === 'station_observation' ? 'estación' : 'reanálisis'})`
                    : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
