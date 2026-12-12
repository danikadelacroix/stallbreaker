import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { MouseEvent as ReactMouseEvent, ReactNode } from 'react'
import './shell.css'
import type { Day, Feed, FeedItem, Journey, RolesNow, ShopInfo, TodoItem } from '../types'
import { clock, dayKey, getFeed, getShops, lastFeed, setShop, shopId, tick } from '../api'
import { usePoll } from '../usePoll'
import { Logo } from '../Logo'
import { ThemeToggle } from '../theme'
import { Link, go, usePath } from '../router'
import { HOME, initials, mainPeople, personOf, signIn, signOut, useSession } from '../session'
import type { Person } from '../session'
import { Icon } from './Icon'
import { ShareDay } from './ShareDay'
import { PAGES, todoHeading, todoPage, waitingOn } from './roleInfo'
import type { Role } from './roleInfo'

const SIDE = 'sb-side'
const WAITING_TARGET = '#waiting-on-you'
const PAGE_TARGET = '#role-work'
let feedTarget: { path: string; selectors: string[] } | null = null

function focusFeedTarget(path: string) {
  if (feedTarget?.path !== path) return
  const target = feedTarget.selectors.map((selector) => document.querySelector<HTMLElement>(selector)).find(Boolean)
  if (!target) return
  feedTarget = null
  target.focus({ preventScroll: true })
  target.scrollIntoView({ block: target.matches(PAGE_TARGET) ? 'start' : 'nearest' })
}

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
  saving?: boolean
  children: ReactNode
}

