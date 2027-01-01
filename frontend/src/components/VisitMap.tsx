import { useCallback, useEffect, useRef } from 'react'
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
Corrección 1/1/2027: la creación asíncrona del mapa dibuja directamente con
los valores vigentes; antes, el efecto de marcadores llegaba antes de que
existiera el mapa y el primer «Ver en el mapa» salía vacío.
*/
export function VisitMap({ visit, places }: { visit: VisitItem; places: PlaceItem[] }) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<import('leaflet').Map | null>(null)
  const markers = useRef<import('leaflet').LayerGroup | null>(null)
  const visitRef = useRef(visit)
  const placesRef = useRef(places)

  // Sincroniza los valores vigentes ANTES de que el init asíncrono dibuje
  useEffect(() => {
    visitRef.current = visit
    placesRef.current = places
  })

  const drawMarkers = useCallback(
    (L: typeof import('leaflet'), target: VisitItem, placeList: PlaceItem[]) => {
      const instance = map.current
      const group = markers.current
      if (!instance || !group) return
      group.clearLayers()
      const center: [number, number] | null =
        target.approx_latitude !== null && target.approx_longitude !== null
          ? [target.approx_latitude, target.approx_longitude]
          : null

      const bounds: [number, number][] = []
      if (center) {
        bounds.push(center)
        L.circleMarker(center, { radius: 7, color: '#0284c7', fillOpacity: 0.9 })
          .addTo(group)
          .bindPopup(
            `Parada · ${formatTime(target.started_at ?? '')}${
              target.duration_seconds ? ` · ${Math.round(target.duration_seconds / 60)} min` : ''
            }`,
          )
          .openPopup()
        if (target.accuracy_m) {
          L.circle(center, {
            radius: target.accuracy_m,
            fillOpacity: 0.08,
            weight: 1,
            color: '#0284c7',
          })
            .addTo(group)
            .bindPopup(`Precisión: ±${Math.round(target.accuracy_m)} m`)
        }
      }
      for (const place of placeList) {
        if (place.latitude === null || place.longitude === null) continue
        if (
          center &&
          distanceM(center[0], center[1], place.latitude, place.longitude) > PLACE_RANGE_M
        )
          continue
        bounds.push([place.latitude, place.longitude])
        L.circleMarker([place.latitude, place.longitude], {
          radius: 6,
          color: '#059669',
          fillOpacity: 0.9,
        })
          .addTo(group)
          .bindPopup(
            `<strong>${place.name}</strong>${place.category ? `<br/>${place.category}` : ''}`,
          )
      }
      if (bounds.length === 1) {
        instance.setView(bounds[0], 17)
      } else if (bounds.length > 1) {
        instance.fitBounds(bounds, { padding: [40, 40] })
      }
    },
    [],
  )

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
        // Dibuja con los valores vigentes: evita la carrera del primer clic
        drawMarkers(L, visitRef.current, placesRef.current)
      })
    }
    return () => {
      disposed = true
      map.current?.remove()
      map.current = null
      markers.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!map.current || !markers.current) return
    import('leaflet').then((L) => drawMarkers(L, visit, places))
  }, [visit, places, drawMarkers])

  return (
    <div
      ref={container}
      className="h-64 w-full rounded-xl border border-neutral-200 dark:border-neutral-700"
      role="img"
      aria-label="Mapa de la parada con círculo de precisión y locales cercanos"
    />
  )
}
