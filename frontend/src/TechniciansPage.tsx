import { useEffect, useState } from 'react'
import './roles/roles.css'
import './manager.css'
import './pages.css'
import type { Day, TechBlock, TechnicianRow, Technicians } from './types'
import { clock, getDay, getTechnicians, resetDay, seen, setClock, span } from './api'
import { DemoClock } from './DemoClock'
import { Shell } from './roles/Shell'
import { useRoles } from './roles/roleInfo'
import { initials } from './session'
import { usePoll } from './usePoll'

const STATE: Record<TechnicianRow['state'], string> = { working: 'Working', waiting_for_part: 'Waiting for a part', free: 'Free' }
const KIND: Record<TechBlock['kind'], string> = { done: 'done', working: 'under way', waiting_for_part: 'stopped for a part', to_come: 'still to come' }

/** What a technician is on this minute, in one line (spec 136 rule 3). */
function nowLine(t: TechnicianRow): string {
  const c = t.current
  if (t.state === 'working' && c && c.over_min > 0) return `${c.description} · ${c.bay} · ${span(c.over_min)} past its planned finish`
  if (t.state === 'working' && c) return `${c.description} · ${c.bay}${c.until_min !== null ? ` · until ${clock(c.until_min)}` : ''}`
  if (t.state === 'waiting_for_part' && c) return `${c.description} · ${c.bay} · ${c.until_min !== null ? `part due ${clock(c.until_min)}` : 'no part ordered yet'}`
  return t.next ? `Next: ${t.next.ro_id} at ${clock(t.next.start_min)} · ${t.next.bay}` : 'Nothing more today'
}

/** Each technician's day: what they are on now, the day as a bar, and how much of it is still open (spec 136). */
export function TechniciansPage() {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [data, setData] = useState<Technicians | null>(seen.technicians)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const roles = useRoles()

  const load = async () => { const [d, t] = await Promise.all([getDay(), getTechnicians()]); setDay(d); setData(t) }
  useEffect(() => { load().catch(() => setError('Could not load the day. Check the connection and try again.')) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  if (!day || !data) return <main className="center">{error ? <p className="error" role="alert">{error}</p> : <p>Loading the day…</p>}</main>

  const change = (work: () => Promise<unknown>) => {
    setBusy(true)
    work().then(load).then(() => setError(null))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Something went wrong'))
      .finally(() => { setBusy(false); void roles.refresh() })
  }
  const closes = data.closes_min
  const at = (min: number) => `${(Math.min(Math.max(min, 0), closes) / closes) * 100}%`
  const hours = Array.from({ length: Math.floor(closes / 120) + 1 }, (_, i) => i * 120)
  const n = data.counts

  return (
    <Shell role="manager" day={day} now={roles.now} title="Technicians"
      demo={<DemoClock day={day} busy={busy} locked={!!day.open_proposal_id} onClock={(min) => change(() => setClock(min))} onReset={() => change(resetDay)} />}>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="tk">
        <ul className="td-kpis tk-kpis" aria-label="Technicians right now">
          <li className="td-kpi"><span className="td-kpi-label">Working</span><strong className="td-kpi-num">{n.working}<small>of {data.technicians.length}</small></strong></li>
          <li className={`td-kpi ${n.waiting_for_part ? 'hot' : ''}`}><span className="td-kpi-label">Waiting for a part</span><strong className="td-kpi-num">{n.waiting_for_part}</strong></li>
          <li className="td-kpi"><span className="td-kpi-label">Free</span><strong className="td-kpi-num">{n.free}</strong></li>
        </ul>

        <section className="td-card tk-card" aria-label="Technicians">
          <div className="tk-head" aria-hidden="true">
            <span /><span />
            <span className="tk-axis">{hours.map((h) => <i key={h} style={{ left: at(h) }}>{clock(h)}</i>)}</span>
            <span />
          </div>
          <ul className="tk-list">
            {data.technicians.map((t) => (
              <li key={t.id} className="tk-row">
                <div className="tk-who">
                  <span className="tk-face" aria-hidden="true">{initials(t.name)}</span>
                  <span className="tk-name"><b>{t.name}</b><small>{t.skills.join(' · ')}</small></span>
                </div>
                <div className="tk-now">
                  {t.current && t.current.over_min > 0 ? <span className="tk-state over">Running over</span> : <span className={`tk-state ${t.state}`}>{STATE[t.state]}</span>}
                  {t.current && <b className="mono">{t.current.ro_id}</b>}
                  <small>{nowLine(t)}</small>
                </div>
                <div className="tk-day" role="img"
                  aria-label={t.blocks.length ? t.blocks.map((b) => `${b.ro_id} ${clock(b.start_min)} to ${clock(b.end_min)}, ${KIND[b.kind]}`).join('; ') : 'No work today'}>
                  {hours.map((h) => <i key={h} className="tk-tick" style={{ left: at(h) }} />)}
                  {t.blocks.map((b) => (
                    <span key={`${b.ro_id}-${b.start_min}`} className={`tk-block k-${b.kind} ${b.late ? 'k-late' : ''}`}
                      style={{ left: at(b.start_min), width: `${((Math.min(b.end_min, closes) - b.start_min) / closes) * 100}%` }}
                      title={`${b.ro_id} ${b.description}, ${clock(b.start_min)} to ${clock(b.end_min)}${b.late ? ', late' : ''}`} />
                  ))}
                  <i className="tk-nowline" style={{ left: at(data.now_min) }} />
                </div>
                <div className="tk-nums">
                  <span><b className="mono">{t.jobs_done}</b> of <b className="mono">{t.jobs_total}</b> jobs</span>
                  <span>{span(t.booked_min)} planned</span>
                  <span className={t.free_min === 0 ? 'tk-full' : ''}>{t.free_min === 0 ? 'No time free' : `${span(t.free_min)} free`}</span>
                  {t.late > 0 && <span className="badge bad">{t.late} late</span>}
                </div>
              </li>
            ))}
          </ul>
          <ul className="tk-key" aria-hidden="true">
            <li><i className="k-done" />Done</li><li><i className="k-working" />Under way</li><li><i className="k-waiting_for_part" />Stopped for a part</li>
            <li><i className="k-to_come" />Still to come</li><li><i className="k-latemark" />Finishes late</li><li><i className="k-nowmark" />Now, {clock(data.now_min)}</li>
          </ul>
        </section>
      </div>
    </Shell>
  )
}
