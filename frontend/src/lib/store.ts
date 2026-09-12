import { create } from 'zustand'
import type { RoutingClass } from './types'

export type ScreenKey =
  | 'landing'
  | 'map'
  | 'leads'
  | 'lead'
  | 'qualify'
  | 'ops'
  | 'model'
  | 'data'
  | 'partners'

export type BasemapKey = 'liberty' | 'demotiles' | 'osm' | 'satellite'

interface FilterState {
  minPropensity: number
  minFinancing: number
  routingClass: RoutingClass | null
  pincode: string
}

interface UiState {
  screen: ScreenKey
  selectedLeadId: string | null
  basemap: BasemapKey
  showHeat: boolean
  showCoverage: boolean
  filters: FilterState
  lastBboxRequest: string
  setScreen: (screen: ScreenKey) => void
  selectLead: (leadId: string | null) => void
  setBasemap: (basemap: BasemapKey) => void
  toggleHeat: () => void
  toggleCoverage: () => void
  setFilters: (filters: Partial<FilterState>) => void
  setLastBboxRequest: (request: string) => void
}

export const useUi = create<UiState>((set) => ({
  screen: 'landing',
  selectedLeadId: null,
  basemap: 'liberty',
  showHeat: true,
  showCoverage: true,
  filters: {
    minPropensity: 0,
    minFinancing: 0,
    routingClass: null,
    pincode: '',
  },
  lastBboxRequest: 'no map move yet',
  setScreen: (screen) => set({ screen }),
  selectLead: (selectedLeadId) => set({ selectedLeadId }),
  setBasemap: (basemap) => set({ basemap }),
  toggleHeat: () => set((state) => ({ showHeat: !state.showHeat })),
  toggleCoverage: () => set((state) => ({ showCoverage: !state.showCoverage })),
  setFilters: (filters) =>
    set((state) => ({ filters: { ...state.filters, ...filters } })),
  setLastBboxRequest: (lastBboxRequest) => set({ lastBboxRequest }),
}))
