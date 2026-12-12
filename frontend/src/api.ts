import type { Autonomy, Customers, Day, Feed, FlagKind, IntakeInfo, JobType, LateCheck, LogEntry, NoteReading, OrderQuote, People, PlanWords, Precheck, Proposal, RoleId, RolesNow, ShopInfo, Stock, SupplierRef, Technicians, Today, WayBack } from './types'
import { go } from './router'
import { getSession, signOut } from './session'

// Each browser has its own demo day (spec 117): a random id, and the highest version of that day seen so far.
// Both live in localStorage so every tab and role view in this browser shares them.
const DAY_KEY = 'sb-day'
const SHARED_KEY = 'sb-day-shared'
const SHARED_FOR_MS = 12 * 60 * 60 * 1000  // a day stays marked as shared for 12 hours after the link was last shown or opened
const SHOP_KEY = 'sb-shop'
const MAIN_SHOP = 'main'
let memoryDay: string | null = null
const memoryVersion: Record<string, number> = {}  // by shop: each shop's part of the day is saved on its own (spec 144 rule 9)
let memoryShared = 0
let memoryShop: string | null = null
/** The shop this browser is signed in to, or about to sign in to (spec 144 rule 8). */
export function shopId(): string {
  try { return localStorage.getItem(SHOP_KEY) ?? memoryShop ?? MAIN_SHOP } catch { return memoryShop ?? MAIN_SHOP }
}
/** Choose the shop. Nothing seen of the other shop is kept on screen. */
export function setShop(id: string) {
  if (id === shopId()) return
  memoryShop = id
  try { localStorage.setItem(SHOP_KEY, id) } catch { /* this visit only */ }
  forgetSeen()
}
const versionKey = (shop = shopId()) => shop === MAIN_SHOP ? `${DAY_KEY}-v` : `${DAY_KEY}-v-${shop}`
function dayId(): string {
  try {
    const saved = localStorage.getItem(DAY_KEY)
    if (saved && /^[a-f0-9]{16,64}$/.test(saved)) return saved
  } catch { /* storage blocked: keep the id for this page only */ }
  if (!memoryDay) {
    memoryDay = (crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')).replace(/-/g, '')
    try { localStorage.setItem(DAY_KEY, memoryDay) } catch { /* this page only */ }
  }
  return memoryDay
}
/** Which day this browser is on, in which shop: what a person has seen is kept per day (spec 134 rule 2). */
export const dayKey = (): string => shopId() === MAIN_SHOP ? dayId() : `${dayId()}-${shopId()}`
function knownVersion(shop = shopId()): number {
  const mine = memoryVersion[shop] ?? 0
  try { return Math.max(mine, Number(localStorage.getItem(versionKey(shop)) ?? 0) || 0) } catch { return mine }
}
function seeVersion(v: number, shop: string) {
  if (!(v > knownVersion(shop))) return
  memoryVersion[shop] = v
  try { localStorage.setItem(versionKey(shop), String(v)) } catch { /* this page only */ }
}
function forgetVersions() {
  for (const shop of Object.keys(memoryVersion)) delete memoryVersion[shop]
  try {
    for (const key of Object.keys(localStorage)) if (key.startsWith(`${DAY_KEY}-v`)) localStorage.removeItem(key)
  } catch { /* this page only */ }
}

/** True when this browser's day is also used from another device (spec 123 rule 6). The server then looks for the other device's changes. */
export function dayIsShared(): boolean {
  let since = memoryShared
  try { since = Math.max(since, Number(localStorage.getItem(SHARED_KEY) ?? 0) || 0) } catch { /* this page only */ }
  return Date.now() - since < SHARED_FOR_MS
}
function markShared() {
  memoryShared = Date.now()
  try { localStorage.setItem(SHARED_KEY, String(memoryShared)) } catch { /* this page only */ }
}
/** The link that opens this day in another browser. Asking for it marks the day as shared. */
export function shareLink(): string {
  markShared()
  return `${window.location.origin}/#join=${dayId()}`
}
/** If the address carries a day to join, use that day from now on and take its id out of the address bar. True if it did. */
export function joinFromAddress(): boolean {
  const found = /^#join=([a-f0-9]{16,64})$/.exec(window.location.hash)
  if (!found) return false
  memoryDay = found[1]
  forgetVersions()
  try { localStorage.setItem(DAY_KEY, found[1]) } catch { /* this page only */ }
  markShared()
  window.history.replaceState(null, '', window.location.pathname + window.location.search)
  return true
}
/** Leave a shared day: this browser gets a day of its own again on its next request. */
export function leaveSharedDay() {
  memoryDay = null
  forgetVersions()
  memoryShared = 0
  try { localStorage.removeItem(DAY_KEY); localStorage.removeItem(SHARED_KEY) } catch { /* this page only */ }
  forgetSeen()
}

/** What every request carries: the day, the version of it seen so far, and who is asking. */
function asking() {
  const shop = shopId()
  const headers: Record<string, string> = { 'Content-Type': 'application/json', 'X-Shop': shop, 'X-Demo-Day': dayId(), 'X-Day-Version': String(knownVersion(shop)) }
  if (dayIsShared()) headers['X-Day-Shared'] = '1'
  // Every request says who is asking, for which shop; the server decides from that what they may see and do (spec 138 rule 1, spec 144 rule 6).
  const session = getSession()
  if (session) {
    headers['X-Role'] = session.role
    const person = session.role === 'technician' ? session.technician : session.id ?? session.role
    if (person) headers['X-Person'] = person
  }
  return { headers, session, shop }
}

export const NO_ANSWER = 'No answer from the shop just now. Check the connection, then look again before repeating it.'

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const { headers, session, shop } = asking()
  // A request that never got an answer is said in plain words, not the browser's own (spec 147 rule 7).
  const res = await fetch(path, { ...init, headers }).catch(() => { throw new Error(NO_ANSWER) })
  const v = Number(res.headers.get('X-Day-Version'))
  if (v) seeVersion(v, shop)
  if (res.status === 401 && session) { signOut(); go('/', true) }  // the server no longer accepts this sign-in (spec 138 rule 15)
  if (!res.ok) {
    // The API explains refusals in a "detail" field; show that when it is there.
    const body = await res.json().catch(() => null)
    const detail = body && typeof body.detail === 'string' ? body.detail : `Request failed (${res.status})`
    throw new Error(detail)
  }
  const body = await res.json() as T
  // An answer that comes back after the person changed was theirs: it is not kept for the next (spec 138 rule 14).
  if (JSON.stringify(getSession()) === JSON.stringify(session) && shopId() === shop) remember(path, body)
  return body
}

