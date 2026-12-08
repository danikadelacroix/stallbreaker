import type { LogEntry } from './types'
import { clock, span } from './api'

const money = (n: unknown) => (typeof n === 'number' ? `$${Math.round(n)}` : '')

/** A saving in words, or what it cost when the plan went the other way (spec 137 rule 7). */
const saved = (n: number, one: string, many: string, worse: string) => (n >= 0 ? `${n} ${n === 1 ? one : many}` : `${-n} ${worse}`)

const SWITCH_WHY: Record<string, string> = {
  new_time: 'the first source gave a later time', cannot_supply: 'the first source could not supply it', no_answer: 'the first source had not answered',
}

/** What has been decided today, newest first. */
export function LogPanel({ entries }: { entries: LogEntry[] }) {
  return (
    <section className="log" aria-label="Activity">
      <ol>
        {entries.map((e) => {
          const d = e.detail
          if (e.kind === 'parts_ordered_ahead') {
            const orders = (d.orders ?? []) as { ro_id: string; part: string; source: string; arrives_min: number; job_starts_min: number }[]
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> Parts check: {orders.length} {orders.length === 1 ? 'part' : 'parts'} ordered ahead ({money(d.total_cost)}). The schedule did not change.</p>
                <ul className="sub">
                  {orders.map((o) => <li key={`${o.ro_id}-${o.part}`}><strong>{o.ro_id}</strong> {o.part} from {o.source}, arriving {clock(o.arrives_min)} (job starts {clock(o.job_starts_min)})</li>)}
                </ul>
              </li>
            )
          }
          if (e.kind === 'part_late_plan_holds') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {String(d.part)} now arriving {clock(Number(d.arrives_min))}, not {clock(Number(d.old_arrives_min))}. The plan holds with {String(d.spare_min)} min to spare.</p>
              </li>
            )
          }
          if (e.kind === 'request_answered') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {String(d.part)} from {String(d.source)} {d.answer === 'received' ? 'has been received' : `was confirmed by the source for ${clock(Number(d.arrives_min))}`}.</p>
              </li>
            )
          }
          if (e.kind === 'stall_resolved' || e.kind === 'part_late_replanned' || e.kind === 'source_switched') {
            const byHand = Array.isArray(d.to_do_by_hand) ? (d.to_do_by_hand as string[]) : []
            const moved = Array.isArray(d.jobs_moved) ? (d.jobs_moved as string[]) : []
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p>
                  <time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {e.kind === 'source_switched'
                    ? `${String(d.part)}: source changed from ${String(d.old_source)} to ${String(d.source)} (${money(d.cost)}), arriving ${clock(Number(d.arrives_min))}, because ${SWITCH_WHY[String(d.why)] ?? 'the manager chose to'}.`
                    : e.kind === 'part_late_replanned'
                    ? `${String(d.part)} now arriving ${clock(Number(d.arrives_min))}, not ${clock(Number(d.old_arrives_min))}.`
                    : `${String(d.part)} sourced from ${String(d.source)} (${money(d.cost)}), arriving ${clock(Number(d.arrives_min))}.`}
                  {' '}Plan approved{d.by ? ` by ${String(d.by)}` : ''} ({String(d.option).toLowerCase()}): {Number(d.missed_promises) === 1 ? '1 promise missed' : `${String(d.missed_promises)} promises missed`}, {moved.length ? `moved ${moved.join(', ')}` : 'no other job moved'}.
                </p>
                {d.reason && <p className="log-why"><strong>Why:</strong> {d.reason}</p>}
                {d.if_nobody_replans && typeof d.late_minutes === 'number' && (
                  <p className="log-why">
                    <strong>Against waiting for {d.if_nobody_replans.source} ({clock(d.if_nobody_replans.arrives_min)}):</strong>{' '}
                    {saved(d.if_nobody_replans.missed_promises - Number(d.missed_promises), 'promise kept', 'promises kept', 'more promises missed')},{' '}
                    {saved(d.if_nobody_replans.late_minutes - d.late_minutes, 'late minute avoided', 'late minutes avoided', 'more late minutes')}.
                  </p>
                )}
                {(e.notices ?? []).length > 0 && (
                  <p className="log-told">
                    <strong>Who knows:</strong>{' '}
                    {(e.notices ?? []).map((n, i) => (
                      <span key={i} className={n.done_min !== null ? 'yes' : n.closed_because ? 'old' : 'no'}>
                        {n.kind === 'tell_customer' ? `customer of ${n.ro_id}` : n.kind === 'cancel_order' ? 'old request' : n.kind === 'restock' ? 'replacement for the lender' : `${n.who} (${n.ro_id})`}{' '}
                        {n.done_min !== null ? `${n.kind === 'tell_customer' ? 'told' : n.kind === 'cancel_order' ? 'cancelled' : n.kind === 'restock' ? 'ordered' : 'saw it'} ${clock(n.done_min)}`
                          : n.closed_because ? 'replaced by a newer plan' : n.kind === 'tell_customer' ? 'not told yet' : n.kind === 'cancel_order' ? 'not cancelled yet' : n.kind === 'restock' ? 'not ordered yet' : 'has not seen it yet'}
                      </span>
                    ))}
                  </p>
                )}
                {byHand.length > 0 && <p className="by-hand"><strong>To do by hand:</strong> {byHand.join(' ')}</p>}
                {(d.customer_messages ?? []).map((m) => (
                  <blockquote key={m.ro_id}>
                    <span className="msg-label">Message to the customer of {m.ro_id}{m.written_by?.startsWith('model: ') ? ' · AI draft' : ''}</span>
                    {m.text}
                  </blockquote>
                ))}
              </li>
            )
          }
          if (e.kind === 'shortage_reported') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {String(d.part)} reported missing{d.by ? ` by ${String(d.by)}` : ''}{d.technician && !String(d.by ?? '').startsWith(`${String(d.technician)} `) ? ` (${String(d.technician)}\u2019s job)` : ''}.</p>
              </li>
            )
          }
          if (e.kind === 'job_started' || e.kind === 'job_done') {
            // Who said the job started, and that it was done (spec 139 rule 11).
            const ahead = Number(d.planned_end_min) - e.at_min
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {e.kind === 'job_started' ? 'started' : 'done'}{d.by ? `, said ${String(d.by)}` : ''}
                  {e.kind === 'job_done' && ahead > 0 ? `, ${span(ahead)} ahead of the plan` : e.kind === 'job_done' && ahead < 0 ? `, ${span(-ahead)} past the planned finish` : ''}.</p>
              </li>
            )
          }
          if (e.kind === 'order_added') {
            // A repair order added during the day, and where it was placed (spec 142 rule 10).
            const short = (d.short as { name: string }[] | undefined) ?? []
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong> added{d.by ? ` by ${String(d.by)}` : ''}: {String(d.description).toLowerCase()} for {String(d.customer)},
                  {' '}{String(d.technician)} in {String(d.bay)}, {clock(Number(d.start_min))} to {clock(Number(d.end_min))}, promised {clock(Number(d.promise_min))}.
                  {short.length > 0 && ` Not on the shelf for it: ${short.map((p) => p.name.toLowerCase()).join(', ')}.`}</p>
              </li>
            )
          }
          if (e.kind === 'stock_counted') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> Shelf count corrected: {String(d.part)} from {String(d.was)} to {String(d.now)}{d.by ? `, by ${String(d.by)}` : ''}.</p>
              </li>
            )
          }
          if (e.kind === 'job_start_undone' || e.kind === 'job_done_undone') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {e.kind === 'job_start_undone' ? 'the start' : 'the done'} was taken back{d.by ? ` by ${String(d.by)}` : ''}.</p>
              </li>
            )
          }
          if (e.kind === 'moved_up') {
            const moved = Array.isArray(d.jobs_moved) ? (d.jobs_moved as string[]) : []
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: moved up{d.by ? ` by ${String(d.by)}` : ''} after the {String(d.part).toLowerCase()} came in at {clock(Number(d.came_min))}. Now {String(d.bay)} at {clock(Number(d.start_min))}, ready {clock(Number(d.end_min))}, not {clock(Number(d.was_end_min))}; {moved.length ? `moved ${moved.join(', ')}` : 'no other job moved'}.</p>
              </li>
            )
          }
          if (e.kind === 'flag_sent') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> {String(d.text)}</p>
              </li>
            )
          }
          if (e.kind === 'flag_withdrawn') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: {String(d.by)} withdrew a technician update.</p>
              </li>
            )
          }
          if (e.kind === 'note_sent') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> Note from {String(d.by)}{d.ro_id ? <>, about <strong>{String(d.ro_id)}</strong></> : ''}: “{String(d.text)}”</p>
              </li>
            )
          }
          if (e.kind === 'photo_added') {
            return (
              <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
                <p><time>{clock(e.at_min)}</time> <strong>{String(d.ro_id)}</strong>: photo added by {String(d.by)}.</p>
              </li>
            )
          }
          if (e.kind !== 'morning_plan') return null
          return (
            <li key={e.id} id={`log-${e.id}`} tabIndex={-1}>
              <p><time>{clock(e.at_min)}</time> Morning plan: {String(d.orders)} repair orders, {String(d.missed_promises)} promises missed.</p>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
