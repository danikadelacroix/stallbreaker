import type { ReactNode } from 'react'
import './landing.css'
import { Logo, Wordmark } from './Logo'
import { ThemeToggle } from './theme'
import { Icon } from './roles/Icon'
import { ROLES, type Role } from './roles/roleInfo'

const Mic = () => (
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
  </svg>
)

/** Minutes after 08:00 as a share of the 08:00 to 16:00 strip. */
const at = (min: number) => `${(min / 480) * 100}%`
const span = (from: number, to: number) => ({ left: at(from), width: at(to - from) })

/** The board with the recommended plan previewed: RO-1013 moved to Bay 4 at 11:30 and RO-1024 into Bay 7. */
function Board() {
  return (
    <div className="lp-board">
      <div className="lp-board-head"><span>Bay board</span><span>Preview: fewest missed promises</span></div>
      <div className="lp-board-grid">
        <div className="lp-axis">{[8, 12, 16].map((h) => <span key={h} style={{ left: at((h - 8) * 60) }}>{String(h).padStart(2, '0')}:00</span>)}</div>
        <div className="lp-row"><span className="lp-row-label">Bay 6</span><div className="lp-track">
          <span className="lp-bar done" style={span(0, 45)}><b>1010</b></span>
          <span className="lp-bar busy" style={span(60, 170)}><b>1029</b><span className="lp-bar-text">Control arm</span></span>
          <span className="lp-bar sched" style={span(170, 250)}><b>1036</b></span>
          <span className="lp-bar sched" style={span(255, 405)}><b>1017</b><span className="lp-bar-text">Timing belt</span></span>
        </div></div>
        <div className="lp-row"><span className="lp-row-label">Bay 7</span><div className="lp-track">
          <span className="lp-bar done" style={span(0, 120)}><b>1002</b></span>
          <span className="lp-bar moved" style={span(200, 310)}><b>1024</b><span className="lp-bar-text">Control arm</span></span>
          <span className="lp-bar sched" style={span(330, 420)}><b>1040</b></span>
        </div></div>
        <div className="lp-row"><span className="lp-row-label">Bay 4</span><div className="lp-track">
          <span className="lp-bar done" style={span(0, 120)}><b>1008</b></span>
          <span className="lp-bar sched" style={span(150, 200)}><b>1039</b></span>
          <span className="lp-bar moved" style={span(210, 390)}><b>1013</b><span className="lp-bar-text">Water pump</span></span>
        </div></div>
        <span className="lp-now" style={{ left: `calc(var(--lbl) + (100% - var(--lbl)) * ${150 / 480})` }}><i>10:30</i></span>
      </div>
    </div>
  )
}

/** The service manager's screen at 10:30 on the demo day, with the first stall's plans ready (spec 128 rule 2). */
function ProductShot() {
  return (
    <a className="lp-shot" href="/demo" aria-label="Open the demo shop">
      <div className="lp-app" aria-hidden="true">
        <div className="lp-app-top">
          <span className="lp-app-brand"><Logo size={18} />Main Street</span>
          <span className="lp-app-tabs">{ROLES.map((r) => <span key={r.id} className={r.id === 'manager' ? 'on' : ''}>{r.short}</span>)}</span>
          <span className="lp-app-clock">10:30</span>
        </div>
        <div className="lp-app-body">
          <div className="lp-app-side">
            <p className="lp-app-h">Waiting on you</p>
            <div className="lp-card">
              <span className="lp-tag hot">Decide</span>
              <b>RO-1013 · Water pump gasket kit</b>
              <span>Reported missing at 10:30. Plans are ready to compare.</span>
            </div>
            <div className="lp-app-plan">
              <p className="lp-app-plan-h">Recommended plan</p>
              <dl>
                <div><dt>Source</dt><dd>Local vendor</dd></div>
                <div><dt>Arrives</dt><dd>11:30</dd></div>
                <div><dt>Promises missed</dt><dd>1</dd></div>
                <div><dt>Late minutes</dt><dd>30</dd></div>
              </dl>
              <p className="lp-app-plan-vs">No re-plan: 2 missed, 375 min late</p>
              <span className="lp-btn-pic">Approve plan</span>
            </div>
          </div>
          <Board />
        </div>
      </div>
    </a>
  )
}