/** The frame around every signed-in page: the sidebar of pages, the top bar, and the work (spec 130 rules 5 to 11). */
export function Shell({ role, day, now, title, me, demo, panel, tracker = false, saving = false, children }: Props) {
  const path = usePath()
  useEffect(() => focusFeedTarget(path), [path])
  // The shop does not wait for anyone: each screen brings the day up to its clock as it refreshes (spec 154 rule 4).
  usePoll(() => tick().then(() => undefined).catch(() => { /* the next round will try again */ }))
  const session = useSession()
  const [wide, setWide] = useState(() => { try { return localStorage.getItem(SIDE) !== 'narrow' } catch { return true } })
  const toggle = () => { const next = !wide; setWide(next); try { localStorage.setItem(SIDE, next ? 'wide' : 'narrow') } catch { /* this visit only */ } }
  const pages = PAGES[role]
  // On a phone a person with more than five pages gets four in the bar and the rest under "More" (spec 135 rule 9).
  const extra = pages.length > 5 ? pages.slice(4) : []
  const [more, setMore] = useState(false)
  useEffect(() => setMore(false), [path])
  const waiting = waitingOn(now, role, me)
  const who = personOf(day, session ?? { role })
  // A technician is sent the stall of their own job only (spec 138 rule 7). While it still waits for their report,
  // the "Report it" card says so and the tracker stays away (rule 12).
  const showTracker = tracker && !!now && now.journey.step !== null && !(role === 'technician' && now.journey.step === 1)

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
                <li key={p.to} className={`${here ? 'here' : ''} ${extra.includes(p) ? 'extra' : ''}`}>
                  <Link to={p.to} aria-current={here ? 'page' : undefined} title={wide ? undefined : p.label}
                    aria-label={`${p.label}${count ? `, ${count} waiting` : ''}`}>
                    <span className="side-icon"><Icon name={p.icon} size={20} /></span>
                    <span className="side-text">{p.short ? <><span className="lbl-wide">{p.label}</span><span className="lbl-phone">{p.short}</span></> : p.label}</span>
                    {count > 0 && <span className="side-count" aria-hidden="true">{count}</span>}
                  </Link>
                </li>
              )
            })}
            {extra.length > 0 && (
              <li className={`side-more ${extra.some((p) => p.to === path) ? 'here' : ''}`}>
                <button type="button" aria-expanded={more} onClick={() => setMore(!more)}>
                  <span className="side-icon"><Icon name="more" size={20} /></span>
                  <span className="side-text">More</span>
                </button>
                {more && (
                  <>
                    <div className="side-shade" onClick={() => setMore(false)} />
                    <ul className="side-sheet">
                      {extra.map((p) => (
                        <li key={p.to} className={p.to === path ? 'here' : ''}>
                          <Link to={p.to} aria-current={p.to === path ? 'page' : undefined}><Icon name={p.icon} size={20} />{p.label}</Link>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </li>
            )}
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
            <DemoMenu day={day} who={who} saving={saving}>{demo}</DemoMenu>
            <Bell key={`${role}-${who.technician ?? ''}`} role={role} technician={who.technician} waiting={waiting} to={todoPage(role)} />
            <ThemeToggle />
            <PersonMenu day={day} who={who} saving={saving} />
          </div>
        </header>
        <div className={`page ${panel ? 'with-panel' : ''}`}>
          {panel && <aside className="role-panel" id="waiting-on-you" tabIndex={-1} aria-label="Waiting on you">{panel}</aside>}
          <main className="work" id="role-work" tabIndex={-1}>
            {showTracker && <StallTracker journey={now.journey} role={role} me={me} stopped={day?.orders.find((o) => o.id === now.journey.ro_id)?.status === 'waiting_for_part'} />}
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
function DemoMenu({ day, who, saving, children }: { day: Day; who: Person; saving: boolean; children?: ReactNode }) {
  const pop = usePop()
  // Seeing the day as somebody else is a thing only a demo has, so it sits here and not in the person's own menu (spec 149 rule 3).
  const others = mainPeople(day).filter((p) => !(p.role === who.role && p.technician === who.technician))
  const as = (p: Person) => { pop.setOpen(false); signIn(p.role, p.technician, p.id); go(HOME[p.role]) }
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="demo-tag" aria-expanded={pop.open} aria-label={`Shop time ${clock(day.now_min)}`}
        onClick={() => pop.setOpen(!pop.open)}>
        {day.clock?.running && <span className="clock-live" aria-hidden="true" />}
        <span className="mono">{clock(day.now_min)}</span><Icon name="chevron" size={14} />
      </button>
      {/* Kept in the page while closed, so the "Use another device" box stays open on its own. */}
      <div className="pop pop-demo" hidden={!pop.open}>
        <p className="pop-h">Shop time</p>
        {children}
        <p className="pop-h pop-h-next">See the day as</p>
        {saving && <p className="pop-text" role="status">Saving your update…</p>}
        {others.map((p) => (
          <button type="button" className="pop-item" key={`${p.role}-${p.technician ?? ''}`} disabled={saving} onClick={() => as(p)}>
            <span className="avatar small">{initials(p.name)}</span><span className="person-text"><b>{p.name}</b><small>{p.title}</small></span>
          </button>
        ))}
        <ShareDay />
      </div>
    </div>
  )
}

const FEED_PAGE: Record<FeedItem['page'], string> = { today: '/app/today', schedule: '/app/schedule', activity: '/app/activity', jobs: '/app/jobs', parts: '/app/parts', customers: '/app/customers' }
const NEWS: Record<string, string> = {
  morning_plan: 'Plan ready', shortage_reported: 'Reported missing', parts_ordered_ahead: 'Ordered ahead', plan_approved: 'Plan approved',
  order_placed: 'New order', order_moved: 'Order changed', plan_changed: 'Your plan changed', part_confirmed: 'Confirmed', part_received: 'Part is here', part_late: 'New time', order_added: 'New repair order', flag: 'From a technician', flag_withdrawn: 'Update withdrawn', note: 'Note',
  agent_acted: 'StallBreaker', ran_over: 'Running over', agent_undone: 'Undone', customer: 'Customer',
}

/** What a person did themself is in their list, and is not counted as news to them. */
const OWN: Record<Role, string[]> = { manager: ['plan_approved'], parts: ['parts_ordered_ahead'], technician: [] }

/** The lines this person has already seen, kept on this browser for this day (spec 134 rule 2). A reset day starts again. */
function seenLines(key: string, epoch: number | undefined): Set<string> {
  try {
    const kept = JSON.parse(localStorage.getItem(key) ?? 'null') as { epoch: number; ids: string[] } | null
    return new Set(kept && kept.epoch === epoch ? kept.ids : [])
  } catch { return new Set() }
}

/** What happened today that concerns the person, newest first, and how many lines they have not seen (spec 134 rules 1 to 3). */
function Bell({ role, technician, waiting, to }: { role: Role; technician?: string; waiting: TodoItem[]; to: string }) {
  const pop = usePop()
  const path = usePath()
  const [feed, setFeed] = useState<Feed | null>(() => lastFeed(role, technician))
  const [marked, setMarked] = useState(0)  // goes up each time the list is marked as seen
  const [fresh, setFresh] = useState<Set<string>>(new Set())  // the lines that were new when the list was opened
  const load = useCallback(() => getFeed(role, technician).then(setFeed).catch(() => { /* the next round will try again */ }), [role, technician])
  useEffect(() => { void load() }, [load])
  usePoll(load)

  const key = `sb-bell:${dayKey()}:${role}:${technician ?? ''}`
  const epoch = feed?.epoch
  const seen = useMemo(() => seenLines(key, epoch), [key, epoch, marked])  // eslint-disable-line react-hooks/exhaustive-deps
  const items = feed?.items ?? []
  const unseen = items.filter((i) => !seen.has(i.id) && !OWN[role].includes(i.kind))
  const toggle = () => {
    if (!pop.open && feed) {
      setFresh(new Set(unseen.map((i) => i.id)))
      try { localStorage.setItem(key, JSON.stringify({ epoch: feed.epoch, ids: items.map((i) => i.id) })) } catch { /* this visit only */ }
      setMarked((n) => n + 1)
    }
    pop.setOpen(!pop.open)
  }
  const follow = (event: ReactMouseEvent<HTMLAnchorElement>, destination: string, ...selectors: string[]) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    feedTarget = { path: destination, selectors: [...selectors, PAGE_TARGET] }
    pop.setOpen(false)
    if (path === destination) focusFeedTarget(path)
  }
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="bell" aria-expanded={pop.open} aria-label={unseen.length ? `${unseen.length} new` : 'Nothing new'} onClick={toggle}>
        <Icon name="bell" size={19} />{unseen.length > 0 && <span className="bell-count" aria-hidden="true">{unseen.length}</span>}
      </button>
      {pop.open && (
        <div className="pop pop-bell">
          <p className="pop-h">Today</p>
          {waiting.length > 0 && (
            <Link to={to} className="feed-waits" onClick={(event) => follow(event, to, WAITING_TARGET)}>
              <span><b>{waiting.length} {waiting.length === 1 ? 'thing waits' : 'things wait'} on you</b>
                <small>{todoHeading(waiting[0])}{waiting.length > 1 ? ` and ${waiting.length - 1} more` : ''}</small></span>
              <Icon name="arrow" size={17} />
            </Link>
          )}
          {items.length === 0 ? <p className="pop-text">Nothing has happened yet today.</p> : (
            <ul className="pop-list">
              {items.map((i) => (
                <li key={i.id} className={fresh.has(i.id) ? 'feed-new' : ''}>
                  <Link to={FEED_PAGE[i.page]} onClick={(event) => follow(event, FEED_PAGE[i.page],
                    i.page === 'activity' ? `#${CSS.escape(i.id)}` : `[data-feed-job="${CSS.escape(i.ro_id ?? '')}"]`,
                    ...(i.page === 'schedule' ? [WAITING_TARGET] : []))}>
                    <span className="feed-top"><span className="pop-tag">{NEWS[i.kind] ?? 'Update'}</span><time className="mono">{clock(i.at_min)}</time></span>
                    <span className="feed-text">{i.text}</span>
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

/** Who is signed in, with a way to another shop or out (spec 130 rule 9, spec 149 rules 3, 4). */
function PersonMenu({ day, who, saving }: { day: Day; who: Person; saving: boolean }) {
  const pop = usePop()
  const [shops, setShops] = useState<ShopInfo[]>([])
  useEffect(() => { getShops().then(setShops).catch(() => { /* with no list, signing out still reaches the other shop */ }) }, [])
  const here = shopId()
  /** Another shop has its own people: go to its sign-in with that shop already chosen. */
  const toShop = (id: string) => { signOut(); setShop(id); go('/') }
  return (
    <div className="pop-wrap" ref={pop.ref}>
      <button type="button" className="person" aria-haspopup="menu" aria-expanded={pop.open} disabled={saving} onClick={() => pop.setOpen(!pop.open)}>
        <span className="avatar">{initials(who.name)}</span>
        <span className="person-text"><b>{who.name}</b><small>{who.title}</small></span>
        <Icon name="chevron" size={16} />
      </button>
      {pop.open && (
        <div className="pop pop-person" role="menu">
          <p className="pop-who"><b>{who.name}</b><small>{who.title} · {day.store.name}</small></p>
          {shops.filter((x) => x.id !== here).map((x) => (
            <button type="button" role="menuitem" className="pop-item out" key={x.id} disabled={saving} onClick={() => toShop(x.id)}>
              <Icon name="arrow" size={18} /><span>Go to {x.name}</span>
            </button>
          ))}
          <button type="button" role="menuitem" className="pop-item out" disabled={saving} onClick={() => { signOut(); go('/') }}>
            <Icon name="signout" size={18} /><span>Sign out</span>
          </button>
        </div>
      )}
    </div>
  )
}

const STEPS = ['Report', 'Approve plan', 'Part arrives', 'Back to work']

/** Where the stalled job stands between report and back to work, and whether it is this person's turn (spec 130 rule 17). */
function StallTracker({ journey, role, me, stopped = false }: { journey: Journey; role: Role; me?: string; /** The job has stopped for the part: only then is it called stalled (spec 147 rule 5). */ stopped?: boolean }) {
  const step = journey.step ?? 4
  const ahead = step === 4 && journey.starts_min != null  // the part is here, the job's start is still ahead (spec 151 rule 6)
  const back = step === 4 && !ahead  // the part is here and the job is back on
  // A technician's step is only the turn of the technician whose job it is (spec 127 rule 5).
  const mine = journey.owner === role && !(role === 'technician' && !!me && !!journey.technician && journey.technician !== me)
  return (
    <section className={`tracker ${back ? 'back' : ''}`} aria-label="The stalled job" title={journey.says}>
      <div className="tracker-head">
        <p><span className="tracker-tag">{back ? 'Back on track' : ahead ? `Part is here · starts ${clock(journey.starts_min!)}` : stopped ? 'Stalled job' : step === 3 ? 'Part on its way' : 'Short of a part'}</span><strong>{journey.ro_id} · {journey.part_name}</strong></p>
        {mine && !back && !ahead && <span className="tracker-you">Your turn</span>}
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
      <p className="visually-hidden">{journey.says}</p>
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
