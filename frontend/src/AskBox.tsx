import { useState } from 'react'
import type { FormEvent } from 'react'
import { askStallBreaker } from './api'
import type { AskAnswer } from './api'
import { useDictation } from './useDictation'

const MicIcon = () => (
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
)

const TRY = ['How is the day going?', 'Which promises are at risk?', 'What parts are coming in?']

/** Ask StallBreaker about the day in plain words, typed or spoken (spec 157). */
export function AskBox({ onPlans }: { onPlans: () => void }) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<AskAnswer | null>(null)
  const [asked, setAsked] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const send = (q: string) => {
    const text = q.trim()
    if (!text) return
    setBusy(true); setError(''); setAsked(text)
    askStallBreaker(text).then((a) => { setAnswer(a); setQuestion(''); if (a.proposal_id) onPlans() })
      .catch((e: unknown) => { setAnswer(null); setError(e instanceof Error ? e.message : String(e)) }).finally(() => setBusy(false))
  }
  const mic = useDictation(setQuestion, send)
  const submit = (e: FormEvent) => { e.preventDefault(); send(question) }
  return (
    <section className="td-card ask" aria-label="Ask StallBreaker">
      <form className="ask-row" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="ask-q">Ask StallBreaker</label>
        <input id="ask-q" value={question} maxLength={300} placeholder="Ask StallBreaker about today" onChange={(e) => setQuestion(e.target.value)} disabled={busy} />
        {mic.supported && (
          <button type="button" className={`ghost ask-mic ${mic.listening ? 'on' : ''}`} aria-pressed={mic.listening} aria-label={mic.listening ? 'Stop listening' : 'Speak the question'}
            onClick={mic.toggle} disabled={busy}><MicIcon /></button>
        )}
        <button type="submit" className="primary" disabled={busy || !question.trim()}>{busy ? 'Asking…' : 'Ask'}</button>
      </form>
      {mic.problem && <p className="error">{mic.problem}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {answer ? (
        <div className="ask-answer" aria-live="polite">
          <p className="ask-q">{asked}</p>
          <p>{answer.answer}</p>
          {answer.worded_by?.startsWith('model: ') && <span className="badge plain">AI</span>}
        </div>
      ) : (
        <div className="ask-try">
          {TRY.map((t) => <button type="button" key={t} className="link" disabled={busy} onClick={() => send(t)}>{t}</button>)}
        </div>
      )}
    </section>
  )
}
