import { useEffect, useState } from 'react'
import type { Day, LogEntry, Order, PlanOption, Proposal, Segment, SupplierRef, TodoItem } from './types'
import { addOrder, answerRequest, approveProposal, checkLate, clock, confirmLate, dismissProposal, getDay, getLog, getProposal, moveUp, noticeDone, noticeUndo, orderPrecheck, replanLate, reportStall, resetDay, seen, setClock } from './api'
import type { SourceNews } from './api'
import { Inbox } from './Inbox'
import { Board } from './Board'
import { OrderPanel } from './OrderPanel'
import { StallCard } from './StallCard'
import { OrdersTable } from './OrdersTable'
import { NewOrder } from './NewOrder'
import { DemoClock } from './DemoClock'
import { go } from './router'
import { IntakePanel } from './IntakePanel'
import './roles/roles.css'
import './manager.css'
import { Shell } from './roles/Shell'
import { useRoles } from './roles/roleInfo'
import { usePoll } from './usePoll'

const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong')

/** While a stall is open, the board shows the plan being previewed instead of the live one. */
function buildView(day: Day | null, proposal: Proposal | null, option: PlanOption | null): { orders: Order[]; segments: Segment[]; moved?: Set<string> } {
  if (!day) return { orders: [], segments: [] }
  if (!proposal || !option) return { orders: day.orders, segments: day.segments }
  const orders = day.orders.map((o): Order => {
    const a = option.assignments[o.id]
    if (!a) return o
    const waiting = o.id === proposal.ro_id && proposal.in_progress
    return { ...o, start_min: a.start_min, end_min: a.end_min, technician: a.technician, bay: a.bay, late: a.end_min > o.promise_min,
      status: waiting ? 'waiting_for_part' : o.status, short_of_parts: option.unresolved_parts?.some((part) => part.ro_id === o.id) ?? o.short_of_parts }
  })
  const moved = new Set(option.changes.map((c) => c.ro_id))
  if (proposal.kind === 'late_part' || proposal.retiming_hold) {
    // The car is already waiting: its blocked bay just lasts until the new restart time.
    const segments = day.segments.map((s) => (s.ro_id === proposal.ro_id && s.kind === 'hold' ? { ...s, end_min: option.stalled_job.start_min } : s))
    return { orders, segments, moved }
  }
  const stalled = proposal.current
  // A car that is rolled out keeps its bay and technician only until it is out; nothing is held after that.
  const rolledOut = option.bay_decision === 'roll_out' && option.rolled_out_until !== null
  const extra: Segment[] = !proposal.in_progress ? [] : rolledOut ? [
    { ro_id: proposal.ro_id, kind: 'done', start_min: stalled.start_min, end_min: option.rolled_out_until!, technician: stalled.technician, bay: stalled.bay },
  ] : [
    { ro_id: proposal.ro_id, kind: 'done', start_min: stalled.start_min, end_min: proposal.now_min, technician: stalled.technician, bay: stalled.bay },
    { ro_id: proposal.ro_id, kind: 'hold', start_min: proposal.now_min, end_min: option.stalled_job.start_min, technician: null, bay: stalled.bay },
  ]
  return { orders, segments: [...day.segments, ...extra.filter((s) => s.end_min > s.start_min)], moved }
}

