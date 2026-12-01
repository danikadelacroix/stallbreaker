import '../landing.css'
import './roles.css'
import { Wordmark } from '../Logo'
import { ThemeToggle } from '../theme'
import { Icon } from './Icon'
import { ShareDay } from './ShareDay'
import { ROLES } from './roleInfo'

/** The first screen of the demo: who are you today? (spec 116 rules 1, 2) */
export function RolePicker({ joined = false }: { joined?: boolean }) {
  return (
    <div className="lp">
      <header className="lp-nav">
        <div className="lp-wrap lp-nav-inner">
          <a href="/" className="lp-home" aria-label="StallBreaker home"><Wordmark /></a>
          <div className="lp-nav-actions"><ShareDay /><ThemeToggle /></div>
        </div>
      </header>
      <main>
        <section className="lp-wrap picker">
          <p className="lp-kicker"><span className="lp-dot" aria-hidden="true" />Main Street · a simulated dealership · 10:30</p>
          {joined && <p className="notice" role="status">You joined a shared day. Pick who you are on this device: what you do here shows on the other device within a few seconds.</p>}
          <h1>Who are you today?</h1>
          <p className="lp-lead">Three people handle a stalled job. Pick one to see the day from where they stand. You can switch at any time, and all three share the same day.</p>
          <ol className="picker-roles">
            {ROLES.map((r, i) => (
              <li key={r.id}>
                <a href={`/demo/${r.id}`}>
                  <span className="picker-icon"><Icon name={r.id} size={24} /></span>
                  <span className="lp-step-no">{String(i + 1).padStart(2, '0')} · {r.verb}</span>
                  <strong>{r.name}</strong>
                  <span className="picker-does">{r.does}</span>
                  <span className="picker-go">Continue as {r.name.toLowerCase()} <span aria-hidden="true">→</span></span>
                </a>
              </li>
            ))}
          </ol>
          <p className="lp-note">New here? Follow the work: start as the technician and report the missing part, then switch to the service manager to approve a plan, then the parts counter to follow the order. These are demo roles: there is no sign-in. This demo day is yours alone: other visitors get their own, and it stays as you left it.</p>
        </section>
      </main>
    </div>
  )
}
