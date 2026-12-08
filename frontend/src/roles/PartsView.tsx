import { useEffect, useState } from 'react'
import './roles.css'
import type { Day, Precheck, Proposal, SupplierRef } from '../types'
import { answerRequest, checkLate, clock, confirmLate, getDay, getPrecheck, getProposal, noticeDone, noticeUndo, orderPrecheck, receiveDelivery, replanLate, reportShortage, reviewShortage, seen, wayBackText } from '../api'
import { IntakePanel } from '../IntakePanel'
import { OrderPanel } from '../OrderPanel'
import { PrecheckPanel } from '../PrecheckPanel'
import { usePoll } from '../usePoll'
import '../manager.css'
import '../pages.css'
import { Shell, TodoCard } from './Shell'
import { useRoles } from './roleInfo'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')
const STATE = { requested: 'Requested', confirmed: 'Confirmed', received: 'Received' }

/** The parts counter's pages: Parts on order (every ordered part and what its source said) and Parts check (what can be ordered ahead) (spec 116 rules 9 to 11, spec 130 rule 15). */
export function PartsView({ page = 'orders' }: { page?: 'orders' | 'check' }) {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [check, setCheck] = useState<Precheck | null>(seen.precheck)
  const [pending, setPending] = useState<Proposal | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNoticeText] = useState<string | null>(null)
  const [undo, setUndo] = useState<(() => Promise<void>) | null>(null)
  const setNotice = (text: string | null, back?: () => Promise<void>) => {
    setNoticeText(text)
    setUndo(back ? () => back : null)
  }
  const [picked, setPicked] = useState<string[]>([])  // ordered parts ticked as part of one delivery
  const roles = useRoles()

  const load = async () => {
    const [d, c] = await Promise.all([getDay(), getPrecheck()])
    setDay(d); setCheck(c)
    setPending(d.open_proposal_id ? await getProposal(d.open_proposal_id) : null)
  }
  useEffect(() => { load().catch((e) => setError(message(e))) }, [])
  useEffect(() => { setNotice(null); setError(null) }, [page])  // a message belongs to the page it was shown on
  useEffect(() => {
    if (!selectedId) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setSelectedId(null) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedId])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  /** Run one action against the API; true if it went through, false (with the error shown) if not. */
  const run = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    try { await work(); setError(null); return true } catch (e) { setError(message(e)); return false } finally { setBusy(false); void roles.refresh() }
  }

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not load the day. Check the connection and try again. ({error})</p></main>
  if (!day) return <main className="center"><p>Loading the day…</p></main>

  /** News the plan cannot absorb goes to the service manager as a proposal; no plan is shown here (rule 10). */
  const toManager = async (p: Proposal) => { setPending(p); await load(); setNotice(`Sent to the service manager: ${p.part_name} for ${p.ro_id} needs a new plan.`) }
  const answer = (roId: string, partId: string, what: 'confirmed' | 'received', ref: SupplierRef) => run(async () => {
    setDay(await answerRequest(roId, partId, what, ref))
    setNotice(what === 'confirmed' ? `Recorded: the source confirmed the part for ${roId}.` : `Recorded: the part for ${roId} is here.`)
  })
  const late = (roId: string, partId: string, arrives: number, ref: SupplierRef) => run(async () => {
    const verdict = await checkLate(roId, partId, arrives, ref)
    if (verdict.holds) { setDay(await confirmLate(roId, partId, arrives, ref)); setNotice(`New time recorded for ${roId}: ${clock(arrives)}. The plan still holds.`) }
    else await toManager(await replanLate(roId, partId, ref, { arrives_min: arrives }))
  })
  const otherSources = (roId: string, partId: string, cannotSupply: boolean, ref: SupplierRef) => run(async () => { await toManager(await replanLate(roId, partId, ref, { cannot_supply: cannotSupply })) })
  /** A missing part goes to the service manager, from the note box as from the job drawer (spec 141 rule 10). */
  const missing = (roId: string, partId: string) => run(async () => {
    await reportShortage(roId, partId); await load()
    setNotice(`Sent to the service manager: ${day.orders.find((o) => o.id === roId)?.parts.find((p) => p.part_id === partId)?.name ?? partId} for ${roId} is missing.`)
  })
  /** The request with the old source has been cancelled (spec 141 rule 6). */
  const cancelled = (noticeId: number) => run(async () => {
    await noticeDone(noticeId)
    setNotice('Recorded: the old request is cancelled.', async () => {
      await noticeUndo(noticeId)
      setNotice('The cancellation task is open again.')
    })
  })
  /** The replacement for a part a sister store lent has been ordered (spec 151 rule 4). */
  const restocked = (noticeId: number) => run(async () => {
    await noticeDone(noticeId)
    setNotice('Recorded: the replacement is ordered.', async () => {
      await noticeUndo(noticeId)
      setNotice('The replacement task is open again.')
    })
  })
  const review = (roId: string, partId: string, answer: Parameters<typeof reviewShortage>[2], quote?: Parameters<typeof reviewShortage>[3]) => run(async () => {
    const result = await reviewShortage(roId, partId, answer, quote)
    setDay(result.day)
    setNotice(result.ordered ? `Recorded the confirmed vendor order for ${roId}.` : `Sent to the service manager. ${result.reason}`)
  })
  const orderAhead = () => run(async () => { const r = await orderPrecheck(); setDay(r.day); setCheck(r.precheck); setNotice('Parts ordered ahead. The schedule did not change.') })

  const paused = pending ? `${pending.ro_id}’s ${pending.part_name.toLowerCase()} is with the service manager. A new time or another source for a different part can be sent once that is decided.` : null
  const rows = day.orders.filter((o) => o.status !== 'done').flatMap((o) => o.parts.filter((p) => p.request).map((p) => ({ o, p, r: p.request! })))
    .sort((a, b) => Number(!!b.r.chase) - Number(!!a.r.chase) || Number(a.r.state === 'received') - Number(b.r.state === 'received') || a.r.arrives_min - b.r.arrives_min)
  const selected = day.orders.find((o) => o.id === selectedId) ?? null
  const keyOf = (roId: string, partId: string) => `${roId}|${partId}`
  const onTheirWay = rows.filter(({ r }) => r.state !== 'received')
  const delivery = onTheirWay.filter(({ o, p }) => picked.includes(keyOf(o.id, p.part_id)))
  const tick = (key: string) => setPicked((now) => (now.includes(key) ? now.filter((k) => k !== key) : [...now, key]))
  /** A delivery: every ticked part is here, in one step (spec 141 rule 1). */
  const receive = () => run(async () => {
    setDay(await receiveDelivery(delivery.map(({ o, p, r }) => ({ ro_id: o.id, part_id: p.part_id, ref: r }))))
    setNotice(`Recorded: ${delivery.length} ${delivery.length === 1 ? 'part is' : 'parts are'} here.`); setPicked([])
  })
  /** The car is apart when work on it has begun: it is in progress, or it stopped for the part part-way (spec 141 rule 5). */
  const apart = (roId: string, status: string) => status === 'in_progress' || day.segments.some((s) => s.ro_id === roId)

  const todo = roles.now?.todo.parts ?? []
  const TAG = { chase: 'Chase the source', confirm: 'Get it confirmed', order_ahead: 'Order ahead', cancel_order: 'Cancel the old request' } as const
  const panel = (
    <>
      <p className="panel-h"><span>Waiting on you</span><b>{todo.length}</b></p>
      {todo.length === 0 && <p className="panel-empty">Nothing waits on you right now. Every ordered part is confirmed or here.</p>}
      {todo.length > 0 && (
        <ul className="todos">
          {todo.map((i, n) => i.kind === 'order_ahead' ? (
            <TodoCard key="order-ahead" first={n === 0} tag={TAG.order_ahead} tone="ok" title={`${i.count} ${i.count === 1 ? 'part' : 'parts'} for later jobs`} text={i.text}>
              <button type="button" className="primary" disabled={busy} onClick={() => void orderAhead()}>Order {i.count === 1 ? 'it' : `all ${i.count}`} (${Math.round(i.cost ?? 0)})</button>
            </TodoCard>
          ) : i.kind === 'review_shortage' ? (
            <TodoCard key={`review-${i.ro_id}-${i.part_id}`} first={n === 0} tag="Check the local vendor" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
              {i.lead_minutes != null && (
                <form className="supplier-quote" onSubmit={(event) => {
                  event.preventDefault()
                  const quote = new FormData(event.currentTarget)
                  void review(i.ro_id!, i.part_id!, 'confirmed', { cost: Number(quote.get('cost')), lead_minutes: Number(quote.get('lead_minutes')) })
                }}>
                  <label>Quoted price ($)<input name="cost" type="number" min={0} max={100000} step="0.01" defaultValue={i.cost ?? undefined} required disabled={busy} /></label>
                  <label>Delivery in minutes<input name="lead_minutes" type="number" min={0} max={900} defaultValue={i.lead_minutes} required disabled={busy} /></label>
                  <button type="submit" className="primary" disabled={busy}>Confirm quote and order</button>
                </form>
              )}
              <button type="button" className="ghost" disabled={busy} onClick={() => void review(i.ro_id!, i.part_id!, 'cannot_supply')}>Cannot supply</button>
              <button type="button" className="ghost" disabled={busy} onClick={() => void review(i.ro_id!, i.part_id!, 'different_quote')}>Ask the manager</button>
            </TodoCard>
          ) : i.kind === 'cancel_order' ? (
            <TodoCard key={`cancel-${i.notice_id}`} first={n === 0} tag={TAG.cancel_order} tone="warn" title={i.title ?? i.ro_id ?? ''} text={i.text}>
              <button type="button" className="primary" disabled={busy} onClick={() => void cancelled(i.notice_id!)}>Cancelled</button>
            </TodoCard>
          ) : i.kind === 'restock' ? (
            <TodoCard key={`restock-${i.notice_id}`} first={n === 0} tag="Replace the lent part" tone="calm" title={i.title ?? i.ro_id ?? ''} text={i.text}>
              <button type="button" className="primary" disabled={busy} onClick={() => void restocked(i.notice_id!)}>Ordered</button>
            </TodoCard>
          ) : i.kind === 'with_manager' ? (
            <TodoCard key={`handed-${i.ro_id}-${i.part_id}`} first={n === 0} tag="With the service manager" tone="calm" title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
              <button type="button" className="ghost" disabled={busy} onClick={() => void answer(i.ro_id!, i.part_id!, 'received', i.request!)}>It is here after all</button>
              <button type="button" className="link" onClick={() => setSelectedId(i.ro_id)}>More</button>
            </TodoCard>
          ) : (
            <TodoCard key={`${i.kind}-${i.ro_id}-${i.part_id}`} first={n === 0} tag={TAG[i.kind as keyof typeof TAG] ?? 'Ordered part'}
              tone={i.kind === 'chase' ? 'bad' : 'warn'} title={`${i.ro_id} · ${i.part_name}`} text={i.text}>
              {i.chase !== 'not_here' && <button type="button" className="ghost" disabled={busy} onClick={() => void answer(i.ro_id!, i.part_id!, 'confirmed', i.request!)}>They confirmed</button>}
              <button type="button" className="ghost" disabled={busy} onClick={() => void answer(i.ro_id!, i.part_id!, 'received', i.request!)}>It is here</button>
              <button type="button" className="link" onClick={() => setSelectedId(i.ro_id)}>More</button>
            </TodoCard>
          ))}
        </ul>
      )}
      {paused && <p className="panel-note">{paused}</p>}
    </>
  )

  return (
    <Shell role="parts" day={day} now={roles.now} title={page === 'check' ? 'Parts check' : 'Parts on order'} panel={page === 'orders' ? panel : undefined} tracker={page === 'orders'}>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && (
        <p className="notice undo-line" role="status">
          <span>{notice}</span>
          {undo && <button type="button" className="ghost" disabled={busy} onClick={() => void run(undo)}>Undo</button>}
        </p>
      )}

      {page === 'check' && check && (check.flagged.length === 0
        ? <p className="panel-empty">Every open job has its parts on the shelf or on order.</p>
        : <PrecheckPanel check={check} busy={busy} canDecide={false} onOrder={() => void orderAhead()} onDecide={() => undefined} />)}

      {page === 'orders' && <>
      <IntakePanel busy={busy} label="What did the source say? Paste or type the reply." placeholder="For example: north confirmed the tensioner"
        help="Nothing was recorded. Say it another way, or use the buttons on the order."
        yes={{ cannot_supply: 'Yes, send to the service manager', late_part: 'Yes, check the plan', missing_part: 'Yes, send to the service manager' }}
        onAnswer={(ro, part, what, ref) => { setSelectedId(ro); return answer(ro, part, what, ref) }}
        onLate={(ro, part, at, ref) => { if (paused) { setError(paused); return false } return late(ro, part, at, ref) }}
        onCannotSupply={(ro, part, ref) => { if (paused) { setError(paused); return false } return otherSources(ro, part, true, ref) }}
        onMissing={missing} />

      <section className="orders-card" aria-label="Ordered parts">
        <div className="po-bar">
          <h2 className="role-h">Ordered parts</h2>
          {check && check.ordered_today > 0 && <span className="po-spend">{check.ordered_today} ordered today · ${Math.round(check.spent_today)}</span>}
          {delivery.length > 0 && <button type="button" className="primary" disabled={busy} onClick={() => void receive()}>Mark {delivery.length === 1 ? 'it' : `${delivery.length}`} as here</button>}
        </div>
        {rows.length === 0 ? <p className="muted">Nothing is on order yet. Parts ordered ahead or by an approved plan appear here.</p> : (
          <div className="table-scroll">
            <table className="orders-table">
              <thead><tr><th scope="col"><span className="visually-hidden">In this delivery</span></th><th scope="col">Job</th><th scope="col">For</th><th scope="col">Part</th><th scope="col">From</th><th scope="col">Due</th><th scope="col">State</th><th scope="col">Needed by</th><th scope="col">If it falls through</th><th scope="col"><span className="visually-hidden">Open</span></th></tr></thead>
              <tbody>
                {rows.map(({ o, p, r }) => (
                  <tr key={`${o.id}-${p.part_id}`} tabIndex={-1} data-feed-job={o.id} className={[r.chase ? 'chase' : '', selectedId === o.id ? 'picked' : ''].join(' ')}>
                    <td>{r.state !== 'received' && (
                      <input type="checkbox" className="po-pick" aria-label={`${p.name} for ${o.id} is in this delivery`} disabled={busy}
                        checked={picked.includes(keyOf(o.id, p.part_id))} onChange={() => tick(keyOf(o.id, p.part_id))} />
                    )}</td>
                    <th scope="row">{o.id}<small>{o.description}</small></th>
                    <td className="po-for">{o.technician ?? 'Nobody yet'}<small>{o.bay ?? 'no bay'}{apart(o.id, o.status) && <span className="po-apart"> · car is apart</span>}</small></td>
                    <td>{p.name}</td>
                    <td>{r.source_name}</td>
                    <td className="mono">{clock(r.arrives_min)}{r.said?.why === 'new_time' && r.said.arrives_min != null && <small className="chase-text">now {clock(r.said.arrives_min)}</small>}</td>
                    <td>{r.said && r.said.why !== 'no_answer'
                      ? <><span className="badge bad">{r.said.why === 'cannot_supply' ? 'Cannot supply' : 'Late'}</span><small className="chase-text">With the service manager</small></>
                      : <><span className={`badge ${r.state === 'requested' ? 'warn' : 'ok'}`}>{STATE[r.state]}</span>{r.chase && <small className="chase-text">{r.chase === 'no_answer' ? 'No answer yet' : 'Should be here'}</small>}</>}</td>
                    <td className="mono">{clock(r.needed_by_min)}</td>
                    <td><small>{r.state === 'received' ? 'It is here.' : o.start_min !== null && day.now_min >= o.start_min ? 'The job was due to start and the part is not here.' : wayBackText(r, r.source_name, day.now_min)}</small></td>
                    <td><button type="button" className="link" onClick={() => setSelectedId(o.id)}>Open</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      </>}

      {page === 'orders' && selected && (
        <div className="drawer" role="dialog" aria-label={`Repair order ${selected.id}`}>
          <div className="drawer-head">
            <span className="muted small">Job details</span>
            <button type="button" className="ghost" onClick={() => setSelectedId(null)}>Close</button>
          </div>
          <OrderPanel order={selected} busy={busy} canReport now={day.now_min} forParts
            deciding={pending ? { ro_id: pending.ro_id, part_id: pending.part_id } : null}
            onReport={(ro, part) => void run(async () => { await reportShortage(ro, part); await load(); setNotice(`Sent to the service manager: ${part} for ${ro} is missing.`) })}
            onAnswer={(ro, part, what, ref) => void answer(ro, part, what, ref)}
            onOtherSources={(ro, part, cannot, ref) => void otherSources(ro, part, cannot, ref)}
            onLateConfirm={(ro, part, t, ref) => void run(async () => { setDay(await confirmLate(ro, part, t, ref)); setNotice(`New time recorded for ${ro}. The plan did not change.`) })}
            onLateReplan={(p) => void toManager(p)} />
        </div>
      )}
    </Shell>
  )
}
