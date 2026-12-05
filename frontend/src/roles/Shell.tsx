import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import './shell.css'
import type { Day, Journey, RolesNow, TodoItem } from '../types'
import { clock } from '../api'
import { Logo } from '../Logo'
import { ThemeToggle } from '../theme'
import { Link, go, usePath } from '../router'
import { HOME, initials, mainPeople, personOf, signIn, signOut, useSession } from '../session'
import type { Person } from '../session'
import { Icon } from './Icon'
import { ShareDay } from './ShareDay'
import { PAGES, waitingOn } from './roleInfo'
import type { Role } from './roleInfo'

const SIDE = 'sb-side'

interface Props {
  role: Role
  day: Day
  now: RolesNow | null
  /** The page's name, shown in the top bar. */
  title: string
  /** The technician signed in, for what waits on them. */
  me?: string
  /** The service manager's clock and reset, shown in the demo menu. */
  demo?: ReactNode
  /** What waits on this person, with the buttons that do it. Only their first page has it. */
  panel?: ReactNode
  /** Show the stalled job's tracker above the work (spec 130 rule 17). */
  tracker?: boolean
  children: ReactNode
}

/** The frame around every signed-in page: the sidebar of pages, the top bar, and the work (spec 130 rules 5 to 11). */
export function Shell({ role, day, now, title, me, demo, panel, tracker = false, children }: Props) {
  const path = usePath()
  const session = useSession()
  const [wide, setWide] = useState(() => { try { return localStorage.getItem(SIDE) !== 'narrow' } catch { return true } })
  const toggle = () => { const next = !wide; setWide(next); try { localStorage.setItem(SIDE, next ? 'wide' : 'narrow') } catch { /* this visit only */ } }
  const pages = PAGES[role]
  const waiting = waitingOn(now, role, me)
  const who = personOf(day, session ?? { role })
  // A technician sees the tracker for their own stalled job only; another technician's stall is not their business.
  const others = role === 'technician' && !!me && !!now?.journey.technician && now.journey.technician !== me
  const showTracker = tracker && !!now && now.journey.step !== null && !others

  return (
    <div className={`frame ${wide ? '' : 'narrow'} ${pages.length === 1 ? 'one-page' : ''}`}>
      <aside className="side">
        <Link to={HOME[role]} className="side-brand" aria-label={`StallBreaker, ${day.store.name}`}>
          <Logo size={30} />
          <span className="side-text"><b>StallBreaker</b><small>{day.store.name}</small></span>
        </Link>
        <nav aria-label="Pages">
          <ul>
            {pages.map((p) => {
              const here = p.to === path
              const count = p.waits ? waiting.length : 0
              return (
                <li key={p.to} className={here ? 'here' : ''}>
                  <Link to={p.to} aria-current={here ? 'page' : undefined} title={wide ? undefined : p.label}
                    aria-label={`${p.label}${count ? `, ${count} waiting` : ''}`}>
                    <span className="side-icon"><Icon name={p.icon} size={20} /></span>
                    <span className="side-text">{p.label}</span>
                    {count > 0 && <span className="side-count" aria-hidden="true">{count}</span>}
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>
        <button type="button" className="side-toggle" onClick={toggle} aria-expanded={wide} title={wide ? 'Collapse the sidebar' : 'Expand the sidebar'}>
          <span className={wide ? '' : 'flip'}><Icon name="collapse" size={18} /></span>
          <span className="side-text">Collapse</span>
          <span className="visually-hidden">{wide ? 'Collapse the sidebar' : 'Expand the sidebar'}</span>
        </button>
      </aside>
      <div className="frame-main">
        <header className="topbar">
          <div className="top-title">
            <span className="top-logo"><Logo size={28} /></span>
            <span className="top-store">{day.store.name}</span><span className="top-sep" aria-hidden="true">/</span>
            <h1>{title}</h1>
          </div>
          <div className="top-tools">
            <DemoMenu day={day}>{demo}</DemoMenu>
            <Bell items={waiting} to={HOME[role]} />
            <ThemeToggle />
            <PersonMenu day={day} who={who} />
          </div>
        </header>
        <div className={`page ${panel ? 'with-panel' : ''}`}>
          {panel && <aside className="role-panel" aria-label="Waiting on you">{panel}</aside>}
          <main className="work">
            {showTracker && <StallTracker journey={now.journey} role={role} me={me} />}
            {children}
          </main>
        </div>
      </div>
    </div>
  )
}

/** A small menu under a button. It closes on a click outside it and on Escape. */
function usePop() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', key)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', key) }
  }, [open])
  return { open, setOpen, ref }
}

/** The demo tag: the shop's clock, and the things only a demo has (spec 130 rule 10). */
function DemoMenu({ day, children }: { day: Day; children?: ReactNode }) {
  const pop = usePop()
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="demo-tag" aria-expanded={pop.open} aria-label={`Demo environment, shop time ${clock(day.now_min)}`}
        onClick={() => pop.setOpen(!pop.open)}>
        <span>Demo</span><span className="mono">{clock(day.now_min)}</span><Icon name="chevron" size={14} />
      </button>
      {/* Kept in the page while closed, so the "Use another device" box stays open on its own. */}
      <div className="pop pop-demo" hidden={!pop.open}>
        <p className="pop-h">Demo environment</p>
        <p className="pop-text">The shop and its data are simulated.</p>
        {children}
        <ShareDay />
      </div>
    </div>
  )
}

