import { useEffect, useState } from 'react'
import './roles.css'
import type { Day, FlagKind, Order, PartNeed, SupplierRef } from '../types'
import { addPhoto, answerRequest, clock, finishJob, getDay, getIntakeInfo, noticeDone, noticeUndo, reportShortage, seen as lastSeen, sendFlag, sendNote, span, startJob, undoFinish, undoFlag, undoStart } from '../api'
import { useSession } from '../session'
import { IntakePanel } from '../IntakePanel'
import { JobPhotos } from '../Photos'
import { DayStrip } from '../DayStrip'
import { usePoll } from '../usePoll'
import { Shell, TodoCard } from './Shell'
import { useRoles, waitingOn } from './roleInfo'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')
const STATUS: Record<Order['status'], string> = { done: 'Done', in_progress: 'In progress', scheduled: 'Up next', waiting_for_part: 'Waiting for a part', unplanned: 'Not planned' }

/** Where one part stands, in a technician's words. No sources compared, no costs (spec 116 rule 5). */
function partLine(p: PartNeed): { text: string; tone: 'ok' | 'warn' | 'plain' } {
  if (p.reported_missing) return { text: p.parts_review ? 'The parts counter is checking the local vendor.' : 'Reported missing. Waiting for the service manager.', tone: 'warn' }
  if (p.request?.state === 'received') return { text: `Here, from ${p.request.source_name}`, tone: 'ok' }
  if (p.request) return { text: `Arriving ${clock(p.request.arrives_min)} from ${p.request.source_name}`, tone: 'warn' }
  if (p.shortfall) return { text: 'Not on the shelf', tone: 'warn' }
  return { text: 'On the shelf', tone: 'plain' }
}

const SAID: Record<FlagKind, string> = { help: 'I need help', over: 'Running over', more_work: 'Found more work', customer_ok: 'Need the customer’s OK' }

/** Four things to tell the service manager about a job with one tap (spec 145 rule 6). */
function JobFlags({ order, busy, onFlag }: { order: Order; busy: boolean; onFlag: (roId: string, what: FlagKind, more?: { minutes?: number; text?: string }) => Promise<boolean> }) {
  const [open, setOpen] = useState<FlagKind | null>(null)
  const [words, setWords] = useState('')
  const send = async (what: FlagKind, more?: { minutes?: number; text?: string }) => { if (await onFlag(order.id, what, more)) { setOpen(null); setWords('') } }
  const pick = (what: FlagKind) => { setWords(''); setOpen(open === what ? null : what) }
  return (
    <div className="jf" role="group" aria-label={`Tell the service manager about ${order.id}`}>
      <button type="button" className="ghost" disabled={busy} onClick={() => void send('help')}>{SAID.help}</button>
      {(['over', 'more_work', 'customer_ok'] as FlagKind[]).filter((what) => what !== 'over' || order.started_min !== null).map((what) => (
        <button key={what} type="button" className="ghost" aria-expanded={open === what} disabled={busy} onClick={() => pick(what)}>{SAID[what]}</button>
      ))}
      {open === 'over' && (
        <div className="jf-pick">
          <span>By about</span>
          {[15, 30, 60].map((m) => <button key={m} type="button" className="primary" disabled={busy} onClick={() => void send('over', { minutes: m })}>{span(m)}</button>)}
        </div>
      )}
      {(open === 'more_work' || open === 'customer_ok') && (
        <form className="jf-pick" onSubmit={(e) => { e.preventDefault(); void send(open, { text: words.trim() }) }}>
          <input type="text" value={words} maxLength={140} autoFocus aria-label="What is it? One line, or leave it empty"
            placeholder={open === 'more_work' ? 'What did you find? (optional)' : 'What does the customer need to agree to? (optional)'} onChange={(e) => setWords(e.target.value)} />
          <button type="submit" className="primary" disabled={busy}>Send</button>
        </form>
      )}
    </div>
  )
}

