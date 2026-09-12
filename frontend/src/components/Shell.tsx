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
    <div className="flex min-h-full flex-col bg-ink">
      <header className="sticky top-0 z-30 border-b border-line bg-ink/92 backdrop-blur">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-5 gap-y-2 px-5 py-3">
          <button
            onClick={() => go('landing')}
            className="flex items-center gap-2.5 text-left"
            title="Back to the pitch page"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-sm bg-amber">
              <span className="block h-2.5 w-2.5 rounded-pill bg-ink" />
            </span>
            <span>
              <span className="block text-xs font-semibold leading-4 text-text">
                Solar Lead Engine
              </span>
              <span className="label-caps block text-text-faint">
                Rooftop solar intelligence
              </span>
            </span>
          </button>

          <nav className="flex flex-wrap items-center gap-1">
            {NAV.map((item) => (
              <button
                key={item.key}
                onClick={() => go(item.key)}
                className={`rounded-sm px-2.5 py-1.5 label-caps transition-colors duration-150 ease-scene ${
                  screen === item.key
                    ? 'bg-surface-raised text-amber'
                    : 'text-text-muted hover:bg-surface hover:text-text'
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="ml-auto hidden label-caps text-text-faint sm:block">
            Live engine
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1400px] flex-1 px-5 py-6">{children}</main>

      <footer className="border-t border-line px-5 py-4 label-caps text-text-faint">
        <div className="mx-auto max-w-[1400px]">
          Every number carries its source. Basemaps are attributed on the map.
        </div>
      </footer>
    </div>
  )
}
