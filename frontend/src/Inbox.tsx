import { useState } from 'react'
import type { ReactNode } from 'react'
import type { Proposal, RolesNow, TodoItem } from './types'
import { TodoCard } from './roles/Shell'
import { askCustomer, clock, undoAgent } from './api'
import { Link } from './router'

interface Props {
  now: RolesNow | null; proposal: Proposal | null; busy: boolean
  /** How many plans have been decided today. */
  decided: number
  /** Show the decision for the stall that is waiting. */
  onDecision: () => void
  /** Ask the engine for plans for a job that will be short of a part. */
  onPlan: (roId: string, partId: string) => void
  /** The customer has been told (spec 125 rule 7). */
  onTold: (noticeId: number) => void
  /** Order the parts that can arrive in time but cost more than the parts counter may spend (spec 141 rule 7). */
  onOrderAbove: () => void
  /** A source said something the plan cannot absorb: draw up the plans for it (spec 147 rule 1). */
  onLate: (item: TodoItem) => void
  /** A part came in early: move its job up (spec 146 rule 9). */
  onMoveUp: (roId: string) => void
  /** The note box, one step away. */
  children?: ReactNode
}

const TAG = { decide: 'Decide', reported: 'Reported missing', redecide: 'Still needs a plan', plan_ahead: 'Plan ahead', waiting: 'Waiting for a part', tell_customer: 'Tell the customer' } as const
const FLAG = { help: 'Needs help', over: 'Running over', more_work: 'More work found', customer_ok: 'Customer’s OK needed' } as const
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** What waits on the service manager, most urgent first, in the role panel (spec 122 rules 4, 6, 8; spec 125 rules 5 to 7). */
export function Inbox({ now, proposal, busy, decided, onDecision, onPlan, onTold, onOrderAbove, onLate, onMoveUp, children }: Props) {
  const [copied, setCopied] = useState<number | null>(null)
  const items = now?.todo.manager ?? []
  const later = now?.later ?? []
  const unseen = now?.unseen ?? []
  const copy = async (id: number, text: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(id) } catch { /* the message is on the card to copy by hand */ }
  }
  return (
    <>
      <p className="panel-h"><span>Waiting on you</span><b>{items.length}</b></p>
      {items.length === 0
        ? <p className="panel-empty">Nothing waits on you right now. {later.length ? 'The technicians have parts to report first.' : 'The day is on plan.'}</p>
        : (
          <ul className="todos">
            {items.map((i, n) => i.kind === 'agent_did' ? (
              <AgentDid key={`agent-${i.action_id}`} first={n === 0} item={i} busy={busy} />
            ) : i.kind === 'tell_customer' ? (
              <TodoCard key={`tell-${i.notice_id}`} first={n === 0} tag={TAG.tell_customer} title={i.title ?? i.ro_id ?? ''} text={i.text}>
                <button type="button" className="ghost" onClick={() => void copy(i.notice_id!, i.text)}>{copied === i.notice_id ? 'Copied' : 'Copy the message'}</button>
                <button type="button" className="primary" disabled={busy} onClick={() => onTold(i.notice_id!)}>Send</button>
                {i.written_by?.startsWith('model: ') && <span className="badge plain">AI draft</span>}
              </TodoCard>
            ) : i.kind === 'move_up' ? (
              <TodoCard key={`move-up-${i.ro_id}`} first={n === 0} tag="Part came early" tone="ok" title={i.title ?? i.ro_id ?? ''} text={i.text}>
                <button type="button" className="primary" disabled={busy || !!proposal} onClick={() => onMoveUp(i.ro_id!)}>Move it up</button>
              </TodoCard>
            ) : i.kind === 'late_part' ? (
              <TodoCard key={`late-${i.ro_id}-${i.part_id}`} first={n === 0} tag="Needs a new plan" tone="bad" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
                <button type="button" className="ghost" disabled={busy || !!proposal} onClick={() => onLate(i)}>See the plans</button>
              </TodoCard>
            ) : i.kind === 'approve_spend' ? (
              <TodoCard key="approve-spend" first={n === 0} tag="Above the spending limit" tone="warn" title={`${plural(i.count ?? 0, 'part')} for later jobs`} text={i.text}>
                <button type="button" className="primary" disabled={busy} onClick={onOrderAbove}>Order {i.count === 1 ? 'it' : `all ${i.count}`} (${Math.round(i.cost ?? 0)})</button>
              </TodoCard>
            ) : i.kind === 'flag' ? (
              <TodoCard key={`flag-${i.notice_id}`} first={n === 0} tag={FLAG[i.what ?? 'help']} tone={i.what === 'help' ? 'warn' : 'calm'} title={i.title ?? i.ro_id ?? ''} text={i.text}>
                {(i.what === 'more_work' || i.what === 'customer_ok') && <AskCustomer noticeId={i.notice_id!} busy={busy} />}
                <button type="button" className="primary" disabled={busy} onClick={() => onTold(i.notice_id!)}>Seen</button>
              </TodoCard>
            ) : i.kind === 'customer_reply' ? (
              <TodoCard key={`reply-${i.notice_id}`} first={n === 0} tag="From a customer" tone={i.text.includes('would like a call') ? 'warn' : 'calm'} title={i.title ?? i.ro_id ?? ''} text={i.text}>
                <button type="button" className="primary" disabled={busy} onClick={() => onTold(i.notice_id!)}>Seen</button>
              </TodoCard>
            ) : i.kind === 'note' ? (
              <TodoCard key={`note-${i.notice_id}`} first={n === 0} tag="Note from a technician" tone="calm" title={i.title ?? i.technician ?? ''} text={`\u201c${i.text}\u201d`}>
                <button type="button" className="primary" disabled={busy} onClick={() => onTold(i.notice_id!)}>Seen</button>
              </TodoCard>
            ) : (
              <TodoCard key={`${i.kind}-${i.ro_id}-${i.part_id}`} first={n === 0} tag={TAG[i.kind as keyof typeof TAG] ?? 'Decide'}
                title={`${i.ro_id} · ${i.part_name}`} text={i.text} tone={i.kind === 'decide' ? 'warn' : 'bad'}>
                {i.kind === 'decide'
                  ? <button type="button" className="primary" onClick={onDecision}>Go to the decision</button>
                  : <button type="button" className="ghost" disabled={busy || !!proposal} onClick={() => onPlan(i.ro_id!, i.part_id!)}>See the plans</button>}
              </TodoCard>
            ))}
          </ul>
        )}
      {unseen.length > 0 && (
        <>
          <p className="panel-h"><span>Not seen yet</span></p>
          <ul className="todos">
            {unseen.map((i) => (
              <TodoCard key={`unseen-${i.notice_id}`} tag={`${i.technician} has not seen it`} tone="calm" title={i.title ?? i.ro_id ?? ''} text={i.text} />
            ))}
          </ul>
        </>
      )}
      {later.length > 0 && (
        <>
          <p className="panel-h"><span>Not reported yet</span></p>
          <ul className="todos">
            {later.map((i) => (
              <TodoCard key={`later-${i.ro_id}-${i.part_id}`} tag={`${i.technician}\u2019s job`} tone="calm" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
                <button type="button" className="link" disabled={busy || !!proposal} onClick={() => onPlan(i.ro_id!, i.part_id!)}>Plan it now instead</button>
              </TodoCard>
            ))}
          </ul>
        </>
      )}
      {proposal && later.length > 0 && <p className="panel-note">One decision at a time. Decide or close {proposal.ro_id} first.</p>}
      {children && (
        <details className="inbox-note">
          <summary>Got a note or a reply? Read it here</summary>
          {children}
        </details>
      )}
      <footer className="panel-foot">
        <Link to="/app/activity">{decided === 0 ? 'Nothing decided yet today' : `${plural(decided, 'plan')} decided today`} · see the activity</Link>
      </footer>
    </>
  )
}

