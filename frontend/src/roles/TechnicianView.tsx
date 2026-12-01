import { useEffect, useState } from 'react'
import './roles.css'
import type { Day, Order, PartNeed, SupplierRef } from '../types'
import { answerRequest, clock, getDay, reportShortage } from '../api'
import { IntakePanel } from '../IntakePanel'
import { StartHere } from '../StartHere'
import { usePoll } from '../usePoll'
import { RoleBar } from './RoleBar'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')
const STATUS: Record<Order['status'], string> = { done: 'Done', in_progress: 'In progress', scheduled: 'Up next', waiting_for_part: 'Waiting for a part', unplanned: 'Not planned' }
const ME = 'sb-technician'

/** Where one part stands, in a technician's words. No sources compared, no costs (spec 116 rule 5). */
function partLine(p: PartNeed): { text: string; tone: 'ok' | 'warn' | 'plain' } {
  if (p.reported_missing) return { text: 'Reported missing. Waiting for a decision.', tone: 'warn' }
  if (p.request?.state === 'received') return { text: `Here, from ${p.request.source_name}`, tone: 'ok' }
  if (p.request) return { text: `Arriving ${clock(p.request.arrives_min)} from ${p.request.source_name}`, tone: 'warn' }
  if (p.shortfall) return { text: 'Not on the shelf', tone: 'warn' }
  return { text: 'On the shelf', tone: 'plain' }
}

/** The technician's day: their own jobs, and a way to say what is missing (spec 116 rules 4 to 8). */
export function TechnicianView() {
  const [day, setDay] = useState<Day | null>(null)
  const [me, setMe] = useState(() => { try { return localStorage.getItem(ME) ?? 'Pooja' } catch { return 'Pooja' } })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = async () => setDay(await getDay())
  useEffect(() => { void getDay().then(setDay).catch((e) => setError(message(e))) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  /** Run one action against the API; true if it went through, false (with the error shown) if not. */
  const run = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    try { await work(); setError(null); return true } catch (e) { setError(message(e)); return false } finally { setBusy(false) }
  }

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not reach the StallBreaker API. ({error})</p></main>
  if (!day) return <main className="center"><p>Loading the day…</p></main>

  const report = (roId: string, partId: string) => run(async () => {
    await reportShortage(roId, partId)
    const part = day.orders.find((o) => o.id === roId)?.parts.find((p) => p.part_id === partId)
    setNotice(`Saved for the service manager: ${part?.name ?? partId} for ${roId}.`)
    // The report is already saved. Poll again if the immediate refresh fails.
    await load().catch(() => undefined)
  })
  const here = (roId: string, partId: string, ref: SupplierRef) => run(async () => {
    setDay(await answerRequest(roId, partId, 'received', ref))
    setNotice(`Recorded: the part for ${roId} is here.`)
  })
  const pick = (name: string) => { setMe(name); try { localStorage.setItem(ME, name) } catch { /* this visit only */ } }

  const mine = day.orders.filter((o) => o.technician === me).sort((a, b) => (a.start_min ?? 0) - (b.start_min ?? 0))
  const open = mine.filter((o) => o.status !== 'done' || o.parts.some((p) => p.reported_missing))
    .sort((a, b) => Number(b.status === 'in_progress') - Number(a.status === 'in_progress'))
  const done = mine.filter((o) => o.status === 'done' && !o.parts.some((p) => p.reported_missing))

  /** One job and its parts, with what the technician can do about each part. */
  const jobCard = (o: Order, first = false) => {
    const waiting = o.parts.some((p) => p.reported_missing)
    return (
      <li key={o.id} className={`job ${o.status}`}>
        <div className="job-head">
          <div>
            <p className="job-id">{o.id} · {o.bay} · {o.start_min !== null ? `${clock(o.start_min)} to ${clock(o.end_min!)}` : 'not planned'}</p>
            <h3>{o.description}</h3>
            <p className="muted">{o.vehicle} · promised {clock(o.promise_min)}</p>
          </div>
          <span className={`badge ${waiting || o.status === 'waiting_for_part' ? 'warn' : 'ok'}`}>{waiting ? 'Waiting for a decision' : STATUS[o.status]}</span>
        </div>
        {(o.short_of_parts || o.parts_blocked) && <p className="job-late">Planned times are provisional while parts are missing.</p>}
        {o.late && !o.short_of_parts && !o.parts_blocked && <p className="job-late">This job will finish after its promise time.</p>}
        {o.parts.length > 0 && (
          <ul className="job-parts">
            {o.parts.map((p) => {
              const line = partLine(p)
              return (
                <li key={p.part_id}>
                  <div><span>{p.name}</span><span className={`part-state ${line.tone}`}>{line.text}</span></div>
                  {o.status !== 'done' && p.request?.state !== 'received' && !p.reported_missing && <button type="button" className={first && p.shortfall && !p.request ? 'primary shortage-action' : 'link'} disabled={busy} onClick={() => void report(o.id, p.part_id)}>Report missing</button>}
                  {p.request && p.request.state !== 'received' && <button type="button" className="link" disabled={busy} onClick={() => void here(o.id, p.part_id, p.request!)}>It is here</button>}
                </li>
              )
            })}
          </ul>
        )}
      </li>
    )
  }

  return (
    <>
      <RoleBar role="technician" store={day.store.name}><span className="role-clock">{clock(day.now_min)}</span></RoleBar>
      <main className="role-main narrow tech">
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}
        <div className="who">
          <label htmlFor="who">I am</label>
          <select id="who" value={me} onChange={(e) => pick(e.target.value)}>
            {day.technicians.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <span className="muted small">{open.length} {open.length === 1 ? 'job' : 'jobs'} left today</span>
        </div>

        <div className="tech-next">
          <h2 className="role-h">{open[0]?.status === 'in_progress' ? 'Current job' : open.length ? 'Next job' : 'My jobs'}</h2>
          {open.length === 0 && <p className="muted">No open jobs for {me} today.</p>}
          {open.length > 0 && <ul className="jobs">{jobCard(open[0], true)}</ul>}
        </div>

        <div className="tech-note">
          <IntakePanel busy={busy} label="What is wrong? Say it or type it." placeholder="For example: 1013 no gasket kit in the bin"
            accept={['missing_part', 'received']} notYours="That sounds like news from a source. Pass it to the parts counter."
            yes={{ missing_part: 'Yes, send to the service manager', received: 'Yes, it is here' }}
            onMissing={report} onAnswer={(ro, part, _what, ref) => here(ro, part, ref)}
            onLate={() => false} onCannotSupply={() => false} />
        </div>

        <StartHere id="sb-guide-technician-121">
          <p>For the rehearsal, use <strong>Reset day</strong> in the service manager tab, then choose Pooja here. For RO-1013, press <strong>Report missing</strong> on the gasket kit or say “1013 no gasket kit” and confirm the reading.</p>
          <p>Switch to the service manager to approve a plan. Come back here to see the revised job time and bay.</p>
        </StartHere>

        {open.length > 1 && (
          <div className="tech-later">
            <h2 className="role-h">Later today</h2>
            <ul className="jobs">{open.slice(1).map((o) => jobCard(o))}</ul>
          </div>
        )}
        {done.length > 0 && <p className="muted done-line">Done today: {done.map((o) => `${o.id} ${o.description}`).join(' · ')}</p>}
      </main>
    </>
  )
}
