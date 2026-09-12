import { useEffect, useState } from 'react'
import Shell from './components/Shell'
import DegradedBanner from './components/DegradedBanner'
import Landing from './screens/Landing'
import MapScreen from './screens/MapScreen'
import Leads from './screens/Leads'
import LeadDetailScreen from './screens/LeadDetailScreen'
import Qualify from './screens/Qualify'
import Ops from './screens/Ops'
import ModelScreen from './screens/ModelScreen'
import DataScreen from './screens/DataScreen'
import Partners from './screens/Partners'
import { goTo, leadIdFromHash, screenFromHash } from './lib/hash'
import { useUi } from './lib/store'

export default function App() {
  const screen = useUi((state) => state.screen)
  const setScreen = useUi((state) => state.setScreen)
  const selectLead = useUi((state) => state.selectLead)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    const sync = () => {
      const next = screenFromHash(window.location.hash)
      setScreen(next)
      const leadId = leadIdFromHash(window.location.hash)
      if (leadId) selectLead(leadId)
    }
    sync()
    setReady(true)
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [setScreen, selectLead])

  useEffect(() => {
    if (!ready) return
    if (!window.location.hash) goTo('landing')
  }, [ready])

  // The landing page is full-bleed and cinematic, so it sits outside the
  // console chrome. Every other screen keeps the instrument shell.
  if (screen === 'landing') {
    return (
      <div className="min-h-full">
        <DegradedBanner />
        <Landing />
      </div>
    )
  }

  return (
    <div className="min-h-full">
      <DegradedBanner />
      <Shell>
        {screen === 'map' && <MapScreen />}
        {screen === 'leads' && <Leads />}
        {screen === 'lead' && <LeadDetailScreen />}
        {screen === 'qualify' && <Qualify />}
        {screen === 'ops' && <Ops />}
        {screen === 'model' && <ModelScreen />}
        {screen === 'data' && <DataScreen />}
        {screen === 'partners' && <Partners />}
      </Shell>
    </div>
  )
}