/** The last answers seen, so a page that opens after another paints at once and then refreshes (spec 130 rule 7). */
export const seen: { day: Day | null; roles: RolesNow | null; log: LogEntry[] | null; precheck: Precheck | null; today: Today | null; stock: Stock | null; customers: Customers | null; technicians: Technicians | null; feed: { who: string; feed: Feed } | null; people: People | null } =
  { day: null, roles: null, log: null, precheck: null, today: null, stock: null, customers: null, technicians: null, feed: null, people: null }
const isDay = (x: unknown): x is Day => !!x && typeof x === 'object' && 'orders' in x && 'store' in x
function remember(path: string, body: unknown) {
  const inner = body && typeof body === 'object' ? body as { day?: unknown; precheck?: unknown } : {}
  if (isDay(body)) seen.day = body
  else if (isDay(inner.day)) seen.day = inner.day
  if (path === '/api/people') seen.people = body as People
  if (path === '/api/roles') seen.roles = body as RolesNow
  if (path === '/api/log') seen.log = body as LogEntry[]
  if (path === '/api/today') seen.today = body as Today
  if (path === '/api/stock') seen.stock = body as Stock
  if (path === '/api/customers') seen.customers = body as Customers
  if (path === '/api/technicians') seen.technicians = body as Technicians
  if (path === '/api/precheck') seen.precheck = body as Precheck
  else if (inner.precheck) seen.precheck = inner.precheck as Precheck
}
/** Forget what the last person's pages held, so nothing of theirs is painted for the next (spec 138 rule 14). */
export function forgetPerson() { seen.day = null; seen.roles = null; seen.log = null; seen.precheck = null; seen.today = null; seen.stock = null; seen.customers = null; seen.technicians = null; seen.feed = null }
/** Forget what was seen: the day was left for another. */
export function forgetSeen() { forgetPerson(); seen.people = null }
const post = (body?: unknown): RequestInit => ({ method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export const getDay = () => call<Day>('/api/day')
/** The job has been started, said by its technician or the service manager (spec 139). */
export const startJob = (ro_id: string) => call<{ day: Day }>(`/api/jobs/${ro_id}/start`, post()).then((r) => r.day)
/** A part came in early: move its job to where it can finish soonest (spec 146). */
export const moveUp = (ro_id: string) => call<{ moved: string[]; day: Day }>(`/api/jobs/${ro_id}/move-up`, post())
/** The job is done. */
export const finishJob = (ro_id: string) => call<{ day: Day }>(`/api/jobs/${ro_id}/done`, post()).then((r) => r.day)
/** The names on the sign-in page. Needs nobody to be signed in (spec 138 rule 2). */
export const getPeople = () => call<People>('/api/people')
/** The shops to sign in to (spec 144). */
export const getShops = () => call<ShopInfo[]>('/api/shops')
export const setClock = (now_min: number) => call<Day>('/api/clock', post({ now_min }))
/** Bring the day up to the time its clock has reached (spec 154 rule 4). Every screen asks this as it refreshes. */
export const tick = () => call<{ changed: boolean; now_min: number }>('/api/clock/tick', post())
/** Let the clock run at a speed, or hold it (spec 154 rule 3). */
export const runClock = (running: boolean, speed?: number) => call<Day>('/api/clock/run', post(speed ? { running, speed } : { running }))
/** How much StallBreaker does on its own (spec 155 rule 1). */
export const setAutonomy = (level: Autonomy) => call<Day>('/api/agent', post({ level }))
/** Put back what StallBreaker did on its own, while it still can be (spec 155 rule 7). */
export const undoAgent = (id: number) => call<Day>(`/api/agent/actions/${id}/undo`, post())
/** The private link to one customer's own page (spec 156 rule 1). It opens on any phone, and opens nothing but that car. */
export async function customerLink(ro_id: string): Promise<string> {
  const { token } = await call<{ token: string }>(`/api/customers/${ro_id}/link`, post())
  return `${window.location.origin}/c/${token}`  // the server knows the day and shop from the token alone (spec 156 rule 2)
}
/** Pass a technician's extra work or question on to the customer's page (spec 156 rule 5). */
export const askCustomer = (noticeId: number) => call<{ ok: boolean }>(`/api/notices/${noticeId}/ask-customer`, post())
/** What StallBreaker answered (spec 157): which tool it used, who picked it and worded it, and the plans it drew up, if it did. */
export interface AskAnswer { answer: string; tool: string; ro_id: string | null; by: string; worded_by?: string; proposal_id: string | null }
export const askStallBreaker = (question: string) => call<AskAnswer>('/api/ask', post({ question }))
export const resetDay = () => call<{ day: Day }>('/api/reset', post()).then((r) => r.day)
export const getLog = () => call<LogEntry[]>('/api/log')
/** The service manager's first page: today's numbers (spec 132). */
export const getToday = () => call<Today>('/api/today')
/** The parts shelf, and what the sister stores hold (spec 133). */
export const getStock = () => call<Stock>('/api/stock')
/** Every customer of the day, and who has been told (spec 135). */
export const getCustomers = () => call<Customers>('/api/customers')
/** Each technician's day, and who is free (spec 136). */
export const getTechnicians = () => call<Technicians>('/api/technicians')
/** What happened today for one person, newest first (spec 134). */
export function getFeed(role: RoleId, technician?: string): Promise<Feed> {
  const who = role === 'technician' ? `technician&technician=${encodeURIComponent(technician ?? '')}` : role
  return call<Feed>(`/api/feed?role=${who}`).then((feed) => { seen.feed = { who, feed }; return feed })
}
/** The list last seen for this person, to paint the bell at once. */
export const lastFeed = (role: RoleId, technician?: string): Feed | null => {
  const who = role === 'technician' ? `technician&technician=${encodeURIComponent(technician ?? '')}` : role
  return seen.feed?.who === who ? seen.feed.feed : null
}
export const reportShortage = (ro_id: string, part_id: string) =>
  call<{ ro_id: string; part_id: string }>('/api/shortages', post({ ro_id, part_id }))
export const reviewShortage = (ro_id: string, part_id: string, answer: 'confirmed' | 'cannot_supply' | 'different_quote', quote?: { cost: number; lead_minutes: number }) =>
  call<{ ordered: boolean; reason?: string; day: Day }>('/api/shortages/review', post({ ro_id, part_id, answer, ...quote }))
export const reportStall = (ro_id: string, part_id: string, force_source: string | null = null, force_bay: 'hold' | 'roll_out' | null = null) =>
  call<Proposal>('/api/stalls', post({ ro_id, part_id, force_source, force_bay }))
export const getProposal = (id: string) => call<Proposal>(`/api/proposals/${id}`)
export const approveProposal = (proposal: Proposal, option: string) => call<{ day: Day }>(`/api/proposals/${proposal.id}/approve`, post({ option, plan_version: proposal.plan_version, ro_id: proposal.ro_id })).then((r) => r.day)
export const dismissProposal = (id: string) => call<Day>(`/api/proposals/${id}/dismiss`, post())

const wordsOnTheirWay = new Map<string, Promise<PlanWords>>()
/** Why this plan, and what the customer is told (spec 103). One request per plan at a time; asked again once if the day moved on meanwhile. */
export function getWords(proposalId: string, option: string): Promise<PlanWords> {
  const key = `${proposalId}:${option}`
  const running = wordsOnTheirWay.get(key)
  if (running) return running
  const ask = () => call<PlanWords>(`/api/proposals/${proposalId}/words`, post({ option }))
  const asked = ask()
    .catch((e: unknown) => { if (e instanceof Error && e.message.startsWith('The day changed')) return ask(); throw e })
    .finally(() => wordsOnTheirWay.delete(key))
  wordsOnTheirWay.set(key, asked)
  return asked
}
/** Read a note. `speaker` is the technician whose screen it came from, so "mine" and "the one I'm on" can be read (spec 124). */
export const readNote = (text: string, speaker?: string) => call<NoteReading>('/api/intake', post(speaker ? { text, speaker } : { text }))
export const getIntakeInfo = () => call<IntakeInfo>('/api/intake/info')
/** A technician's own words for the service manager, as written (spec 140). `ro_id` is the job it was filed with, if any. */
export const sendNote = (text: string) => call<{ notice_id: number; ro_id: string | null }>('/api/notes', post({ text }))
/** Keep a photo with a job. `image` is a JPEG as base64, already shrunk (spec 140 rule 5). */
export const addPhoto = (ro_id: string, image: string) => call<{ day: Day }>('/api/photos', post({ ro_id, image })).then((r) => r.day)
/** What the label in a photo says, as a reading to confirm. Sends the photo to the vision model; saves nothing. */
export const readPhoto = (id: string) => call<NoteReading>(`/api/photos/${id}/read`, post())
const pictures = new Map<string, Promise<string>>()
/** An address this page can show a photo from. Each photo is fetched once, as the person signed in. */
export function photoUrl(id: string): Promise<string> {
  const key = `${dayId()}:${id}`
  const kept = pictures.get(key)
  if (kept) return kept
  const asked = fetch(`/api/photos/${id}`, { headers: asking().headers })
    .then((res) => { if (!res.ok) throw new Error(`Request failed (${res.status})`); return res.blob() })
    .then((blob) => URL.createObjectURL(blob))
  asked.catch(() => pictures.delete(key))
  pictures.set(key, asked)
  return asked
}
export const getJobTypes = () => call<JobType[]>('/api/job-types')
/** When a job of this type could be ready. Asking changes nothing (spec 142). */
export const quoteOrder = (job_code: string) => call<OrderQuote>(`/api/orders/quote?job_code=${encodeURIComponent(job_code)}`)
export const addOrder = (order: { customer: string; vehicle: string; job_code: string; promise_min: number }) =>
  call<{ order: OrderQuote & { ro_id: string }; day: Day }>('/api/orders', post(order))

export const getPrecheck = () => call<Precheck>('/api/precheck')
/** A technician has seen a changed plan, or the manager has told a customer (spec 125). */
export const noticeDone = (id: number) => call<{ ok: boolean }>(`/api/notices/${id}/done`, post())
/** Open again a notice that was marked by mistake, within 5 minutes (spec 145 rule 4). */
export const noticeUndo = (id: number) => call<{ ok: boolean }>(`/api/notices/${id}/undo`, post())
/** Take back a start or a done said by mistake, within 5 minutes (spec 145 rule 1). */
export const undoStart = (ro_id: string) => call<{ day: Day }>(`/api/jobs/${ro_id}/start/undo`, post()).then((r) => r.day)
export const undoFinish = (ro_id: string) => call<{ day: Day }>(`/api/jobs/${ro_id}/done/undo`, post()).then((r) => r.day)
/** One of four things a technician says about their job with one tap (spec 145 rule 6). */
export const sendFlag = (ro_id: string, what: FlagKind, more: { minutes?: number; text?: string } = {}) =>
  call<{ notice_id: number }>('/api/notes/flag', post({ ro_id, what, ...more }))
export const undoFlag = (id: number) => call<{ ok: boolean }>(`/api/notes/flag/${id}/undo`, post())
/** What waits on each role, and whose turn it is (spec 122). */
export const getRoles = () => call<RolesNow>('/api/roles')
/** Order the parts that can arrive in time and cost no more than the spending limit; with `aboveLimit`, the service manager orders the ones that cost more (spec 141). */
export const orderPrecheck = (aboveLimit = false) => call<{ precheck: Precheck; day: Day }>('/api/precheck/order', post(aboveLimit ? { above_limit: true } : undefined))
/** A delivery: several ordered parts are here, marked in one step (spec 141). */
export const receiveDelivery = (items: { ro_id: string; part_id: string; ref: SupplierRef }[]) =>
  call<{ day: Day }>('/api/requests/receive', post({ items: items.map((i) => ({ ro_id: i.ro_id, part_id: i.part_id, ...supplier(i.ref) })) })).then((r) => r.day)
/** Correct how many of a part are on the shelf (spec 141). */
export const countStock = (part_id: string, on_hand: number) =>
  call<{ stock: Stock }>('/api/stock/count', post({ part_id, on_hand })).then((r) => { seen.stock = r.stock; return r.stock })
const supplier = (ref: SupplierRef) => ({ request_id: ref.request_id, request_revision: ref.revision })
export const checkLate = (ro_id: string, part_id: string, arrives_min: number, ref: SupplierRef) =>
  call<LateCheck>('/api/late/check', post({ ro_id, part_id, arrives_min, ...supplier(ref) }))
/** What is known about the source of a part on its way: a new time, that it cannot supply, or nothing (no answer). */
export interface SourceNews { arrives_min?: number; cannot_supply?: boolean; force_source?: string | null }
export const replanLate = (ro_id: string, part_id: string, ref: SupplierRef, news: SourceNews = {}) =>
  call<Proposal>('/api/late/replan', post({ ro_id, part_id, ...supplier(ref), ...news }))
export const answerRequest = (ro_id: string, part_id: string, answer: 'confirmed' | 'received', ref: SupplierRef) =>
  call<{ day: Day }>('/api/requests/answer', post({ ro_id, part_id, answer, ...supplier(ref) })).then((r) => r.day)
export const confirmLate = (ro_id: string, part_id: string, arrives_min: number, ref: SupplierRef) =>
  call<{ day: Day }>('/api/late/confirm', post({ ro_id, part_id, arrives_min, ...supplier(ref) })).then((r) => r.day)

/** Minutes after 08:00 as a clock time, e.g. 150 -> "10:30". */
export function clock(min: number): string {
  const h = 8 + Math.floor(min / 60)
  const m = min % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

/** One sentence on what can still be done if the source of a part falls through. */
export function wayBackText(w: WayBack, sourceName: string, now: number): string {
  if (!w.backup_name) return 'No other safe source has this part.'
  if (w.switch_by_min === null) return `No way back that leaves the plan untouched: ${w.backup_name} would take ${span(w.backup_eta_min!)} from the moment you order.`
  if (now === w.switch_by_min) return `Now is the last moment to switch to ${w.backup_name} without changing the plan.`
  if (now > w.switch_by_min) return `The last moment to switch to ${w.backup_name} without changing the plan was ${clock(w.switch_by_min)}.`
  return `If ${sourceName} falls through, ${w.backup_name} can still get the part here in time if you switch by ${clock(w.switch_by_min)}.`
}

/** A length of time in plain words, e.g. 110 -> "1 h 50 min". */
export function span(min: number): string {
  if (min < 60) return `${min} min`
  const h = Math.floor(min / 60)
  const m = min % 60
  return m ? `${h} h ${m} min` : `${h} h`
}