/** A screen's top line: whose screen it is, and the clock. */
const ScreenTop = ({ role, time }: { role: Role; time?: string }) => (
  <p className="lp-scr-top"><span><Icon name={role} size={15} />{ROLES.find((r) => r.id === role)!.name}</span>{time && <span className="mono">{time}</span>}</p>
)

/** The technician says what is missing; the reading comes back to confirm (IntakePanel's own words). */
function TechnicianScreen() {
  return (
    <div className="lp-scr phone">
      <ScreenTop role="technician" time="10:30" />
      <div className="lp-card plain">
        <span className="lp-eyebrow-pic">Pooja’s next job</span>
        <b>RO-1013 · Water pump replacement</b>
        <span className="mono">Bay 7 · 10:30</span>
      </div>
      <p className="lp-bubble"><Mic />“1013 no gasket kit”</p>
      <div className="lp-card">
        <span className="lp-eyebrow-pic">Is this right?</span>
        <span className="lp-strong">Water pump gasket kit is missing or wrong</span>
        <span>From the words “no gasket kit”.</span>
        <span className="lp-btn-pic">Yes, send to the service manager</span>
      </div>
    </div>
  )
}

/** The four sources for RO-1013 with the recommended plan's result. */
function ManagerScreen() {
  const sources = [
    { name: 'Sister store North', when: '11:10 · $15', tag: <span className="lp-tag bad">Unsafe to lend</span> },
    { name: 'Local vendor', when: '11:30 · $85', tag: <span className="lp-tag hot">Recommended</span>, on: true },
    { name: 'Sister store East', when: '12:20 · $15' },
    { name: 'OEM depot', when: '14:30 · $0' },
  ]
  return (
    <div className="lp-scr">
      <ScreenTop role="manager" time="10:30" />
      <ul className="lp-sources">
        {sources.map((s) => (
          <li key={s.name} className={s.on ? 'on' : ''}>
            <span><b>{s.name}</b><span className="mono">{s.when}</span></span>{s.tag}
          </li>
        ))}
      </ul>
      <p className="lp-result"><b className="mono">1</b> promise missed <span>instead of 2</span></p>
      <span className="lp-btn-pic">Approve plan</span>
    </div>
  )
}

/** The ordered part on its way, and the parts to order ahead. */
function PartsScreen() {
  return (
    <div className="lp-scr">
      <ScreenTop role="parts" />
      <div className="lp-card plain">
        <b>RO-1013 · Water pump gasket kit</b>
        <span className="mono">Local vendor · arriving 11:30</span>
        <ol className="lp-states"><li className="done">Requested</li><li className="done">Confirmed</li><li>Here</li></ol>
        <span className="lp-btn-pic ghost">It is here</span>
      </div>
      <div className="lp-card plain">
        <span className="lp-tag ok">Order ahead</span>
        <b>3 parts for later jobs</b>
        <span className="lp-btn-pic">Order all 3 ($45)</span>
      </div>
    </div>
  )
}

const STEPS: { role: Role; title: string; line: string; screen: ReactNode }[] = [
  { role: 'technician', title: 'Report it', line: 'Say it or type it, in shop words.', screen: <TechnicianScreen /> },
  { role: 'manager', title: 'Approve the best plan', line: 'Every source and every bay, usually planned in under a second.', screen: <ManagerScreen /> },
  { role: 'parts', title: 'Follow it in', line: 'From requested to here, and when to chase.', screen: <PartsScreen /> },
]

