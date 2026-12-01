import type { ReactNode } from 'react'
import type { Proposal, RolesNow } from './types'
import { TodoCard } from './roles/Shell'

interface Props {
  now: RolesNow | null; proposal: Proposal | null; busy: boolean
  /** How many plans have been decided today. */
  decided: number
  /** Show the decision for the stall that is waiting. */
  onDecision: () => void
  /** Ask the engine for plans for a job that will be short of a part. */
  onPlan: (roId: string, partId: string) => void
  /** The note box, one step away. */
  children?: ReactNode
}

const TAG = { decide: 'Decide', redecide: 'Still needs a plan', plan_ahead: 'Plan ahead' } as const
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** What waits on the service manager, most urgent first, in the role panel (spec 122 rules 4, 6, 8). */
export function Inbox({ now, proposal, busy, decided, onDecision, onPlan, children }: Props) {
  const items = now?.todo.manager ?? []
  const later = now?.later ?? []
  return (
    <>
      <p className="panel-h"><span>Waiting on you</span><b>{items.length}</b></p>
      {items.length === 0
        ? <p className="panel-empty">Nothing waits on you right now. {later.length ? 'The technicians have parts to report first.' : 'The day is on plan.'}</p>
        : (
          <ul className="todos">
            {items.map((i, n) => (
              <TodoCard key={`${i.kind}-${i.ro_id}-${i.part_id}`} first={n === 0} tag={TAG[i.kind as keyof typeof TAG] ?? 'Decide'}
                title={`${i.ro_id} · ${i.part_name}`} text={i.text} tone={i.kind === 'decide' ? 'warn' : 'bad'}>
                {i.kind === 'decide'
                  ? <button type="button" className="primary" onClick={onDecision}>Go to the decision</button>
                  : <button type="button" className="ghost" disabled={busy || !!proposal} onClick={() => onPlan(i.ro_id!, i.part_id!)}>See the plans</button>}
              </TodoCard>
            ))}
          </ul>
        )}
      {later.length > 0 && (
        <>
          <p className="panel-h"><span>Not reported yet</span><span>not counted</span></p>
          <ul className="todos">
            {later.map((i) => (
              <TodoCard key={`later-${i.ro_id}-${i.part_id}`} tag={`${i.technician}'s job`} tone="calm" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
                <button type="button" className="link" disabled={busy || !!proposal} onClick={() => onPlan(i.ro_id!, i.part_id!)}>Plan it now instead</button>
              </TodoCard>
            ))}
          </ul>
        </>
      )}
      {proposal && later.length > 0 && <p className="panel-note">One stall is planned at a time. Decide or close {proposal.ro_id} to plan the next.</p>}
      {children && (
        <details className="inbox-note">
          <summary>Got a note or a reply? Read it here</summary>
          {children}
        </details>
      )}
      <footer className="panel-foot">
        <a href="#log">{decided === 0 ? 'Nothing decided yet today' : `${plural(decided, 'plan')} decided today`} · see the log</a>
      </footer>
    </>
  )
}
