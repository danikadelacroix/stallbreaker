import { useState } from 'react'
import type { Autonomy, Day } from './types'
import { clock, runClock, setAutonomy } from './api'

const LEVELS: { level: Autonomy; label: string }[] = [{ level: 'off', label: 'Waits to be asked' }, { level: 'plan', label: 'Prepares plans' }, { level: 'act', label: 'Acts within limits' }]
const SPEEDS: { speed: number; label: string }[] = [{ speed: 1, label: 'Real time' }, { speed: 10, label: '10×' }, { speed: 30, label: '30×' }]

/** The service manager's clock controls: let the shop's clock run or hold it, how fast, set it by hand, or start the day again
 * (spec 130 rule 10, spec 154 rule 3). */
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
  // What was just asked of the clock shows at once; the day catches up on its next refresh.
  const [asked, setAsked] = useState<{ running: boolean; speed: number } | null>(null)
  const [error, setError] = useState('')
  const live = day.clock ?? { running: false, speed: 1 }
  const run = asked && (asked.running !== live.running || asked.speed !== live.speed) ? asked : live
  const shown = drag ?? day.now_min
  const commit = () => { if (drag !== null && drag !== day.now_min) onClock(drag); setDrag(null) }
  const set = (running: boolean, speed = run.speed) => {
    setAsked({ running, speed }); setError('')
    runClock(running, speed).catch((e: unknown) => { setAsked(null); setError(e instanceof Error ? e.message : String(e)) })
  }
  // How much StallBreaker does on its own (spec 155 rule 1): shown at once, the day catches up on its next refresh.
  const [level, setLevel] = useState<Autonomy | null>(null)
  const shownLevel = level && level !== day.autonomy ? level : day.autonomy ?? 'act'
  const pick = (l: Autonomy) => {
    setLevel(l); setError('')
    setAutonomy(l).catch((e: unknown) => { setLevel(null); setError(e instanceof Error ? e.message : String(e)) })
  }
  const closed = day.now_min >= day.horizon_min
  return (
    <div className="clock">
      <label htmlFor="clock">Time of day <strong className="mono">{clock(shown)}</strong></label>
      <input id="clock" type="range" min={0} max={day.horizon_min} step={15} value={shown} disabled={busy || locked}
        onChange={(e) => setDrag(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
      <div className="clock-run" role="group" aria-label="Clock">
        <button type="button" className={run.running ? '' : 'primary'} disabled={busy || closed} aria-pressed={run.running}
          onClick={() => set(!run.running)}>{run.running ? 'Pause' : 'Run'}</button>
        {SPEEDS.map((s) => (
          <button type="button" key={s.speed} className={`clock-speed ${run.speed === s.speed ? 'on' : ''}`} aria-pressed={run.speed === s.speed}
            disabled={busy || closed} onClick={() => set(true, s.speed)}>{s.label}</button>
        ))}
      </div>
      <p className="clock-h">StallBreaker</p>
      <div className="clock-run" role="group" aria-label="What StallBreaker does on its own">
        {LEVELS.map((l) => (
          <button type="button" key={l.level} className={`clock-speed ${shownLevel === l.level ? 'on' : ''}`} aria-pressed={shownLevel === l.level}
            disabled={busy} onClick={() => pick(l.level)}>{l.label}</button>
        ))}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {asking ? (
        <span className="clock-ask" role="group" aria-label="Clear today and start again?">
          <span>Clear today and start again?</span>
          <button type="button" className="danger" disabled={busy} onClick={() => { setAsking(false); setAsked(null); onReset() }}>Yes, reset</button>
          <button type="button" onClick={() => setAsking(false)}>Keep it</button>
        </span>
      ) : <button type="button" disabled={busy} onClick={() => setAsking(true)}>{busy ? 'Working…' : 'Reset day'}</button>}
    </div>
  )
}
