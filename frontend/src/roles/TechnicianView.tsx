import { useEffect, useState } from 'react'
import './roles.css'
import type { Day, Order, PartNeed, SupplierRef } from '../types'
import { answerRequest, clock, getDay, noticeDone, reportShortage } from '../api'
import { IntakePanel } from '../IntakePanel'
import { usePoll } from '../usePoll'
import { Shell, TodoCard } from './Shell'
import { chooseTechnician, chosenTechnician, useRoles, waitingOn } from './roleInfo'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')
const STATUS: Record<Order['status'], string> = { done: 'Done', in_progress: 'In progress', scheduled: 'Up next', waiting_for_part: 'Waiting for a part', unplanned: 'Not planned' }

/** Where one part stands, in a technician's words. No sources compared, no costs (spec 116 rule 5). */
function partLine(p: PartNeed): { text: string; tone: 'ok' | 'warn' | 'plain' } {
  if (p.reported_missing) return { text: 'Reported missing. Waiting for the service manager.', tone: 'warn' }
  if (p.request?.state === 'received') return { text: `Here, from ${p.request.source_name}`, tone: 'ok' }
  if (p.request) return { text: `Arriving ${clock(p.request.arrives_min)} from ${p.request.source_name}`, tone: 'warn' }
  if (p.shortfall) return { text: 'Not on the shelf', tone: 'warn' }
  return { text: 'On the shelf', tone: 'plain' }
}

/** The technician's day: their own jobs, and a way to say what is missing (spec 116 rules 4 to 8). */
export function TechnicianView() {
  const [day, setDay] = useState<Day | null>(null)
  const [me, setMe] = useState(chosenTechnician)
  const roles = useRoles()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = async () => setDay(await getDay())
  useEffect(() => { load().catch((e) => setError(message(e))) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  /** Run one action against the API; true if it went through, false (with the error shown) if not. */
  const run = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    try { await work(); setError(null); return true } catch (e) { setError(message(e)); return false } finally { setBusy(false); void roles.refresh() }
  }

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not reach the StallBreaker API. ({error})</p></main>
  if (!day) return <main className="center"><p>Loading the day…</p></main>

  /** A report is saved at once, even while the manager decides another job; the manager plans each in turn. */
  const report = (roId: string, partId: string) => run(async () => {
    await reportShortage(roId, partId)
    const part = day.orders.find((o) => o.id === roId)?.parts.find((p) => p.part_id === partId)
    setNotice(`Sent to the service manager: ${part?.name ?? partId} for ${roId}. You will see the new time here once a plan is approved.`)
    await load().catch(() => undefined)  // the report is saved; the next round shows it if this one fails
  })
  const here = (roId: string, partId: string, ref: SupplierRef) => run(async () => {
    setDay(await answerRequest(roId, partId, 'received', ref))
    setNotice(`Recorded: the part for ${roId} is here.`)
  })
  const pick = (name: string) => { setMe(name); chooseTechnician(name) }
  /** The technician has seen that a plan moved their job (spec 125 rule 4). */
  const seen = (noticeId: number) => run(async () => { await noticeDone(noticeId); setNotice(null) })

  const mine = day.orders.filter((o) => o.technician === me).sort((a, b) => (a.start_min ?? 0) - (b.start_min ?? 0))
  const blocked = (o: Order) => o.parts.some((p) => p.reported_missing)
  const open = mine.filter((o) => o.status !== 'done' || blocked(o))
  const done = mine.filter((o) => o.status === 'done' && !blocked(o))

  /** One job and its parts, with what the technician can do about each part. */
  const jobCard = (o: Order) => {
    const waiting = blocked(o)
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
                  {o.status !== 'done' && p.request?.state !== 'received' && !p.reported_missing && <button type="button" className="link" disabled={busy} onClick={() => void report(o.id, p.part_id)}>Report missing</button>}
                  {p.request && p.request.state !== 'received' && <button type="button" className="link" disabled={busy} onClick={() => void here(o.id, p.part_id, p.request!)}>It is here</button>}
                </li>
              )
            })}
          </ul>
        )}
      </li>
    )
  }

  const waiting = waitingOn(roles.now, 'technician', me)
  // Parts this technician has reported and that still wait on the service manager.
  const sent = mine.flatMap((o) => o.parts.filter((p) => p.reported_missing).map((p) => ({ o, p })))
  const panel = (
    <>
      <div className="panel-who">
        <label htmlFor="who">You are</label>
        <select id="who" value={me} onChange={(e) => pick(e.target.value)}>
          {day.technicians.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
      </div>
      <p className="panel-h"><span>Waiting on you</span><b>{waiting.length}</b></p>
      {waiting.length > 0 && (
        <ul className="todos">
          {waiting.map((i, n) => i.kind === 'plan_changed' ? (
            <TodoCard key={`notice-${i.notice_id}`} first={n === 0} tag="Your plan changed" tone="ok" title={i.title ?? i.ro_id ?? ''} text={i.text}>
              <button type="button" className="primary" disabled={busy} onClick={() => void seen(i.notice_id!)}>Got it</button>
            </TodoCard>
          ) : (
            <TodoCard key={`${i.ro_id}-${i.part_id}`} first={n === 0} tag="Report it" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
              <button type="button" className="primary" disabled={busy} onClick={() => void report(i.ro_id!, i.part_id!)}>Report it now</button>
              <span className="muted small">or say it in the note box</span>
            </TodoCard>
          ))}
        </ul>
      )}
      {sent.length > 0 && (
        <ul className="todos">
          {sent.map(({ o, p }) => (
            <TodoCard key={`sent-${o.id}-${p.part_id}`} tag="Sent to the service manager" tone="calm" title={`${o.id} · ${p.name}`}
              text="The service manager plans it next. Your new time and bay show here once a plan is approved." />
          ))}
        </ul>
      )}
      {waiting.length === 0 && sent.length === 0 && <p className="panel-empty">Nothing waits on you, {me}. Your jobs for the day are in order on this screen.</p>}
    </>
  )

  return (
    <Shell role="technician" store={day.store.name} now={roles.now} me={me} panel={panel}
      actions={<span className="role-clock">{clock(day.now_min)}</span>}>
      <div className="tech">
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}

        <div className="tech-next">
          <h2 className="role-h">{open.length ? `${me}'s next job` : `${me}'s jobs`}</h2>
          {open.length === 0 && <p className="muted">No open jobs for {me} today.</p>}
          {open.length > 0 && <ul className="jobs">{jobCard(open[0])}</ul>}
        </div>

        <div className="tech-note">
          <IntakePanel busy={busy} label="What is wrong? Say it or type it." placeholder="For example: 1013 no gasket kit in the bin"
            accept={['missing_part', 'received']} notYours="That sounds like news from a source. Pass it to the parts counter."
            yes={{ missing_part: 'Yes, send to the service manager', received: 'Yes, it is here' }} speaker={me}
            onMissing={(ro, part) => report(ro, part)} onAnswer={(ro, part, _what, ref) => here(ro, part, ref)}
            onLate={() => undefined} onCannotSupply={() => undefined} />
        </div>

        {open.length > 1 && (
          <div className="tech-later">
            <h2 className="role-h">Later today</h2>
            <ul className="jobs">{open.slice(1).map(jobCard)}</ul>
          </div>
        )}
        {done.length > 0 && <p className="muted done-line">Done today: {done.map((o) => `${o.id} ${o.description}`).join(' · ')}</p>}
      </div>
    </Shell>
  )
}
