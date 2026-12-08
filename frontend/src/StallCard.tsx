import { useEffect, useState } from 'react'
import type { Photo, PlanOption, PlanWords, Proposal } from './types'
import { Photos } from './Photos'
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
  /** What the technician photographed on this job (spec 140 rule 7). */
  photos?: Photo[]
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
        <p className="margin-note"><strong>Times not firm yet:</strong> {list(waitingOnParts)} {waitingOnParts.length === 1 ? 'is' : 'are'} still short of {waitingOnParts.length === 1 ? 'a part of its own' : 'parts of their own'}, so {waitingOnParts.length === 1 ? 'its time holds' : 'their times hold'} only once those are confirmed.</p>
      )}
      <p className={`margin-note ${o.late_margin_min === 0 ? 'tight' : ''}`}><strong>If the part is late:</strong> {marginText(o, p.ro_id)}</p>
      <p className="margin-note"><strong>If the source falls through:</strong> {wayBackText(o, o.source_name, p.now_min)}</p>
    </div>
  )
}

/** True for a customer message a model drafted: it is marked so the person sending it reads it first (spec 131 rule 4). */
const aiDraft = (m: PlanWords['messages'][number]) => m.written_by.startsWith('model: ')

function Plan({ o, proposal: p, title, hero, chosen, busy, words, writing, alreadyOrdered, bayChoice, onPreview, onApprove }: PlanProps) {
  const price = alreadyOrdered ? 'already ordered' : money(o.cost)
  // Every plan the solver finished is the best for its own goal, so saying so on each card says nothing (spec 147 rule 4).
  // Only a plan the solver ran out of time on is marked.
  const proven = o.proven_best ? null : <span className="badge warn" title="The solver ran out of time before it could rule out a better plan.">Best found in time</span>
  // A source that would do better for the customer but was passed over as risky is said on the card, not left in a folded table (spec 147 rule 4).
  const quicker = !hero || p.forced_source ? undefined : p.sources.find((s) => s.available && !s.safe && s.id !== o.source_id && !!s.outcome
    && (s.outcome.missed_promises < o.missed_promises || (s.outcome.missed_promises === o.missed_promises && s.outcome.late_minutes < o.late_minutes)))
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
  // What moves, what happens if the part is late, and the customer's draft: read when wanted, not before the button (spec 148 rule 2).
  const more = (
    <details className="plan-more">
      <summary>{words && words.messages.length > 0 ? 'What moves, what if it is late, what the customer is told' : 'What moves, and what if it is late'}</summary>
      <Facts o={o} proposal={p} busy={busy} bayChoice={bayChoice} />
      {words && words.messages.length > 0 && (
        <div className="plan-told">
          <p className="plan-why-h">What the customer is told <span>a draft: nothing is sent</span></p>
          {words.messages.map((m) => (
            <blockquote key={m.ro_id}><span className="msg-label">{m.ro_id} · {m.vehicle}{aiDraft(m) && ' · AI draft'}</span>{m.text}</blockquote>
          ))}
        </div>
      )}
    </details>
  )
  if (!hero) {
    // The same source as the recommended plan: say only what differs, so the two cards do not read as one plan twice (spec 151 rule 8).
    const top = p.options[0]
    const same = top.source_id === o.source_id && top.arrives_min === o.arrives_min
    const versus = (mine: number, theirs: number, one: string, many: string) => mine === theirs ? null : `${mine} ${mine === 1 ? one : many}, not ${theirs}`
    const differs = [versus(o.missed_promises, top.missed_promises, 'promise missed', 'promises missed'), versus(o.late_minutes, top.late_minutes, 'late minute', 'late minutes'),
      versus(o.jobs_moved, top.jobs_moved, 'job moved', 'jobs moved'), o.bay_blocked_min === top.bay_blocked_min ? null : `bay blocked ${span(o.bay_blocked_min)}, not ${span(top.bay_blocked_min)}`]
      .filter((d): d is string => d !== null)
    return (
      <article className={`plan alt ${chosen ? 'chosen' : ''}`}>
        <header><p className="plan-kicker">Another plan · {title}</p>{proven}</header>
        {same ? <p className="plan-source">Same part, same source <span>· only the schedule differs</span></p>
          : <p className="plan-source">{o.source_name} <span>· arrives {clock(o.arrives_min)} · {price}</span></p>}
        <p className="plan-inline">
          {same ? (differs.length ? differs.map((d, i) => <span key={d}>{i > 0 && ' · '}{d}</span>) : 'The same day as the recommended plan.') : (
            <><span className={o.missed_promises ? 'bad' : 'good'}>{o.missed_promises} {promises(o.missed_promises)}</span> · {o.late_minutes} late min · {o.jobs_moved} {o.jobs_moved === 1 ? 'job' : 'jobs'} moved · bay blocked {span(o.bay_blocked_min)}</>
          )}
        </p>
        {needs}
        {buttons}
        {more}
      </article>
    )
  }
  return (
    <article className={`plan hero ${chosen ? 'chosen' : ''}`}>
      <header><p className="plan-kicker">{title}</p>{proven}</header>
      <p className="plan-source">{o.source_name} <span>· arrives {clock(o.arrives_min)} · {price}</span></p>
      <div className="plan-why" aria-live="polite">
        <p className="plan-why-text">{words ? words.reason : writing ? 'Writing the reason…' : 'The reason could not be loaded. The numbers below are the plan.'}</p>
      </div>
      <ul className="plan-numbers">
        <li className={o.missed_promises ? 'bad' : 'good'}><strong>{o.missed_promises}</strong><span>{promises(o.missed_promises)}</span></li>
        <li><strong>{o.late_minutes}</strong><span>late minutes</span></li>
        <li><strong>{o.jobs_moved}</strong><span>{o.jobs_moved === 1 ? 'job moved' : 'jobs moved'}</span></li>
        <li><strong>{span(o.bay_blocked_min)}</strong><span>bay blocked</span></li>
      </ul>
      {needs}
      {quicker && (
        <p className="plan-quicker" role="note">
          {quicker.name} could have it by {clock(p.now_min + quicker.eta_min)} with {quicker.outcome!.missed_promises === 0 ? 'no promise missed' : `${quicker.outcome!.missed_promises} ${promises(quicker.outcome!.missed_promises)}`}, but lending it would leave that store at risk of running short. It is under the sources below.
        </p>
      )}
      {buttons}
      {more}
    </article>
  )
}

