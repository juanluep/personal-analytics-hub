import { useCallback, useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { ApiError, getJson, mutate } from '../api/client'
import type { ActivityDay } from '../api/types'
import { Chart } from '../components/Chart'
import { Card, EmptyState, KpiCard, PageHeader } from '../components/Card'
import { PeriodSelector, periodToRange, type PeriodKey } from '../components/PeriodSelector'
import { exportJson, exportRowsCsv } from '../export'
import { formatQuality, formatTime, formatTriState } from '../format'

/** Actividad: clasificación diaria + Pilates. Sin horas laborales (F01). */
export function ActivityPage() {
  const [updatedAt, setUpdatedAt] = useState<string | null>(null)
  const [days, setDays] = useState<ActivityDay[]>([])
  const [missing, setMissing] = useState<string[]>([])
  const [loaded, setLoaded] = useState(false)
  const [editing, setEditing] = useState<ActivityDay | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const load = useCallback(() => {
    const params = new URLSearchParams(window.location.search)
    const key = (params.get('p') as PeriodKey | null) ?? 'mes'
    const { start, end } = periodToRange(key, params)
    getJson<{ days: ActivityDay[]; missing_days: string[] }>(`/api/v1/activity?start=${start}&end=${end}`)
      .then((payload) => {
        setDays(payload.days)
        setMissing(payload.missing_days)
        setLoaded(true)
        setUpdatedAt(new Date().toISOString())
      })
  }, [])

  useEffect(load, [load])

  const save = async (day: ActivityDay, office: boolean | null, remoteWork: boolean | null) => {
    setMessage(null)
    const body: Record<string, unknown> = {}
    if (office !== null) body.office = office
    if (remoteWork !== null) body.remote_work = remoteWork
    body.expected_revision = day.revision
    try {
      await mutate(`/api/v1/activity/${day.date}`, 'PATCH', body)
      setEditing(null)
      load()
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 409) {
        setMessage('La revisión cambió mientras editabas: recargando…')
        load()
      } else {
        setMessage(exc instanceof Error ? exc.message : 'Error al guardar')
      }
    }
  }

  const officeDays = days.filter((day) => day.office === true).length
  const remoteDays = days.filter((day) => day.remote_work === true).length
  const registered = days.filter(
    (day) => day.office !== null || day.remote_work !== null || day.pilates !== null,
  ).length
  const pilatesSessions = days.reduce((total, day) => total + (day.pilates_sessions ?? 0), 0)

  const sessionsOption = useMemo<EChartsOption>(() => {
    const hasAny = days.some((day) => (day.pilates_sessions ?? 0) > 0)
    if (!hasAny) return { series: [] }
    return {
      color: ['#006A61'],
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 16, top: 16, bottom: 24 },
      xAxis: {
        type: 'category',
        data: days.map((day) => day.date.slice(5)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#C4C5D5' } },
      },
      yAxis: { type: 'value', name: 'sesiones', splitLine: { lineStyle: { color: '#C4C5D5', opacity: 0.5 } } },
      series: [
        {
          name: 'Sesiones de Pilates',
          type: 'bar',
          itemStyle: { borderRadius: [4, 4, 0, 0] },
          data: days.map((day) => day.pilates_sessions ?? 0),
        },
      ],
    }
  }, [days])

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Actividad"
        description="Clasificación diaria de oficina, teletrabajo y Pilates. Sin horas laborales (F01)."
        actions={<PeriodSelector />}
      />
      {message && (
        <p role="alert" className="pill pill-warn px-3 py-1.5">
          {message}
        </p>
      )}
      {missing.length > 0 && (
        <p className="type-note text-ink-variant">Días sin datos: {missing.join(', ')}</p>
      )}

      {/* Fila 1: 3 KPIs adaptados a las reglas del proyecto */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiCard
          label="Días con oficina"
          value={`${officeDays}`}
          detail={`de ${registered} días registrados`}
          icon="work_history"
          className="text-[28px]!"
        />
        <KpiCard
          label="Días con teletrabajo"
          value={`${remoteDays}`}
          detail="señal validada de HA"
          icon="laptop_home"
          accent="primary"
          className="text-[28px]!"
        />
        <KpiCard
          label="Sesiones de Pilates"
          value={`${pilatesSessions}`}
          detail={`estancia ≥ 30 min en la zona`}
          icon="self_improvement"
          accent="success"
          className="text-[28px]!"
        />
      </div>

      {/* Fila 2: serie diaria de sesiones */}
      <Card title="Sesiones de Pilates por día" icon="bar_chart">
        {days.some((day) => (day.pilates_sessions ?? 0) > 0) ? (
          <Chart option={sessionsOption} height={220} />
        ) : (
          <EmptyState message="Sin sesiones de Pilates en el periodo." />
        )}
      </Card>

      {/* Fila 3: registro diario */}
      <Card
        title="Registro diario"
        icon="table_chart"
        className="overflow-x-auto"
      >
        <div className="mb-3 flex flex-wrap gap-2">
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() =>
              exportRowsCsv(
                'actividad.csv',
                ['día', 'oficina', 'teletrabajo', 'pilates', 'sesiones', 'calidad', 'revisión'],
                days.map((day) => [
                  day.date,
                  formatTriState(day.office),
                  formatTriState(day.remote_work),
                  formatTriState(day.pilates),
                  day.pilates_sessions ?? '',
                  formatQuality(day.quality),
                  day.revision,
                ]),
              )
            }
          >
            <span className="material-symbols-outlined" aria-hidden="true">
              download
            </span>
            Exportar CSV
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => exportJson('actividad.json', days)}>
            <span className="material-symbols-outlined" aria-hidden="true">
              code
            </span>
            Exportar JSON
          </button>
        </div>
        {loaded && days.length === 0 && <EmptyState message="Sin datos de actividad en el periodo." />}
        <table className="table-standard min-w-[680px]">
          <thead>
            <tr>
              <th>Día</th>
              <th>Oficina</th>
              <th>Teletrabajo</th>
              <th>Pilates</th>
              <th className="text-right">Sesiones</th>
              <th>Calidad</th>
              <th className="text-right">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date}>
                <td className="type-mono">{day.date}</td>
                <td>{formatTriState(day.office)}</td>
                <td>{formatTriState(day.remote_work)}</td>
                <td>
                  {formatTriState(day.pilates)}
                  {day.pilates_sessions ? (
                    <span className="pill pill-ok ml-2">{day.pilates_sessions}</span>
                  ) : null}
                </td>
                <td className="cell-numeric">{day.pilates_sessions ?? '—'}</td>
                <td>
                  <span className="pill pill-neutral">{formatQuality(day.quality)}</span>
                </td>
                <td className="text-right">
                  {editing?.date === day.date ? (
                    <span className="inline-flex flex-wrap justify-end gap-1">
                      <button type="button" className="btn btn-ghost px-2 py-1 text-[12px]" onClick={() => save(day, true, null)}>
                        Sí oficina
                      </button>
                      <button type="button" className="btn btn-ghost px-2 py-1 text-[12px]" onClick={() => save(day, false, null)}>
                        No oficina
                      </button>
                      <button type="button" className="btn btn-ghost px-2 py-1 text-[12px]" onClick={() => save(day, null, true)}>
                        Sí teletrabajo
                      </button>
                      <button type="button" className="btn btn-ghost px-2 py-1 text-[12px]" onClick={() => setEditing(null)}>
                        Cancelar
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-ghost px-2 py-1 text-[12px]"
                      onClick={() => setEditing(day)}
                    >
                      Corregir{day.manual_override ? ' · manual' : ''}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <p className="type-note text-ink-variant">
        Última actualización {updatedAt ? formatTime(updatedAt) : '—'} · «desconocido» = sin evidencia
        suficiente; lo manual prevalece al recalcular.
      </p>
    </div>
  )
}
