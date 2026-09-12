import type { StyleSpecification } from 'maplibre-gl'

export type BasemapKey = 'liberty' | 'demotiles' | 'osm' | 'satellite'

export interface BasemapDef {
  key: BasemapKey
  label: string
  attribution: string
  style: string | StyleSpecification
}

export const SITAPURA = { latitude: 26.7833, longitude: 75.8667, radius_m: 5000 }

export const BASEMAPS: Record<BasemapKey, BasemapDef> = {
  liberty: {
    key: 'liberty',
    label: 'Liberty (vector)',
    attribution: 'OpenFreeMap, OpenMapTiles, OpenStreetMap contributors',
    style: 'https://tiles.openfreemap.org/styles/liberty',
  },
  demotiles: {
    key: 'demotiles',
    label: 'MapLibre demotiles (vector)',
    attribution: 'MapLibre, OpenMapTiles, OpenStreetMap contributors',
    style: 'https://demotiles.maplibre.org/style.json',
  },
  osm: {
    key: 'osm',
    label: 'OSM raster',
    attribution: 'OpenStreetMap contributors, ODbL 1.0',
    style: {
      version: 8,
      sources: {
        osm: {
          type: 'raster',
          tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
          tileSize: 256,
          maxzoom: 19,
          attribution: 'OpenStreetMap contributors, ODbL 1.0',
        },
      },
      layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
    },
  },
  satellite: {
    key: 'satellite',
    label: 'Esri World Imagery (satellite)',
    attribution: 'Esri, Maxar, Earthstar Geographics',
    style: {
      version: 8,
      sources: {
        esri: {
          type: 'raster',
          tiles: [
            'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
          ],
          tileSize: 256,
          maxzoom: 19,
          attribution: 'Esri, Maxar, Earthstar Geographics',
        },
      },
      layers: [{ id: 'esri', type: 'raster', source: 'esri' }],
    },
  },
}

export function coveragePolygon(
  latitude: number,
  longitude: number,
  radiusMeters: number,
  steps = 96,
): GeoJSON.Feature<GeoJSON.Polygon> {
  const points: [number, number][] = []
  const latRadians = (latitude * Math.PI) / 180
  const dLat = radiusMeters / 111_320
  const dLon = radiusMeters / (111_320 * Math.cos(latRadians))
  for (let index = 0; index <= steps; index += 1) {
    const angle = (index / steps) * Math.PI * 2
    points.push([longitude + dLon * Math.cos(angle), latitude + dLat * Math.sin(angle)])
  }
  return {
    type: 'Feature',
    properties: { name: 'EPIP Sitapura coverage, 5 km' },
    geometry: { type: 'Polygon', coordinates: [points] },
  }
}
