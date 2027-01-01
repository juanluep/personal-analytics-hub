import { useEffect, useRef } from 'react'
import type { VisitItem } from '../api/types'
import { formatTime } from '../format'

/** Mapa de parada con círculo de precisión y atribución OSM (F07).

Teselas bajo demanda: la PWA no hace precache de teselas (docs/openstreetmap.md).
*/
export function VisitMap({ visit }: { visit: VisitItem }) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<import('leaflet').Map | null>(null)

  useEffect(() => {
    let disposed = false
    if (container.current && !map.current) {
      import('leaflet').then((L) => {
        if (disposed || !container.current) return
        if (!import.meta.env) return
        const instance = L.map(container.current).setView([37.389, -5.984], 15)
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        }).addTo(instance)
        map.current = instance
      })
    }
    return () => {
      disposed = true
      map.current?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    if (!map.current || visit.approx_latitude === null || visit.approx_longitude === null) return
    import('leaflet').then((L) => {
      const center: [number, number] = [visit.approx_latitude!, visit.approx_longitude!]
      map.current!.setView(center, 17)
      L.circleMarker(center, { radius: 6 })
        .addTo(map.current!)
        .bindPopup(
          `${formatTime(visit.started_at ?? '')} · ${visit.duration_seconds ? Math.round(visit.duration_seconds / 60) + ' min' : 'duración desconocida'}`,
        )
        .openPopup()
      if (visit.accuracy_m) {
        L.circle(center, { radius: visit.accuracy_m, fillOpacity: 0.08, weight: 1 })
          .addTo(map.current!)
          .bindPopup(`Precisión: ±${Math.round(visit.accuracy_m)} m`)
      }
    })
  }, [visit])

  return (
    <div
      ref={container}
      className="h-56 w-full rounded-lg border border-neutral-200 dark:border-neutral-700"
      role="img"
      aria-label="Mapa de la parada con círculo de precisión"
    />
  )
}
