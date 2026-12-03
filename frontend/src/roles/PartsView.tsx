import { useEffect, useState } from 'react'
import './roles.css'
import type { Day, Precheck, Proposal, SupplierRef } from '../types'
import { answerRequest, checkLate, clock, confirmLate, getDay, getPrecheck, getProposal, orderPrecheck, replanLate, reportShortage, wayBackText } from '../api'
import { IntakePanel } from '../IntakePanel'
import { OrderPanel } from '../OrderPanel'
import { PrecheckPanel } from '../PrecheckPanel'
import { usePoll } from '../usePoll'
import '../manager.css'
import { Shell, TodoCard } from './Shell'
import { useRoles } from './roleInfo'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')
const STATE = { requested: 'Requested', confirmed: 'Confirmed', received: 'Received' }

/** The parts counter's day: every ordered part, what its source said, and what can be ordered ahead (spec 116 rules 9 to 11). */
export function PartsView() {
  const [day, setDay] = useState<Day | null>(null)
  const [check, setCheck] = useState<Precheck | null>(null)
  const [pending, setPending] = useState<Proposal | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const roles = useRoles()

  const load = async () => {
    const [d, c] = await Promise.all([getDay(), getPrecheck()])
    setDay(d); setCheck(c)
    setPending(d.open_proposal_id ? await getProposal(d.open_proposal_id) : null)
  }
  useEffect(() => { load().catch((e) => setError(message(e))) }, [])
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

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not reach the StallBreaker API. ({error})</p></main>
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
  const orderAhead = () => run(async () => { const r = await orderPrecheck(); setDay(r.day); setCheck(r.precheck); setNotice('Parts ordered ahead. The schedule did not change.') })

  const paused = pending ? `${pending.ro_id}’s ${pending.part_name.toLowerCase()} is with the service manager. A new time or another source for a different part can be sent once that is decided.` : null
  const rows = day.orders.filter((o) => o.status !== 'done').flatMap((o) => o.parts.filter((p) => p.request).map((p) => ({ o, p, r: p.request! })))
    .sort((a, b) => Number(!!b.r.chase) - Number(!!a.r.chase) || Number(a.r.state === 'received') - Number(b.r.state === 'received') || a.r.arrives_min - b.r.arrives_min)
  const selected = day.orders.find((o) => o.id === selectedId) ?? null

  const todo = roles.now?.todo.parts ?? []
  const TAG = { chase: 'Chase the source', confirm: 'Get it confirmed', order_ahead: 'Order ahead' } as const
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
    <Shell role="parts" store={day.store.name} now={roles.now} panel={panel}
      actions={<span className="role-clock">{clock(day.now_min)}</span>}>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <IntakePanel busy={busy} label="What did the source say? Paste or type the reply." placeholder="For example: north confirmed the tensioner"
        accept={['confirmed', 'received', 'late_part', 'cannot_supply']} notYours="That is a technician’s report. It goes to the service manager from the technician’s screen."
        yes={{ cannot_supply: 'Yes, send to the service manager', late_part: 'Yes, check the plan' }}
        onAnswer={(ro, part, what, ref) => { setSelectedId(ro); return answer(ro, part, what, ref) }} onLate={late}
        onCannotSupply={(ro, part, ref) => otherSources(ro, part, true, ref)} onMissing={() => false} />

      <section className="orders-card" aria-label="Ordered parts">
        <h2 className="role-h">Ordered parts</h2>
        {rows.length === 0 ? <p className="muted">Nothing is on order yet. Parts ordered ahead or by an approved plan appear here.</p> : (
          <div className="table-scroll">
            <table className="orders-table">
              <thead><tr><th scope="col">Job</th><th scope="col">Part</th><th scope="col">From</th><th scope="col">Due</th><th scope="col">State</th><th scope="col">Needed by</th><th scope="col">If it falls through</th><th scope="col"><span className="visually-hidden">Open</span></th></tr></thead>
              <tbody>
                {rows.map(({ o, p, r }) => (
                  <tr key={`${o.id}-${p.part_id}`} className={[r.chase ? 'chase' : '', selectedId === o.id ? 'picked' : ''].join(' ')}>
                    <th scope="row">{o.id}<small>{o.description}</small></th>
                    <td>{p.name}</td>
                    <td>{r.source_name}</td>
                    <td className="mono">{clock(r.arrives_min)}</td>
                    <td><span className={`badge ${r.state === 'requested' ? 'warn' : 'ok'}`}>{STATE[r.state]}</span>{r.chase && <small className="chase-text">{r.chase === 'no_answer' ? 'No answer yet' : 'Should be here'}</small>}</td>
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

      {check && <PrecheckPanel check={check} busy={busy} canDecide={false} onOrder={() => void orderAhead()} onDecide={() => undefined} />}

      {selected && (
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
