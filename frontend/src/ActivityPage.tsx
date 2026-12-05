import { useEffect, useState } from 'react'
import './roles/roles.css'
import './manager.css'
import type { Day, LogEntry } from './types'
import { getDay, getLog, resetDay, seen, setClock } from './api'
import { DemoClock } from './DemoClock'
import { LogPanel } from './LogPanel'
import { Shell } from './roles/Shell'
import { useRoles } from './roles/roleInfo'
import { usePoll } from './usePoll'

/** What has been decided and recorded today, newest first (spec 130 rule 14). */
export function ActivityPage() {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [log, setLog] = useState<LogEntry[] | null>(seen.log)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const roles = useRoles()

  const load = async () => { const [d, l] = await Promise.all([getDay(), getLog()]); setDay(d); setLog(l) }
  useEffect(() => { load().catch(() => setError('Could not load the day. Check the connection and try again.')) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  if (!day || !log) return <main className="center">{error ? <p className="error" role="alert">{error}</p> : <p>Loading the day…</p>}</main>

  const change = (work: () => Promise<Day>) => {
    setBusy(true)
    work().then(async (d) => { setDay(d); setLog(await getLog()); setError(null) })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Something went wrong'))
      .finally(() => { setBusy(false); void roles.refresh() })
  }
  return (
    <Shell role="manager" day={day} now={roles.now} title="Activity"
      demo={<DemoClock day={day} busy={busy} locked={!!day.open_proposal_id} onClock={(min) => change(() => setClock(min))} onReset={() => change(resetDay)} />}>
      {error && <p className="error" role="alert">{error}</p>}
      <LogPanel entries={log} />
    </Shell>
  )
}
