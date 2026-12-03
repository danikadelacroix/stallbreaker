import { useEffect, useState } from 'react'
import type { PlanOption, PlanWords, Proposal } from './types'
import { clock, getWords, span, wayBackText } from './api'

interface Props {
  proposal: Proposal
  previewKey: string
  busy: boolean
  onPreview: (key: string) => void
  onForce: (sourceId: string | null) => void
  /** Keep the car in its bay, roll it out, or (null) let the engine decide. */
  onBay: (bay: 'hold' | 'roll_out' | null) => void
  onApprove: (key: string) => void
  onDismiss: () => void
}

const pctText = (r: number | null) => (r === null ? '—' : `${Math.round(r * 100)}%`)
const money = (n: number) => `$${Math.round(n)}`
const slack = (min: number, capped: boolean) => (capped ? `over ${span(min)}` : span(min))

/** One sentence on how much delay of the part the plan can take. */
function marginText(o: PlanOption, roId: string): string {
  const selfLate = o.late_orders.some((l) => l.ro_id === roId)
  const own = selfLate ? `${roId} gets later with any delay. ` : ''
  const further = o.missed_promises ? 'further ' : ''
  if (o.late_margin_min === 0) return `${own}No slack: a part 15 min late costs another promise.`
  if (o.late_margin_capped) return `${own}No ${further}promise is lost even if the part is ${span(o.late_margin_min)} late.`
  return `${own}No ${further}promise is lost if the part is up to ${span(o.late_margin_min)} late.`
}

interface PlanProps {
  o: PlanOption; proposal: Proposal; title: string; hero: boolean; chosen: boolean; busy: boolean
  /** Why this plan and what the customer is told; null while they are being written or if they could not be. */
  words: PlanWords | null
  /** True while this plan's words are being written. */
  writing: boolean
  /** True when this plan stays with a source that has already been ordered from. */
  alreadyOrdered: boolean
  /** What the manager may switch the bay decision to, if anything. */
  bayChoice: { label: string; onClick: () => void } | null
  onPreview: () => void; onApprove: () => void
}

const promises = (n: number) => (n === 1 ? 'promise missed' : 'promises missed')
/** "A", "A and B", "A, B and C". */
const list = (names: string[]) => (names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`)

/** What moves, how late the part can be, the way back, and the bay: everything behind the numbers (spec 119 rule 6). */
function Facts({ o, proposal: p, busy, bayChoice }: Pick<PlanProps, 'o' | 'proposal' | 'busy' | 'bayChoice'>) {
  // Other repairs whose own parts are not confirmed yet: this plan cannot promise their times.
  const waitingOnParts = [...new Set((o.unresolved_parts ?? []).map((u) => u.ro_id))]
  return (
    <div className="plan-facts">
      {o.changes.length > 0 && (
        <ul className="changes">
          {o.changes.map((c) => (
            <li key={c.ro_id}>
              <strong>{c.ro_id}</strong> {c.description}: {c.before.bay} {clock(c.before.start_min)} ({c.before.technician}) → {c.after.bay} {clock(c.after.start_min)} ({c.after.technician})
            </li>
          ))}
        </ul>
      )}
      {o.late_orders.filter((l) => !l.late_before).map((l) => (
        <p key={l.ro_id} className="late-note">{l.ro_id} would be ready at {clock(l.end_min)}, {span(l.end_min - l.promise_min)} after its promise.</p>
      ))}
      {o.bay_note && (
        <p className="bay-note">
          <strong>The bay:</strong> {o.bay_note}{' '}
          {bayChoice && <button type="button" className="link" disabled={busy} onClick={bayChoice.onClick}>{bayChoice.label}</button>}
        </p>
      )}
      {waitingOnParts.length > 0 && (
        <p className="margin-note"><strong>Times still provisional:</strong> {list(waitingOnParts)} {waitingOnParts.length === 1 ? 'is' : 'are'} still short of {waitingOnParts.length === 1 ? 'a part of its own' : 'parts of their own'}, so {waitingOnParts.length === 1 ? 'its time holds' : 'their times hold'} only once those are confirmed.</p>
      )}
      <p className={`margin-note ${o.late_margin_min === 0 ? 'tight' : ''}`}><strong>If the part is late:</strong> {marginText(o, p.ro_id)}</p>
      <p className="margin-note"><strong>If the source falls through:</strong> {wayBackText(o, o.source_name, p.now_min)}</p>
    </div>
  )
}

/** Who wrote the customer messages on a plan, and that a model's were checked (spec 103 rule 8). Null when nobody is told anything. */
function byLine(w: PlanWords): string | null {
  if (w.messages.length === 0) return null
  const model = w.messages.map((m) => m.written_by).find((by) => by.startsWith('model: '))?.replace('model: ', '')
  const one = w.messages.length === 1
  if (w.fell_back_because) return `Fixed wording was used where the model's message could not be: ${w.fell_back_because}.`
  if (model) return `${one ? 'Message' : 'Messages'} drafted by ${model}. Every time and number in ${one ? 'it' : 'them'} was checked against the plan.`
  return `${one ? 'Message' : 'Messages'} in fixed wording. A model drafts ${one ? 'it' : 'them'} once one is set up.`
}

