import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as Slider from '@radix-ui/react-slider'
import maplibregl from 'maplibre-gl'
import { useLead, useHeatmap } from '../lib/queries'
import { goTo } from '../lib/hash'
import { useUi, type BasemapKey } from '../lib/store'
import { BASEMAPS, SITAPURA, coveragePolygon } from '../lib/mapStyles'
import { ROUTING, ROUTING_ORDER, routingMeta } from '../lib/routing'
import LeadDetailBody from '../components/LeadDetailBody'
import Drawer from '../components/Drawer'
import { Button, Card, ErrorState, Pill, Select, Spinner } from '../components/ui'

interface Bbox {
  min_lon: number
  min_lat: number
  max_lon: number
  max_lat: number
  min_propensity: number
  limit: number
}

const EMPTY_FC: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

// The debug overlay is off for users. Append ?mapdebug=1 to the URL (either
// before the hash or inside it) to reveal the raw viewport query again.
function debugOverlayEnabled(): boolean {
  try {
    const search = new URLSearchParams(window.location.search)
    if (search.get('mapdebug') === '1') return true
    const hashQuery = window.location.hash.split('?')[1] ?? ''
    return new URLSearchParams(hashQuery).get('mapdebug') === '1'
  } catch {
    return false
  }
}

// A symbol layer must name a font stack the active basemap's glyph server
// serves. When it does not, the glyph load fails during tile parsing and the
// whole clustered source stops delivering features, so every layer over it
// draws nothing. Read a font the style already uses rather than guessing, and
// skip the count layer entirely on a style with no symbol text (raster).
function styleTextFont(map: maplibregl.Map): string[] | null {
  const layers = map.getStyle().layers ?? []
  for (const layer of layers) {
    const layout = (layer as { layout?: Record<string, unknown> }).layout
    const font = layout?.['text-font']
    if (Array.isArray(font) && font.length > 0) {
      return font as string[]
    }
  }
  return null
}

