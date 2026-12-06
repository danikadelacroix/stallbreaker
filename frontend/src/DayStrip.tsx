import type { Order } from './types'
import { clock } from './api'

const CLOSES = 600  // 18:00
const HOURS = [0, 120, 240, 360, 480, 600]
const at = (min: number) => `${(Math.min(Math.max(min, 0), CLOSES) / CLOSES) * 100}%`

type Kind = 'done' | 'working' | 'waiting_for_part' | 'to_come'
const KIND: Record<Kind, string> = { done: 'done', working: 'under way', waiting_for_part: 'stopped for a part', to_come: 'still to come' }
const kindOf = (o: Order): Kind =>
  o.status === 'done' ? 'done' : o.status === 'waiting_for_part' || o.parts.some((p) => p.reported_missing) ? 'waiting_for_part' : o.status === 'in_progress' ? 'working' : 'to_come'

/** A technician's whole day as one strip: each job from its planned start to its planned end, and the line for now
 * (spec 145 rule 11). The colours are the ones the service manager's Technicians page uses. */
export function DayStrip({ orders, now }: { orders: Order[]; now: number }) {
  const planned = orders.filter((o) => o.start_min !== null && o.end_min !== null)
  if (planned.length === 0) return null
  const done = orders.filter((o) => o.status === 'done').length
  const next = planned.find((o) => o.status !== 'done' && o.start_min! > now)
  const part = orders.flatMap((o) => o.parts.filter((p) => p.request && p.request.state !== 'received').map((p) => ({ o, p })))
    .sort((a, b) => a.p.request!.arrives_min - b.p.request!.arrives_min)[0]
  return (
    <section className="ds" aria-label="My day">
      <div className="ds-axis" aria-hidden="true">{HOURS.map((h) => <i key={h} style={{ left: at(h) }}>{clock(h)}</i>)}</div>
      <div className="ds-bar" role="img" aria-label={planned.map((o) => `${o.id} ${clock(o.start_min!)} to ${clock(o.end_min!)}, ${KIND[kindOf(o)]}`).join('; ')}>
        {HOURS.map((h) => <i key={h} className="tk-tick" style={{ left: at(h) }} />)}
        {planned.map((o) => (
          <span key={o.id} className={`tk-block ds-block k-${kindOf(o)} ${o.late ? 'k-late' : ''}`}
            style={{ left: at(o.start_min!), width: `${((Math.min(o.end_min!, CLOSES) - o.start_min!) / CLOSES) * 100}%` }}
            title={`${o.id} ${o.description}, ${clock(o.start_min!)} to ${clock(o.end_min!)}`}>
            <b>{o.id.replace('RO-', '')}</b>
          </span>
        ))}
        <i className="tk-nowline" style={{ left: at(now) }} />
      </div>
      <p className="ds-line">
        <span><b className="mono">{done}</b> of <b className="mono">{orders.length}</b> jobs done</span>
        {next && <span>Next: <b className="mono">{next.id}</b> at {clock(next.start_min!)} in {next.bay}</span>}
        {part && <span>{part.p.name} for <b className="mono">{part.o.id}</b> due {clock(part.p.request!.arrives_min)}</span>}
      </p>
    </section>
  )
}
