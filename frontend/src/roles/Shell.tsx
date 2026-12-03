import { useState } from 'react'
import type { ReactNode } from 'react'
import './shell.css'
import type { Journey, RolesNow } from '../types'
import { Logo } from '../Logo'
import { ThemeToggle } from '../theme'
import { Icon } from './Icon'
import { ShareDay } from './ShareDay'
import { ROLES, roleOf, waitingOn } from './roleInfo'
import type { Role } from './roleInfo'

const PANEL = 'sb-panel'
const STEPS: { n: 1 | 2 | 3 | 4; label: string; role: Role }[] = [
  { n: 1, label: 'Report', role: 'technician' }, { n: 2, label: 'Decide', role: 'manager' },
  { n: 3, label: 'Get the part', role: 'parts' }, { n: 4, label: 'Back to work', role: 'technician' },
]

interface Props {
  role: Role
  store: string
  now: RolesNow | null
  /** The technician chosen on the technician screen (for the technician's number in the rail). */
  me?: string
  /** Controls for the top bar, such as the clock. */
  actions?: ReactNode
  /** What waits on this role, with the buttons that do it. */
  panel: ReactNode
  children: ReactNode
}

/** Every role screen: the top bar, the rail of the three roles, this role's panel, and the work (spec 122 rules 1 to 4, 13, 14). */
export function Shell({ role, store, now, me, actions, panel, children }: Props) {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(PANEL) !== 'closed' } catch { return true } })
  const toggle = () => { const next = !open; setOpen(next); try { localStorage.setItem(PANEL, next ? 'open' : 'closed') } catch { /* this visit only */ } }
  const r = roleOf(role)

  return (
    <div className="app">
      <header className="top">
        <a href="/" className="brand brand-link" aria-label="StallBreaker home">
          <Logo size={32} />
          <div>
            <h1>StallBreaker</h1>
            <p>{store} · {r.name.toLowerCase()} · simulated data</p>
          </div>
        </a>
        <div className="top-actions">{actions}<ShareDay /><ThemeToggle /></div>
      </header>
      <div className={`shell ${open ? '' : 'collapsed'}`}>
        <nav className="rail" aria-label="Roles">
          <ul>
            {ROLES.map((x) => {
              const items = waitingOn(now, x.id, me)
              const here = x.id === role
              return (
                <li key={x.id} className={here ? 'here' : ''}>
                  <a href={`/demo/${x.id}`} aria-current={here ? 'page' : undefined}
                    aria-label={`${x.name}${items.length ? `, ${items.length} waiting` : ''}`}>
                    <span className="rail-icon"><Icon name={x.id} />{items.length > 0 && <span className="rail-count" aria-hidden="true">{items.length}</span>}</span>
                    <span className="rail-name">{x.short}</span>
                  </a>
                  <div className="rail-card" aria-hidden="true">
                    <strong>{x.name}</strong>
                    <span className="rail-card-job">{x.job}</span>
                    <span className="rail-card-now">{items.length ? items[0].text : 'Nothing waits on this role right now.'}</span>
                    {items.length > 1 && <span className="rail-card-more">and {items.length - 1} more</span>}
                    <span className="rail-card-go">{here ? 'You are here' : `Switch to ${x.name.toLowerCase()}`}</span>
                  </div>
                </li>
              )
            })}
          </ul>
          <button type="button" className="rail-toggle" onClick={toggle} aria-expanded={open} aria-controls="role-panel"
            title={open ? 'Hide the panel' : 'Show the panel'}>
            <span className={open ? '' : 'flip'}><Icon name="collapse" size={18} /></span>
            <span className="visually-hidden">{open ? 'Hide the panel' : 'Show the panel'}</span>
          </button>
        </nav>
        {/* Hidden by CSS when collapsed on a wide screen; on a phone it always shows (rule 14). */}
        <aside className="role-panel" id="role-panel" aria-label={`${r.name}: what waits on you`}>
          <header className="role-panel-head">
            <span className="role-panel-icon"><Icon name={role} size={20} /></span>
            <div><h2>{r.name}</h2><p>{r.job}</p></div>
          </header>
          {panel}
          <details className="role-does">
            <summary>What this role does</summary>
            <p className="role-does-h">You can</p>
            <ul>{r.can.map((c) => <li key={c}>{c}</li>)}</ul>
            <p className="role-does-h">Not yours</p>
            <ul>{r.notYours.map((c) => <li key={c}>{c}</li>)}</ul>
          </details>
        </aside>
        <main className="work">
          {now && <JourneyStrip journey={now.journey} role={role} me={me} />}
          {children}
        </main>
      </div>
    </div>
  )
}

/** Where the stalled job is between the three roles, and whose turn it is (spec 122 rules 9, 10). */
function JourneyStrip({ journey, role, me }: { journey: Journey; role: Role; me?: string }) {
  const step = journey.step
  const owner = journey.owner ? roleOf(journey.owner) : null
  // On the technician's screen it is only the turn of the technician whose job it is (spec 127 rule 5).
  const someoneElse = role === 'technician' && !!me && !!journey.technician && journey.technician !== me
  return (
    <section className={`journey ${step ? '' : 'calm'}`} aria-label="Whose turn it is">
      <ol className="journey-steps">
        {STEPS.map((s) => {
          const state = step === null ? 'idle' : s.n < step ? 'done' : s.n === step ? 'current' : 'next'
          return (
            <li key={s.n} className={`step-${state}`} aria-current={state === 'current' ? 'step' : undefined}>
              <span className="journey-mark">{state === 'done' ? <Icon name="check" size={14} /> : s.n}</span>
              <span className="journey-label">{s.label}<small>{roleOf(s.role).name}</small></span>
            </li>
          )
        })}
      </ol>
      <p className="journey-says">
        {journey.ro_id && <strong>{journey.ro_id} · {journey.part_name}. </strong>}
        {journey.says}
        {owner && journey.owner !== role && <> <a href={`/demo/${owner.id}`}>Go to the {owner.name.toLowerCase()} <span aria-hidden="true">→</span></a></>}
        {owner && journey.owner === role && !someoneElse && <span className="journey-you"> Your turn.</span>}
        {owner && journey.owner === role && someoneElse && <> It is {journey.technician}’s to do, not yours.</>}
      </p>
    </section>
  )
}

/** One thing waiting on this role, with its buttons. */
export function TodoCard({ tag, title, text, tone = 'warn', first = false, children }: {
  tag: string; title: string; text: string; tone?: 'warn' | 'bad' | 'ok' | 'calm'; first?: boolean; children?: ReactNode
}) {
  return (
    <li className={`todo ${tone} ${first ? 'first' : ''}`}>
      <span className="todo-tag">{first ? `Do now · ${tag}` : tag}</span>
      <strong>{title}</strong>
      <span className="todo-text">{text}</span>
      {children && <div className="todo-actions">{children}</div>}
    </li>
  )
}