const TAGS: Record<TodoItem['kind'], string> = {
  report: 'Report it', decide: 'Decide', reported: 'Reported missing', redecide: 'Still needs a plan', plan_ahead: 'Plan ahead',
  chase: 'Chase the source', order_ahead: 'Order ahead', confirm: 'Get it confirmed', plan_changed: 'Your plan changed', tell_customer: 'Tell the customer',
}
const heading = (i: TodoItem) => i.title ?? (i.kind === 'order_ahead' ? `${i.count} ${i.count === 1 ? 'part' : 'parts'} for later jobs` : `${i.ro_id} · ${i.part_name}`)

/** How many things wait on the person, and what they are (spec 130 rule 8). */
function Bell({ items, to }: { items: TodoItem[]; to: string }) {
  const pop = usePop()
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="bell" aria-expanded={pop.open} aria-label={items.length ? `${items.length} waiting on you` : 'Nothing waits on you'}
        onClick={() => pop.setOpen(!pop.open)}>
        <Icon name="bell" size={19} />{items.length > 0 && <span className="bell-count" aria-hidden="true">{items.length}</span>}
      </button>
      {pop.open && (
        <div className="pop pop-bell">
          <p className="pop-h">Waiting on you</p>
          {items.length === 0 ? <p className="pop-text">Nothing waits on you right now.</p> : (
            <ul className="pop-list">
              {items.map((i, n) => (
                <li key={`${i.kind}-${i.ro_id}-${i.part_id}-${i.notice_id ?? n}`}>
                  <Link to={to} onClick={() => pop.setOpen(false)}>
                    <span className="pop-tag">{TAGS[i.kind]}</span>
                    <b>{heading(i)}</b>
                    {i.kind !== 'tell_customer' && <span className="pop-line">{i.text}</span>}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

/** Who is signed in, with a way to switch to another person or sign out (spec 130 rule 9). */
function PersonMenu({ day, who }: { day: Day; who: Person }) {
  const pop = usePop()
  const others = mainPeople(day).filter((p) => !(p.role === who.role && p.technician === who.technician))
  const as = (p: Person) => { pop.setOpen(false); signIn(p.role, p.technician); go(HOME[p.role]) }
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="person" aria-haspopup="menu" aria-expanded={pop.open} onClick={() => pop.setOpen(!pop.open)}>
        <span className="avatar">{initials(who.name)}</span>
        <span className="person-text"><b>{who.name}</b><small>{who.title}</small></span>
        <Icon name="chevron" size={16} />
      </button>
      {pop.open && (
        <div className="pop pop-person" role="menu">
          <p className="pop-who"><b>{who.name}</b><small>{who.title} · {day.store.name}</small></p>
          <p className="pop-h">Switch to</p>
          {others.map((p) => (
            <button type="button" role="menuitem" className="pop-item" key={`${p.role}-${p.technician ?? ''}`} onClick={() => as(p)}>
              <span className="avatar small">{initials(p.name)}</span><span className="person-text"><b>{p.name}</b><small>{p.title}</small></span>
            </button>
          ))}
          <button type="button" role="menuitem" className="pop-item out" onClick={() => { signOut(); go('/') }}>
            <Icon name="signout" size={18} /><span>Sign out</span>
          </button>
        </div>
      )}
    </div>
  )
}

const STEPS = ['Report', 'Approve plan', 'Part arrives', 'Back to work']

/** Where the stalled job stands between report and back to work, and whether it is this person's turn (spec 130 rule 17). */
function StallTracker({ journey, role, me }: { journey: Journey; role: Role; me?: string }) {
  const step = journey.step ?? 4
  const back = step === 4  // the part is here and the job is back on
  // A technician's step is only the turn of the technician whose job it is (spec 127 rule 5).
  const mine = journey.owner === role && !(role === 'technician' && !!me && !!journey.technician && journey.technician !== me)
  return (
    <section className={`tracker ${back ? 'back' : ''}`} aria-label="The stalled job">
      <div className="tracker-head">
        <p><span className="tracker-tag">{back ? 'Back on' : 'Stalled job'}</span><strong>{journey.ro_id} · {journey.part_name}</strong></p>
        {mine && !back && <span className="tracker-you">Your turn</span>}
      </div>
      <ol className="tracker-steps">
        {STEPS.map((label, i) => {
          const state = back || i + 1 < step ? 'done' : i + 1 === step ? 'current' : 'next'
          return (
            <li key={label} className={`step-${state}`} aria-current={state === 'current' ? 'step' : undefined}>
              <span className="tracker-mark">{state === 'done' && <Icon name="check" size={12} />}</span>{label}
            </li>
          )
        })}
      </ol>
      <p className="tracker-says">{journey.says}</p>
    </section>
  )
}

/** One thing waiting on this person, with its buttons. */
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
