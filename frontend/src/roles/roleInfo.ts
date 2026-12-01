import { useCallback, useEffect, useState } from 'react'
import type { RoleId, RolesNow } from '../types'
import { getRoles } from '../api'
import { usePoll } from '../usePoll'

export type Role = RoleId

/** What each role is for, what it can do, and what is not its job (spec 116, shown by spec 122). */
export const ROLES: { id: Role; name: string; short: string; verb: string; job: string; does: string; can: string[]; notYours: string[] }[] = [
  {
    id: 'technician', name: 'Technician', short: 'Technician', verb: 'Reports', job: 'Fixes the cars on the board',
    does: 'See your jobs for the day and report a missing part by voice or text.',
    can: ['See your own jobs and their parts', 'Report a missing part, by voice or by typing', 'Say a part has arrived'],
    notYours: ['Choosing a plan or a source', 'Costs'],
  },
  {
    id: 'manager', name: 'Service manager', short: 'Manager', verb: 'Decides', job: 'Decides how the day changes',
    does: 'See what needs a decision, compare the plans on the board, and approve one.',
    can: ['Compare plans and approve one', 'Plan a shortage before anyone reports it', 'See every bay and every job', 'Move the demo clock'],
    notYours: ['Chasing sources day to day: the parts counter does that'],
  },
  {
    id: 'parts', name: 'Parts counter', short: 'Parts', verb: 'Gets parts in', job: 'Gets every part in on time',
    does: 'Track every ordered part, record what the source said, and order ahead.',
    can: ['Order parts that arrive in time, within the $50 limit', 'Record what a source says', 'Chase a source that is late or silent'],
    notYours: ['Choosing a new plan: news that needs one goes to the service manager', 'Changing the schedule'],
  },
]
export const roleOf = (id: Role) => ROLES.find((r) => r.id === id)!

const ME = 'sb-technician'
/** The technician chosen on the technician screen, shared by every screen in this browser. */
export function chosenTechnician(): string {
  try { return localStorage.getItem(ME) ?? 'Pooja' } catch { return 'Pooja' }
}
export function chooseTechnician(name: string) {
  try { localStorage.setItem(ME, name) } catch { /* this visit only */ }
}

/** What waits on each role, refreshed with the screen every 4 seconds (spec 122 rule 11). */
export function useRoles() {
  const [now, setNow] = useState<RolesNow | null>(null)
  const refresh = useCallback(() => getRoles().then(setNow).catch(() => { /* the next round will try again */ }), [])
  useEffect(() => { void refresh() }, [refresh])
  usePoll(refresh)
  return { now, refresh }
}

/** The items waiting on one role; for the technician, only the chosen technician's. */
export function waitingOn(now: RolesNow | null, role: Role, me = chosenTechnician()) {
  if (!now) return []
  const items = now.todo[role]
  return role === 'technician' ? items.filter((i) => i.technician === me) : items
}
