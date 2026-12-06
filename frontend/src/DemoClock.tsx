import { useEffect, useState } from 'react'
import type { Day } from './types'
import { clock } from './api'

/** The service manager's demo controls: move the shop's clock, or start the day again (spec 130 rule 10). */
export function DemoClock({ day, busy, locked, onClock, onReset }: {
  day: Day; busy: boolean
  /** A decision is open: the clock waits for it. */
  locked: boolean
  onClock: (min: number) => void; onReset: () => void
}) {
  // Reset clears the whole day, so it asks once more first (spec 145 rule 5). The question goes away by itself.
  const [asking, setAsking] = useState(false)
  useEffect(() => {
    if (!asking) return
    const t = window.setTimeout(() => setAsking(false), 6000)
    return () => window.clearTimeout(t)
  }, [asking])
  return (
    <div className="clock">
      <label htmlFor="clock">Time of day <strong className="mono">{clock(day.now_min)}</strong></label>
      <input id="clock" type="range" min={0} max={day.horizon_min} step={15} value={day.now_min} disabled={busy || locked}
        onChange={(e) => onClock(Number(e.target.value))} />
      {asking ? (
        <span className="clock-ask" role="group" aria-label="Clear today and start again?">
          <span>Clear today and start again?</span>
          <button type="button" className="danger" disabled={busy} onClick={() => { setAsking(false); onReset() }}>Yes, reset</button>
          <button type="button" onClick={() => setAsking(false)}>Keep it</button>
        </span>
      ) : <button type="button" disabled={busy} onClick={() => setAsking(true)}>{busy ? 'Working…' : 'Reset day'}</button>}
    </div>
  )
}
