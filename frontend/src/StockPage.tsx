import { Fragment, useEffect, useState } from 'react'
import './roles/roles.css'
import './manager.css'
import './pages.css'
import type { Day, Stock, StockPart } from './types'
import { clock, countStock, getDay, getStock, seen } from './api'
import { Icon } from './roles/Icon'
import { Shell } from './roles/Shell'
import { useRoles } from './roles/roleInfo'
import { usePoll } from './usePoll'

type Tab = 'all' | 'short' | 'on_order'
const STATUS: Record<StockPart['status'], { label: string; tone: string }> = {
  short: { label: 'Short', tone: 'bad' }, on_order: { label: 'On order', tone: 'warn' }, enough: { label: 'Enough', tone: 'ok' },
}
const JOB: Record<StockPart['jobs'][number]['state'], { label: string; tone: string }> = {
  on_shelf: { label: 'On the shelf', tone: 'ok' }, short: { label: 'Short', tone: 'bad' }, reported: { label: 'Reported missing', tone: 'bad' },
  on_order: { label: 'On order', tone: 'warn' }, received: { label: 'Received', tone: 'ok' },
}
const percent = (risk: number | null) => (risk === null ? '' : ` (${Math.round(risk * 100)}%)`)

/** Whether a sister store can spare one, by the rule plans use (spec 133 rule 5). */
function lending(s: StockPart['stores'][number]): string {
  if (!s.can_lend) return 'None to lend.'
  if (s.basis === null) return s.safe ? 'Lending one is safe.' : 'Lending one is a risk.'
  return `Lending one is ${s.safe ? 'safe' : 'a risk'}: ${s.basis}${percent(s.risk)}.`
}

