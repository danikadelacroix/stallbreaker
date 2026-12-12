import { useCallback, useEffect, useState } from 'react'
import './customer.css'
import { Logo } from './Logo'
import { clock } from './api'
import { usePoll } from './usePoll'

/** What a customer sees of their own car (spec 156 rule 2). */
interface CarPage {
  shop: string; customer: string; vehicle: string; ro_id: string; job: string
  stage: 'checked_in' | 'waiting_for_part' | 'in_work' | 'ready'
  now_min: number; promise_min: number; ready_min: number | null; tomorrow: boolean
  messages: { at_min: number; text: string }[]
  can_answer_delay: boolean
  replies: { at_min: number; answer: 'fine' | 'tomorrow' | 'call' | 'yes' | 'no' }[]
  asks: { id: number; text: string; at_min: number; answer: 'yes' | 'no' | null }[]
}

const STEPS: { stage: CarPage['stage']; label: string }[] = [
  { stage: 'checked_in', label: 'Checked in' }, { stage: 'waiting_for_part', label: 'Part on its way' },
  { stage: 'in_work', label: 'Being worked on' }, { stage: 'ready', label: 'Ready' },
]
const SAID = { fine: 'The new time is fine.', tomorrow: 'I’ll collect it tomorrow.', call: 'Please call me.', yes: 'Yes, go ahead.', no: 'No, thank you.' } as const

/** The customer's own page, opened from the private link the service desk gave them (spec 156). No sign-in. */
export function CustomerPage({ token }: { token: string }) {
  // The link carries nothing but the token: the server knows which day and shop it belongs to (spec 156 rule 2).
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const [car, setCar] = useState<CarPage | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const ask = useCallback(async (path: string, body?: unknown) => {
    const res = await fetch(`/api/c/${token}${path}`, body === undefined ? { headers } : { method: 'POST', headers, body: JSON.stringify(body) })
    const json = await res.json().catch(() => null)
    if (!res.ok) throw new Error(json && typeof json.detail === 'string' ? json.detail : 'No answer from the shop just now. Try again in a moment.')
    return json as CarPage
  }, [token])  // eslint-disable-line react-hooks/exhaustive-deps -- the link does not change while the page is open
  const load = useCallback(() => ask('').then((c) => { setCar(c); setError('') }).catch((e: Error) => setError(e.message)), [ask])
  useEffect(() => { void load() }, [load])
  usePoll(load, 8000)
  const send = (path: string, body: unknown) => {
    setBusy(true)
    ask(path, body).then(setCar).catch((e: Error) => setError(e.message)).finally(() => setBusy(false))
  }

  if (!car) {
    return <main className="cp"><p className={error ? 'cp-error' : 'cp-muted'} role={error ? 'alert' : undefined}>{error || 'Loading your car…'}</p></main>
  }
  const at = STEPS.findIndex((s) => s.stage === car.stage)
  const steps = car.stage === 'waiting_for_part' ? STEPS : STEPS.filter((s) => s.stage !== 'waiting_for_part')
  const late = car.ready_min !== null && car.ready_min > car.promise_min && !car.tomorrow
  return (
    <main className="cp">
      <header className="cp-top"><Logo size={26} /><span>{car.shop}</span><span className="cp-ro mono">{car.ro_id}</span></header>
      <section className="cp-card">
        <p className="cp-hi">Hi {car.customer},</p>
        <h1>{car.stage === 'ready' ? 'Your car is ready.' : car.tomorrow ? 'Your car will be ready tomorrow.' : `Ready by ${clock(car.ready_min ?? car.promise_min)}`}</h1>
        <p className="cp-car">{car.vehicle} · {car.job}</p>
        {car.stage !== 'ready' && !car.tomorrow && (
          <p className={`cp-promise ${late ? 'late' : ''}`}>{late ? `We promised ${clock(car.promise_min)}. We’re sorry it will be later.` : `On time for ${clock(car.promise_min)}, as promised.`}</p>
        )}
        <ol className="cp-steps" aria-label="Where your car is">
          {steps.map((s) => {
            const n = STEPS.findIndex((x) => x.stage === s.stage)
            return <li key={s.stage} className={n < at ? 'cp-done' : n === at ? 'cp-now' : ''} aria-current={n === at ? 'step' : undefined}>{s.label}</li>
          })}
        </ol>
      </section>

      {car.asks.filter((a) => a.answer === null).map((a) => (
        <section className="cp-card cp-ask" key={a.id}>
          <h2>Your OK is needed</h2>
          <p>{a.text}</p>
          <div className="cp-acts">
            <button type="button" className="primary" disabled={busy} onClick={() => send(`/asks/${a.id}`, { yes: true })}>Yes, go ahead</button>
            <button type="button" className="ghost" disabled={busy} onClick={() => send(`/asks/${a.id}`, { yes: false })}>No, thank you</button>
          </div>
        </section>
      ))}

      {car.messages.length > 0 && (
        <section className="cp-card">
          <h2>From the service desk</h2>
          <ul className="cp-msgs">
            {[...car.messages].reverse().map((m, i) => <li key={i}><time className="mono">{clock(m.at_min)}</time><p>{m.text}</p></li>)}
          </ul>
          {car.can_answer_delay && (
            <div className="cp-acts">
              <button type="button" className="primary" disabled={busy} onClick={() => send('/reply', { answer: 'fine' })}>That’s fine</button>
              <button type="button" className="ghost" disabled={busy} onClick={() => send('/reply', { answer: 'tomorrow' })}>I’ll collect it tomorrow</button>
              <button type="button" className="ghost" disabled={busy} onClick={() => send('/reply', { answer: 'call' })}>Please call me</button>
            </div>
          )}
        </section>
      )}

      {(car.replies.length > 0 || car.asks.some((a) => a.answer)) && (
        <section className="cp-card">
          <h2>What you told us</h2>
          <ul className="cp-msgs">
            {car.asks.filter((a) => a.answer).map((a) => <li key={`a${a.id}`}><p>{a.text}</p><p className="cp-said">{SAID[a.answer!]}</p></li>)}
            {car.replies.filter((r) => r.answer !== 'yes' && r.answer !== 'no').map((r, i) => <li key={i}><time className="mono">{clock(r.at_min)}</time><p className="cp-said">{SAID[r.answer]}</p></li>)}
          </ul>
        </section>
      )}
      {error && <p className="cp-error" role="alert">{error}</p>}
    </main>
  )
}
