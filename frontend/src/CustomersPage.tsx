import { Fragment, useEffect, useState } from 'react'
import './roles/roles.css'
import './manager.css'
import './pages.css'
import type { CustomerRow, Customers, Day } from './types'
import { clock, getCustomers, getDay, noticeDone, resetDay, seen, setClock, span } from './api'
import { DemoClock } from './DemoClock'
import { Icon } from './roles/Icon'
import { CustomerLink } from './roles/CustomerLink'
import { Shell } from './roles/Shell'
import { useRoles } from './roles/roleInfo'
import { usePoll } from './usePoll'

type Tab = 'all' | 'to_tell' | 'waiting' | 'ready'
const CAR: Record<CustomerRow['car'], { label: string; tone: string }> = {
  ready: { label: 'Ready', tone: 'ok' }, in_bay: { label: 'In the bay', tone: 'plain' }, waiting_for_part: { label: 'Waiting for a part', tone: 'warn' },
  not_started: { label: 'Not started', tone: 'quiet' }, not_planned: { label: 'Not planned', tone: 'bad' },
}

/** How a car with no message stands against its promise, in one line (spec 135 rule 6). */
function standing(c: CustomerRow): string {
  if (c.ready_min === null) return 'This job is not planned yet.'
  if (c.car === 'ready') return `Ready since ${clock(c.ready_min)}. It was promised for ${clock(c.promise_min)}.`
  if (c.late_min > 0) return `The plan has it ready at ${clock(c.ready_min)}, ${span(c.late_min)} after the promise. No message has been drafted yet.`
  if (c.short_of_part) return `At risk: planned ready by ${clock(c.ready_min)} for a promise of ${clock(c.promise_min)}, but a part it needs is not here yet.`
  return `On time: ready by ${clock(c.ready_min)}, promised for ${clock(c.promise_min)}.`
}

