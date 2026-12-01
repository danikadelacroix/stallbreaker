import type { Day, IntakeInfo, LateCheck, LogEntry, NoteReading, PlanWords, Precheck, Proposal, RolesNow, WayBack } from './types'

// Each browser has its own demo day (spec 117): a random id, and the highest version of that day seen so far.
// Both live in localStorage so every tab and role view in this browser shares them.
const DAY_KEY = 'sb-day'
let memoryDay: string | null = null
let memoryVersion = 0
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
function knownVersion(): number {
  try { return Math.max(memoryVersion, Number(localStorage.getItem(`${DAY_KEY}-v`) ?? 0) || 0) } catch { return memoryVersion }
}
function seeVersion(v: number) {
  if (!(v > knownVersion())) return
  memoryVersion = v
  try { localStorage.setItem(`${DAY_KEY}-v`, String(v)) } catch { /* this page only */ }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', 'X-Demo-Day': dayId(), 'X-Day-Version': String(knownVersion()) } })
  const v = Number(res.headers.get('X-Day-Version'))
  if (v) seeVersion(v)
  if (!res.ok) {
    // The API explains refusals in a "detail" field; show that when it is there.
    const body = await res.json().catch(() => null)
    const detail = body && typeof body.detail === 'string' ? body.detail : `Request failed (${res.status})`
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}
const post = (body?: unknown): RequestInit => ({ method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export const getDay = () => call<Day>('/api/day')
export const setClock = (now_min: number) => call<Day>('/api/clock', post({ now_min }))
export const resetDay = () => call<{ day: Day }>('/api/reset', post()).then((r) => r.day)
export const getLog = () => call<LogEntry[]>('/api/log')
export const reportStall = (ro_id: string, part_id: string, force_source: string | null = null, force_bay: 'hold' | 'roll_out' | null = null) =>
  call<Proposal>('/api/stalls', post({ ro_id, part_id, force_source, force_bay }))
export const getProposal = (id: number) => call<Proposal>(`/api/proposals/${id}`)
export const approveProposal = (proposal: Proposal, option: string) => call<{ day: Day }>(`/api/proposals/${proposal.id}/approve`, post({ option, plan_version: proposal.plan_version, ro_id: proposal.ro_id })).then((r) => r.day)
export const dismissProposal = (id: number) => call<Day>(`/api/proposals/${id}/dismiss`, post())

const wordsOnTheirWay = new Map<string, Promise<PlanWords>>()
/** Why this plan, and what the customer is told (spec 103). One request per plan at a time; asked again once if the day moved on meanwhile. */
export function getWords(proposalId: number, option: string): Promise<PlanWords> {
  const key = `${proposalId}:${option}`
  const running = wordsOnTheirWay.get(key)
  if (running) return running
  const ask = () => call<PlanWords>(`/api/proposals/${proposalId}/words`, post({ option }))
  const asked = ask()
    .catch((e: unknown) => { if (e instanceof Error && e.message.startsWith('The demo day changed')) return ask(); throw e })
    .finally(() => wordsOnTheirWay.delete(key))
  wordsOnTheirWay.set(key, asked)
  return asked
}
export const readNote = (text: string) => call<NoteReading>('/api/intake', post({ text }))
export const getIntakeInfo = () => call<IntakeInfo>('/api/intake/info')
export const getPrecheck = () => call<Precheck>('/api/precheck')
/** What waits on each role, and whose turn it is (spec 122). */
export const getRoles = () => call<RolesNow>('/api/roles')
export const orderPrecheck = () => call<{ precheck: Precheck; day: Day }>('/api/precheck/order', post())
export const checkLate = (ro_id: string, part_id: string, arrives_min: number) => call<LateCheck>('/api/late/check', post({ ro_id, part_id, arrives_min }))
/** What is known about the source of a part on its way: a new time, that it cannot supply, or nothing (no answer). */
export interface SourceNews { arrives_min?: number; cannot_supply?: boolean; force_source?: string | null }
export const replanLate = (ro_id: string, part_id: string, news: SourceNews = {}) => call<Proposal>('/api/late/replan', post({ ro_id, part_id, ...news }))
export const answerRequest = (ro_id: string, part_id: string, answer: 'confirmed' | 'received') =>
  call<{ day: Day }>('/api/requests/answer', post({ ro_id, part_id, answer })).then((r) => r.day)
export const confirmLate = (ro_id: string, part_id: string, arrives_min: number) =>
  call<{ day: Day }>('/api/late/confirm', post({ ro_id, part_id, arrives_min })).then((r) => r.day)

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
