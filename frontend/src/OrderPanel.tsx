import { useEffect, useState } from 'react'
import type { LateCheck, Order, PartNeed, Proposal, SupplierRef } from './types'
import { checkLate, clock, replanLate, wayBackText } from './api'
import { Photos } from './Photos'

const STATUS_LABEL: Record<Order['status'], string> = {
  done: 'Done', in_progress: 'In progress', scheduled: 'Scheduled', waiting_for_part: 'Waiting for a part', unplanned: 'Not planned',
}
const SHORT_TEXT = { out_of_stock: 'Not in stock here', reported_missing: 'Reported missing', claimed_by_earlier_jobs: 'Earlier jobs will use the stock' }

interface LateProps { order: Order; part: PartNeed; busy: boolean; onConfirm: (arrives: number) => void; onReplan: (p: Proposal) => void }

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** Move a part's arrival time and see at once whether the plan can absorb it. */
function LateControl({ order, part, busy, onConfirm, onReplan }: LateProps) {
  const original = part.arrives_min!
  const { request_id, revision } = part.request!
  const [arrives, setArrives] = useState(original)
  const [result, setResult] = useState<{ at: number; check: LateCheck } | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const [opening, setOpening] = useState(false)

  // Ask the engine shortly after the slider stops moving. Asking saves nothing.
  useEffect(() => {
    if (arrives === original) return
    let alive = true
    const timer = setTimeout(() => {
      checkLate(order.id, part.part_id, arrives, { request_id, revision })
        .then((check) => { if (alive) { setResult({ at: arrives, check }); setProblem(null) } })
        .catch((e: unknown) => { if (alive) setProblem(e instanceof Error ? e.message : 'Could not check the plan') })
    }, 250)
    return () => { alive = false; clearTimeout(timer) }
  }, [arrives, original, order.id, part.part_id, request_id, revision])

  const verdict = arrives !== original && result && result.at === arrives ? result.check : null
  return (
    <div className="late-box">
      <label htmlFor={`late-${part.part_id}`}>New arrival time <strong>{clock(arrives)}</strong></label>
      <input id={`late-${part.part_id}`} type="range" min={original} max={original + 240} step={15} value={arrives} disabled={busy}
        onChange={(e) => setArrives(Number(e.target.value))} />
      {problem && <p className="verdict bad" role="alert">{problem}</p>}
      {arrives === original && <p className="verdict muted">Drag to see what a delay would do to the plan.</p>}
      {arrives !== original && !verdict && !problem && <p className="verdict muted">Checking the plan…</p>}
      {verdict?.holds && (
        <>
          <p className="verdict good" role="status">The plan holds. The job {order.status === 'waiting_for_part' ? 'resumes' : 'starts'} at {clock(verdict.starts_min)}, {verdict.spare_min} min after the part arrives.</p>
          <button type="button" className="ghost" disabled={busy} onClick={() => onConfirm(arrives)}>Record the new time</button>
        </>
      )}
      {verdict && !verdict.holds && (
        <>
          <p className="verdict bad" role="status">
            The plan no longer holds: the job was due to {order.status === 'waiting_for_part' ? 'resume' : 'start'} at {clock(order.start_min!)}.
            Staying with this source: {plural(verdict.missed_promises, 'promise')} missed, {plural(verdict.jobs_moved, 'job')} moved. Another source may do better.
          </p>
          <button type="button" className="primary" disabled={busy || opening} onClick={() => {
            setOpening(true)
            replanLate(order.id, part.part_id, { request_id, revision }, { arrives_min: arrives })
              .then(onReplan)
              .catch((e: unknown) => setProblem(e instanceof Error ? e.message : 'Could not open the new plan'))
              .finally(() => setOpening(false))
          }}>{opening ? 'Opening…' : 'See the options'}</button>
        </>
      )}
    </div>
  )
}

interface Props {
  order: Order | null; busy: boolean; canReport: boolean; now: number
  /** The stall the service manager is deciding, if any. News that needs a new plan waits for it (spec 127 rules 6, 7). */
  deciding?: { ro_id: string; part_id: string } | null
  /** Whose screen this is: the parts counter is never told to decide. */
  forParts?: boolean
  onReport: (roId: string, partId: string) => void
  onLateConfirm: (roId: string, partId: string, arrives: number, ref: SupplierRef) => void
  onLateReplan: (p: Proposal) => void
  /** The source confirmed the part, or the part is here. */
  onAnswer: (roId: string, partId: string, answer: 'confirmed' | 'received', ref: SupplierRef) => void
  /** The source cannot supply the part, or has not answered: look at the other sources. */
  onOtherSources: (roId: string, partId: string, cannotSupply: boolean, ref: SupplierRef) => void
}

const STATE_TEXT = { requested: 'Requested, not confirmed', confirmed: 'Confirmed by the source', received: 'Received' }
const CHASE_TEXT = { no_answer: 'No answer yet. Chase the source, or look at the others.', not_here: 'It should be here by now.' }

