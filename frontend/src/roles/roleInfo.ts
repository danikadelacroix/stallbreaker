import { useCallback, useEffect, useState } from 'react'
import type { RoleId, RolesNow, TodoItem } from '../types'
import { getRoles, seen } from '../api'
import { usePoll } from '../usePoll'
import type { IconName } from './Icon'

export type Role = RoleId

/** The pages each person has, first page first (spec 130 rule 6, spec 132 rule 1, spec 133 rule 1, spec 135 rule 1, spec 136 rule 1).
 * `waits` marks the page where their to-do list is; `short` is the page's name in the phone's bottom bar. */
export const PAGES: Record<Role, { to: string; label: string; short?: string; icon: IconName; waits?: boolean }[]> = {
  manager: [
    { to: '/app/today', label: 'Today', icon: 'today' },
    { to: '/app/schedule', label: 'Schedule', icon: 'schedule', waits: true },
    { to: '/app/orders', label: 'Repair orders', short: 'Orders', icon: 'orders' },
    { to: '/app/customers', label: 'Customers', icon: 'customers' },
    { to: '/app/technicians', label: 'Technicians', icon: 'team' },
    { to: '/app/activity', label: 'Activity', icon: 'activity' },
  ],
  technician: [{ to: '/app/jobs', label: 'My jobs', icon: 'technician', waits: true }],
  parts: [
    { to: '/app/parts', label: 'Parts on order', icon: 'parts', waits: true },
    { to: '/app/parts-check', label: 'Parts check', icon: 'partscheck' },
    { to: '/app/stock', label: 'Stock', icon: 'stock' },
  ],
}
/** The page where a person does what waits on them (spec 130 rule 8, spec 132 rule 1). */
export const todoPage = (role: Role): string => PAGES[role].find((p) => p.waits)!.to
/** Whose page an address is, if it is a page at all. */
export function roleOfPage(path: string): Role | null {
  return (Object.keys(PAGES) as Role[]).find((r) => PAGES[r].some((p) => p.to === path)) ?? null
}

const ME = 'sb-technician'
/** The technician signed in on this browser (set by signing in), shared by every page. */
export function chosenTechnician(): string {
  try { return localStorage.getItem(ME) ?? '' } catch { return '' }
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

/** A short name for each kind of thing that waits on a person. */
export const TODO_TAGS: Record<TodoItem['kind'], string> = {
  report: 'Report it', decide: 'Decide', reported: 'Reported missing', redecide: 'Still needs a plan', plan_ahead: 'Plan ahead',
  chase: 'Chase the source', order_ahead: 'Order ahead', confirm: 'Get it confirmed', plan_changed: 'Your plan changed', tell_customer: 'Tell the customer', note: 'Note from a technician',
  cancel_order: 'Cancel the old request', approve_spend: 'Above the spending limit', flag: 'From a technician', move_up: 'Part came early', late_part: 'Needs a new plan', with_manager: 'With the service manager', review_shortage: 'Check the local vendor', part_here: 'Your part is here', restock: 'Replace the lent part', waiting: 'Waiting for a part', agent_did: 'Done by StallBreaker', customer_reply: 'From a customer', customer_answer: 'The customer answered',
}
/** What one waiting thing is about, in a few words. */
export const todoHeading = (i: TodoItem): string =>
  i.title ?? (i.kind === 'order_ahead' || i.kind === 'approve_spend' ? `${i.count} ${i.count === 1 ? 'part' : 'parts'} for later jobs` : `${i.ro_id} · ${i.part_name}`)
