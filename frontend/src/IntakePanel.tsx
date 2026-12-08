import { useEffect, useState } from 'react'
import type { IntakeInfo, NoteReading, SupplierRef } from './types'
import { clock, getIntakeInfo, readNote } from './api'
import { useDictation } from './useDictation'
import { useReadBack } from './useReadBack'

/** What an action returns: true once the server accepted it, false if it was refused or failed (the note is then kept, spec 118 rule 2). */
type Done = boolean | Promise<boolean>

interface Props {
  busy: boolean
  /** The reading was confirmed: open the stall for this job and part. */
  onMissing: (roId: string, partId: string) => Done
  /** The reading was confirmed: a part on its way will arrive at a new time. */
  onLate: (roId: string, partId: string, arrives: number, ref: SupplierRef) => Done
  /** The reading was confirmed: the source said yes, or the part is here. */
  onAnswer: (roId: string, partId: string, answer: 'confirmed' | 'received', ref: SupplierRef) => Done
  /** The reading was confirmed: the source cannot supply the part. */
  onCannotSupply: (roId: string, partId: string, ref: SupplierRef) => Done
  /** The question above the box, and its example. Each role asks in its own words. */
  label?: string; placeholder?: string
  /** The readings this role acts on. Any other reading is shown with `notYours` instead of a yes button. */
  accept?: NoteReading['kind'][]; notYours?: string
  /** This role's wording for the yes button, by kind of reading. */
  yes?: Partial<Record<NoteReading['kind'], string>>
  /** Set when nothing can be reported right now, with the reason. */
  paused?: string | null
  /** The technician using this screen. Sent with each note, and named on the confirm card when the reading is for someone else's job (spec 124). */
  speaker?: string
  /** Send a note that could not be read to the service manager as it is (spec 140 rule 1). Only a technician's box offers it. */
  onNote?: (text: string) => Done
  /** What to do about a note that could not be read, in this role's words. */
  help?: string
}

const YES: Record<NoteReading['kind'], string> = {
  missing_part: 'Yes, show the options', late_part: 'Yes, check the plan', confirmed: 'Yes, record it',
  received: 'Yes, record it', cannot_supply: 'Yes, see other sources', unclear: '',
}

/** The reading as a sentence to say aloud, with the repair order digit by digit (spec 120 rule 6). */
function aloud(r: NoteReading): string {
  if (r.kind === 'unclear') return `I could not read that. ${r.why_unclear ?? ''} Nothing was opened.`
  const order = `R O ${r.ro_id!.replace('RO-', '').split('').join(' ')}`
  return `${order}, ${r.description}. ${understood(r)}. Is that right?`
}

/** One line on what the note was understood to say. */
function understood(r: NoteReading): string {
  const part = r.part_name!, from = r.source_name
  switch (r.kind) {
    case 'late_part': return `${part}${from ? ` from ${from}` : ''} will now arrive at ${clock(r.arrives_min!)}`
    case 'confirmed': return `${from} confirmed the ${part.toLowerCase()}`
    case 'received': return `The ${part.toLowerCase()} from ${from} is here`
    case 'cannot_supply': return `${from} cannot supply the ${part.toLowerCase()}`
    default: return `${part} is missing or wrong`
  }
}

/** A technician's note goes in, a reading comes out, and a person confirms it before anything else happens. */
const MicIcon = () => (
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
)

