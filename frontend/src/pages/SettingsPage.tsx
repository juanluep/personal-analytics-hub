import { useEffect, useState } from 'react'
import { getJson } from '../api/client'
import { Card, InsetWell, PageHeader } from '../components/Card'

interface SettingsPayload {
  app_env: string
  app_timezone: string
  ha_url_set: boolean
  ha_poll_seconds: number
  ha_backfill_days: number
  ha_kiosk_enabled: boolean
  location_retention_days: number
  weather_requery_days: number
  aemet_configured: boolean
  reports_enabled: boolean
  osm_lookup_enabled: boolean
  ai_enabled: boolean
  notes: string[]
}

interface SourcesPayload {
  sources: Array<{
    key: string
    kind: string
    enabled: boolean
    last_success_at: string | null
    entities: number
  }>
}

/** Ajustes según design.md 5.7: conexiones, sensores y preferencias. Sin secretos. */
export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsPayload | null>(null)
  const [sources, setSources] = useState<SourcesPayload | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getJson<SettingsPayload>('/api/v1/settings')
      .then(setSettings)
      .catch((exc) => setError(exc instanceof Error ? exc.message : 'Error'))
    getJson<SourcesPayload>('/api/v1/sources')
      .then(setSources)
      .catch(() => undefined)
  }, [])

  if (error) return <p className="type-body text-error">{error}</p>
  if (!settings) return <p className="type-body text-ink-variant">Cargando…</p>

  const ha = sources?.sources.find((source) => source.key === 'home_assistant')

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Ajustes" description="Integraciones, umbrales y preferencias (solo lectura)." />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Tarjeta 1: conexión Home Assistant */}
        <Card title="Conexión Home Assistant" icon="hub">
          <InsetWell className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Instancia</span>
              <span className="type-mono">{settings.ha_url_set ? 'configurada' : 'sin URL'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Intervalo de sondeo</span>
              <span className="type-mono">{settings.ha_poll_seconds} s</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Última ingesta correcta</span>
              <span className="type-mono">
                {ha?.last_success_at ? new Date(ha.last_success_at).toLocaleString('es-ES') : '—'}
              </span>
            </div>
          </InsetWell>
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-success" aria-hidden="true" />
            <span className="type-body font-medium text-success">activo</span>
            <span className="pill pill-neutral ml-auto">HA · {settings.ha_poll_seconds} s</span>
          </div>
        </Card>

        {/* Tarjeta 2: sensores mapeados */}
        <Card title="Sensores mapeados" icon="sensors">
          <InsetWell className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Entidades del catálogo</span>
              <span className="type-mono">{ha?.entities ?? '—'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Ventana de backfill</span>
              <span className="type-mono">{settings.ha_backfill_days} días</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="type-body text-ink-variant">Fuente Kiosk (nube)</span>
              <span className={`pill ${settings.ha_kiosk_enabled ? 'pill-ok' : 'pill-neutral'}`}>
                {settings.ha_kiosk_enabled ? 'activada' : 'desactivada'}
              </span>
            </div>
          </InsetWell>
          <p className="type-note text-ink-variant">
            Estado por entidad disponible vía API de fuentes; salud individual de sensores en el
            panel de Home Assistant.
          </p>
        </Card>
      </div>

      {/* Tarjeta 3: preferencias y privacidad */}
      <Card title="Preferencias y privacidad" icon="tune">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <InsetWell>
            <p className="type-subtitle mb-1">Zona horaria</p>
            <p className="type-mono">{settings.app_timezone}</p>
          </InsetWell>
          <InsetWell>
            <p className="type-subtitle mb-1">Unidades</p>
            <p className="type-mono">Métrico · kWh · °C</p>
          </InsetWell>
          <InsetWell>
            <p className="type-subtitle mb-1">Retención de coordenadas</p>
            <p className="type-mono">{settings.location_retention_days} días · purga diaria</p>
          </InsetWell>
        </div>
        <div className="flex flex-wrap gap-2">
          <span className={`pill ${settings.aemet_configured ? 'pill-ok' : 'pill-warn'}`}>
            AEMET {settings.aemet_configured ? 'configurado' : 'pendiente'}
          </span>
          <span className="pill pill-neutral">Informes {settings.reports_enabled ? 'activados' : 'desactivados'}</span>
          <span className="pill pill-neutral">OSM {settings.osm_lookup_enabled ? 'activado' : 'desactivado'}</span>
          <span className="pill pill-neutral">IA {settings.ai_enabled ? 'activada' : 'desactivada'}</span>
        </div>
        <ul className="list-disc pl-5">
          {settings.notes.map((note) => (
            <li key={note} className="type-note text-ink-variant">
              {note}
            </li>
          ))}
        </ul>
      </Card>
      <p className="type-note text-ink-variant">
        Ningún secreto se muestra ni se envía al navegador. La edición de umbrales llega con la
        fase de informes.
      </p>
    </div>
  )
}