/** What StallBreaker did on its own, with a way to put it back for a few minutes (spec 155 rule 7). */
function AgentDid({ item, first, busy }: { item: TodoItem; first: boolean; busy: boolean }) {
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [undone, setUndone] = useState(false)
  const undo = () => {
    setWorking(true); setError('')
    undoAgent(item.action_id!).then(() => setUndone(true)).catch((e: unknown) => setError(e instanceof Error ? e.message : String(e))).finally(() => setWorking(false))
  }
  return (
    <TodoCard first={first} tag="Done by StallBreaker" tone="ok" title={`At ${clock(item.at_min ?? 0)}`} text={undone ? 'Undone.' : item.text}>
      {!undone && <button type="button" className="ghost" disabled={busy || working} onClick={undo}>{working ? 'Undoing…' : 'Undo'}</button>}
      {error && <p className="error" role="alert">{error}</p>}
    </TodoCard>
  )
}

/** Pass the technician's extra work or question on to the customer's own page (spec 156 rule 5). */
function AskCustomer({ noticeId, busy }: { noticeId: number; busy: boolean }) {
  const [state, setState] = useState<'idle' | 'working' | 'sent'>('idle')
  const [error, setError] = useState('')
  const ask = () => {
    setState('working'); setError('')
    askCustomer(noticeId).then(() => setState('sent')).catch((e: unknown) => { setState('idle'); setError(e instanceof Error ? e.message : String(e)) })
  }
  return (
    <>
      <button type="button" className="ghost" disabled={busy || state !== 'idle'} onClick={ask}>{state === 'sent' ? 'Sent to the customer' : 'Ask the customer'}</button>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}
