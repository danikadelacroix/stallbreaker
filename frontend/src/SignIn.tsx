import { useEffect, useState } from 'react'
import './roles/shell.css'
import './signin.css'
import type { People, ShopInfo } from './types'
import { getPeople, getShops, seen, setShop, shopId } from './api'
import { Logo, Wordmark } from './Logo'
import { ThemeToggle } from './theme'
import { go } from './router'
import { HOME, initials, mainPeople, otherTechnicians, signIn } from './session'
import type { Person } from './session'
import { Icon } from './roles/Icon'

/** Minutes after 08:00 as a share of the 08:00 to 16:00 strip. */
const at = (min: number) => `${(min / 480) * 100}%`
const span = (from: number, to: number) => ({ left: at(from), width: at(to - from) })

/** A picture of the service manager's schedule at 10:30, with the first stall's plan previewed. The numbers are the demo day's own. */
function ProductShot() {
  return (
    <div className="shot" aria-hidden="true">
      <div className="shot-side"><Logo size={20} /><i className="on" /><i /><i /></div>
      <div className="shot-main">
        <div className="shot-top">
          <b>Schedule</b>
          <span className="shot-chip">Demo 10:30</span>
          <span className="shot-who"><span className="shot-av" />Service manager</span>
        </div>
        <div className="shot-body">
          <div className="shot-panel">
            <p className="shot-h">Waiting on you</p>
            <div className="shot-card">
              <span className="shot-tag">Decide</span>
              <b>RO-1013 · Water pump gasket kit</b>
              <span>Reported missing at 10:30. Plans are ready to compare.</span>
            </div>
            <div className="shot-plan">
              <p className="shot-plan-h">Recommended plan</p>
              <dl>
                <div><dt>Source</dt><dd>Local vendor</dd></div>
                <div><dt>Arrives</dt><dd>11:30</dd></div>
                <div><dt>Promises missed</dt><dd>1</dd></div>
                <div><dt>Late minutes</dt><dd>30</dd></div>
              </dl>
              <span className="shot-btn">Approve plan</span>
            </div>
          </div>
          <div className="shot-board">
            <div className="shot-board-head"><span>Bay board</span><span>Preview: fewest missed promises</span></div>
            <div className="shot-grid">
              <div className="shot-axis">{[8, 12, 16].map((h) => <span key={h} style={{ left: at((h - 8) * 60) }}>{String(h).padStart(2, '0')}:00</span>)}</div>
              <div className="shot-row"><span className="shot-label">Bay 6</span><div className="shot-track">
                <span className="shot-bar done" style={span(0, 45)}><b>1010</b></span>
                <span className="shot-bar busy" style={span(60, 170)}><b>1029</b><span>Control arm</span></span>
                <span className="shot-bar sched" style={span(170, 250)}><b>1036</b></span>
                <span className="shot-bar sched" style={span(255, 405)}><b>1017</b><span>Timing belt</span></span>
              </div></div>
              <div className="shot-row"><span className="shot-label">Bay 7</span><div className="shot-track">
                <span className="shot-bar done" style={span(0, 120)}><b>1002</b></span>
                <span className="shot-bar moved" style={span(200, 310)}><b>1024</b><span>Control arm</span></span>
                <span className="shot-bar sched" style={span(330, 420)}><b>1040</b></span>
              </div></div>
              <div className="shot-row"><span className="shot-label">Bay 4</span><div className="shot-track">
                <span className="shot-bar done" style={span(0, 120)}><b>1008</b></span>
                <span className="shot-bar sched" style={span(150, 200)}><b>1039</b></span>
                <span className="shot-bar moved" style={span(210, 390)}><b>1013</b><span>Water pump</span></span>
              </div></div>
              <span className="shot-now" style={{ left: `calc(var(--lbl) + (100% - var(--lbl)) * ${150 / 480})` }}><i>10:30</i></span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

/** The front door: pick who you are, and the app opens on your first page (spec 130 rules 1, 2). */
export function SignIn({ joined = false }: { joined?: boolean }) {
  const [day, setDay] = useState<People | null>(seen.people)  // the shop's names only: the day is for people who are signed in
  const [problem, setProblem] = useState(false)
  const [shops, setShops] = useState<ShopInfo[] | null>(null)
  const [shop, setShopHere] = useState(shopId)
  const load = () => {
    setProblem(false)
    const asked = shopId()
    getPeople().then((p) => { if (shopId() === asked) setDay(p) }).catch(() => setProblem(true))
    getShops().then(setShops).catch(() => { /* the shop already chosen still signs in */ })
  }
  useEffect(load, [])
  /** Choose the shop first, then the person (spec 144 rule 8). */
  const choose = (id: string) => { if (id === shop) return; setShop(id); setShopHere(id); setDay(null); load() }

  const enter = (p: Person) => { signIn(p.role, p.technician, p.id); go(HOME[p.role]) }
  const row = (p: Person) => (
    <li key={`${p.role}-${p.technician ?? ''}`}>
      <button type="button" onClick={() => enter(p)}>
        <span className="avatar">{initials(p.name)}</span>
        <span className="person-text"><b>{p.name}</b><small>{p.title}</small></span>
        <span className="signin-go"><Icon name="arrow" size={18} /></span>
      </button>
    </li>
  )

  return (
    <div className="signin">
      <section className="signin-brand">
        <Wordmark size={32} />
        <p className="signin-line">Keep the service day moving when a part goes missing.</p>
        <p className="signin-for">One plan for a car dealership’s service manager, technicians and parts counter.</p>
        <ProductShot />
      </section>
      <main className="signin-main">
        <div className="signin-top">
          <span className="signin-wordmark"><Wordmark /></span>
          <ThemeToggle />
        </div>
        <div className="signin-card">
          <h1>Sign in to {shops?.find((x) => x.id === shop)?.name ?? day?.store.name ?? 'your shop'}</h1>
          <p className="signin-for small">One plan for a car dealership’s service manager, technicians and parts counter.</p>
          <p className="signin-sub">Pick your shop, then who you are.</p>
          {shops && shops.length > 1 && (
            <div className="signin-shops" role="radiogroup" aria-label="Shop">
              {shops.map((x) => (
                <button type="button" role="radio" aria-checked={x.id === shop} key={x.id} className={x.id === shop ? 'on' : ''} onClick={() => choose(x.id)}>
                  <b>{x.name}</b><small>{x.technicians} technicians · {x.bays} bays</small>
                </button>
              ))}
            </div>
          )}
          {joined && <p className="notice" role="status">You joined a shared day. What you do here shows on the other device within a few seconds.</p>}
          {problem && <p className="error" role="alert">Could not load the shop. <button type="button" className="link" onClick={load}>Try again</button></p>}
          {!day && !problem && <ul className="signin-people" aria-hidden="true"><li className="wait" /><li className="wait" /><li className="wait" /></ul>}
          {day && (
            <>
              <ul className="signin-people">{mainPeople(day).map(row)}</ul>
              <details className="signin-more">
                <summary>Sign in as another technician</summary>
                <ul className="signin-people compact">{otherTechnicians(day).map(row)}</ul>
              </details>
            </>
          )}
          <p className="signin-note">Demo sign-in: the shop and its data are simulated. In a dealership this is the dealer’s own sign-in.</p>
        </div>
      </main>
    </div>
  )
}