/** One stall: where the part could come from, and the plans the engine offers. */
export function StallCard({ proposal: p, previewKey, busy: working, onPreview, onForce, onBay, onApprove, onDismiss, photos = [] }: Props) {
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
  // A column that reads the same in every row tells the service manager nothing (spec 147 rule 4).
  const showSlack = new Set(p.sources.filter((x) => x.outcome).map((x) => slack(x.outcome!.late_margin_min, x.outcome!.late_margin_capped))).size > 1
  const gone = p.why === 'cannot_supply' ? 'cannot supply' : 'past its time'
  const headline = !late ? (p.reported_min == null ? `Short of a part · planned ahead ${clock(p.now_min)}` : `Part missing · reported ${clock(p.reported_min)}`)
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
      {photos.length > 0 && (
        <div className="stall-photos">
          <p className="muted small">From the technician</p>
          <Photos photos={photos} roId={p.ro_id} />
        </div>
      )}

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
        <summary>{late ? 'Stay with this source, or change it' : `Compare the ${p.sources.filter((s) => s.available).length} sources`} <span>the best day with each one, and why it was not picked</span></summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th scope="col">Source</th><th scope="col">Stock</th><th scope="col">Arrives</th><th scope="col">Cost</th><th scope="col" title="The chance the lending store runs short itself before its replacement arrives.">Risk to the lender</th><th scope="col">Best day with this source</th>{showSlack && <th scope="col">Part can be late by</th>}<th scope="col"><span className="visually-hidden">Choose</span></th></tr>
              </thead>
              <tbody>
                {p.sources.map((s) => {
                  const picked = shown.source_id === s.id
                  return (
                    <tr key={s.id} className={[picked ? 'picked' : '', !s.available ? 'off' : '', s.available && !s.safe ? 'unsafe' : ''].join(' ')}>
                      <th scope="row">
                        {s.name}
                        {picked && <span className="badge ok">Chosen</span>}
                        {!picked && s.id === p.engine_source_id && <span className="badge ok">Recommended</span>}
                        {s.available && !s.safe && <span className="badge warn">Risky to lend</span>}
                      </th>
                      <td>{s.id === p.old_source_id ? (s.available ? 'ordered' : gone) : s.on_hand === null ? 'orders it in' : s.available ? `${s.on_hand} on hand` : 'none to spare'}</td>
                      <td>{s.available ? clock(p.now_min + s.eta_min) : '—'}</td>
                      <td>{s.available ? money(s.cost) : '—'}</td>
                      <td title={s.risk_basis ?? undefined}>
                        {!s.available ? '—' : s.kind === 'sister_store' ? <span className="risk-num" tabIndex={0}>{pctText(s.risk)}</span> : 'none'}
                      </td>
                      {(
                        <>
                          <td>
                            {s.outcome ? `${s.outcome.missed_promises === 1 ? '1 promise missed' : `${s.outcome.missed_promises} promises missed`}, ${s.outcome.late_minutes} late min` : '—'}
                            {s.outcome && <small>{s.why_not ?? 'The recommended source.'}</small>}
                          </td>
                          {showSlack && <td className={s.outcome && s.outcome.late_margin_min === 0 ? 'tight' : ''}>{s.outcome ? slack(s.outcome.late_margin_min, s.outcome.late_margin_capped) : '\u2014'}</td>}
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
              You chose the source yourself. <button type="button" className="link" disabled={busy} onClick={() => onForce(null)}>Go back to the recommended source</button>
            </p>
          )}
          <p className="baseline">
            <strong>If nobody re-plans</strong> and the shop waits for {nr.source_name} (arrives {clock(nr.arrives_min)}): {nr.missed_promises === 1 ? '1 promise missed' : `${nr.missed_promises} promises missed`}, {nr.late_minutes} late minutes{nr.bay_blocked_min ? `, bay blocked ${span(nr.bay_blocked_min)}` : ''}.
          </p>
      </details>
    </section>
  )
}
