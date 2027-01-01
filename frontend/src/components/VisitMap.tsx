import { useEffect, useRef } from 'react'
import type { PlaceItem, VisitItem } from '../api/types'
import { formatTime } from '../format'

const PLACE_RANGE_M = 400

function distanceM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const rad = Math.PI / 180
  const dphi = (lat2 - lat1) * rad
  const dlambda = (lon2 - lon1) * rad
  const a =
    Math.sin(dphi / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dlambda / 2) ** 2
  return 2 * 6_371_000 * Math.asin(Math.sqrt(a))
}

/** Mapa de parada con círculo de precisión y locales cercanos (F07).

Teselas bajo demanda: la PWA no hace precache de teselas (docs/openstreetmap.md).
*/
export function VisitMap({ visit, places }: { visit: VisitItem; places: PlaceItem[] }) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<import('leaflet').Map | null>(null)
  const markers = useRef<import('leaflet').LayerGroup | null>(null)

  useEffect(() => {
    let disposed = false
    if (container.current && !map.current) {
      import('leaflet').then((L) => {
        if (disposed || !container.current) return
        const instance = L.map(container.current).setView([37.389, -5.984], 15)
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        }).addTo(instance)
        markers.current = L.layerGroup().addTo(instance)
        map.current = instance
      })
    }
    return () => {
      disposed = true
      map.current?.remove()
      map.current = null
      markers.current = null
    }
  }, [])

  useEffect(() => {
    const L = map.current
    const group = markers.current
    if (!L || !group) return
    import('leaflet').then((leaflet) => {
      group.clearLayers()
      const center: [number, number] | null =
        visit.approx_latitude !== null && visit.approx_longitude !== null
          ? [visit.approx_latitude, visit.approx_longitude]
          : null

      const bounds: [number, number][] = []
      if (center) {
        bounds.push(center)
        leaflet
          .circleMarker(center, { radius: 7, color: '#0284c7', fillOpacity: 0.9 })
          .addTo(group)
          .bindPopup(
            `Parada · ${formatTime(visit.started_at ?? '')}${
              visit.duration_seconds ? ` · ${Math.round(visit.duration_seconds / 60)} min` : ''
            }`,
          )
          .openPopup()
        if (visit.accuracy_m) {
          leaflet
            .circle(center, {
              radius: visit.accuracy_m,
              fillOpacity: 0.08,
              weight: 1,
              color: '#0284c7',
            })
            .addTo(group)
            .bindPopup(`Precisión: ±${Math.round(visit.accuracy_m)} m`)
        }
      }
      for (const place of places) {
        if (place.latitude === null || place.longitude === null) continue
        if (center && distanceM(center[0], center[1], place.latitude, place.longitude) > PLACE_RANGE_M)
          continue
        bounds.push([place.latitude, place.longitude])
        leaflet
          .circleMarker([place.latitude, place.longitude], {
            radius: 6,
            color: '#059669',
            fillOpacity: 0.9,
          })
          .addTo(group)
          .bindPopup(`<strong>${place.name}</strong>${place.category ? `<br/>${place.category}` : ''}`)
      }
      if (bounds.length === 1) {
        L.setView(bounds[0], 17)
      } else if (bounds.length > 1) {
        L.fitBounds(bounds, { padding: [40, 40] })
      }
    })
  }, [visit, places])

  return (
    <div
      ref={container}
      className="h-64 w-full rounded-xl border border-neutral-200 dark:border-neutral-700"
      role="img"
      aria-label="Mapa de la parada con círculo de precisión y locales cercanos"
    />
  )
}
