import './pages.css'
import type { Replanning } from './types'

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
const money = (n: number) => `$${Math.round(Math.abs(n))}`

/** What today's approved plans saved against waiting for the part each time (spec 137 rules 4, 5, 7). Nothing is shown before the first plan. */
export function Impact({ r }: { r: Replanning | undefined }) {
  if (!r || r.measured === 0) return null
  const kept = r.promises_kept
  const avoided = r.late_minutes_avoided
  const left = r.plans - r.measured
  return (
    <section className="imp" aria-label="What re-planning saved today">
      <header>
        <h2>Re-planning today</h2>
        <p>{plural(r.measured, 'plan')} approved, against waiting for the part{left > 0 ? `. ${plural(left, 'earlier plan')} not counted` : ''}</p>
      </header>
      <dl>
        <div className={kept > 0 ? 'good' : ''}>
          <dt>{kept >= 0 ? (kept === 1 ? 'Promise kept' : 'Promises kept') : 'More promises missed'}</dt>
          <dd>{Math.abs(kept)}</dd>
        </div>
        <div className={avoided > 0 ? 'good' : ''}>
          <dt>{avoided >= 0 ? 'Late minutes avoided' : 'More late minutes'}</dt>
          <dd>{Math.abs(avoided)}</dd>
        </div>
        <div>
          <dt>Spent on parts</dt>
          <dd>{money(r.parts_spend)}</dd>
          <small>{r.extra_spend > 0 ? `${money(r.extra_spend)} more than waiting` : r.extra_spend < 0 ? `${money(r.extra_spend)} less than waiting` : 'No more than waiting'}</small>
        </div>
      </dl>
    </section>
  )
}