/** The parts shelf: what is here, what today's jobs need, what is short and what the sister stores hold (spec 133). */
export function StockPage() {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [stock, setStock] = useState<Stock | null>(seen.stock)
  const [tab, setTab] = useState<Tab>('all')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [counting, setCounting] = useState<{ part: string; value: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const roles = useRoles()

  /** A count that is wrong is put right; shortages follow from it at once (spec 141 rules 2, 3). */
  const saveCount = async () => {
    if (!counting) return
    setSaving(true)
    try { setStock(await countStock(counting.part, Number(counting.value))); setCounting(null); setError(null); void roles.refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not save the count') }
    finally { setSaving(false) }
  }

  const load = async () => { const [d, s] = await Promise.all([getDay(), getStock()]); setDay(d); setStock(s) }
  useEffect(() => { load().catch(() => setError('Could not load the day. Check the connection and try again.')) }, [])
  usePoll(() => { if (!saving) return load().catch(() => { /* the next round will try again */ }) })

  if (!day || !stock) return <main className="center">{error ? <p className="error" role="alert">{error}</p> : <p>Loading the day…</p>}</main>

  const q = query.trim().toLowerCase()
  const count = (s: StockPart['status']) => stock.parts.filter((p) => p.status === s).length
  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: 'all', label: 'All', n: stock.parts.length }, { key: 'short', label: 'Short', n: count('short') }, { key: 'on_order', label: 'On order', n: count('on_order') },
  ]
  const rows = stock.parts.filter((p) => tab === 'all' || p.status === tab).filter((p) => !q || `${p.name} ${p.part_id}`.toLowerCase().includes(q))
  const stores = stock.parts[0]?.stores ?? []

  return (
    <Shell role="parts" day={day} now={roles.now} title="Stock">
      {error && <p className="error" role="alert">{error}</p>}
      <section className="orders-card" aria-label="Parts stock">
        <div className="table-tools">
          <div className="tabs" role="tablist" aria-label="Status">
            {tabs.map((t) => (
              <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
                {t.label}<span className="mono">{t.n}</span>
              </button>
            ))}
          </div>
          <label className="search">
            <Icon name="search" size={16} /><span className="visually-hidden">Search parts</span>
            <input type="search" value={query} placeholder="Search part name or number" onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
        {rows.length === 0 ? <p className="muted table-empty">No parts match.</p> : (
          <div className="table-scroll">
            <table className="orders-table stk-table">
              <thead>
                <tr>
                  <th scope="col">Part</th><th scope="col">Status</th><th scope="col" className="stk-n">On the shelf</th><th scope="col" className="stk-n">Needed today</th>
                  <th scope="col" className="stk-n">Left over</th><th scope="col" className="stk-n">Short</th><th scope="col">On order</th>
                  {stores.map((s) => <th scope="col" key={s.id}>{s.name}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => {
                  const shown = open === p.part_id
                  return (
                    <Fragment key={p.part_id}>
                      <tr className={`stk-row ${shown ? 'shown' : ''}`} onClick={() => setOpen(shown ? null : p.part_id)}>
                        <th scope="row">
                          <button type="button" className="stk-open" aria-expanded={shown} onClick={(e) => { e.stopPropagation(); setOpen(shown ? null : p.part_id) }}>
                            <span className="stk-chev"><Icon name="chevron" size={14} /></span>{p.name}
                          </button>
                          <small className="mono">{p.part_id}</small>
                          <small className="stk-brief">{p.on_hand} here · {p.needed} needed{p.short ? ` · ${p.short} short` : ''}{p.on_order ? ` · ${p.on_order} on order` : ''}</small>
                        </th>
                        <td><span className={`badge ${STATUS[p.status].tone}`}>{STATUS[p.status].label}</span></td>
                        <td className="mono stk-n">{p.on_hand}</td>
                        <td className="mono stk-n">{p.needed}</td>
                        <td className="mono stk-n">{p.spare}</td>
                        <td className={`mono stk-n ${p.short ? 'stk-bad' : 'stk-none'}`}>{p.short}</td>
                        <td className={p.on_order ? '' : 'stk-none'}>{p.on_order ? <><span className="mono">{p.on_order}</span> due <span className="mono">{clock(p.next_arrival_min!)}</span></> : <span className="mono">0</span>}</td>
                        {p.stores.map((s) => (
                          <td key={s.id}>
                            <span className="mono">{s.on_hand}</span>
                            <span className={`stk-lend ${!s.can_lend ? 'none' : s.safe ? 'ok' : 'risk'}`}>{!s.can_lend ? 'None to lend' : s.safe ? 'Safe to lend' : 'Risky to lend'}</span>
                          </td>
                        ))}
                      </tr>
                      {shown && (
                        <tr className="stk-detail">
                          <td colSpan={7 + p.stores.length}>
                            <div className="stk-more">
                              <div>
                                <h3>Jobs that need it today</h3>
                                {p.jobs.length === 0 ? <p className="muted">No open job needs this part today.</p> : (
                                  <ul className="stk-jobs">
                                    {p.jobs.map((j) => (
                                      <li key={j.ro_id}>
                                        <span className="mono">{j.start_min !== null ? clock(j.start_min) : '-'}</span>
                                        <b className="mono">{j.ro_id}</b>
                                        <span>needs {j.qty}</span>
                                        <span className={`badge ${JOB[j.state].tone}`}>{JOB[j.state].label}</span>
                                        {j.state === 'on_order' && <small>{j.source_name}, due {clock(j.arrives_min!)}</small>}
                                        {j.state === 'received' && j.source_name && <small>from {j.source_name}</small>}
                                      </li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                              <div>
                                <h3>Sister stores</h3>
                                <ul className="stk-stores">
                                  {p.stores.map((s) => <li key={s.id}><b>{s.name}</b> holds {s.on_hand}. {lending(s)}</li>)}
                                </ul>
                                <p className="stk-cost">${p.unit_cost.toFixed(2)} each</p>
                                <h3>On this shelf</h3>
                                {counting?.part === p.part_id ? (
                                  <form className="stk-count" onSubmit={(e) => { e.preventDefault(); void saveCount() }}>
                                    <label htmlFor={`count-${p.part_id}`}>How many are here?</label>
                                    <input id={`count-${p.part_id}`} type="number" inputMode="numeric" min={0} max={999} step={1} required autoFocus
                                      value={counting.value} onChange={(e) => setCounting({ part: p.part_id, value: e.target.value })} />
                                    <button type="submit" className="primary" disabled={saving || counting.value === '' || !/^\d{1,3}$/.test(counting.value)}>{saving ? 'Saving…' : 'Save the count'}</button>
                                    <button type="button" className="ghost" disabled={saving} onClick={() => setCounting(null)}>Cancel</button>
                                  </form>
                                ) : (
                                  <p className="stk-counted">
                                    <span>{p.on_hand} here, counted at {clock(p.counted_min)}.</span>
                                    <button type="button" className="ghost" onClick={() => setCounting({ part: p.part_id, value: String(p.on_hand) })}>Correct the count</button>
                                  </p>
                                )}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="stk-foot">The shelf was counted at {clock(stock.counted_min)}. Open a part to correct its count.</p>
      </section>
    </Shell>
  )
}
