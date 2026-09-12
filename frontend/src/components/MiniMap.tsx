import { PALETTE } from '../lib/palette'
import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import { coveragePolygon, BASEMAPS, SITAPURA, type BasemapKey } from '../lib/mapStyles'

export default function MiniMap({
  latitude,
  longitude,
  basemap = 'liberty',
  height = 240,
  label,
}: {
  latitude: number | null
  longitude: number | null
  basemap?: BasemapKey
  height?: number
  label?: string
}) {
  const container = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)

  useEffect(() => {
    if (!container.current || latitude === null || longitude === null) return
    const map = new maplibregl.Map({
      container: container.current,
      style: BASEMAPS[basemap].style,
      center: [longitude, latitude],
      zoom: 14.6,
      pitch: 35,
      attributionControl: false,
    })
    mapRef.current = map
    map.addControl(
      new maplibregl.NavigationControl({ visualizePitch: true }),
      'top-right',
    )
    map.addControl(
      new maplibregl.AttributionControl({ compact: true }),
      'bottom-right',
    )

    map.on('load', () => {
      map.addSource('coverage', {
        type: 'geojson',
        data: coveragePolygon(
          SITAPURA.latitude,
          SITAPURA.longitude,
          SITAPURA.radius_m,
        ),
      })
      map.addLayer({
        id: 'coverage-line',
        type: 'line',
        source: 'coverage',
        paint: {
          'line-color': PALETTE.amber,
          'line-width': 1.5,
          'line-dasharray': [3, 2],
        },
      })
      new maplibregl.Marker({ color: PALETTE.amber })
        .setLngLat([longitude, latitude])
        .addTo(map)
    })

    return () => map.remove()
  }, [latitude, longitude, basemap])

  if (latitude === null || longitude === null) {
    return (
      <div
        style={{ height }}
        className="flex items-center justify-center rounded-sm border border-dashed border-line text-xs text-text-faint"
      >
        No coordinate on this lead, so there is nothing to place on a map.
      </div>
    )
  }

  return (
    <div className="overflow-hidden rounded-sm border border-line">
      <div ref={container} style={{ height }} />
      {label && (
        <div className="border-t border-line bg-surface px-2 py-1 text-label text-text-faint">
          {label}
        </div>
      )}
    </div>
  )
}