/** The service manager's pages that act on the day: Schedule (what waits, the decision, the board) and Repair orders (spec 130 rules 12, 13). */
export default function App({ page = 'schedule' }: { page?: 'schedule' | 'orders' }) {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [log, setLog] = useState<LogEntry[]>(seen.log ?? [])
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [previewKey, setPreviewKey] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [panelOpen, setPanelOpen] = useState(false)  // the job details at the side (spec 119 rule 10)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  /** The notice last marked, which can be opened again for a few minutes (spec 145 rule 4). */
  const [undoId, setUndoId] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const roles = useRoles()

  /** Run one action against the API, showing its error if it fails. What waits on each role is read again after it. */
  const run = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    try { await work(); setError(null); return true }
    catch (e) { setError(message(e)); return false }
    finally { setBusy(false); void roles.refresh() }
  }

  // A message belongs to the page it was shown on.
  const [adding, setAdding] = useState(false)
  useEffect(() => { setNotice(null); setPanelOpen(false); setAdding(false) }, [page])

  // Escape closes the job details.
  useEffect(() => {
    if (!panelOpen) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setPanelOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [panelOpen])

  // First load: the day, the log, and any stall still waiting for a decision (so a refresh loses nothing).
  useEffect(() => {
    let alive = true
    ;(async () => {
      try {
        const [d, l] = await Promise.all([getDay(), getLog()])
        const p = d.open_proposal_id ? await getProposal(d.open_proposal_id) : null
        if (!alive) return
        setDay(d); setLog(l); setProposal(p); setPreviewKey(p?.options[0]?.key ?? '')
        if (p) setSelectedId(p.ro_id)
      } catch (e) { if (alive) setError(message(e)) }
    })()
    return () => { alive = false }
  }, [])

  // Another role may have reported a stall, recorded an answer or ordered parts: pick that up (spec 116 rule 3).
  usePoll(async () => {
    if (busy || !day) return
    try {
      const d = await getDay()
      const openId = d.open_proposal_id
      if (openId !== (proposal?.id ?? null)) {
        const p = openId ? await getProposal(openId) : null
        setProposal(p); setPreviewKey(p?.options[0]?.key ?? '')
        if (p) setSelectedId(p.ro_id)
      }
      if (d.plan_version !== day.plan_version || openId !== day.open_proposal_id || d.now_min !== day.now_min || JSON.stringify(d.orders) !== JSON.stringify(day.orders)) {
        setDay(d)
        setLog(await getLog())
      }
    } catch { /* the next round will try again */ }
  })

  const option = proposal ? proposal.options.find((o) => o.key === previewKey) ?? proposal.options[0] : null

  const view = buildView(day, proposal, option)

  if (error && !day) return <main className="center"><p className="error" role="alert">Could not load the day. Check the connection and try again. ({error})</p></main>
  if (!day) return <main className="center"><p>Loading the day…</p></main>

  // The board shows the plan being previewed; the table shows the day as it stands.
  const selected = (page === 'orders' ? day.orders : view.orders).find((o) => o.id === selectedId) ?? null
  const s = day.summary
  // On time in the plan, but short of a part or waiting on a source: the same count Today calls "At risk" (spec 147 rule 5).
  const atRisk = day.orders.filter((o) => o.status !== 'done' && !o.late && (o.short_of_parts || o.over_min > 0 || o.parts.some((p) => p.request?.chase))).length
  const decided = log.filter((e) => ['stall_resolved', 'part_late_replanned', 'source_switched'].includes(e.kind)).length
  /** Bring the decision into view after the manager asked for it. */
  const toDecision = () => {
    if (page !== 'schedule') go('/app/schedule')
    window.setTimeout(() => document.getElementById('decision')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
  }
  const openJob = (roId: string) => { setSelectedId(roId); setPanelOpen(true) }

  const openStall = (roId: string, partId: string, force: string | null = null, bay: 'hold' | 'roll_out' | null = null) => run(async () => {
    const p = await reportStall(roId, partId, force, bay)
    setProposal(p); setPreviewKey(p.options[0].key); setSelectedId(p.ro_id); setNotice(null); setPanelOpen(false); toDecision()
  })
  /** The log changes whenever the plan or the stock does. */
  const refreshSide = async () => { setLog(await getLog()) }
  const approve = (key: string) => run(async () => {
    if (!proposal) return
    const chosen = proposal.options.find((o) => o.key === key)
    setDay(await approveProposal(proposal, key))
    await refreshSide()
    setNotice(proposal.kind !== 'late_part'
      ? `Plan approved for ${proposal.ro_id}: ${proposal.part_name} from ${chosen?.source_name}. The decision is in Activity.`
      : chosen?.source_id === proposal.old_source_id
        ? `New plan approved for ${proposal.ro_id}: staying with ${chosen?.source_name}. The decision is in Activity.`
        : `Source changed for ${proposal.ro_id}: ${proposal.part_name} now from ${chosen?.source_name}. What to do by hand is in Activity.`)
    setProposal(null)
  })
  const dismiss = () => run(async () => {
    if (!proposal) return
    setDay(await dismissProposal(proposal.id)); setProposal(null)
  })
  const lateConfirm = (roId: string, partId: string, arrives: number, ref: SupplierRef) => run(async () => {
    setDay(await confirmLate(roId, partId, arrives, ref)); await refreshSide()
    setNotice(`New arrival time recorded for ${roId}. The plan did not change.`)
  })
  /** A note said a part on its way will be late: record the time if the plan holds, otherwise open the new plans. */
  const lateFromNote = (roId: string, partId: string, arrives: number, ref: SupplierRef) => run(async () => {
    const verdict = await checkLate(roId, partId, arrives, ref)
    if (verdict.holds) {
      setDay(await confirmLate(roId, partId, arrives, ref)); await refreshSide(); setSelectedId(roId)
      setNotice(`New arrival time recorded for ${roId}. The plan still holds.`)
    } else {
      lateReplan(await replanLate(roId, partId, ref, { arrives_min: arrives }))
    }
  })
  /** Plan the source of a part on its way again: it slipped, cannot supply, or has not answered. */
  const otherSources = (roId: string, partId: string, ref: SupplierRef, news: SourceNews) => run(async () => { lateReplan(await replanLate(roId, partId, ref, news)) })
  const answer = (roId: string, partId: string, what: 'confirmed' | 'received', ref: SupplierRef) => run(async () => {
    setDay(await answerRequest(roId, partId, what, ref)); await refreshSide()
    setNotice(what === 'confirmed' ? `Recorded: the source confirmed the part for ${roId}.` : `Recorded: the part for ${roId} is here.`)
  })
  /** What a source said is still waiting for a plan: record the time if the plan now holds, otherwise draw up the plans (spec 147 rule 1). */
  const lateFromList = (i: TodoItem) => {
    if (!i.ro_id || !i.part_id || !i.request) return
    if (i.why === 'new_time' && i.arrives_min != null) return void lateFromNote(i.ro_id, i.part_id, i.arrives_min, i.request)
    void otherSources(i.ro_id, i.part_id, i.request, i.why === 'cannot_supply' ? { cannot_supply: true } : {})
  }
  const lateReplan = (p: Proposal) => { setProposal(p); setPreviewKey(p.options[0].key); setSelectedId(p.ro_id); setNotice(null); setPanelOpen(false); toDecision() }

  const clockControls = (
    <DemoClock day={day} busy={busy} locked={!!proposal}
      onClock={(min) => void run(async () => { setDay(await setClock(min)); await refreshSide() })}
      onReset={() => void run(async () => {
        setDay(await resetDay()); await refreshSide(); setProposal(null); setSelectedId(null); setNotice(null); setPanelOpen(false)
      })} />
  )

  return (
    <Shell role="manager" day={day} now={roles.now} title={page === 'orders' ? 'Repair orders' : 'Schedule'} demo={clockControls} tracker={page === 'schedule'}
      panel={page !== 'schedule' ? undefined : (
        <Inbox now={roles.now} proposal={proposal} busy={busy} decided={decided} onDecision={toDecision} onPlan={(ro, part) => void openStall(ro, part)} onLate={lateFromList}
          onTold={(id) => void run(async () => { await noticeDone(id); await refreshSide(); setNotice('Marked.'); setUndoId(id) })}
          onOrderAbove={() => void run(async () => { setDay((await orderPrecheck(true)).day); await refreshSide(); setNotice('Ordered. The schedule did not change.') })}
          onMoveUp={(ro) => void run(async () => {
            const r = await moveUp(ro); setDay(r.day); setSelectedId(ro); await refreshSide()
            setNotice(r.moved.length > 1 ? `${ro} moved up. ${r.moved.slice(1).join(', ')} moved with it. Their technicians have been told.` : `${ro} moved up. Its technician has been told.`)
          })}>
          <IntakePanel busy={busy} label="What were you told?" onMissing={(ro, part) => openStall(ro, part)} onLate={lateFromNote}
            onAnswer={(ro, part, what, ref) => { setSelectedId(ro); return answer(ro, part, what, ref) }}
            onCannotSupply={(ro, part, ref) => otherSources(ro, part, ref, { cannot_supply: true })} />
        </Inbox>
      )}>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && (
        <p className="notice undo-line" role="status">
          <span>{notice}</span>
          {undoId !== null && notice === 'Marked.' && (
            <button type="button" className="ghost" disabled={busy} onClick={() => void run(async () => { await noticeUndo(undoId); setUndoId(null); setNotice(null); await refreshSide() })}>Undo</button>
          )}
        </p>
      )}
      {page === 'orders' && (
        <>
          {proposal && <p className="notice" role="status">{proposal.ro_id} is waiting for your decision. <button type="button" className="link" onClick={toDecision}>Go to the decision</button></p>}
          {adding && <NewOrder now={day.now_min} busy={busy} onClose={() => setAdding(false)}
            onAdd={(order) => run(async () => {
              const { order: placed, day: next } = await addOrder(order)
              setDay(next); await refreshSide()
              setNotice(`${placed.ro_id} added: ${placed.technician_name}, ${placed.bay}, ${clock(placed.start_min!)} to ${clock(placed.ready_min!)}.`)
            })} />}
          <OrdersTable orders={day.orders} selectedId={panelOpen ? selectedId : null} onOpen={openJob}
            action={!adding && <button type="button" className="primary" onClick={() => { setAdding(true); setNotice(null) }}>New repair order</button>} />
        </>
      )}
      {page === 'schedule' && <p className="day-line" aria-label="Today at a glance">
        <strong className={s.promises_at_risk ? 'bad' : 'good'}>{s.promises_at_risk} {s.promises_at_risk === 1 ? 'promise' : 'promises'} missed</strong>
        {atRisk > 0 && <strong className="warn">{atRisk} at risk</strong>}
        <span>{s.orders} repair orders</span><span>{s.done} done</span><span>{s.in_progress} in progress</span>
        {s.waiting_for_part > 0 && <span>{s.waiting_for_part} waiting for a part</span>}<span>{s.scheduled} still to start</span>
      </p>}
      {page === 'schedule' && <div className="mgr-main">
        {proposal && (
          <StallCard
            key={proposal.id} proposal={proposal} previewKey={option!.key} busy={busy} photos={day.orders.find((o) => o.id === proposal.ro_id)?.photos}
            onPreview={setPreviewKey}
            onForce={(src) => {
              if (proposal.kind === 'missing_part') void openStall(proposal.ro_id, proposal.part_id, src, proposal.forced_bay)
              else if (proposal.request) void otherSources(proposal.ro_id, proposal.part_id, proposal.request, { arrives_min: proposal.new_arrives_min ?? undefined, cannot_supply: proposal.why === 'cannot_supply', force_source: src })
            }}
            onBay={(bay) => { if (proposal.kind === 'missing_part') void openStall(proposal.ro_id, proposal.part_id, proposal.forced_source, bay) }}
            onApprove={(key) => void approve(key)}
            onDismiss={() => void dismiss()}
          />
        )}
        <Board day={day} orders={view.orders} segments={view.segments} selectedId={selectedId} onSelect={openJob}
          moved={view.moved} preview={proposal && option ? option.title : null}
          plans={proposal && option ? proposal.options.map((o) => ({ key: o.key, title: o.title, shown: o.key === option.key })) : []} onPlan={setPreviewKey} />
      </div>}
      {panelOpen && selected && (
        <div className="drawer" role="dialog" aria-label={`Repair order ${selected.id}`}>
          <div className="drawer-head">
            <span className="muted small">Job details</span>
            <button type="button" className="ghost" onClick={() => setPanelOpen(false)}>Close</button>
          </div>
          <OrderPanel order={selected} busy={busy} canReport={!proposal} now={day.now_min}
            deciding={proposal ? { ro_id: proposal.ro_id, part_id: proposal.part_id } : null} onReport={(ro, part) => void openStall(ro, part)}
            onAnswer={(ro, part, what, ref) => void answer(ro, part, what, ref)}
            onOtherSources={(ro, part, cannotSupply, ref) => void otherSources(ro, part, ref, { cannot_supply: cannotSupply })}
            onLateConfirm={(ro, part, t, ref) => void lateConfirm(ro, part, t, ref)} onLateReplan={lateReplan} />
        </div>
      )}
    </Shell>
  )
}