export default function MapScreen() {
  const container = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const latestHeat = useRef<GeoJSON.FeatureCollection>(EMPTY_FC)
  const basemapInitialised = useRef(false)
  const styleReady = useRef(false)
  const debugOverlay = useMemo(() => debugOverlayEnabled(), [])

  const basemap = useUi((state) => state.basemap)
  const setBasemap = useUi((state) => state.setBasemap)
  const showHeat = useUi((state) => state.showHeat)
  const toggleHeat = useUi((state) => state.toggleHeat)
  const showCoverage = useUi((state) => state.showCoverage)
  const toggleCoverage = useUi((state) => state.toggleCoverage)
  const filters = useUi((state) => state.filters)
  const setFilters = useUi((state) => state.setFilters)
  const selectedLeadId = useUi((state) => state.selectedLeadId)
  const selectLead = useUi((state) => state.selectLead)
  const setLastBboxRequest = useUi((state) => state.setLastBboxRequest)
  const lastBboxRequest = useUi((state) => state.lastBboxRequest)

  const [bbox, setBbox] = useState<Bbox | null>(null)
  const heat = useHeatmap(bbox)
  const selected = useLead(selectedLeadId)

  const installLayers = useCallback((map: maplibregl.Map) => {
    if (!map.getSource('coverage')) {
      map.addSource('coverage', {
        type: 'geojson',
        data: coveragePolygon(
          SITAPURA.latitude,
          SITAPURA.longitude,
          SITAPURA.radius_m,
        ),
      })
      map.addLayer({
        id: 'coverage-fill',
        type: 'fill',
        source: 'coverage',
        paint: { 'fill-color': '#f7c948', 'fill-opacity': 0.04 },
      })
      map.addLayer({
        id: 'coverage-line',
        type: 'line',
        source: 'coverage',
        paint: {
          'line-color': '#f7c948',
          'line-width': 1.4,
          'line-dasharray': [3, 2],
        },
      })
    }

    if (!map.getSource('heat')) {
      map.addSource('heat', {
        type: 'geojson',
        data: latestHeat.current,
      })
      map.addLayer({
        id: 'heat-glow',
        type: 'heatmap',
        source: 'heat',
        paint: {
          'heatmap-weight': [
            'interpolate', ['linear'], ['coalesce', ['get', 'propensity_score'], 0],
            0, 0.1, 100, 1,
          ],
          'heatmap-intensity': 0.9,
          'heatmap-radius': 34,
          'heatmap-opacity': 0.55,
          'heatmap-color': [
            'interpolate', ['linear'], ['heatmap-density'],
            0, 'rgba(7,11,18,0)',
            0.2, 'rgba(59,130,246,0.4)',
            0.5, 'rgba(34,197,94,0.55)',
            0.8, 'rgba(247,201,72,0.7)',
            1, 'rgba(239,68,68,0.85)',
          ],
        },
      })
    }

    if (!map.getSource('leads')) {
      map.addSource('leads', {
        type: 'geojson',
        data: latestHeat.current,
        cluster: true,
        clusterMaxZoom: 14,
        clusterRadius: 46,
      })

      map.addLayer({
        id: 'clusters',
        type: 'circle',
        source: 'leads',
        filter: ['has', 'point_count'],
        paint: {
          'circle-color': [
            'step', ['get', 'point_count'],
            '#1d9e75', 5,
            '#e9a825', 15,
            '#ef4444',
          ],
          'circle-radius': [
            'step', ['get', 'point_count'],
            15, 5, 20, 15, 26,
          ],
          'circle-opacity': 0.9,
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#070b12',
        },
      })
      const clusterFont = styleTextFont(map)
      if (clusterFont) {
        map.addLayer({
          id: 'cluster-count',
          type: 'symbol',
          source: 'leads',
          filter: ['has', 'point_count'],
          layout: {
            'text-field': ['get', 'point_count_abbreviated'],
            'text-size': 12,
            'text-font': clusterFont,
          },
          paint: { 'text-color': '#070b12' },
        })
      }
      map.addLayer({
        id: 'unclustered',
        type: 'circle',
        source: 'leads',
        filter: ['!', ['has', 'point_count']],
        paint: {
          'circle-color': [
            'match', ['get', 'routing_class'],
            'high_priority', '#22c55e',
            'high_propensity_finance_risk', '#ef4444',
            'low_propensity_financeable', '#3b82f6',
            '#64748b',
          ],
          'circle-radius': 6,
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#070b12',
        },
      })
    }

    if (!map.getLayer('heat-glow')) return
    map.setLayoutProperty('heat-glow', 'visibility', showHeat ? 'visible' : 'none')
    if (map.getLayer('coverage-fill')) {
      map.setLayoutProperty('coverage-fill', 'visibility', showCoverage ? 'visible' : 'none')
      map.setLayoutProperty('coverage-line', 'visibility', showCoverage ? 'visible' : 'none')
    }
  }, [showHeat, showCoverage])

  const publishBbox = useCallback(
    (map: maplibregl.Map) => {
      const bounds = map.getBounds()
      const next: Bbox = {
        min_lon: Number(bounds.getWest().toFixed(6)),
        min_lat: Number(bounds.getSouth().toFixed(6)),
        max_lon: Number(bounds.getEast().toFixed(6)),
        max_lat: Number(bounds.getNorth().toFixed(6)),
        min_propensity: filters.minPropensity,
        limit: 2000,
      }
      setBbox(next)
      const request =
        `/api/v1/heatmap/leads?min_lat=${next.min_lat}` +
        `&max_lat=${next.max_lat}&min_lon=${next.min_lon}` +
        `&max_lon=${next.max_lon}&min_propensity=${next.min_propensity}` +
        `&limit=${next.limit}`
      setLastBboxRequest(request)
      if (debugOverlay) {
        // eslint-disable-next-line no-console
        console.info('[bbox] moveend issues', request)
      }
    },
    [filters.minPropensity, setLastBboxRequest, debugOverlay],
  )

  useEffect(() => {
    if (!container.current || mapRef.current) return
    const map = new maplibregl.Map({
      container: container.current,
      style: BASEMAPS[basemap].style,
      center: [SITAPURA.longitude, SITAPURA.latitude],
      zoom: 12.4,
      pitch: 45,
      bearing: -18,
      attributionControl: false,
    })
    mapRef.current = map
    // Exposed for the render proof: a script can query rendered features and
    // drive a pan to show the moveend handler firing a fresh bbox request.
    ;(window as unknown as Record<string, unknown>).__prabhaMap = map
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right')
    map.addControl(
      new maplibregl.AttributionControl({ compact: true }),
      'bottom-right',
    )

    map.on('load', () => {
      styleReady.current = true
      installLayers(map)
      publishBbox(map)
    })
    map.on('style.load', () => {
      // Kept for URL styles, which fire style.load after the style arrives.
      if (!styleReady.current) return
      installLayers(map)
    })
    map.on('styledata', () => {
      // setStyle with a style object fires styledata but not style.load, so
      // this is the hook that rebuilds the sources and layers after a
      // basemap change. installLayers is guarded, so repeated styledata
      // events do not add duplicates.
      if (!styleReady.current) return
      installLayers(map)
    })
    map.on('moveend', () => publishBbox(map))

    map.on('click', 'clusters', (event) => {
      const feature = map.queryRenderedFeatures(event.point, { layers: ['clusters'] })[0]
      if (!feature) return
      const clusterId = feature.properties?.cluster_id as number
      const source = map.getSource('leads') as maplibregl.GeoJSONSource
      source.getClusterExpansionZoom(clusterId).then((zoom) => {
        map.easeTo({
          center: (feature.geometry as GeoJSON.Point).coordinates as [number, number],
          zoom,
        })
      })
    })

    map.on('click', 'unclustered', (event) => {
      const feature = event.features?.[0]
      const leadId = feature?.properties?.lead_id as string | undefined
      if (leadId) {
        selectLead(leadId)
        publishBbox(map)
      }
    })

    map.on('mouseenter', 'clusters', () => {
      map.getCanvas().style.cursor = 'pointer'
    })
    map.on('mouseleave', 'clusters', () => {
      map.getCanvas().style.cursor = ''
    })
    map.on('mouseenter', 'unclustered', () => {
      map.getCanvas().style.cursor = 'pointer'
    })
    map.on('mouseleave', 'unclustered', () => {
      map.getCanvas().style.cursor = ''
    })

    return () => {
      map.remove()
      mapRef.current = null
    }
    // The map is created once. Basemap changes go through setStyle below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    // The map is already created with the current basemap. Calling setStyle on
    // mount resets the style mid-load and leaves the clustered source in a
    // state where its clusters are never built, so skip the first run.
    if (!basemapInitialised.current) {
      basemapInitialised.current = true
      return
    }
    map.setStyle(BASEMAPS[basemap].style)
  }, [basemap])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('heat-glow')) return
    map.setLayoutProperty('heat-glow', 'visibility', showHeat ? 'visible' : 'none')
  }, [showHeat])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('coverage-fill')) return
    const visibility = showCoverage ? 'visible' : 'none'
    map.setLayoutProperty('coverage-fill', 'visibility', visibility)
    map.setLayoutProperty('coverage-line', 'visibility', visibility)
  }, [showCoverage])

  useEffect(() => {
    const map = mapRef.current
    const collection = (heat.data as unknown as GeoJSON.FeatureCollection) ?? EMPTY_FC
    latestHeat.current = collection
    if (!map || !map.getSource('leads')) return
    ;(map.getSource('leads') as maplibregl.GeoJSONSource).setData(collection)
    ;(map.getSource('heat') as maplibregl.GeoJSONSource).setData(collection)
  }, [heat.data])

  const visibleFeatures = useMemo(() => {
    const features = heat.data?.features ?? []
    return features.filter((feature) => {
      const props = feature.properties as unknown as Record<string, unknown>
      if (filters.routingClass && props.routing_class !== filters.routingClass) return false
      if (
        filters.minFinancing > 0 &&
        Number(props.financing_score ?? 0) < filters.minFinancing
      ) {
        return false
      }
      if (filters.pincode && !String(props.lead_id ?? '').includes(filters.pincode)) {
        return false
      }
      return true
    })
  }, [heat.data, filters.routingClass, filters.minFinancing, filters.pincode])

  const inView = visibleFeatures.length

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Territory map</h1>
        <Pill tone="amber" title="The 5 km coverage ring for EPIP Sitapura">
          EPIP Sitapura, 5 km outline
        </Pill>
        <span className="text-xs text-slate-400">
          {heat.isSuccess ? `${inView} leads in view` : 'waiting for the first viewport query'}
        </span>
        {heat.isFetching && <Spinner label="querying viewport" />}
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-[320px_1fr]">
        <Card title="Filters and layers" className="xl:order-2">
          <div className="space-y-4">
            <div>
              <div className="mb-1 flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400">
                <span>Minimum propensity</span>
                <span className="tabular-nums text-slate-200">
                  {filters.minPropensity}
                </span>
              </div>
              <Slider.Root
                className="relative flex h-5 w-full touch-none select-none items-center"
                value={[filters.minPropensity]}
                min={0}
                max={100}
                step={5}
                onValueChange={([value]) => setFilters({ minPropensity: value })}
              >
                <Slider.Track className="relative h-1 grow rounded-full bg-ink-700">
                  <Slider.Range className="absolute h-full rounded-full bg-solar-500" />
                </Slider.Track>
                <Slider.Thumb className="block h-3.5 w-3.5 rounded-full border border-solar-600 bg-solar-400" />
              </Slider.Root>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400">
                <span>Minimum financing</span>
                <span className="tabular-nums text-slate-200">
                  {filters.minFinancing}
                </span>
              </div>
              <Slider.Root
                className="relative flex h-5 w-full touch-none select-none items-center"
                value={[filters.minFinancing]}
                min={0}
                max={100}
                step={5}
                onValueChange={([value]) => setFilters({ minFinancing: value })}
              >
                <Slider.Track className="relative h-1 grow rounded-full bg-ink-700">
                  <Slider.Range className="absolute h-full rounded-full bg-quadrant-finance" />
                </Slider.Track>
                <Slider.Thumb className="block h-3.5 w-3.5 rounded-full border border-quadrant-finance bg-blue-300" />
              </Slider.Root>
            </div>

            <label className="block">
              <span className="text-[11px] uppercase tracking-wider text-slate-400">
                Routing class
              </span>
              <Select
                className="mt-1"
                value={filters.routingClass ?? ''}
                onChange={(event) =>
                  setFilters({
                    routingClass: (event.target.value || null) as never,
                  })
                }
              >
                <option value="">All classes</option>
                {ROUTING_ORDER.map((key) => (
                  <option key={key} value={key}>
                    {ROUTING[key].label}
                  </option>
                ))}
              </Select>
            </label>

            <label className="block">
              <span className="text-[11px] uppercase tracking-wider text-slate-400">
                Pincode search
              </span>
              <input
                value={filters.pincode}
                onChange={(event) => setFilters({ pincode: event.target.value })}
                placeholder="302022 or a lead prefix"
                className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-solar-500"
              />
            </label>

            <div className="flex flex-wrap gap-2">
              <Button variant="ghost" onClick={toggleHeat}>
                {showHeat ? 'Hide heat layer' : 'Show heat layer'}
              </Button>
              <Button variant="ghost" onClick={toggleCoverage}>
                {showCoverage ? 'Hide 5 km outline' : 'Show 5 km outline'}
              </Button>
            </div>

            <label className="block">
              <span className="text-[11px] uppercase tracking-wider text-slate-400">
                Basemap
              </span>
              <Select
                className="mt-1"
                value={basemap}
                onChange={(event) => setBasemap(event.target.value as BasemapKey)}
              >
                {Object.values(BASEMAPS).map((entry) => (
                  <option key={entry.key} value={entry.key}>
                    {entry.label}
                  </option>
                ))}
              </Select>
            </label>
            <p className="text-[11px] text-slate-500">
              {BASEMAPS[basemap].attribution}
            </p>

            <div className="flex flex-wrap gap-1.5">
              {ROUTING_ORDER.map((key) => (
                <span key={key} className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ background: routingMeta(key).hex }}
                  />
                  {ROUTING[key].short}
                </span>
              ))}
            </div>
          </div>
        </Card>

        <div className="xl:order-1">
          <div className="relative overflow-hidden rounded-xl border border-ink-700">
            <div ref={container} style={{ height: '70vh', minHeight: 540 }} />
            <div className="pointer-events-none absolute left-2 top-2 rounded-md border border-ink-700 bg-ink-950/85 px-2.5 py-1.5 text-[11px] text-slate-300">
              <div>{heat.isSuccess ? `${inView} leads in view` : 'querying the API'}</div>
              {debugOverlay && (
                <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                  {lastBboxRequest}
                </div>
              )}
            </div>
          </div>
          {heat.isError && (
            <div className="mt-2">
              <ErrorState
                message="The viewport query failed, so this map is not showing live leads."
                onRetry={() => heat.refetch()}
              />
            </div>
          )}
          <div className="mt-2 text-[11px] text-slate-500">
            Every moveend issues the four bbox parameters to /api/v1/heatmap/leads
            and refreshes the lead count. Add ?mapdebug=1 to the URL to show the
            raw query on the map.
          </div>
        </div>
      </div>

      <Drawer
        open={Boolean(selectedLeadId)}
        onClose={() => selectLead(null)}
        title={selected.data ? `${selected.data.entity_name ?? selected.data.lead_id}` : 'Lead detail'}
      >
        {selected.isLoading && <Spinner />}
        {selected.isError && (
          <ErrorState message="This lead could not be loaded from the live engine." />
        )}
        {selected.data && (
          <>
            <div className="mb-3">
              <Button
                onClick={() => {
                  goTo('lead', selected.data?.lead_id)
                }}
              >
                Open the full detail screen
              </Button>
            </div>
            <LeadDetailBody lead={selected.data} />
          </>
        )}
      </Drawer>
    </div>
  )
}
