import { useState } from 'react'
import type { ReactNode } from 'react'
import type { Order, OrderStatus } from './types'
import { clock, span } from './api'
import { Icon } from './roles/Icon'

const STATUS: Record<OrderStatus, { label: string; tone: string }> = {
  in_progress: { label: 'In progress', tone: 'ok' }, waiting_for_part: { label: 'Waiting for a part', tone: 'warn' },
  scheduled: { label: 'Scheduled', tone: 'plain' }, done: { label: 'Done', tone: 'quiet' }, unplanned: { label: 'Not planned', tone: 'bad' },
}
const ORDER: OrderStatus[] = ['in_progress', 'waiting_for_part', 'scheduled', 'done', 'unplanned']

/** Every repair order of the day, by status, with a search (spec 130 rule 13). */
export function OrdersTable({ orders, selectedId, onOpen, action }: { orders: Order[]; selectedId: string | null; onOpen: (id: string) => void; action?: ReactNode }) {
  const [tab, setTab] = useState<'all' | OrderStatus>('all')
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const count = (s: OrderStatus) => orders.filter((o) => o.status === s).length
  const tabs = [{ key: 'all' as const, label: 'All', n: orders.length },
    ...ORDER.filter((s) => s !== 'unplanned' || count(s) > 0).map((s) => ({ key: s, label: STATUS[s].label, n: count(s) }))]
  const rows = orders
    .filter((o) => tab === 'all' || o.status === tab)
    .filter((o) => !q || `${o.id} ${o.customer} ${o.vehicle} ${o.description} ${o.technician ?? ''}`.toLowerCase().includes(q))
    .sort((a, b) => (a.start_min ?? 9999) - (b.start_min ?? 9999) || a.id.localeCompare(b.id))

  return (
    <section className="orders-card" aria-label="Repair orders">
      <div className="table-tools">
        <div className="tabs" role="tablist" aria-label="Status">
          {tabs.map((t) => (
            <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
              {t.label}<span className="mono">{t.n}</span>
            </button>
          ))}
        </div>
        <label className="search">
          <Icon name="search" size={16} /><span className="visually-hidden">Search repair orders</span>
          <input type="search" value={query} placeholder="Search order, customer, vehicle or job" onChange={(e) => setQuery(e.target.value)} />
        </label>
        {action}
      </div>
      {rows.length === 0 ? <p className="muted table-empty">No repair orders match.</p> : (
        <div className="table-scroll">
          <table className="orders-table ro-table">
            <thead>
              <tr><th scope="col">Order</th><th scope="col">Customer</th><th scope="col">Vehicle</th><th scope="col">Job</th><th scope="col">Technician</th><th scope="col">Bay</th><th scope="col">Time</th><th scope="col">Promised</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {rows.map((o) => (
                <tr key={o.id} className={selectedId === o.id ? 'picked' : ''} onClick={() => onOpen(o.id)}>
                  <th scope="row"><button type="button" className="row-open mono" onClick={(e) => { e.stopPropagation(); onOpen(o.id) }}>{o.id}</button></th>
                  <td>{o.customer}</td>
                  <td>{o.vehicle}</td>
                  <td>{o.description}</td>
                  <td>{o.technician ?? '-'}</td>
                  <td>{o.bay ?? '-'}</td>
                  <td className="mono">{o.start_min !== null ? `${clock(o.start_min)} to ${clock(o.end_min!)}` : '-'}</td>
                  <td className="mono">{clock(o.promise_min)}{o.late && <span className="badge bad">Late</span>}</td>
                  <td>{o.over_min > 0 ? <span className="badge warn">Running over {span(o.over_min)}</span>
                    : <span className={`badge ${STATUS[o.status].tone}`}>{STATUS[o.status].label}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