/** The technician's day: their own jobs, and a way to say what is missing (spec 116 rules 4 to 8). */
export function TechnicianView() {
  const [day, setDay] = useState<Day | null>(lastSeen.day)
  const me = useSession()?.technician ?? ''  // who the technician is comes from signing in (spec 130 rule 15)
  const roles = useRoles()
  const [busy, setBusy] = useState(false)
  // "Done" within a few minutes of "Start" is asked once more: it is nearly always a slip (spec 153 rule 14).
  const [sure, setSure] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNoticeText] = useState<string | null>(null)
  /** How to take back the last thing said, while it can be (spec 145 rules 1, 4). */
  const [undo, setUndo] = useState<(() => Promise<void>) | null>(null)
  const setNotice = (text: string | null, back?: () => Promise<void>) => { setNoticeText(text); setUndo(back ? () => back : null) }

  const [readsPhotos, setReadsPhotos] = useState(false)

  const load = async () => setDay(await getDay())
  useEffect(() => { load().catch((e) => setError(message(e))) }, [])
  useEffect(() => { getIntakeInfo().then((i) => setReadsPhotos(!!i.reads_photos)).catch(() => { /* photos are still kept; they are just not read */ }) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  /** Run one action against the API; true if it went through, false (with the error shown) if not. */
  const run = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    try { await work(); setError(null); return true } catch (e) { setError(message(e)); return false } finally { setBusy(false); void roles.refresh() }
  }

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not load the day. Check the connection and try again. ({error})</p></main>
  if (!day) return <main className="center"><p>Loading the day…</p></main>

  /** A report is saved at once, even while the manager decides another job; the manager plans each in turn. */
  const report = (roId: string, partId: string) => run(async () => {
    await reportShortage(roId, partId)
    const part = day.orders.find((o) => o.id === roId)?.parts.find((p) => p.part_id === partId)
    setNotice(`Sent to the parts counter: ${part?.name ?? partId} for ${roId}.`)
    await load().catch(() => undefined)  // the report is saved; the next round shows it if this one fails
  })
  const here = (roId: string, partId: string, ref: SupplierRef) => run(async () => {
    setDay(await answerRequest(roId, partId, 'received', ref))
    setNotice(`Recorded: the part for ${roId} is here.`)
  })
  /** The technician says the job has started, and later that it is done (spec 139 rule 9). */
  const start = (roId: string) => run(async () => {
    setDay(await startJob(roId))
    setNotice(`${roId} is started.`, async () => { setDay(await undoStart(roId)); setNotice(`${roId} is not started.`) })
  })
  const finish = (roId: string) => run(async () => {
    setDay(await finishJob(roId))
    setNotice(`${roId} is marked done.`, async () => { setDay(await undoFinish(roId)); setNotice(`${roId} is under way again.`) })
  })
  /** One of the four things said with one tap (spec 145 rule 6). */
  const flag = (roId: string, what: FlagKind, more?: { minutes?: number; text?: string }) => run(async () => {
    const { notice_id } = await sendFlag(roId, what, more)
    setNotice(`Sent to the service manager: ${what === 'help' ? SAID.help : SAID[what].toLowerCase()}${what === 'over' && more?.minutes ? ` by about ${span(more.minutes)}` : ''}, ${roId}.`, async () => {
      await undoFlag(notice_id)
      setNotice(`Update for ${roId} taken back.`)
    })
  })
  /** A photo goes with the job, for the service manager and the parts counter to see (spec 140 rule 5). */
  const photo = (roId: string, image: string) => run(async () => { setDay(await addPhoto(roId, image)); setNotice(`Photo added to ${roId}. The service manager can see it.`) })
  /** Words that are not a part report go to the service manager as they are (spec 140 rule 1). */
  const note = (text: string) => run(async () => {
    const sent = await sendNote(text)
    setNotice(`Sent to the service manager${sent.ro_id ? `, with ${sent.ro_id}` : ''}.`)
  })
  /** The technician has seen that a plan moved their job (spec 125 rule 4). */
  const seen = (noticeId: number) => run(async () => {
    await noticeDone(noticeId)
    setNotice('Marked as seen.', async () => { await noticeUndo(noticeId); setNotice(null) })
  })

  const mine = day.orders.filter((o) => o.technician === me).sort((a, b) => (a.start_min ?? 0) - (b.start_min ?? 0))
  const blocked = (o: Order) => o.parts.some((p) => p.reported_missing)
  const open = mine.filter((o) => o.status !== 'done' || blocked(o))
  const done = mine.filter((o) => o.status === 'done' && !blocked(o))

  /** One job and its parts, with what the technician can do about each part. */
  const jobCard = (o: Order, next = false) => {
    const waiting = blocked(o)
    const stopped = waiting || o.status === 'waiting_for_part'
    // A job can be started from its planned time, once every part is here (spec 139 rule 2).
    const canStart = o.started_min === null && o.status !== 'done' && o.start_min !== null && day.now_min >= o.start_min && !o.short_of_parts && !o.parts_blocked
    const under = o.started_min !== null && o.done_min === null
    const busyWith = mine.find((x) => x.id !== o.id && x.started_min !== null && x.done_min === null)
    const badge = waiting ? 'Waiting for a decision' : under && o.over_min > 0 ? 'Running over' : canStart ? 'Ready to start' : STATUS[o.status]
    return (
      <li key={o.id} data-feed-job={o.id} tabIndex={-1} className={`job ${o.status}`}>
        <div className="job-head">
          <div>
            <p className="job-id">{o.id} · {o.bay} · {o.start_min !== null ? `${clock(o.start_min)} to ${clock(o.end_min!)}` : 'not planned'}</p>
            <h3>{o.description}</h3>
            <p className="muted">{o.vehicle} · {o.customer} · promised {clock(o.promise_min)}</p>
          </div>
          <span className={`badge ${stopped || (under && o.over_min > 0) ? 'warn' : 'ok'}`}>{badge}</span>
        </div>
        {(canStart || under) && (
          <div className="job-go">
            {canStart
              ? <button type="button" className="primary job-big" disabled={busy} onClick={() => void start(o.id)}>Start job</button>
              : sure === o.id
                ? <span className="job-sure" role="group" aria-label="Finished already?">
                    <button type="button" className="primary" disabled={busy} onClick={() => { setSure(null); void finish(o.id) }}>Yes, it is done</button>
                    <button type="button" className="ghost" onClick={() => setSure(null)}>Not yet</button>
                  </span>
                : <button type="button" className="primary job-big" disabled={busy || stopped}
                    onClick={() => (o.started_min !== null && day.now_min - o.started_min < 5 && o.end_min !== null && day.now_min < o.end_min ? setSure(o.id) : void finish(o.id))}>Done</button>}
            {under && <span className={`job-go-note ${o.over_min > 0 ? 'over' : ''}`}>Started {clock(o.started_min!)}{o.over_min > 0 ? ` · ${span(o.over_min)} past the planned finish` : ''}</span>}
          </div>
        )}
        {next && !canStart && !under && o.status !== 'done' && !stopped && o.start_min !== null && (
          <p className="muted small">{day.now_min < o.start_min ? `Starts ${clock(o.start_min)}` : busyWith ? `Finish ${busyWith.id} first` : ''}</p>
        )}
        {o.late && !o.short_of_parts && !o.parts_blocked && <p className="job-late">This job will finish after its promise time.</p>}
        {o.parts.length > 0 && (
          <ul className="job-parts">
            {o.parts.map((p) => {
              const line = partLine(p)
              return (
                <li key={p.part_id}>
                  <div><span>{p.name}</span><span className={`part-state ${line.tone}`}>{line.text}</span></div>
                  <span className="job-acts">
                    {/* A part that is on order offers only "It is here" (spec 139 rule 9). */}
                    {o.status !== 'done' && !p.request && !p.reported_missing && <button type="button" className="ghost job-act" disabled={busy} onClick={() => void report(o.id, p.part_id)}>Missing or wrong</button>}
                    {p.request && p.request.state !== 'received' && <button type="button" className="ghost job-act" disabled={busy} onClick={() => void here(o.id, p.part_id, p.request!)}>It is here</button>}
                  </span>
                </li>
              )
            })}
          </ul>
        )}
        {/* Photos and the four flags are for the job in hand or under way; a later job keeps its parts (spec 148 rule 4). */}
        {(next || under) && <JobPhotos order={o} busy={busy} reads={readsPhotos} onAdd={photo} onReport={report} />}
        {(next || under) && o.status !== 'done' && <JobFlags order={o} busy={busy} onFlag={flag} />}
      </li>
    )
  }

  const waiting = waitingOn(roles.now, 'technician', me)
  const panel = waiting.length === 0 ? undefined : (
    <>
      <p className="panel-h"><span>Waiting on you</span><b>{waiting.length}</b></p>
      <ul className="todos">
        {waiting.map((i, n) => i.kind === 'plan_changed' || i.kind === 'part_here' || i.kind === 'customer_answer' ? (
          <TodoCard key={`notice-${i.notice_id}`} first={n === 0} tag={i.kind === 'part_here' ? 'Your part is here' : i.kind === 'customer_answer' ? 'The customer answered' : 'Your plan changed'} tone="ok" title={i.title ?? i.ro_id ?? ''} text={i.text}>
            <button type="button" className="primary" disabled={busy} onClick={() => void seen(i.notice_id!)}>Got it</button>
          </TodoCard>
        ) : (
          <TodoCard key={`${i.ro_id}-${i.part_id}`} first={n === 0} tag="Report it" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
            <button type="button" className="primary" disabled={busy} onClick={() => void report(i.ro_id!, i.part_id!)}>Report it now</button>
          </TodoCard>
        ))}
      </ul>
    </>
  )

  return (
    <Shell role="technician" day={day} now={roles.now} me={me} title="My jobs" panel={panel} tracker saving={busy}>
      <div className="tech">
        {error && <p className="error" role="alert">{error}</p>}
        {notice && (
          <p className="notice undo-line" role="status">
            <span>{notice}</span>
            {undo && <button type="button" className="ghost" disabled={busy} onClick={() => void run(undo)}>Undo</button>}
          </p>
        )}

        <DayStrip orders={mine} now={day.now_min} />

        <div className="tech-next">
          <h2 className="role-h">{!open.length ? 'Jobs' : open[0].started_min !== null && open[0].done_min === null ? 'Current job' : 'Next job'}</h2>
          {open.length === 0 && <p className="muted">No open jobs today.</p>}
          {open.length > 0 && <ul className="jobs">{jobCard(open[0], true)}</ul>}
        </div>

        <div className="tech-note">
          <IntakePanel busy={busy} label="What is wrong? Say it or type it." placeholder="For example: 1013 no gasket kit in the bin"
            accept={['missing_part', 'received']} notYours="That sounds like news from a source. Pass it to the parts counter."
            yes={{ missing_part: 'Yes, report it', received: 'Yes, it is here' }} speaker={me}
            onMissing={(ro, part) => report(ro, part)} onAnswer={(ro, part, _what, ref) => here(ro, part, ref)}
            onLate={() => false} onCannotSupply={() => false} onNote={note} />
        </div>

        {open.length > 1 && (
          <div className="tech-later">
            <h2 className="role-h">Later today</h2>
            <ul className="jobs">{open.slice(1).map((o) => jobCard(o))}</ul>
          </div>
        )}
        {done.length > 0 && <p className="muted done-line">Done today: {done.map((o) => `${o.id} ${o.description}`).join(' · ')}</p>}
      </div>
    </Shell>
  )
}
