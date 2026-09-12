export interface LicenceEntry {
  source: string
  licence: string
  attribution: string
  where: string
}

// Every source the engine or the basemap touches, with the licence it is
// used under. The basis panel prints the rows that a given lead actually
// depends on, so a number can always be traced to a licensable origin.
export const LICENCES: LicenceEntry[] = [
  {
    source: 'PVGIS (European Commission JRC)',
    licence: 'Reuse permitted with attribution',
    attribution: 'European Commission Joint Research Centre, PVGIS',
    where: 'solar resource, plane-of-array, specific yield, derate profiles',
  },
  {
    source: 'ERA5 via Open-Meteo archive',
    licence: 'Copernicus licence, CC BY 4.0',
    attribution: 'Copernicus Climate Change Service (C3S), ECMWF',
    where: 'monthly daytime ambient temperature for the derate temperature term',
  },
  {
    source: 'pvlib clearsky',
    licence: 'BSD 3-Clause',
    attribution: 'pvlib-python developers',
    where: 'representative clear-sky irradiance and solar position',
  },
  {
    source: 'OpenStreetMap contributors',
    licence: 'ODbL 1.0',
    attribution: 'OpenStreetMap contributors',
    where: 'geometry source and the OSM raster basemap',
  },
  {
    source: 'OpenFreeMap Liberty',
    licence: 'OpenMapTiles and OSM data, ODbL 1.0',
    attribution: 'OpenFreeMap, OpenMapTiles, OpenStreetMap contributors',
    where: 'default vector basemap',
  },
  {
    source: 'MapLibre demotiles',
    licence: 'OpenMapTiles, ODbL 1.0',
    attribution: 'MapLibre, OpenMapTiles, OpenStreetMap contributors',
    where: 'vector fallback basemap',
  },
  {
    source: 'Esri World Imagery',
    licence: 'Esri Master Agreement, attribution required',
    attribution: 'Esri, Maxar, Earthstar Geographics',
    where: 'satellite basemap toggle',
  },
  {
    source: 'data/reliability.json',
    licence: 'Internal, configured default',
    attribution: 'This repository',
    where: 'availability derate via SAIDI',
  },
  {
    source: 'data/tariffs.json and data/partners.json',
    licence: 'Internal, configured default',
    attribution: 'This repository',
    where: 'tariff slabs and the partner registry',
  },
]

export function licencesFor(sourceText: string): LicenceEntry[] {
  const text = sourceText.toLowerCase()
  const matched: LicenceEntry[] = []
  const rules: Array<[RegExp, string]> = [
    [/era5|open-meteo/, 'ERA5 via Open-Meteo archive'],
    [/pvgis/, 'PVGIS (European Commission JRC)'],
    [/pvlib|clearsky|clear-sky/, 'pvlib clearsky'],
    [/reliability|saidi/, 'data/reliability.json'],
  ]
  rules.forEach(([pattern, name]) => {
    if (pattern.test(text)) {
      const entry = LICENCES.find((item) => item.source === name)
      if (entry && !matched.includes(entry)) matched.push(entry)
    }
  })
  return matched
}
