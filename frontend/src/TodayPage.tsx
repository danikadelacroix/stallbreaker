import { useEffect, useState } from 'react'
import './roles/roles.css'
import './manager.css'
import './pages.css'
import type { BayNow, Day, PromiseState, Today } from './types'
import { clock, getDay, getToday, resetDay, seen, setClock } from './api'
import { DemoClock } from './DemoClock'
import { AskBox } from './AskBox'
import { Link, go } from './router'
import { Icon } from './roles/Icon'
import { Shell } from './roles/Shell'
import { TODO_TAGS, todoHeading, todoPage, useRoles } from './roles/roleInfo'
import { usePoll } from './usePoll'

const PROMISE: Record<PromiseState, { label: string; tone: string }> = {
  on_time: { label: 'On time', tone: 'ok' }, at_risk: { label: 'At risk', tone: 'warn' }, late: { label: 'Late', tone: 'bad' },
}
const BAY: Record<BayNow['state'], string> = { working: 'Working', waiting_for_part: 'Waiting', free: 'Free' }
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** The service manager's first page: how today stands, at a glance (spec 132). */
export function TodayPage() {
  const [day, setDay] = useState<Day | null>(seen.day)
  const [today, setToday] = useState<Today | null>(seen.today)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const roles = useRoles()

  const load = async () => { const [d, t] = await Promise.all([getDay(), getToday()]); setDay(d); setToday(t) }
  useEffect(() => { load().catch(() => setError('Could not load the day. Check the connection and try again.')) }, [])
  usePoll(() => { if (!busy) return load().catch(() => { /* the next round will try again */ }) })

  if (!day || !today) return <main className="center">{error ? <p className="error" role="alert">{error}</p> : <p>Loading the day…</p>}</main>

  const change = (work: () => Promise<Day>) => {
    setBusy(true)
    work().then(async (d) => { setDay(d); setToday(await getToday()); setError(null) })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Something went wrong'))
      .finally(() => { setBusy(false); void roles.refresh() })
  }
  const p = today.promises
  const w = today.work
  const needs = roles.now?.todo.manager ?? []
  const stopped = today.bays.filter((b) => b.state === 'waiting_for_part')
  const next = today.parts_on_the_way[0]
  const watch = today.watch ?? []
  const work = [
    { key: 'w-done', label: 'done', n: w.done }, { key: 'w-busy', label: 'in progress', n: w.in_progress },
    { key: 'w-stopped', label: 'waiting for a part', n: w.waiting_for_part }, { key: 'w-start', label: 'still to start', n: w.to_start },
  ]
  const manager = day.staff.find((s) => s.role === 'manager')?.name.split(' ')[0]
  const hour = 8 + Math.floor(today.now_min / 60)

  return (
    <Shell role="manager" day={day} now={roles.now} title="Today"
      demo={<DemoClock day={day} busy={busy} locked={!!day.open_proposal_id} onClock={(min) => change(() => setClock(min))} onReset={() => change(resetDay)} />}>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="td">
        <header className="td-hello">
          <h2>Good {hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening'}{manager ? `, ${manager}` : ''}</h2>
          <p>{plural(p.total, 'repair order')} today · {clock(today.now_min)}</p>
        </header>

        <AskBox onPlans={() => go('/app/schedule')} />

        <ul className="td-kpis" aria-label="Today in numbers">
          <li className="td-kpi">
            <span className="td-kpi-label">Promises on time</span>
            <strong className="td-kpi-num">{p.on_time}<small>of {p.total}</small></strong>
            <span className="td-split" aria-hidden="true">
              {p.on_time > 0 && <i className="on_time" style={{ flexGrow: p.on_time }} />}
              {p.at_risk > 0 && <i className="at_risk" style={{ flexGrow: p.at_risk }} />}
              {p.late > 0 && <i className="late" style={{ flexGrow: p.late }} />}
            </span>
            <span className={`td-kpi-sub ${p.late ? 'bad' : ''}`}>{p.late ? `${p.late} late` : 'None late'}</span>
          </li>
          <li className={`td-kpi ${p.at_risk ? 'warn' : ''}`}>
            <span className="td-kpi-label">At risk</span>
            <strong className="td-kpi-num">{p.at_risk}</strong>
            <span className="td-kpi-sub">{p.at_risk ? 'Short of a part, or a part to chase' : w.waiting_for_part ? 'The jobs waiting are already late' : 'Every part is here or on its way'}</span>
          </li>
          <li className={`td-kpi ${w.waiting_for_part ? 'hot' : ''}`}>
            <span className="td-kpi-label">Waiting for a part</span>
            <strong className="td-kpi-num">{w.waiting_for_part}</strong>
            <span className="td-kpi-sub">{stopped.length ? stopped.map((b) => `${b.ro_id} in ${b.name}`).join(', ') : w.waiting_for_part ? 'Out of the bay until the part is here' : 'No car is stopped'}</span>
          </li>
          <li className="td-kpi">
            <span className="td-kpi-label">Parts on the way</span>
            <strong className="td-kpi-num">{today.parts_on_the_way.length}</strong>
            <span className="td-kpi-sub">{next ? `Next at ${clock(next.arrives_min)}: ${next.part_name}` : 'Nothing on order'}</span>
          </li>
        </ul>

        <div className="td-cols">
          <div className="td-stack">
            <section className="td-card" aria-label="Today's work">
              <header className="td-h"><h2>Today’s work</h2></header>
              <div className="td-bar" role="img" aria-label={work.map((s) => `${s.n} ${s.label}`).join(', ')}>
                {work.filter((s) => s.n > 0).map((s) => <i key={s.key} className={s.key} style={{ flexGrow: s.n }} />)}
              </div>
              <ul className="td-legend">
                {work.map((s) => <li key={s.key}><i className={s.key} aria-hidden="true" /><b>{s.n}</b> {s.label}</li>)}
              </ul>
            </section>

            <section className="td-card" aria-label="Bays now">
              <header className="td-h"><h2>Bays now</h2><Link to="/app/schedule">Schedule<Icon name="arrow" size={14} /></Link></header>
              <ul className="td-bays">
                {today.bays.map((b) => (
                  <li key={b.id} className={`td-bay ${b.state}`}>
                    <span className="td-bay-top"><b>{b.name}</b><span>{BAY[b.state]}</span></span>
                    {b.state === 'free' ? (
                      <span className="td-bay-who">{b.next ? `Next: ${b.next.ro_id} at ${clock(b.next.start_min)}` : 'Nothing more today'}</span>
                    ) : (
                      <>
                        <span className="td-bay-ro"><span className="mono">{b.ro_id}</span> {b.description}</span>
                        <span className="td-bay-who">{b.technician} · {b.until_min !== null ? `until ${clock(b.until_min)}` : b.state === 'working' ? 'running over' : 'no part ordered yet'}</span>
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </section>

            <div className="td-pair">
              <section className="td-card" aria-label="Parts on the way">
                <header className="td-h"><h2>Parts on the way</h2>{today.parts_spend > 0 && <span className="td-note">${Math.round(today.parts_spend)} today</span>}</header>
                {today.parts_on_the_way.length === 0 ? <p className="td-empty">Nothing is on order.</p> : (
                  <ul className="td-rows">
                    {today.parts_on_the_way.map((x) => (
                      <li key={`${x.ro_id}-${x.part_id}`}>
                        <span className="td-time mono">{clock(x.arrives_min)}</span>
                        <span className="td-main"><b>{x.part_name}</b><small>{x.ro_id} · {x.source_name}</small></span>
                        <span className={`badge ${x.chase ? 'bad' : x.state === 'confirmed' ? 'ok' : 'warn'}`}>
                          {x.chase === 'no_answer' ? 'No answer yet' : x.chase === 'not_here' ? 'Should be here' : x.state === 'confirmed' ? 'Confirmed' : 'Requested'}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="td-card" aria-label="Promised next">
                <header className="td-h"><h2>Promised next</h2><Link to="/app/orders">All repair orders<Icon name="arrow" size={14} /></Link></header>
                {today.due_next.length === 0 ? <p className="td-empty">Every car promised today is done.</p> : (
                  <ul className="td-rows">
                    {today.due_next.map((d) => (
                      <li key={d.ro_id}>
                        <span className="td-time mono">{clock(d.promise_min)}</span>
                        <span className="td-main"><b>{d.ro_id} · {d.customer}</b><small>{d.vehicle} · {d.description}</small></span>
                        <span className={`badge ${PROMISE[d.state].tone}`}>
                          {d.state === 'late' && d.end_min !== null && d.end_min > d.promise_min
                            ? `Late · planned finish ${clock(d.end_min)}` : PROMISE[d.state].label}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          </div>

          <div className="td-stack td-side">
          <section className="td-card" aria-label="Needs you">
            <header className="td-h"><h2>Needs you</h2>{needs.length > 0 && <span className="td-count mono">{needs.length}</span>}</header>
            {needs.length === 0 ? <p className="td-clear"><Icon name="check" size={16} />Nothing needs you right now.</p> : (
              <ul className="td-list">
                {needs.map((i, n) => (
                  <li key={`${i.kind}-${i.ro_id}-${i.part_id}-${i.notice_id ?? n}`}>
                    <Link to={todoPage('manager')}>
                      <span className="td-tag">{TODO_TAGS[i.kind]}</span>
                      <b>{todoHeading(i)}</b>
                      {i.kind !== 'tell_customer' && <span className="td-line">{i.text}</span>}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="td-card" aria-label="Promises to watch">
            <header className="td-h"><h2>Promises to watch</h2>{watch.length > 0 && <span className="td-note">{watch.length}</span>}</header>
            {watch.length === 0 ? <p className="td-clear"><Icon name="check" size={16} />Every promise is safe.</p> : (
              <ul className="td-watch">
                {watch.map((x) => (
                  <li key={x.ro_id} className={x.state}>
                    <span className="td-watch-top"><b>{x.ro_id} · {x.customer}</b><span className={`badge ${PROMISE[x.state].tone}`}>{PROMISE[x.state].label}</span></span>
                    <span className="td-line">{x.why}{x.whose && <> <b>{x.whose}</b></>}</span>
                    <span className="td-watch-when">Promised <span className="mono">{clock(x.promise_min)}</span> · {x.description}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          </div>
        </div>
      </div>
    </Shell>
  )
}
