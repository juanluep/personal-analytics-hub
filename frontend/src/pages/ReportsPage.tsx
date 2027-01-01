import { useCallback, useEffect, useState } from 'react'
import { ApiError, getJson, mutate } from '../api/client'
import { Card, EmptyState, PageHeader } from '../components/Card'
import { isoDaysAgo, todayIso } from '../format'

interface ReportRow {
  id: number
  report_type: 'daily' | 'weekly'
  period_start: string
  period_end_exclusive: string
  revision: number
  status: string
  message_id: string | null
  sent_at: string | null
  error: string | null
  method_version: string
  created_at: string | null
}

interface PreviewResponse {
  title: string
  html: string
  plain_text: string
  missing_days: string[]
}

/** Informes: historial, vista previa sin envío y envío desactivado (fase 6). */
export function ReportsPage() {
  const [reports, setReports] = useState<ReportRow[]>([])
  const [preview, setPreview] = useState<PreviewResponse | null>(null)
  const [date, setDate] = useState(isoDaysAgo(1))
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  const load = useCallback(() => {
    getJson<{ reports: ReportRow[] }>('/api/v1/reports')
      .then((payload) => setReports(payload.reports))
      .catch((exc) => setMessage(exc instanceof Error ? exc.message : 'Error'))
  }, [])

  useEffect(load, [load])

  const doPreview = async () => {
    setBusy(true)
    setMessage(null)
    try {
      const payload = await mutate<PreviewResponse>('/api/v1/reports/preview', 'POST', {
        report_type: 'daily',
        date,
      })
      setPreview(payload)
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : 'Error en la vista previa')
    } finally {
      setBusy(false)
    }
  }

  const doGenerate = async () => {
    setBusy(true)
    setMessage(null)
    try {
      await mutate('/api/v1/reports/generate', 'POST', {
        report_type: 'daily',
        date,
      })
      setMessage('Informe generado y guardado (sin envío).')
      load()
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : 'Error al generar')
    } finally {
      setBusy(false)
    }
  }

  const doSend = async (report: ReportRow) => {
    setMessage(null)
    try {
      await mutate(`/api/v1/reports/${report.id}/send`, 'POST', {})
    } catch (exc) {
      if (exc instanceof ApiError && exc.code === 'reports_disabled') {
        setMessage('El envío está desactivado hasta la prueba autorizada (fase 6).')
      } else if (exc instanceof ApiError && exc.code === 'smtp_not_configured') {
        setMessage('Falta configurar SMTP y destinatario en .env para poder enviar.')
      } else {
        setMessage(exc instanceof Error ? exc.message : 'Error al enviar')
      }
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Informes"
        description="Vista previa y generación sin envío. El envío real está desactivado hasta la prueba autorizada."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor="report-date">
              Fecha del informe
            </label>
            <input
              id="report-date"
              type="date"
              value={date}
              max={todayIso()}
              onChange={(event) => setDate(event.target.value)}
              className="input !w-auto"
            />
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={doPreview}>
              <span className="material-symbols-outlined" aria-hidden="true">visibility</span>
              Vista previa
            </button>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={doGenerate}>
              <span className="material-symbols-outlined" aria-hidden="true">summarize</span>
              Generar informe
            </button>
          </div>
        }
      />
      {message && (
        <p role="alert" className="pill pill-warn px-3 py-1.5">
          {message}
        </p>
      )}

      <Card title="Vista previa (sin envío)" icon="preview">
        {preview ? (
          <>
            <p className="type-subtitle">{preview.title}</p>
            <iframe
              title="Vista previa del informe"
              srcDoc={preview.html}
              className="h-[520px] w-full rounded-md border border-line bg-white"
              sandbox=""
            />
            {preview.missing_days.length > 0 && (
              <p className="type-note text-ink-variant">
                Días sin datos en el periodo: {preview.missing_days.join(', ')}.
              </p>
            )}
          </>
        ) : (
          <EmptyState message="Elige una fecha y pulsa «Vista previa» para ver el informe del día sin enviar nada." />
        )}
      </Card>

      <Card title="Historial de informes" icon="history" className="overflow-x-auto">
        {reports.length === 0 ? (
          <EmptyState message="Sin informes generados todavía." />
        ) : (
          <table className="table-standard min-w-[640px]">
            <thead>
              <tr>
                <th>Tipo</th>
                <th>Periodo</th>
                <th className="text-right">Revisión</th>
                <th>Estado</th>
                <th>Generado</th>
                <th className="text-right">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((report) => (
                <tr key={report.id}>
                  <td>{report.report_type === 'daily' ? 'Diario' : 'Semanal'}</td>
                  <td className="type-mono">{report.period_start}</td>
                  <td className="cell-numeric">{report.revision}</td>
                  <td>
                    <span
                      className={`pill ${
                        report.status === 'sent'
                          ? 'pill-ok'
                          : report.status === 'failed'
                            ? 'pill-missing'
                            : 'pill-warn'
                      }`}
                    >
                      {report.status}
                    </span>
                  </td>
                  <td className="type-mono">{report.created_at?.slice(0, 16).replace('T', ' ') ?? '—'}</td>
                  <td className="text-right">
                    <button
                      type="button"
                      className="btn btn-ghost px-2 py-1 text-[12px]"
                      onClick={() => doSend(report)}
                    >
                      Enviar
                    </button>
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