function Plan({ o, proposal: p, title, hero, chosen, busy, words, writing, alreadyOrdered, bayChoice, onPreview, onApprove }: PlanProps) {
  const nr = p.no_replan
  const price = alreadyOrdered ? 'already ordered' : money(o.cost)
  const proven = (
    <span className={`badge ${o.proven_best ? 'ok' : 'warn'}`}>
      {o.proven_best ? `Proven best in ${o.solve_seconds.toFixed(2)} s` : 'Best found within the time limit'}
    </span>
  )
  const needs = (
    <p className={`needs-you ${o.needs_you.length ? '' : 'clear'}`}>
      {o.needs_you.length ? <><strong>Needs you because</strong> {o.needs_you.join('; ')}.</> : <strong>Nothing is traded off in this plan.</strong>}
    </p>
  )
  const buttons = (
    <div className="actions">
      <button type="button" className="ghost" onClick={onPreview} aria-pressed={chosen} disabled={chosen}>{chosen ? 'Shown on the board' : 'Show on the board'}</button>
      <button type="button" className={`primary ${hero ? 'big' : ''}`} onClick={onApprove} disabled={busy}>Approve this plan</button>
    </div>
  )
  if (!hero) {
    return (
      <article className={`plan alt ${chosen ? 'chosen' : ''}`}>
        <header><p className="plan-kicker">Another plan · {title}</p>{proven}</header>
        <p className="plan-source">{o.source_name} <span>· arrives {clock(o.arrives_min)} · {price}</span></p>
        <p className="plan-inline">
          <span className={o.missed_promises ? 'bad' : 'good'}>{o.missed_promises} {promises(o.missed_promises)}</span> · {o.late_minutes} late min · {o.jobs_moved} {o.jobs_moved === 1 ? 'job' : 'jobs'} moved · bay blocked {span(o.bay_blocked_min)}
        </p>
        {words && <p className="plan-why-text">{words.reason}</p>}
        {needs}
        <details><summary>What moves, and how much room there is</summary><Facts o={o} proposal={p} busy={busy} bayChoice={bayChoice} /></details>
        {buttons}
      </article>
    )
  }
  return (
    <article className={`plan hero ${chosen ? 'chosen' : ''}`}>
      <header><p className="plan-kicker">{title}</p>{proven}</header>
      <p className="plan-source">{o.source_name} <span>· arrives {clock(o.arrives_min)} · {price}</span></p>
      <div className="plan-why" aria-live="polite">
        <p className="plan-why-h">Why this plan <span>from the plan's own numbers</span></p>
        <p className="plan-why-text">{words ? words.reason : writing ? 'Writing the reason…' : 'The reason could not be loaded. The numbers below are the plan.'}</p>
      </div>
      <ul className="plan-numbers">
        <li className={o.missed_promises ? 'bad' : 'good'}>
          <strong>{o.missed_promises}</strong><span>{promises(o.missed_promises)}</span><small>{nr.missed_promises} if nobody re-plans</small>
        </li>
        <li><strong>{o.late_minutes}</strong><span>late minutes</span><small>{nr.late_minutes} if nobody re-plans</small></li>
        <li><strong>{o.jobs_moved}</strong><span>{o.jobs_moved === 1 ? 'job moved' : 'jobs moved'}</span></li>
        <li><strong>{span(o.bay_blocked_min)}</strong><span>bay blocked</span>{nr.bay_blocked_min > 0 && <small>{span(nr.bay_blocked_min)} if nobody re-plans</small>}</li>
      </ul>
      <p className="plan-base">“If nobody re-plans” means waiting for {nr.source_name} (arrives {clock(nr.arrives_min)}) and changing nothing else.</p>
      {needs}
      <Facts o={o} proposal={p} busy={busy} bayChoice={bayChoice} />
      {words && words.messages.length > 0 && (
        <div className="plan-told">
          <p className="plan-why-h">What the customer is told <span>a draft: nothing is sent</span></p>
          {words.messages.map((m) => (
            <blockquote key={m.ro_id}><span className="msg-label">{m.ro_id} · {m.vehicle}</span>{m.text}</blockquote>
          ))}
        </div>
      )}
      {words && byLine(words) && <p className="plan-by">{byLine(words)}</p>}
      {buttons}
    </article>
  )
}

