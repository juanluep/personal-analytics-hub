import { useEffect, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { getJson, isOfflineError } from '../api/client'
import type { DashboardDay } from '../api/types'
import { Chart } from '../components/Chart'
import { Card, EmptyState, KpiCard, PageHeader, QualityPill } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { formatDay, formatNumber, formatSeconds, formatTime, formatTriState } from '../format'

const PALETTE = { solar: '#D97706', primary: '#00288E', success: '#006A61' }

export function HomePage() {
  const [updatedAt, setUpdatedAt] = useState<string | null>(null)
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
        setUpdatedAt(new Date().toISOString())
      })
      .catch((exc) => {
        if (isOfflineError(exc)) setError('Sin conexión con el servidor.')
        else setError(exc instanceof Error ? exc.message : 'Error')
        setLoaded(true)
      })
  }, [])

  const last = [...days].reverse().find((day) => day.energy || day.activity.office !== null)
  const pending = days.reduce((total, day) => total + (day.visits.pending ?? 0), 0)
  const confirmed = days.reduce((total, day) => total + (day.visits.confirmed ?? 0), 0)

  const balanceOption: EChartsOption = {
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
        data: days.map((day) => day.energy?.production_kwh ?? null),
      },
      {
        name: 'Consumo',
        type: 'bar',
        itemStyle: { borderRadius: [4, 4, 0, 0] },
        data: days.map((day) => day.energy?.home_kwh ?? null),
      },
      {
        name: 'Autoconsumo',
        type: 'bar',
        itemStyle: { borderRadius: [4, 4, 0, 0] },
        data: days.map((day) => day.energy?.self_consumed_kwh ?? null),
      },
    ],
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Inicio"
        description={`${formatDay(days.at(-1)?.date ?? '')} · Sevilla`}
        actions={<PeriodSelector />}
      />
      {error && <EmptyState message={error} />}
      {loaded && !error && days.length === 0 && (
        <EmptyState message="Sin datos en el periodo seleccionado." />
      )}
      {missing.length > 0 && (
        <p className="type-note text-ink-variant">Días sin datos: {missing.join(', ')}</p>
      )}

      {/* Fila 1: 4 KPIs (escritorio 4×3 cols; móvil 2×2 con display móvil) */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Estado del día"
          value={
            last
              ? [
                  last.activity.office ? 'oficina' : null,
                  last.activity.remote_work ? 'teletrabajo' : null,
                ]
                  .filter(Boolean)
                  .join(' + ') || 'sin actividad observada'
              : 'desconocido'
          }
          detail={`Pilates: ${formatTriState(last?.activity.pilates ?? null)} (${
            last?.activity.pilates_sessions ?? 0
          } sesiones)`}
          quality={last?.activity.quality}
          icon="work_history"
          className="text-[20px]!"
        />
        <KpiCard
          label="Producción solar"
          value={formatNumber(last?.energy?.production_kwh ?? null, 2, 'kWh')}
          detail={`Exportación ${formatNumber(last?.energy?.export_kwh ?? null, 2, 'kWh')}`}
          quality={last?.climate.quality}
          icon="solar_power"
          accent="solar"
        />
        <KpiCard
          label="Consumo hogar"
          value={formatNumber(last?.energy?.home_kwh ?? null, 2, 'kWh')}
          detail={`Importación ${formatNumber(last?.energy?.import_kwh ?? null, 2, 'kWh')} · Clima ${formatSeconds(
            last?.climate.any_on_seconds ?? null,
          )}`}
          icon="home"
          accent="primary"
        />
        <KpiCard
          label="Clima Sevilla"
          value={formatNumber(last?.weather.mean_c ?? null, 1, '°C')}
          detail={
            last?.weather.dataset
              ? `Fuente ${last.weather.source} (${last.weather.dataset === 'station_observation' ? 'estación' : 'reanálisis'})`
              : 'Sin datos meteorológicos'
          }
          icon="partly_cloudy_day"
        />
      </div>

      {/* Fila 2: balance (7 cols) + actividad reciente (5 cols) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card title="Balance energético del periodo" icon="bolt" className="lg:col-span-7">
          {days.some((day) => day.energy) ? (
            <Chart option={balanceOption} height={260} />
          ) : (
            <EmptyState message="Sin datos de energía en el periodo." />
          )}
        </Card>
        <Card title="Actividad reciente y visitas" icon="event_note" className="lg:col-span-5">
          <ul className="flex flex-col gap-2.5">
            {[...days]
              .reverse()
              .slice(0, 6)
              .map((day) => (
                <li key={day.date} className="flex items-center justify-between gap-2">
                  <span className="type-mono text-ink-variant">{day.date.slice(5)}</span>
                  <span className="type-body truncate">
                    {day.activity.office === null && day.activity.remote_work === null
                      ? 'desconocido'
                      : [
                          day.activity.office ? 'oficina' : null,
                          day.activity.remote_work ? 'teletrabajo' : null,
                        ]
                          .filter(Boolean)
                          .join(' + ') || 'sin actividad'}
                  </span>
                  <span className="type-mono text-ink-variant">
                    {day.visits.confirmed ?? 0}✓ · {day.visits.pending ?? 0}·
                  </span>
                </li>
              ))}
          </ul>
          <div className="inset-well flex items-center justify-between">
            <span className="type-body text-ink-variant">Visitas del periodo</span>
            <span className="type-mono">
              {confirmed} confirmadas · {pending} pendientes
            </span>
          </div>
          <QualityPill quality={last?.climate.quality ?? ['missing']} />
        </Card>
      </div>

      {/* Detalle de visita más reciente para contexto rápido */}
      {days.some((day) => (day.visits.pending ?? 0) > 0) && (
        <p className="type-note text-ink-variant">
          Tienes {pending} visitas pendientes de revisar en la pantalla Visitas.
        </p>
      )}
      <p className="type-note text-ink-variant">
        Última actualización {updatedAt ? formatTime(updatedAt) : '—'} · Sondeo HA 60 s
      </p>
    </div>
  )
}
