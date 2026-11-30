import type { ReactNode } from 'react'
import type { Day, Precheck, Proposal } from './types'
import { clock } from './api'

interface Props {
  day: Day; check: Precheck | null; proposal: Proposal | null; busy: boolean
  /** How many plans have been decided today. */
  decided: number
  /** Show the decision for the stall that is waiting. */
  onDecision: () => void
  /** Ask the engine for plans for a job the parts check found short. */
  onShortfall: (roId: string, partId: string) => void
  onReportedShortage: (roId: string, partId: string) => void
  /** Open the job whose ordered part needs chasing. */
  onChase: (roId: string) => void
  /** Order every part that can arrive before its job starts. */
  onOrder: () => void
  /** The note box, one step away. */
  children?: ReactNode
}

const LATE_WHY: Record<string, string> = {
  cannot_supply: 'its source cannot supply it', no_answer: 'its source has not answered', new_time: 'it is running late',
}
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** Everything waiting on the service manager, most urgent first (spec 119 rules 1 to 3). */
export function Inbox({ day, check, proposal, busy, decided, onDecision, onShortfall, onReportedShortage, onChase, onOrder, children }: Props) {
  const isOpen = (roId: string, partId: string) => proposal?.ro_id === roId && proposal.part_id === partId
  const reported = day.orders.flatMap((o) => o.parts.filter((p) => p.reported_missing).map((p) => ({ o, p })))
    .sort((a, b) => (a.o.start_min ?? Infinity) - (b.o.start_min ?? Infinity))
  const queued = reported.filter(({ o, p }) => proposal?.kind !== 'missing_part' || !isOpen(o.id, p.part_id))
  const shortfalls = (check?.flagged ?? []).filter((f) => !f.fix && !isOpen(f.ro_id, f.part_id)
    && !reported.some(({ o, p }) => o.id === f.ro_id && p.part_id === f.part_id))
    .sort((a, b) => Number(b.already_started) - Number(a.already_started) || a.start_min - b.start_min)
  const chases = day.orders.flatMap((o) => o.parts.filter((p) => p.request?.chase).map((p) => ({ o, p, r: p.request! })))
    .filter(({ o, p }) => !isOpen(o.id, p.part_id))
  const orderable = check?.fixable_without_replan ?? 0
  const count = (proposal ? 1 : 0) + queued.length + shortfalls.length + chases.length + (orderable ? 1 : 0)

  return (
    <aside className="inbox" aria-label="Needs you">
      <header>
        <h2>Needs you</h2>
        <span className={`count ${count ? 'some' : 'none'}`} aria-label={`${plural(count, 'item')}`}>{count}</span>
      </header>
      {count === 0 && <p className="inbox-empty">Nothing needs you right now. The day is on plan.</p>}
      <ul>
        {proposal && (
          <li className="item current">
            <span className="item-tag">Decide now</span>
            <strong>{proposal.ro_id} · {proposal.part_name}</strong>
            <span className="item-why">
              {proposal.kind === 'late_part' ? `Already ordered, but ${LATE_WHY[proposal.why ?? 'new_time']}.` : 'Reported missing.'} Plans are ready.
            </span>
            <button type="button" className="link" onClick={onDecision}>Go to the decision</button>
          </li>
        )}
        {queued.map(({ o, p }) => (
          <li key={`${o.id}-${p.part_id}-report`} className="item short">
            <span className="item-tag">Reported missing</span>
            <strong>{o.id} · {p.name}</strong>
            <span className="item-why">{o.description}{p.request && ` · Awaiting the part from ${p.request.source_name}.`}</span>
            <button type="button" className="link" disabled={busy} onClick={() => onReportedShortage(o.id, p.part_id)}>
              {proposal ? 'Close current draft and see options' : 'See the options'}
            </button>
          </li>
        ))}
        {shortfalls.map((f) => (
          <li key={`${f.ro_id}-${f.part_id}`} className="item short">
            <span className="item-tag">{f.already_started ? 'Car is in the bay' : 'Short of a part'}</span>
            <strong>{f.ro_id} · {f.part_name}</strong>
            <span className="item-why">
              {f.description}, {f.already_started ? 'started' : 'starts'} {clock(f.start_min)}. {f.already_started ? 'The part is not on the shelf.' : 'No safe source can deliver before then.'}
            </span>
            <button type="button" className="link" disabled={busy || !!proposal} onClick={() => onShortfall(f.ro_id, f.part_id)}>See the options</button>
          </li>
        ))}
        {chases.map(({ o, p, r }) => (
          <li key={`${o.id}-${p.part_id}-chase`} className="item chase">
            <span className="item-tag">Chase the source</span>
            <strong>{o.id} · {p.name}</strong>
            <span className="item-why">
              {r.source_name}, due {clock(r.arrives_min)}: {r.chase === 'no_answer' ? 'not confirmed yet.' : 'it should be here by now.'}
            </span>
            <button type="button" className="link" onClick={() => onChase(o.id)}>Open the job</button>
          </li>
        ))}
        {orderable > 0 && check && (
          <li className="item ok">
            <span className="item-tag">No re-plan needed</span>
            <strong>{plural(orderable, 'part')} can be ordered now</strong>
            <span className="item-why">A safe source can deliver before each job starts. ${Math.round(check.fix_cost)} in all; the schedule does not change.</span>
            <button type="button" className="link" disabled={busy} onClick={onOrder}>Order {orderable === 1 ? 'it' : `all ${orderable}`}</button>
          </li>
        )}
      </ul>
      {proposal && shortfalls.length > 0 && <p className="inbox-hint">One stall is planned at a time. Decide or close {proposal.ro_id} to open the next.</p>}
      <footer>
        <a href="#log">{decided === 0 ? 'Nothing decided yet today' : `${plural(decided, 'plan')} decided today`} · see the log</a>
      </footer>
      {children && (
        <details className="inbox-note">
          <summary>Got a note or a reply? Read it here</summary>
          {children}
        </details>
      )}
    </aside>
  )
}