/** One stall: where the part could come from, and the plans the engine offers. */
export function StallCard({ proposal: p, previewKey, busy: working, onPreview, onForce, onBay, onApprove, onDismiss }: Props) {
  const shown = p.options.find((o) => o.key === previewKey) ?? p.options[0]
  // The words for each plan looked at so far. They are asked for once per plan; until they are back the card's buttons wait,
  // so an approval never crosses a save in flight (spec 103 rules 3, 9).
  const [words, setWords] = useState<Record<string, PlanWords>>({})
  const [writing, setWriting] = useState<string | null>(null)
  useEffect(() => {
    if (words[shown.key]) return
    let alive = true
    setWriting(shown.key)
    getWords(p.id, shown.key)
      .then((w) => { if (alive) setWords((all) => ({ ...all, [shown.key]: w })) })
      .catch(() => { /* the card says the reason could not be loaded */ })
      .finally(() => { if (alive) setWriting(null) })
    return () => { alive = false }
  }, [p.id, shown.key, words])
  const busy = working || writing !== null
  const nr = p.no_replan
  const late = p.kind === 'late_part'
  const gone = p.why === 'cannot_supply' ? 'cannot supply' : 'past its time'
  const headline = !late ? `Part missing · reported ${clock(p.now_min)}`
    : p.why === 'cannot_supply' ? `${p.old_source_name} cannot supply the part · it was due ${clock(p.old_arrives_min!)}`
    : p.why === 'no_answer' ? `No answer from ${p.old_source_name} · the part is due ${clock(p.old_arrives_min!)}`
    : `Part running late · now due ${clock(p.new_arrives_min!)}, was ${clock(p.old_arrives_min!)}`
  return (
    <section className="stall decision" id="decision" aria-label={late ? 'Part on its way' : 'Missing part'}>
      <header className="stall-head">
        <div>
          <p className="eyebrow alert">{headline}</p>
          <h2>{p.part_name}</h2>
          <p className="muted">
            {p.ro_id} · {p.description} · {p.vehicle} · {!p.in_progress ? 'work has not started, so no bay is blocked' : shown.bay_decision === 'roll_out' ? `car is in ${p.current.bay} and would be rolled out` : `car is already in ${p.current.bay}, so the bay stays blocked`}
          </p>
        </div>
        <button type="button" className="ghost" onClick={onDismiss} disabled={busy}>Close without deciding</button>
      </header>

      <div className="plans">
        {p.options.map((o, i) => (
          <Plan key={o.key} o={o} proposal={p} hero={i === 0} chosen={o.key === shown.key} busy={busy}
            words={words[o.key] ?? null} writing={writing === o.key}
            title={p.forced_source ? (p.options.length === 1 ? 'Plan with the source you chose' : `With the source you chose · ${o.title.toLowerCase()}`)
              : i === 0 ? `Recommended · ${o.title === 'Recommended plan' ? 'the best plan found' : o.title.toLowerCase()}` : o.title}
            alreadyOrdered={late && o.source_id === p.old_source_id}
            bayChoice={late || !p.can_roll_out ? null
              : p.forced_bay ? { label: 'Let the engine decide', onClick: () => onBay(null) }
              : o.bay_decision === 'hold' ? { label: 'Roll it out anyway', onClick: () => onBay('roll_out') }
              : { label: 'Keep it in the bay', onClick: () => onBay('hold') }}
            onPreview={() => onPreview(o.key)} onApprove={() => onApprove(o.key)} />
        ))}
      </div>
      <details className="compare sources" open={!!p.forced_source || undefined}>
        <summary>{late ? 'Stay with this source, or change it' : `Compare the ${p.sources.filter((s) => s.available).length} sources`} <span>the day with each one, and why the engine did not pick it</span></summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th scope="col">Source</th><th scope="col">Stock</th><th scope="col">Arrives</th><th scope="col">Cost</th><th scope="col">Shortage risk</th><th scope="col">The day with this source</th><th scope="col">Part can be late by</th><th scope="col"><span className="visually-hidden">Choose</span></th></tr>
              </thead>
              <tbody>
                {p.sources.map((s) => {
                  const picked = shown.source_id === s.id
                  return (
                    <tr key={s.id} className={[picked ? 'picked' : '', !s.available ? 'off' : '', s.available && !s.safe ? 'unsafe' : ''].join(' ')}>
                      <th scope="row">
                        {s.name}
                        {picked && <span className="badge ok">Chosen</span>}
                        {!picked && s.id === p.engine_source_id && <span className="badge ok">Engine's pick</span>}
                        {s.available && !s.safe && <span className="badge warn">Unsafe to lend</span>}
                      </th>
                      <td>{s.id === p.old_source_id ? (s.available ? 'ordered' : gone) : s.on_hand === null ? 'supplier' : s.available ? `${s.on_hand} on hand` : 'none to spare'}</td>
                      <td>{s.available ? clock(p.now_min + s.eta_min) : '—'}</td>
                      <td>{s.available ? money(s.cost) : '—'}</td>
                      <td title={s.risk_basis ?? undefined}>
                        {s.available ? pctText(s.risk) : '—'}
                        {s.available && s.risk_basis && s.kind === 'sister_store' && <small>{s.risk_basis}</small>}
                      </td>
                      {(
                        <>
                          <td>
                            {s.outcome ? `${s.outcome.missed_promises === 1 ? '1 promise missed' : `${s.outcome.missed_promises} promises missed`}, ${s.outcome.late_minutes} late min` : '—'}
                            {s.outcome && <small>{s.why_not ?? "The engine's choice."}</small>}
                          </td>
                          <td className={s.outcome && s.outcome.late_margin_min === 0 ? 'tight' : ''}>{s.outcome ? slack(s.outcome.late_margin_min, s.outcome.late_margin_capped) : '—'}</td>
                        </>
                      )}
                      <td>
                        {s.available && p.forced_source !== s.id && (
                          <button type="button" className="link" disabled={busy} onClick={() => onForce(s.id)}>Use this one</button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {p.forced_source && (
            <p className="forced" role="status">
              You chose the source yourself. <button type="button" className="link" disabled={busy} onClick={() => onForce(null)}>Let the engine choose</button>
            </p>
          )}
          <p className="baseline">
            <strong>If nobody re-plans</strong> and the shop waits for {nr.source_name} (arrives {clock(nr.arrives_min)}): {nr.missed_promises === 1 ? '1 promise missed' : `${nr.missed_promises} promises missed`}, {nr.late_minutes} late minutes{nr.bay_blocked_min ? `, bay blocked ${span(nr.bay_blocked_min)}` : ''}.
          </p>
      </details>
    </section>
  )
}
