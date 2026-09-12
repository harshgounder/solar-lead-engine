import type { ReactNode } from 'react'
import { goTo } from '../lib/hash'
import { useUi, type ScreenKey } from '../lib/store'

const NAV: Array<{ key: ScreenKey; label: string }> = [
  { key: 'map', label: 'Map' },
  { key: 'leads', label: 'Leads' },
  { key: 'qualify', label: 'Qualify' },
  { key: 'ops', label: 'Ops' },
  { key: 'model', label: 'Model' },
  { key: 'data', label: 'Data' },
  { key: 'partners', label: 'Partners' },
]

export default function Shell({ children }: { children: ReactNode }) {
  const screen = useUi((state) => state.screen)
  const setScreen = useUi((state) => state.setScreen)

  const go = (key: ScreenKey) => {
    setScreen(key)
    goTo(key)
  }

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-30 border-b border-ink-700 bg-ink-950/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <button
            onClick={() => go('landing')}
            className="flex items-center gap-2 text-left"
            title="Back to the pitch page"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-solar-500 text-sm font-black text-ink-950">
              P
            </span>
            <span>
              <span className="block text-sm font-bold leading-4 text-slate-100">
                Prabha
              </span>
              <span className="block text-[10px] uppercase tracking-wider text-slate-500">
                Solar lead intelligence
              </span>
            </span>
          </button>

          <nav className="flex flex-wrap items-center gap-1">
            {NAV.map((item) => (
              <button
                key={item.key}
                onClick={() => go(item.key)}
                className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                  screen === item.key
                    ? 'bg-ink-700 text-solar-400'
                    : 'text-slate-400 hover:bg-ink-800 hover:text-slate-200'
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="ml-auto hidden text-right text-[10px] uppercase tracking-wider text-slate-500 sm:block">
            Live engine at /api/v1
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-5">
        {children}
      </main>

      <footer className="border-t border-ink-800 px-4 py-3 text-[11px] text-slate-500">
        <div className="mx-auto max-w-[1600px]">
          Every number carries its source. Basemaps are attributed on the map.
          See the basis panel on any lead for the full licence list.
        </div>
      </footer>
    </div>
  )
}
