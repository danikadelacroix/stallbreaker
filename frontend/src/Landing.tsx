import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import './landing.css'
import { Logo, Wordmark } from './Logo'
import { ThemeToggle } from './theme'
import { Icon } from './roles/Icon'
import { ROLES, type Role } from './roles/roleInfo'

const NAME: Record<Role, string> = { technician: 'Technician', manager: 'Service manager', parts: 'Parts counter' }

/** Small line drawings for the product section. */
function Glyph({ name }: { name: 'note' | 'sources' | 'plan' | 'parts' | 'message' | 'log' }) {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {name === 'note' && <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" /></>}
      {name === 'sources' && <><path d="M4 6h10M4 12h16M4 18h7" /><circle cx="18" cy="6" r="2" /><circle cx="15" cy="18" r="2" /></>}
      {name === 'plan' && <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 9h18M7 13h5M10 16.5h7" /></>}
      {name === 'parts' && <><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7" /><circle cx="7" cy="17.5" r="1.8" /><circle cx="17" cy="17.5" r="1.8" /></>}
      {name === 'message' && <path d="M4 5h16v11H9l-5 4z" />}
      {name === 'log' && <><path d="M6 3h9l4 4v14H6z" /><path d="M9.5 11h6M9.5 14.5h6M9.5 18h3.5" /></>}
    </svg>
  )
}

/** What StallBreaker does, as parts of one workspace (spec 128 rule 3). */
const PRODUCT = [
  { glyph: 'note', title: 'Reads the technician’s note', who: 'technician',
    text: 'Typed or spoken, in shop shorthand. It quotes the words it relied on and saves nothing until the technician confirms.' },
  { glyph: 'sources', title: 'Compares every source', who: 'manager',
    text: 'Sister stores, the local vendor and the OEM depot, each with arrival time and cost. A sister store that would likely run short is marked unsafe to borrow from.' },
  { glyph: 'plan', title: 'Re-plans the whole day', who: 'manager',
    text: 'It picks the source and moves the other jobs together, so the fewest customer promises are missed. Each plan says whether it is proven best.' },
  { glyph: 'parts', title: 'Follows up on ordered parts', who: 'parts',
    text: 'Every part as requested, confirmed or here. The parts counter sees when to chase a source and the last moment to switch.' },
  { glyph: 'message', title: 'Drafts the customer’s new time', who: 'manager',
    text: 'When a car will be ready later than promised, it writes the message in plain words for the service manager to pass on.' },
  { glyph: 'log', title: 'Keeps a decision log', who: 'manager',
    text: 'Every approved plan, with what it traded off and anything still to do by hand.' },
] as const

/** Who can do what, as each role's screen allows today (spec 128 rule 5). A string is a "yes, but only this". */
const CAN: { what: string; who: Record<Role, boolean | string> }[] = [
  { what: 'See the day', who: { technician: 'Their own jobs', manager: 'Every bay and job', parts: 'Every ordered part' } },
  { what: 'Report a missing part', who: { technician: true, manager: true, parts: true } },
  { what: 'Say a part is here', who: { technician: true, manager: true, parts: true } },
  { what: 'Record what a source said', who: { technician: false, manager: true, parts: true } },
  { what: 'Order parts ahead, up to $50', who: { technician: false, manager: false, parts: true } },
  { what: 'See part costs', who: { technician: false, manager: true, parts: true } },
  { what: 'Choose a source and approve a plan', who: { technician: false, manager: true, parts: false } },
  { what: 'Tell a customer their new time', who: { technician: false, manager: true, parts: false } },
]

/** How a stall moves through the team. */
const FLOW: { who: Role | 'app'; title: string; text: string; example: string }[] = [
  { who: 'technician', title: 'Reports it', text: 'Says what is missing, the way they would tell a colleague.', example: '“1013 no gasket kit”' },
  { who: 'app', title: 'Re-plans the day', text: 'Finds every source and plans the whole day around each, usually in under a second.', example: '4 sources · 1 unsafe to lend' },
  { who: 'manager', title: 'Approves one plan', text: 'Sees what each plan trades off and what waiting would cost.', example: '1 promise missed instead of 2' },
  { who: 'parts', title: 'Follows the part in', text: 'Records what the source says and knows when to chase or switch.', example: 'Requested → confirmed → here' },
]

const CONTROL = [
  'Nothing is ordered or moved until the service manager approves.',
  'StallBreaker never contacts a supplier on its own.',
  'A note is saved only after the person confirms what was read.',
  'Every decision is logged, with what it traded off.',
  'Each visitor’s demo day is their own, and stays as they left it.',
  'The shop is simulated. The part demand behind every lending check is real.',
]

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

/** The service manager's screen at 10:30 on the demo day, with the first stall's plans ready (spec 128 rule 1). */
function ProductShot() {
  return (
    <figure className="lp-shot">
      <div className="lp-app" aria-hidden="true">
        <div className="lp-app-top">
          <span className="lp-app-brand"><Logo size={18} />Main Street</span>
          <span className="lp-app-tabs">{ROLES.map((r) => <span key={r.id} className={r.id === 'manager' ? 'on' : ''}>{r.short}</span>)}</span>
          <span className="lp-app-clock">10:30</span>
        </div>
        <div className="lp-app-body">
          <div className="lp-app-side">
            <p className="lp-app-h">Waiting on you</p>
            <div className="lp-app-card">
              <span className="lp-tag hot">Decide</span>
              <b>RO-1013 · Water pump gasket kit</b>
              <span>Reported missing at 10:30. Plans are ready to compare.</span>
            </div>
            <div className="lp-app-plan">
              <p className="lp-app-plan-h">Recommended plan</p>
              <dl>
                <div><dt>Source</dt><dd>Local vendor</dd></div>
                <div><dt>Arrives</dt><dd>11:30</dd></div>
                <div><dt>Promises missed</dt><dd>1 <s>2</s></dd></div>
                <div><dt>Late minutes</dt><dd>30 <s>375</s></dd></div>
                <div><dt>Proven best in</dt><dd>0.08 s</dd></div>
              </dl>
              <span className="lp-app-btn">Approve plan</span>
            </div>
          </div>
          <Board />
        </div>
      </div>
      <figcaption>The service manager’s screen on the demo day. Struck through: waiting for the OEM part with no new plan. <a href="/demo/technician">Report this stall yourself <span aria-hidden="true">→</span></a></figcaption>
    </figure>
  )
}

/** A small picture of what each role's screen shows, using the demo day's own words. */
function RoleScreen({ role }: { role: Role }) {
  if (role === 'technician') return (
    <div className="lp-mini phone" aria-hidden="true">
      <p className="lp-mini-top"><span>Pooja</span><span className="mono">10:30</span></p>
      <div className="lp-mini-card">
        <span className="lp-tag hot">Report it</span>
        <b>RO-1013 · Water pump gasket kit</b>
        <span>RO-1013 water pump replacement starts 10:30 and the water pump gasket kit is not on the shelf.</span>
        <span className="lp-app-btn">Report it now</span>
      </div>
      <p className="lp-mini-voice"><Glyph name="note" /><span>Say or type what is missing</span></p>
    </div>
  )
  if (role === 'manager') return (
    <div className="lp-mini" aria-hidden="true">
      <p className="lp-mini-top"><span>RO-1013 · Water pump gasket kit</span><span className="mono">10:30</span></p>
      <div className="lp-mini-option on">
        <p><b>Fewest missed promises</b><span className="lp-tag ok">Recommended</span></p>
        <p className="mono">Local vendor · 11:30 · $85</p>
        <p>1 promise missed · 30 late minutes · 2 jobs moved</p>
      </div>
      <div className="lp-mini-option">
        <p><b>Fewest jobs moved</b></p>
        <p className="mono">Sister store East · 12:20 · $15</p>
        <p>1 promise missed · 130 late minutes · 1 job moved</p>
      </div>
      <p className="lp-mini-foot">With no new plan: the OEM part at 14:30, 2 promises missed.</p>
      <span className="lp-app-btn">Approve</span>
    </div>
  )
  return (
    <div className="lp-mini" aria-hidden="true">
      <p className="lp-mini-top"><span>Ordered parts</span><span className="mono">11:00</span></p>
      <div className="lp-mini-card">
        <span className="lp-tag ok">Order ahead</span>
        <b>3 parts for later jobs</b>
        <span>3 parts can be ordered now and arrive before their jobs start: $45 in all.</span>
        <span className="lp-app-btn">Order all 3 ($45)</span>
      </div>
      <div className="lp-mini-row">
        <span><b className="mono">RO-1013</b> Water pump gasket kit</span>
        <span className="lp-tag warn">Requested · 11:30</span>
      </div>
      <p className="lp-mini-actions"><span>They confirmed</span><span>It is here</span></p>
    </div>
  )
}

/** One tab per role: the job, what their screen shows, what they can do and what is not theirs (spec 128 rule 4). */
function RoleTabs() {
  const [picked, setPicked] = useState<Role>('technician')
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  const move = (e: KeyboardEvent, i: number) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const next = (i + step + ROLES.length) % ROLES.length
    setPicked(ROLES[next].id)
    tabs.current[next]?.focus()
  }
  const r = ROLES.find((x) => x.id === picked)!
  return (
    <div className="lp-tabs">
      <div className="lp-tablist" role="tablist" aria-label="Roles">
        {ROLES.map((x, i) => (
          <button key={x.id} ref={(el) => { tabs.current[i] = el }} type="button" role="tab" id={`tab-${x.id}`} aria-controls={`panel-${x.id}`}
            aria-selected={x.id === picked} tabIndex={x.id === picked ? 0 : -1} onClick={() => setPicked(x.id)} onKeyDown={(e) => move(e, i)}>
            <Icon name={x.id} size={20} /><span className="lp-long">{x.name}</span><span className="lp-short">{x.short}</span>
          </button>
        ))}
      </div>
      <div className="lp-tabpanel" role="tabpanel" id={`panel-${r.id}`} aria-labelledby={`tab-${r.id}`}>
        <div className="lp-role-copy">
          <p className="lp-role-verb">{r.verb}</p>
          <h3>{r.job}</h3>
          <p className="lp-role-does">{r.does}</p>
          <div className="lp-lists">
            <div>
              <h4>Can</h4>
              <ul className="lp-can">{r.can.map((c) => <li key={c}><Icon name="check" size={18} />{c}</li>)}</ul>
            </div>
            <div>
              <h4>Not theirs</h4>
              <ul className="lp-cannot">{r.notYours.map((c) => <li key={c}><span className="lp-dash" aria-hidden="true" />{c}</li>)}</ul>
            </div>
          </div>
          <a className="lp-btn primary" href={`/demo/${r.id}`}>Open the demo as the {r.name.toLowerCase()} <span aria-hidden="true">→</span></a>
        </div>
        <RoleScreen role={r.id} />
      </div>
    </div>
  )
}

const Mark = ({ v }: { v: boolean | string }) => typeof v === 'string'
  ? <span className="lp-cell-text">{v}</span>
  : v ? <span className="lp-yes"><Icon name="check" size={18} /><span className="visually-hidden">Yes</span></span>
    : <span className="lp-no"><span aria-hidden="true">·</span><span className="visually-hidden">No</span></span>

const Section = ({ id, title, sub, alt, children }: { id: string; title: string; sub?: string; alt?: boolean; children: ReactNode }) => (
  <section className={`lp-section${alt ? ' lp-alt' : ''}`} id={id} aria-labelledby={`${id}-title`}>
    <div className="lp-wrap">
      <div className="lp-head">
        <h2 id={`${id}-title`}>{title}</h2>
        {sub && <p>{sub}</p>}
      </div>
      {children}
    </div>
  </section>
)

/** The front page: what StallBreaker is, who uses it, what each person may do, and how to start (specs 115, 128). */
export function Landing() {
  return (
    <div className="lp">
      <header className="lp-nav">
        <div className="lp-wrap lp-nav-inner">
          <a href="/" className="lp-home" aria-label="StallBreaker home"><Wordmark /></a>
          <nav className="lp-links" aria-label="Sections">
            <a href="#product">Product</a>
            <a href="#roles">Roles</a>
            <a href="#permissions">Who can do what</a>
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
              <p className="lp-lead">
                The technician reports the missing part, StallBreaker builds the best new plan for every bay, and the service
                manager approves it. The parts counter follows the part in.
              </p>
              <div className="lp-cta">
                <a className="lp-btn primary" href="/demo">Open the demo shop <span aria-hidden="true">→</span></a>
                <a className="lp-btn ghost" href="#how">See how it works</a>
              </div>
              <ul className="lp-facts">
                <li><Icon name="check" size={16} />No sign-in</li>
                <li><Icon name="check" size={16} />Works on a phone, by voice or text</li>
                <li><Icon name="check" size={16} />A person approves every plan</li>
              </ul>
            </div>
            <ProductShot />
          </div>
        </section>

        <Section id="product" title="Everything a stalled job needs, in one place" sub="From the technician’s first words to the customer’s new time.">
          <ul className="lp-product">
            {PRODUCT.map((p) => (
              <li key={p.title}>
                <span className="lp-glyph"><Glyph name={p.glyph} /></span>
                <h3>{p.title}</h3>
                <p>{p.text}</p>
                <span className="lp-chip"><Icon name={p.who} size={14} />{NAME[p.who]}</span>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="roles" alt title="A screen for each person on the job" sub="Everyone works on the same day. Each person sees their own work and only the actions that are theirs.">
          <RoleTabs />
        </Section>

        <Section id="permissions" title="Who can do what" sub="Each role’s screen offers only that role’s actions. The demo shop has no sign-in, so you can try all three.">
          <div className="lp-table-card">
            <table className="lp-table">
              <thead>
                <tr>
                  <th scope="col">Action</th>
                  {ROLES.map((r) => <th key={r.id} scope="col"><Icon name={r.id} size={16} /><span className="lp-long">{r.name}</span><span className="lp-short">{r.short}</span></th>)}
                </tr>
              </thead>
              <tbody>
                {CAN.map((row) => (
                  <tr key={row.what}>
                    <th scope="row">{row.what}</th>
                    {ROLES.map((r) => <td key={r.id}><Mark v={row.who[r.id]} /></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <Section id="how" alt title="From a missing part to an approved plan" sub="Three people and one plan, from the first report to the part coming in.">
          <ol className="lp-flow">
            {FLOW.map((s, i) => (
              <li key={s.title}>
                <p className="lp-flow-who">
                  <span className="lp-flow-no">{i + 1}</span>
                  {s.who === 'app' ? <><Logo size={16} tile={false} />StallBreaker</> : <><Icon name={s.who} size={16} />{NAME[s.who]}</>}
                </p>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
                <p className="lp-example">{s.example}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Section id="start" title="Start in the demo shop in a minute" sub="Nothing to install and no account to make.">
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
        </Section>

        <Section id="control" alt title="Your team stays in charge">
          <ul className="lp-control">{CONTROL.map((c) => <li key={c}><Icon name="check" size={18} />{c}</li>)}</ul>
        </Section>

        <section className="lp-band" aria-labelledby="band-title">
          <div className="lp-wrap lp-band-inner">
            <div>
              <h2 id="band-title">Try the first stall yourself</h2>
              <p>Report RO-1013’s missing gasket kit as Pooja, approve a plan as the service manager, then follow the part in.</p>
            </div>
            <a className="lp-btn primary" href="/demo/technician">Start as the technician <span aria-hidden="true">→</span></a>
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
            <nav aria-label="Product">
              <h4>Product</h4>
              <a href="#product">What it does</a><a href="#roles">Roles</a><a href="#permissions">Who can do what</a><a href="#how">How it works</a>
            </nav>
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
