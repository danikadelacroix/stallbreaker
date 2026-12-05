import { useCallback, useEffect, useState } from 'react'
import type { RoleId, RolesNow } from '../types'
import { getRoles, seen } from '../api'
import { usePoll } from '../usePoll'
import type { IconName } from './Icon'

export type Role = RoleId

/** The pages each person has, first page first (spec 130 rule 6). `waits` marks the page where their to-do list is. */
export const PAGES: Record<Role, { to: string; label: string; icon: IconName; waits?: boolean }[]> = {
  manager: [
    { to: '/app/schedule', label: 'Schedule', icon: 'schedule', waits: true },
    { to: '/app/orders', label: 'Repair orders', icon: 'orders' },
    { to: '/app/activity', label: 'Activity', icon: 'activity' },
  ],
  technician: [{ to: '/app/jobs', label: 'My jobs', icon: 'technician', waits: true }],
  parts: [
    { to: '/app/parts', label: 'Parts on order', icon: 'parts', waits: true },
    { to: '/app/parts-check', label: 'Parts check', icon: 'partscheck' },
  ],
}
/** Whose page an address is, if it is a page at all. */
export function roleOfPage(path: string): Role | null {
  return (Object.keys(PAGES) as Role[]).find((r) => PAGES[r].some((p) => p.to === path)) ?? null
}

const ME = 'sb-technician'
/** The technician signed in on this browser (set by signing in), shared by every page. */
export function chosenTechnician(): string {
  try { return localStorage.getItem(ME) ?? 'Pooja' } catch { return 'Pooja' }
}

/** What waits on each role, refreshed with the screen every 4 seconds (spec 122 rule 11). */
export function useRoles() {
  const [now, setNow] = useState<RolesNow | null>(seen.roles)
  const refresh = useCallback(() => getRoles().then(setNow).catch(() => { /* the next round will try again */ }), [])
  useEffect(() => { void refresh() }, [refresh])
  usePoll(refresh)
  return { now, refresh }
}

/** The items waiting on one role; for the technician, only the signed-in technician's. */
export function waitingOn(now: RolesNow | null, role: Role, me = chosenTechnician()) {
  if (!now) return []
  const items = now.todo[role]
  return role === 'technician' ? items.filter((i) => i.technician === me) : items
}
