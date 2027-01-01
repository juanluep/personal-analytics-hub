import { useEffect, useState } from 'react'
import { getJson } from '../api/client'
import { PageHeader } from '../components/Card'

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

/** Ajustes de solo lectura, sin secretos (F10). */
export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsPayload | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getJson<SettingsPayload>('/api/v1/settings')
      .then(setSettings)
      .catch((exc) => setError(exc instanceof Error ? exc.message : 'Error'))
  }, [])

  if (error) return <p className="text-sm text-red-600 dark:text-red-300">{error}</p>
  if (!settings) return <p className="text-sm text-neutral-500 dark:text-neutral-400">Cargando…</p>

  const rows: [string, string][] = [
    ['Entorno', settings.app_env],
    ['Zona horaria', settings.app_timezone],
    ['Home Assistant conectado', settings.ha_url_set ? 'sí' : 'no'],
    ['Sondeo HA', `${settings.ha_poll_seconds} s`],
    ['Ventana de backfill', `${settings.ha_backfill_days} días`],
    ['Fuente Kiosk (nube)', settings.ha_kiosk_enabled ? 'activada' : 'desactivada'],
    ['Retención de coordenadas', `${settings.location_retention_days} días (TTL)`],
    ['Reconsulta meteorológica', `${settings.weather_requery_days} días`],
    ['AEMET', settings.aemet_configured ? 'configurado' : 'pendiente de clave y estación'],
    ['Informes por correo', settings.reports_enabled ? 'activados' : 'desactivados (fase 6)'],
    ['Consultas externas OSM', settings.osm_lookup_enabled ? 'activadas' : 'desactivadas'],
    ['IA de informes', settings.ai_enabled ? 'activada' : 'desactivada'],
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="Ajustes"
        description="Configuración vigente, de solo lectura y sin secretos."
      />
      <table className="pah-table">
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label} className="">
              <td className="text-neutral-500 dark:text-neutral-400">{label}</td>
              <td >{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="list-disc space-y-1 pl-5 text-sm text-neutral-500 dark:text-neutral-400">
        {settings.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      <p className="text-xs text-neutral-400 dark:text-neutral-500">
        Ningún secreto se muestra ni se envía al navegador.
      </p>
    </div>
  )
}