export function IntakePanel({ busy, onMissing, onLate, onAnswer, onCannotSupply, label, placeholder, accept, notYours, yes, paused, speaker, onNote, help }: Props) {
  const [text, setText] = useState('')
  const [reading, setReading] = useState<NoteReading | null>(null)
  const [info, setInfo] = useState<IntakeInfo | null>(null)
  const [working, setWorking] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    getIntakeInfo().then((i) => { if (alive) setInfo(i) }).catch(() => { /* the box still works without the score line */ })
    return () => { alive = false }
  }, [])

  const voice = useReadBack()
  /** Read a note. One that was spoken is answered aloud as well (spec 120 rule 6). */
  const read = (note: string, wasSpoken: boolean) => {
    setWorking(true); setProblem(null); setReading(null)
    readNote(note.trim(), speaker)
      .then((r) => { setReading(r); if (wasSpoken) voice.say(aloud(r)) })
      .catch((e: unknown) => setProblem(e instanceof Error ? e.message : 'Could not read the note'))
      .finally(() => setWorking(false))
  }
  const clear = () => { setReading(null); setText(''); voice.stop() }
  // A spoken note is read as soon as the person stops speaking: no second button for busy hands.
  const mic = useDictation(
    (heard) => { setText(heard.slice(0, 600)); setReading(null) },
    (heard) => read(heard.slice(0, 600), true),
  )
  const mine = !reading || reading.kind === 'unclear' || !accept || accept.includes(reading.kind)

  return (
    <section className="intake" aria-label="Read a note">
      <div className="intake-in">
        <label htmlFor="note">{label ?? 'What did the technician or the source say?'}</label>
        <textarea id="note" rows={2} maxLength={600} value={text} disabled={busy || working}
          placeholder={mic.listening ? 'Listening…' : placeholder ?? 'For example: 1013 wp off, gskt kit in bin is for the 2.0 not 2.5t'}
          onChange={(e) => { setText(e.target.value); setReading(null) }} />
        <div className="intake-foot">
          <p className="muted small">{info?.sends_notes_out && 'Read by AI. Phone numbers, emails and VINs are removed first.'}</p>
          <div className="intake-buttons">
            {mic.supported && (
              <button type="button" className={`ghost mic ${mic.listening ? 'on' : ''}`} aria-pressed={mic.listening} disabled={busy || working} onClick={mic.toggle} title="Uses this browser’s own speech service">
                <MicIcon /> {mic.listening ? 'Stop' : 'Speak'}
              </button>
            )}
            <button type="button" className="primary" disabled={busy || working || text.trim().length === 0} onClick={() => read(text, false)}>
              {working ? 'Reading…' : 'Read the note'}
            </button>
          </div>
        </div>
      </div>
      {mic.supported && (mic.problem || voice.supported) && (
        <p className="muted small mic-note">
          {mic.problem}
          {voice.supported && <label className="readback"><input type="checkbox" checked={voice.on} onChange={voice.toggle} /> Read it back aloud</label>}
        </p>
      )}
      {problem && <p className="error" role="alert">{problem}</p>}
      {reading && (
        <div className={`reading ${reading.kind === 'unclear' ? 'unclear' : ''}`} role="status">
          {reading.kind === 'unclear' ? (
            <>
              <p className="eyebrow alert">{reading.refused ? 'Not a note about a job' : 'Could not read this note'}</p>
              <p>{reading.why_unclear}</p>
              {info?.sends_notes_out && reading.read_by === 'rules' && !reading.refused && (
                <p className="muted small">The AI reader did not answer, so the built-in rules read this note. Trying again in a moment may read it better.</p>
              )}
              {reading.refused ? (
                <>
                  <p className="muted small">Nothing was reported and nothing was sent.</p>
                  <div className="actions">
                    <button type="button" className="ghost" disabled={busy} onClick={() => { setReading(null); voice.stop() }}>Close</button>
                  </div>
                </>
              ) : onNote ? (
                <>
                  <p className="muted small">Nothing was reported. Say it another way, or send your words to the service manager as they are.</p>
                  <div className="actions">
                    <button type="button" className="ghost" disabled={busy} onClick={() => { setReading(null); voice.stop() }}>Close</button>
                    <button type="button" className="primary" disabled={busy || text.trim().length === 0} onClick={async () => {
                      setProblem(null)
                      try {
                        if (await onNote(text.trim())) clear()
                        else setProblem('The note was not sent. It is still here.')
                      } catch (e) {
                        setProblem(e instanceof Error ? e.message : 'Could not send the note')
                      }
                    }}>Send to the service manager</button>
                  </div>
                </>
              ) : <p className="muted small">{help ?? 'Nothing was opened. Pick the job on the board, or say it another way.'}</p>}
            </>
          ) : (
            <>
              <p className="eyebrow">Is this right?</p>
              <p className="understood">
                <strong>{reading.ro_id}</strong> · {reading.description} · {reading.vehicle}<br />
                <strong>{understood(reading)}</strong>
              </p>
              <p className="muted small">From the words “{reading.quote}”.</p>
              {speaker && reading.technician && reading.technician !== speaker && (
                <p className="fallback">This is {reading.technician}’s job, not yours. Check it is the one you mean before sending.</p>
              )}
              {!mine && <p className="fallback">{notYours}</p>}
              {mine && paused && <p className="fallback">{paused}</p>}
              <div className="actions">
                <button type="button" className="ghost" disabled={busy} onClick={() => { setReading(null); voice.stop() }}>{mine ? 'No, that is wrong' : 'Close'}</button>
                {mine && !paused && <button type="button" className="primary" disabled={busy} onClick={async () => {
                  const ro = reading.ro_id!, part = reading.part_id!
                  const ref = reading.request
                  if (reading.kind !== 'missing_part' && !ref) {
                    setProblem('Read the note again to identify the current supplier request.')
                    return
                  }
                  setProblem(null)
                  try {
                    const accepted = reading.kind === 'late_part' ? await onLate(ro, part, reading.arrives_min!, ref!)
                      : reading.kind === 'confirmed' || reading.kind === 'received' ? await onAnswer(ro, part, reading.kind, ref!)
                      : reading.kind === 'cannot_supply' ? await onCannotSupply(ro, part, ref!)
                      : await onMissing(ro, part)
                    if (accepted) clear()
                    else setProblem('The action did not complete. Your note is still here.')
                  } catch (e) {
                    setProblem(e instanceof Error ? e.message : 'Could not submit the note')
                  }
                }}>{yes?.[reading.kind] ?? YES[reading.kind]}</button>}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  )
}
