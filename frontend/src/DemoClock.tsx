import { useState } from 'react'
import type { Day } from './types'
import { clock } from './api'

/** The service manager's demo controls: move the shop's clock, or start the day again (spec 130 rule 10). */
export function DemoClock({ day, busy, locked, onClock, onReset }: {
  day: Day; busy: boolean
  /** A decision is open: the clock waits for it. */
  locked: boolean
  onClock: (min: number) => void; onReset: () => void
}) {
  // Reset clears the whole day, so it asks once more first (spec 145 rule 5). The question stays until it is answered (spec 147 rule 7).
  const [asking, setAsking] = useState(false)
  // The handle moves freely and the time is sent once, when it is let go (spec 153 rule 9).
  const [drag, setDrag] = useState<number | null>(null)
  const shown = drag ?? day.now_min
  const commit = () => { if (drag !== null && drag !== day.now_min) onClock(drag); setDrag(null) }
  return (
    <div className="clock">
      <label htmlFor="clock">Time of day <strong className="mono">{clock(shown)}</strong></label>
      <input id="clock" type="range" min={0} max={day.horizon_min} step={15} value={shown} disabled={busy || locked}
        onChange={(e) => setDrag(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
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
