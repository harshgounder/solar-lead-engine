// The design tokens, in one JavaScript home. Canvas and chart libraries cannot
// read CSS custom properties, so the palette is mirrored here from theme.css
// and DESIGN.md. Every literal colour in a map style or a chart reads from
// this object rather than being typed at the call site.
export const PALETTE = {
  ink: '#06090f',
  primary: '#ffb627',
  surface: '#0b1119',
  surfaceRaised: '#121a24',
  line: '#1e2937',
  text: '#f3f6fa',
  textMuted: '#93a1b5',
  textFaint: '#8496ad',
  amber: '#ffb627',
  amberDim: '#8a621a',
  quadrantNow: '#34d399',
  quadrantUnderwriting: '#f87171',
  quadrantWarming: '#60a5fa',
  quadrantNurture: '#64748b',
  canopy: '#0e1620',
  white: '#ffffff',
} as const

export type PaletteKey = keyof typeof PALETTE
