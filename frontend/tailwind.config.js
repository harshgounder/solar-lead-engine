/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#070b12',
          900: '#0b111c',
          850: '#101827',
          800: '#151f31',
          700: '#1e2b41',
          600: '#2b3a52',
        },
        solar: {
          400: '#f7c948',
          500: '#e9a825',
          600: '#c78416',
        },
        quadrant: {
          high: '#22c55e',
          risk: '#ef4444',
          finance: '#3b82f6',
          discard: '#64748b',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
