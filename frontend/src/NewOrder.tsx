import { useEffect, useState } from 'react'
import type { JobType, OrderQuote } from './types'
import { clock, getJobTypes, quoteOrder, span } from './api'

interface Props {
  now: number
  busy: boolean
  onAdd: (order: { customer: string; vehicle: string; job_code: string; promise_min: number }) => Promise<boolean>
  onClose: () => void
}

const CLOSE = 600 // 18:00
const toMin = (hhmm: string) => { const [h, m] = hhmm.split(':').map(Number); return (h - 8) * 60 + m }

/** A car that comes in during the day: pick the job, see when it can be ready, then promise a time (spec 142). */
export function NewOrder({ now, busy, onAdd, onClose }: Props) {
  const [types, setTypes] = useState<JobType[] | null>(null)
  const [code, setCode] = useState('')
  const [customer, setCustomer] = useState('')
  const [vehicle, setVehicle] = useState('')
  const [promise, setPromise] = useState<number | null>(null) // null until the person picks one: the answer then suggests it
  const [quote, setQuote] = useState<OrderQuote | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    getJobTypes().then((t) => { if (alive) setTypes(t) }).catch((e: unknown) => { if (alive) setProblem(e instanceof Error ? e.message : 'Could not load the jobs') })
    return () => { alive = false }
  }, [])

  // Ask again whenever the job or the clock changes. Asking saves nothing.
  useEffect(() => {
    if (!code) return
    let alive = true
    quoteOrder(code).then((q) => { if (alive) { setQuote(q); setProblem(null) } })
      .catch((e: unknown) => { if (alive) setProblem(e instanceof Error ? e.message : 'Could not work out a time') })
    return () => { alive = false }
  }, [code, now])

  const answer = quote && quote.job_code === code ? quote : null
  const ready = answer?.ready_min ?? null
  const suggested = ready === null ? null : Math.min(CLOSE, Math.ceil((ready + 30) / 15) * 15)
  const promised = promise ?? suggested
  const late = ready !== null && promised !== null ? Math.max(0, ready - promised) : 0
  const complete = customer.trim() !== '' && vehicle.trim() !== '' && ready !== null && promised !== null && promised >= now && promised <= CLOSE

  return (
    <form className="no-card" aria-label="New repair order" onSubmit={(e) => {
      e.preventDefault()
      if (!complete) return
      setProblem(null)
      void onAdd({ customer: customer.trim(), vehicle: vehicle.trim(), job_code: code, promise_min: promised }).then((ok) => { if (ok) onClose() })
    }}>
      <div className="no-head">
        <h2>New repair order</h2>
        <button type="button" className="ghost" onClick={onClose}>Cancel</button>
      </div>
      <div className="no-grid">
        <div className="no-fields">
          <label>Job
            <select value={code} required onChange={(e) => { setCode(e.target.value); setPromise(null) }}>
              <option value="" disabled>{types ? 'Choose a job' : 'Loading…'}</option>
              {types?.map((t) => <option key={t.code} value={t.code}>{t.description} · {span(t.minutes)}</option>)}
            </select>
          </label>
          <label>Customer
            <input type="text" value={customer} maxLength={80} required autoComplete="off" placeholder="Name" onChange={(e) => setCustomer(e.target.value)} />
          </label>
          <label>Vehicle
            <input type="text" value={vehicle} maxLength={80} required autoComplete="off" placeholder="For example: 2021 Toyota Camry" onChange={(e) => setVehicle(e.target.value)} />
          </label>
          <label>Promised by
            <input type="time" value={promised === null ? '' : clock(promised)} min={clock(now)} max="18:00" step={300} required disabled={ready === null}
              onChange={(e) => setPromise(e.target.value ? toMin(e.target.value) : null)} />
          </label>
        </div>
        <div className={`no-answer ${answer && ready === null ? 'none' : ''}`} role="status" aria-live="polite">
          {!code && <p className="muted">Choose a job to see when the car can be ready.</p>}
          {code && !answer && !problem && <p className="muted">Finding the earliest free technician and bay…</p>}
          {answer && ready === null && (
            <>
              <p className="eyebrow alert">No place today</p>
              <p>No technician and bay are free for {answer.description.toLowerCase()} before the shop closes at 18:00.</p>
            </>
          )}
          {answer && ready !== null && (
            <>
              <p className="eyebrow">Earliest ready</p>
              <p className="no-ready mono">{clock(ready)}</p>
              <p className="no-with">{answer.technician_name} · {answer.bay} · starts {clock(answer.start_min!)} · {span(answer.minutes)}</p>
              {answer.short.length > 0 && (
                <p className="no-flag">Not on the shelf for this job: {answer.short.map((p) => p.name.toLowerCase()).join(', ')}. It shows on Parts check once the order is added.</p>
              )}
              {late > 0 && <p className="no-flag bad">A promise of {clock(promised!)} would be {span(late)} late.</p>}
              {promised !== null && promised < now && <p className="no-flag bad">That time has passed.</p>}
            </>
          )}
        </div>
      </div>
      {problem && <p className="error" role="alert">{problem}</p>}
      <div className="no-foot">
        <p className="muted small">No other job moves. The next plan takes this order into account.</p>
        <button type="submit" className="primary" disabled={busy || !complete}>Add repair order</button>
      </div>
    </form>
  )
}