/** The front page: the product in pictures, and how to start (specs 115, 128). */
export function Landing() {
  return (
    <div className="lp">
      <header className="lp-nav">
        <div className="lp-wrap lp-nav-inner">
          <a href="/" className="lp-home" aria-label="StallBreaker home"><Wordmark /></a>
          <nav className="lp-links" aria-label="Sections">
            <a href="#how">How it works</a>
            <a href="#start">Get started</a>
          </nav>
          <div className="lp-nav-actions">
            <ThemeToggle />
            <a className="lp-btn primary small" href="/demo"><span className="lp-long">Open the demo shop</span><span className="lp-short">Open demo</span></a>
          </div>
        </div>
      </header>

      <main>
        <section className="lp-hero">
          <div className="lp-wrap lp-hero-grid">
            <div className="lp-hero-copy">
              <p className="lp-eyebrow">For dealership service departments</p>
              <h1>Keep the service day moving when a part goes missing.</h1>
              <p className="lp-lead">The technician reports the missing part, StallBreaker re-plans every bay around it, and the service manager approves.</p>
              <div className="lp-cta">
                <a className="lp-btn primary" href="/demo">Open the demo shop <span aria-hidden="true">→</span></a>
              </div>
            </div>
            <ProductShot />
          </div>
        </section>

        <section className="lp-section lp-alt" id="how" aria-labelledby="how-title">
          <div className="lp-wrap">
            <h2 id="how-title" className="lp-h2">From missing part to new plan</h2>
            <ol className="lp-steps">
              {STEPS.map((s, i) => (
                <li key={s.role}>
                  <a className="lp-screen" href={`/demo/${s.role}`} aria-label={`${s.title}: open the ${ROLES.find((r) => r.id === s.role)!.name.toLowerCase()}'s screen in the demo`}>
                    <span aria-hidden="true">{s.screen}</span>
                  </a>
                  <p className="lp-step-title"><span className="lp-num">{i + 1}</span>{s.title}</p>
                  <p className="lp-step-line">{s.line}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="lp-section" id="start" aria-labelledby="start-title">
          <div className="lp-wrap">
            <h2 id="start-title" className="lp-h2">Start in the demo shop in a minute</h2>
            <p className="lp-sub">Nothing to install and no account to make.</p>
            <ol className="lp-start">
              <li>
                <h3>Open the demo shop</h3>
                <p>Main Street is set up for you: 10 bays, 10 technicians and 40 repair orders, at 10:30 in the morning.</p>
              </li>
              <li>
                <h3>Choose your role</h3>
                <p>Start as the technician to report the first stall. Switch roles at any time.</p>
              </li>
              <li>
                <h3>Bring a teammate</h3>
                <p>Open the same day on a phone with “Use another device”, and each person takes a role.</p>
              </li>
            </ol>
            <div className="lp-cta">
              <a className="lp-btn primary" href="/demo">Open the demo shop <span aria-hidden="true">→</span></a>
              <a className="lp-btn ghost" href="/demo/technician">Start as the technician</a>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap">
          <div className="lp-footer-grid">
            <div className="lp-footer-brand">
              <Wordmark size={24} />
              <p>Re-planning for dealership service departments when a part goes missing.</p>
            </div>
            <nav aria-label="Demo shop">
              <h4>Demo shop</h4>
              <a href="/demo">Choose a role</a>{ROLES.map((r) => <a key={r.id} href={`/demo/${r.id}`}>{r.name}</a>)}
            </nav>
            <nav aria-label="Project">
              <h4>Project</h4>
              <a href="https://github.com/danikadelacroix/stallbreaker">Source on GitHub</a>
              <a href="https://github.com/danikadelacroix/stallbreaker/tree/main/docs/specs">Specs</a>
            </nav>
          </div>
          <p className="lp-footer-note">All shop data is simulated; part demand history is real (Monash car parts dataset). Not connected to any dealer system. Built for Tekion’s Tek Qubit 2026.</p>
        </div>
      </footer>
    </div>
  )
}
