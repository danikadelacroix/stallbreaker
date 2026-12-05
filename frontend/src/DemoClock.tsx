import type { Day } from './types'
import { clock } from './api'

/** The service manager's demo controls: move the shop's clock, or start the day again (spec 130 rule 10). */
export function DemoClock({ day, busy, locked, onClock, onReset }: {
  day: Day; busy: boolean
  /** A decision is open: the clock waits for it. */
  locked: boolean
  onClock: (min: number) => void; onReset: () => void
}) {
  return (
    <div className="clock">
      <label htmlFor="clock">Time of day <strong className="mono">{clock(day.now_min)}</strong></label>
      <input id="clock" type="range" min={0} max={day.horizon_min} step={15} value={day.now_min} disabled={busy || locked}
        onChange={(e) => onClock(Number(e.target.value))} />
      <button type="button" disabled={busy} onClick={onReset}>{busy ? 'Working…' : 'Reset day'}</button>
    </div>
  )
}
