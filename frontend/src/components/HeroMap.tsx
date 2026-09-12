import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import type { Lead } from '../lib/types'
import { BASEMAPS, SITAPURA, coveragePolygon } from '../lib/mapStyles'
import { routingMeta } from '../lib/routing'
import { useProgress } from '../lib/progress'

const HERO_CENTER: [number, number] = [SITAPURA.longitude, SITAPURA.latitude]
const ESTATE_CENTER: [number, number] = [
  SITAPURA.longitude + 0.012,
  SITAPURA.latitude - 0.006,
]

interface FlightState {
  progress: number
  pins: number
}

export interface HeroMapHandle {
  setFlight: (state: FlightState) => void
  flyTo: (longitude: number, latitude: number, zoom?: number) => void
  reset: () => void
}

interface HudReadout {
  zoom: number
  lng: number
  lat: number
  pins: number
}

interface PinEntry {
  inner: HTMLElement
  wrapper: HTMLElement
  order: number
  hero: boolean
}

function interpolate(a: number, b: number, t: number): number {
  return a + (b - a) * t
}

function pointInBounds(
  bounds: maplibregl.LngLatBounds,
  longitude: number,
  latitude: number,
): boolean {
  return (
    longitude >= bounds.getWest() &&
    longitude <= bounds.getEast() &&
    latitude >= bounds.getSouth() &&
    latitude <= bounds.getNorth()
  )
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

const HeroMap = forwardRef<HeroMapHandle, { leads: Lead[] }>(function HeroMap(
  { leads },
  ref,
) {
  const container = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const pins = useRef<PinEntry[]>([])
  const flight = useRef<FlightState>({ progress: 0, pins: 0 })
  const locatedRef = useRef<Lead[]>([])
  const recomputeRef = useRef<() => void>(() => {})
  const mark = useProgress((state) => state.mark)
  const [ready, setReady] = useState(false)
  const [hud, setHud] = useState<HudReadout>({
    zoom: 12.4,
    lng: HERO_CENTER[0],
    lat: HERO_CENTER[1],
    pins: 0,
  })

  const located = useMemo(
    () =>
      leads.filter(
        (lead) => lead.longitude !== null && lead.latitude !== null,
      ),
    [leads],
  )
  locatedRef.current = located

  useEffect(() => {
    if (!container.current || mapRef.current) return

    const map = new maplibregl.Map({
      container: container.current,
      style: BASEMAPS.liberty.style,
      center: HERO_CENTER,
      zoom: 12.4,
      pitch: 52,
      bearing: -24,
      attributionControl: false,
      dragRotate: true,
    })
    mapRef.current = map
    ;(window as unknown as Record<string, unknown>).__solarLeadMap = map

    map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right')

    const settle = () => {
      mark('map-load')
      mark('map-idle')
    }
    map.once('load', () => mark('map-load'))
    map.once('idle', () => mark('map-idle'))
    // Some MapLibre builds stop emitting idle once the map settles without a
    // transition back out of idle. The map's own loaded() state is the ground
    // truth, so settle on the first render where the map reports it is loaded.
    const settleWhenLoaded = () => {
      if (!map.loaded()) return
      mark('map-idle')
      map.off('render', settleWhenLoaded)
    }
    map.on('render', settleWhenLoaded)
    map.once('error', settle)

    const reduce = prefersReducedMotion()
    map.on('load', () => {
      map.addSource('hero-coverage', {
        type: 'geojson',
        data: coveragePolygon(
          SITAPURA.latitude,
          SITAPURA.longitude,
          SITAPURA.radius_m,
        ),
      })
      map.addLayer({
        id: 'hero-coverage-line',
        type: 'line',
        source: 'hero-coverage',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#ffb627',
          'line-width': 1.4,
          'line-opacity': 0.7,
          'line-dasharray': [0, 4000],
        },
      })

      if (reduce) {
        map.setPaintProperty('hero-coverage-line', 'line-dasharray', [2, 2])
      } else {
        const started = performance.now()
        const draw = () => {
          const t = Math.min(1, (performance.now() - started) / 1600)
          map.setPaintProperty('hero-coverage-line', 'line-dasharray', [
            t * 4000,
            Math.max(0.001, 4000 - t * 4000),
          ])
          if (t < 1) window.requestAnimationFrame(draw)
          else map.setPaintProperty('hero-coverage-line', 'line-dasharray', [2, 2])
        }
        window.requestAnimationFrame(draw)
      }
      setReady(true)
    })

    let frame = 0
    const updateHud = () => {
      frame = 0
      const center = map.getCenter()
      const bounds = map.getBounds()
      const pinsInView = locatedRef.current.filter((lead) =>
        pointInBounds(bounds, lead.longitude as number, lead.latitude as number),
      ).length
      setHud({
        zoom: Number(map.getZoom().toFixed(2)),
        lng: Number(center.lng.toFixed(4)),
        lat: Number(center.lat.toFixed(4)),
        pins: pinsInView,
      })
    }
    const scheduleHud = () => {
      if (frame) return
      frame = window.requestAnimationFrame(updateHud)
    }
    recomputeRef.current = updateHud
    map.on('move', scheduleHud)
    updateHud()

    return () => {
      if (frame) window.cancelAnimationFrame(frame)
      pins.current = []
      map.remove()
      mapRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Pins are rebuilt when the live lead set arrives.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return

    const firstByClass = new Map<string, Lead>()
    for (const lead of located) {
      const key = lead.routing_class ?? 'discard_or_nurture'
      if (!firstByClass.has(key)) firstByClass.set(key, lead)
    }
    const heroIds = new Set([...firstByClass.values()].map((lead) => lead.lead_id))
    const ordered = [
      ...[...firstByClass.values()],
      ...located.filter((lead) => !heroIds.has(lead.lead_id)),
    ]

    const reduce = prefersReducedMotion()
    const created: maplibregl.Marker[] = []
    pins.current = []

    ordered.forEach((lead, index) => {
      const meta = routingMeta(lead.routing_class)
      const wrapper = document.createElement('div')
      const inner = document.createElement('span')
      inner.className = `hero-pin${heroIds.has(lead.lead_id) ? ' hero-pin-lead' : ''}`
      inner.style.background = meta.hex
      if (!reduce) {
        inner.style.animation = `pin-rise 700ms cubic-bezier(0.22,1,0.36,1) ${Math.min(
          index * 80,
          800,
        )}ms both`
      }
      wrapper.appendChild(inner)
      wrapper.title = `${lead.entity_name ?? lead.lead_id} | ${meta.short}`
      wrapper.setAttribute('aria-label', wrapper.title)
      const marker = new maplibregl.Marker({ element: wrapper, anchor: 'center' })
        .setLngLat([lead.longitude as number, lead.latitude as number])
        .addTo(map)
      created.push(marker)
      pins.current.push({
        inner,
        wrapper,
        order: index,
        hero: heroIds.has(lead.lead_id),
      })
    })

    const applyFlight = () => {
      const { pins: revealed } = flight.current
      pins.current.forEach((entry) => {
        if (entry.hero) return
        const reveal = Math.max(
          0,
          Math.min(1, (revealed - entry.order / 14) * 1.8),
        )
        entry.inner.style.opacity = String(0.12 + reveal * 0.88)
        entry.inner.style.transform = `scale(${0.35 + reveal * 0.65})`
      })
    }
    applyFlight()

    return () => {
      created.forEach((marker) => marker.remove())
      pins.current = []
    }
  }, [located, ready])

  // The viewport readout follows the live lead set as well as the camera.
  useEffect(() => {
    recomputeRef.current()
  }, [located])

  const applyFlightState = (state: FlightState) => {
    const map = mapRef.current
    if (!map) return
    flight.current = state
    const t = Math.max(0, Math.min(1, state.progress))
    map.jumpTo({
      center: [
        interpolate(HERO_CENTER[0], ESTATE_CENTER[0], t),
        interpolate(HERO_CENTER[1], ESTATE_CENTER[1], t),
      ],
      zoom: interpolate(12.4, 15.1, t),
      pitch: interpolate(52, 58, t),
      bearing: interpolate(-24, -12, t),
    })
    pins.current.forEach((entry) => {
      if (entry.hero) return
      const reveal = Math.max(0, Math.min(1, (state.pins - entry.order / 14) * 1.8))
      entry.inner.style.opacity = String(0.12 + reveal * 0.88)
      entry.inner.style.transform = `scale(${0.35 + reveal * 0.65})`
    })
  }

  useImperativeHandle(
    ref,
    () => ({
      setFlight: applyFlightState,
      flyTo: (longitude: number, latitude: number, zoom = 15.4) => {
        mapRef.current?.flyTo({
          center: [longitude, latitude],
          zoom,
          pitch: 55,
          duration: 1200,
        })
      },
      reset: () => {
        flight.current = { progress: 0, pins: 0 }
        mapRef.current?.jumpTo({
          center: HERO_CENTER,
          zoom: 12.4,
          pitch: 52,
          bearing: -24,
        })
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  return (
    <div className="absolute inset-0">
      <div ref={container} className="absolute inset-0" />
      <div className="pointer-events-none absolute inset-0">
        <span className="hud-corner hud-corner-tl" />
        <span className="hud-corner hud-corner-tr" />
        <span className="hud-corner hud-corner-bl" />
        <span className="hud-corner hud-corner-br" />

        <div className="label-caps absolute left-6 top-6 text-text-faint">
          <span className="animate-pulse-soft mr-2 inline-block h-1.5 w-1.5 rounded-pill bg-amber align-middle" />
          Live territory
        </div>

        <div className="absolute right-5 top-6 text-right">
          <div className="label-caps text-text-faint">Viewport</div>
          <div className="figure-sm mt-1 text-text">
            <div>ZOOM {hud.zoom.toFixed(2)}</div>
            <div>
              {hud.lat >= 0 ? 'N' : 'S'} {Math.abs(hud.lat).toFixed(4)}
            </div>
            <div>
              {hud.lng >= 0 ? 'E' : 'W'} {Math.abs(hud.lng).toFixed(4)}
            </div>
            <div className="text-amber">PINS {String(hud.pins).padStart(3, '0')}</div>
          </div>
        </div>

        <div className="absolute bottom-6 left-6 max-w-xs">
          <div className="label-caps text-text-faint">EPIP Sitapura</div>
          <div className="figure-sm text-text-muted">5 km coverage ring</div>
        </div>
      </div>
    </div>
  )
})

export default HeroMap