/** Every customer with a car in today: how it stands against its promise, and who has been told (spec 135). */
export function CustomersPage() {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [data, setData] = useState<Customers | null>(seen.customers)
  const [tab, setTab] = useState<Tab>('all')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [copied, setCopied] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const roles = useRoles()

  const load = async () => { const [d, c] = await Promise.all([getDay(), getCustomers()]); setDay(d); setData(c) }
  useEffect(() => { load().catch(() => setError('Could not load the day. Check the connection and try again.')) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  if (!day || !data) return <main className="center">{error ? <p className="error" role="alert">{error}</p> : <p>Loading the day…</p>}</main>

  const change = (work: () => Promise<unknown>) => {
    setBusy(true)
    work().then(load).then(() => setError(null))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Something went wrong'))
      .finally(() => { setBusy(false); void roles.refresh() })
  }
  const copy = async (id: number, text: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(id); return } catch { /* no clipboard here: try the older way */ }
    const box = document.createElement('textarea')
    box.value = text
    box.setAttribute('readonly', '')
    box.style.cssText = 'position:fixed;top:0;left:0;opacity:0'
    document.body.appendChild(box)
    box.select()
    let done = false
    try { done = document.execCommand('copy') } catch { /* the message is on the page to copy by hand */ }
    box.remove()
    if (done) setCopied(id)
  }

  const n = data.counts
  const fullName = (id: string | null) => (id ? day.technicians.find((t) => t.id === id)?.name ?? id : '-')
  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: 'all', label: 'All', n: n.total }, { key: 'to_tell', label: 'To tell', n: n.to_tell },
    { key: 'waiting', label: 'Waiting', n: n.waiting }, { key: 'ready', label: 'Ready', n: n.ready },
  ]
  const q = query.trim().toLowerCase()
  const rows = data.customers
    .filter((c) => tab === 'all' || (tab === 'to_tell' ? c.tell === 'to_tell' : tab === 'ready' ? c.car === 'ready' : c.car !== 'ready'))
    .filter((c) => !q || `${c.customer} ${c.vehicle} ${c.ro_id}`.toLowerCase().includes(q))

  return (
    <Shell role="manager" day={day} now={roles.now} title="Customers"
      demo={<DemoClock day={day} busy={busy} locked={!!day.open_proposal_id} onClock={(min) => change(() => setClock(min))} onReset={() => change(resetDay)} />}>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="orders-card" aria-label="Customers">
        <div className="table-tools">
          <div className="tabs" role="tablist" aria-label="Customers">
            {tabs.map((t) => (
              <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
                {t.label}<span className="mono">{t.n}</span>
              </button>
            ))}
          </div>
          <label className="search">
            <Icon name="search" size={16} /><span className="visually-hidden">Search customers</span>
            <input type="search" value={query} placeholder="Search customer, vehicle or order" onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
        {rows.length === 0 ? <p className="muted table-empty">{tab === 'to_tell' && !q ? 'Nobody is waiting to be told.' : 'No customers match.'}</p> : (
          <div className="table-scroll cu-scroll">
            <table className="orders-table cu-table">
              <thead>
                <tr><th scope="col">Customer</th><th scope="col">Order</th><th scope="col">Promised</th><th scope="col">Ready</th><th scope="col">Car</th><th scope="col">Message</th></tr>
              </thead>
              <tbody>
                {rows.map((c) => {
                  const shown = open === c.ro_id
                  const m = c.message
                  return (
                    <Fragment key={c.ro_id}>
                      <tr className={`cu-row ${shown ? 'shown' : ''} ${c.tell === 'to_tell' ? 'cu-ask' : ''}`} onClick={() => setOpen(shown ? null : c.ro_id)}>
                        <th scope="row">
                          <button type="button" className="stk-open" aria-expanded={shown} onClick={(e) => { e.stopPropagation(); setOpen(shown ? null : c.ro_id) }}>
                            <span className="stk-chev"><Icon name="chevron" size={14} /></span>{c.customer}
                          </button>
                          <small>{c.vehicle}</small>
                          <small className="cu-brief">
                            Promised {clock(c.promise_min)}{c.ready_min !== null && c.car !== 'ready' ? ` · ready ${clock(c.ready_min)}` : ''}
                            {c.tell === 'to_tell' ? ' · to tell' : c.tell === 'told' ? ' · told' : ''}
                          </small>
                        </th>
                        <td><span className="mono cu-ro">{c.ro_id}</span><small>{c.description}</small></td>
                        <td className="mono">{clock(c.promise_min)}</td>
                        <td>
                          <span className="mono">{c.ready_min !== null ? clock(c.ready_min) : '-'}</span>
                          {c.late_min > 0 && <small className="cu-late">{span(c.late_min)} late</small>}
                        </td>
                        <td><span className={`badge ${CAR[c.car].tone}`}>{CAR[c.car].label}</span></td>
                        <td>
                          {c.tell === 'to_tell' ? <span className="badge warn">To tell</span>
                            : c.tell === 'told' ? <span className="badge ok">Sent <span className="mono">{clock(m!.told_min!)}</span></span>
                            : <span className="stk-none">-</span>}
                        </td>
                      </tr>
                      {shown && (
                        <tr className="stk-detail">
                          <td colSpan={6}>
                            <div className="cu-more">
                              {m ? (
                                <div>
                                  <h3>Message for {c.customer}{m.written_by?.startsWith('model: ') && <span className="badge plain">AI draft</span>}</h3>
                                  <blockquote className="cu-msg">{m.text}</blockquote>
                                  {m.told_min === null ? (
                                    <p className="cu-acts">
                                      <button type="button" className="ghost" onClick={() => void copy(m.notice_id, m.text)}>{copied === m.notice_id ? 'Copied' : 'Copy the message'}</button>
                                      <button type="button" className="primary" disabled={busy} onClick={() => change(() => noticeDone(m.notice_id))}>Send</button>
                                    </p>
                                  ) : <p className="cu-told"><Icon name="check" size={16} />Sent at <span className="mono">{clock(m.told_min)}</span></p>}
                                </div>
                              ) : <p className="cu-plain">{standing(c)}</p>}
                              <p className="cu-acts"><CustomerLink ro={c.ro_id} customer={c.customer.split(' ')[0]} /></p>
                              <dl className="cu-facts">
                                <div><dt>Job</dt><dd>{c.description}</dd></div>
                                <div><dt>Technician</dt><dd>{fullName(c.technician)}</dd></div>
                                <div><dt>Bay</dt><dd>{c.bay ?? '-'}</dd></div>
                                <div><dt>Time</dt><dd className="mono">{c.start_min !== null && c.ready_min !== null ? `${clock(c.start_min)} to ${clock(c.ready_min)}` : '-'}</dd></div>
                              </dl>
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
      </section>
    </Shell>
  )
}
