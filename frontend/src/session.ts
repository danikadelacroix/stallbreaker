import { useSyncExternalStore } from 'react'
import type { People, RoleId } from './types'
import { forgetPerson } from './api'

/** Who this browser is signed in as (spec 130 rule 2). Every request carries it, and the server decides from it what
 * the person is sent and may do (spec 138). It is claimed, not proven: there are no passwords. */
export interface Session { role: RoleId; technician?: string }

const KEY = 'sb-user'
const TECHNICIAN = 'sb-technician'  // also read by roleInfo, for what waits on the technician
const FIRST_TECHNICIAN = 'Pooja'
let memory: string | null = null
const listeners = new Set<() => void>()

function raw(): string | null {
  try { return localStorage.getItem(KEY) ?? memory } catch { return memory }
}
function parse(text: string | null): Session | null {
  if (!text) return null
  try {
    const s = JSON.parse(text) as Session
    return s.role === 'manager' || s.role === 'parts' || s.role === 'technician' ? s : null
  } catch { return null }
}
export const getSession = (): Session | null => parse(raw())

export function signIn(role: RoleId, technician: string = FIRST_TECHNICIAN) {
  const next = JSON.stringify(role === 'technician' ? { role, technician } : { role })
  if (next !== raw()) forgetPerson()
  memory = next
  try {
    localStorage.setItem(KEY, memory)
    if (role === 'technician') localStorage.setItem(TECHNICIAN, technician)
  } catch { /* this visit only */ }
  listeners.forEach((l) => l())
}
export function signOut() {
  memory = null
  try { localStorage.removeItem(KEY); localStorage.removeItem(TECHNICIAN) } catch { /* this visit only */ }
  forgetPerson()
  listeners.forEach((l) => l())
}
/** The session, re-read whenever someone signs in or out. */
export function useSession(): Session | null {
  const text = useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l) }, raw)
  return parse(text)
}

export const TITLES: Record<RoleId, string> = { manager: 'Service manager', technician: 'Technician', parts: 'Parts counter' }
/** Each person's first page. */
export const HOME: Record<RoleId, string> = { manager: '/app/today', technician: '/app/jobs', parts: '/app/parts' }

export interface Person { role: RoleId; technician?: string; name: string; title: string }

/** The shop's people: the day has them, and so does the sign-in page's list. */
type Shop = Pick<People, 'staff' | 'technicians'>
/** The technician last signed in on this browser, offered first so a visitor can come back to them (spec 138 rule 13). */
function lastTechnician(day: Shop): string {
  let id: string | null = null
  try { id = localStorage.getItem(TECHNICIAN) } catch { /* this visit only */ }
  return id && day.technicians.some((t) => t.id === id) ? id : FIRST_TECHNICIAN
}

function person(day: Shop, role: RoleId, technician?: string): Person {
  const name = role === 'technician'
    ? day.technicians.find((t) => t.id === (technician ?? FIRST_TECHNICIAN))?.name ?? technician ?? FIRST_TECHNICIAN
    : day.staff.find((s) => s.role === role)?.name ?? TITLES[role]
  return { role, technician: role === 'technician' ? technician ?? FIRST_TECHNICIAN : undefined, name, title: TITLES[role] }
}
/** The person a session stands for, with their name from the day (spec 129). */
export const personOf = (day: Shop, s: Session): Person => person(day, s.role, s.technician)
/** The three people offered first when signing in or switching: the order the work passes between them. */
export const mainPeople = (day: Shop): Person[] => [person(day, 'manager'), person(day, 'technician', lastTechnician(day)), person(day, 'parts')]
/** The technicians besides the first one offered. */
export const otherTechnicians = (day: Shop): Person[] =>
  day.technicians.filter((t) => t.id !== lastTechnician(day)).map((t) => person(day, 'technician', t.id))

export const initials = (name: string) => name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