/** Details of the repair order picked on the board, with a way to report a part missing or running late. */
export function OrderPanel({ order, busy, canReport, now, deciding = null, forParts = false, onReport, onLateConfirm, onLateReplan, onAnswer, onOtherSources }: Props) {
  const [lateFor, setLateFor] = useState<string | null>(null)
  if (!order) {
    return (
      <aside className="panel empty">
        <h2>Repair order</h2>
        <p>Pick a job on the board to see its technician, promise time and parts. From there you can report a part as missing.</p>
      </aside>
    )
  }
  const slack = order.end_min !== null ? order.promise_min - order.end_min : null
  const open = order.status === 'in_progress' || order.status === 'scheduled' || order.status === 'waiting_for_part'
  const lateKey = (p: PartNeed) => `${p.request?.request_id}:${p.request?.revision}`
  return (
    <aside className="panel">
      <p className="eyebrow">{order.id} · {STATUS_LABEL[order.status]}</p>
      <h2>{order.description}</h2>
      <p className="vehicle">{order.vehicle} · {order.customer}</p>
      <dl>
        <div><dt>Technician</dt><dd>{order.technician ?? '—'}</dd></div>
        <div><dt>Bay</dt><dd>{order.bay ?? '—'}</dd></div>
        <div><dt>{order.status === 'waiting_for_part' && order.start_min !== null && order.start_min > now ? 'Resumes' : 'Planned'}</dt><dd>{order.start_min !== null ? `${clock(order.start_min)} to ${clock(order.end_min!)}` : '—'}</dd></div>
        <div><dt>Promised</dt><dd>{clock(order.promise_min)}</dd></div>
        <div>
          <dt>Margin</dt>
          <dd className={slack !== null && slack < 0 ? 'bad' : ''}>
            {slack === null ? '—' : slack >= 0 ? `${slack} min before the promise` : `${-slack} min after the promise`}
          </dd>
        </div>
      </dl>
      {(order.short_of_parts || order.parts_blocked) && <p className="muted">Planned times are provisional until the missing parts arrive.</p>}
      {order.photos.length > 0 && (
        <>
          <h3>Photos from the technician</h3>
          <Photos photos={order.photos} roId={order.id} />
        </>
      )}
      <h3>Parts needed</h3>
      {order.parts.length === 0 ? <p className="muted">No parts for this job.</p> : (
        <ul className="parts">
          {order.parts.map((p) => {
            const req = p.request
            const expected = !!req && req.state !== 'received' && order.status !== 'done'
            const overdue = expected && order.start_min !== null && now >= order.start_min
            const withManager = !!deciding && deciding.ro_id === order.id && deciding.part_id === p.part_id
            const canReplan = !deciding
            const said = expected && req?.said && req.said.why !== 'no_answer' ? req.said : null  // news the plan cannot absorb, waiting for a decision (spec 147)
            return (
              <li key={p.part_id} className={p.shortfall || req?.chase ? 'short' : ''}>
                <div className="part-line">
                  <div>
                    <span>{p.name}</span>
                    <span className="stock">
                      {req ? `${req.state === 'received' ? 'From' : `Arriving ${clock(req.arrives_min)} from`} ${req.source_name}` : p.shortfall ? SHORT_TEXT[p.shortfall] : `${p.on_hand_home} in stock`}
                    </span>
                  </div>
                  {open && (!req || overdue) && !p.reported_missing && (
                    <button type="button" className="link" disabled={busy || !canReport} onClick={() => onReport(order.id, p.part_id)}>{overdue ? 'Not here: report missing' : 'Report missing'}</button>
                  )}
                </div>
                {req && (
                  <div className={`request ${req.state}`}>
                    <p><span className={`badge ${req.state === 'requested' ? 'warn' : 'ok'}`}>{STATE_TEXT[req.state]}</span></p>
                    {expected && req.chase && <p className="chase" role="status">{CHASE_TEXT[req.chase]}</p>}
                    {expected && <p className="muted small">Needed by {clock(req.needed_by_min)}. {wayBackText(req, req.source_name, now)}</p>}
                    {said && <p className="chase" role="status">{req.source_name} {said.why === 'cannot_supply' ? 'said it cannot supply this part' : `now says ${clock(said.arrives_min ?? req.arrives_min)}`}.{!withManager && (forParts ? ' With the service manager for a new plan.' : ' It needs a new plan.')}</p>}
                    {expected && withManager && <p className="muted small" role="status">{forParts ? 'With the service manager for a new plan.' : 'Its new plan is open for your decision.'}</p>}
                    {expected && !withManager && (
                      <p className="answers">
                        <span className="muted small">What did {req.source_name} say?</span>
                        {req.state === 'requested' && !said && <button type="button" className="link" disabled={busy} onClick={() => onAnswer(order.id, p.part_id, 'confirmed', req)}>Confirmed</button>}
                        <button type="button" className="link" disabled={busy} onClick={() => onAnswer(order.id, p.part_id, 'received', req)}>It is here</button>
                        {canReplan && <>
                          <button type="button" className="link" disabled={busy} aria-expanded={lateFor === lateKey(p)}
                            onClick={() => setLateFor(lateFor === lateKey(p) ? null : lateKey(p))}>
                            {lateFor === lateKey(p) ? 'Close' : 'New time'}
                          </button>
                          <button type="button" className="link" disabled={busy} onClick={() => onOtherSources(order.id, p.part_id, true, req)}>Cannot supply</button>
                          <button type="button" className="link" disabled={busy} onClick={() => onOtherSources(order.id, p.part_id, false, req)}>No answer: other sources</button>
                        </>}
                      </p>
                    )}
                  </div>
                )}
                {req && expected && !withManager && canReplan && lateFor === lateKey(p) && (
                  <LateControl key={lateKey(p)} order={order} part={p} busy={busy}
                    onConfirm={(t) => { setLateFor(null); onLateConfirm(order.id, p.part_id, t, req) }}
                    onReplan={(proposal) => { setLateFor(null); onLateReplan(proposal) }} />
                )}
              </li>
            )
          })}
        </ul>
      )}
      {open && order.parts.length > 0 && forParts && deciding && deciding.ro_id !== order.id && (
        <p className="muted small">A new time or another source can be sent once the service manager decides {deciding.ro_id}.</p>
      )}
      {open && order.parts.length > 0 && !canReport && !forParts && <p className="muted small">Decide the open stall first.</p>}
    </aside>
  )
}
