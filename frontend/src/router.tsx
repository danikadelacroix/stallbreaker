import { useSyncExternalStore } from 'react'
import type { AnchorHTMLAttributes } from 'react'

// Pages change without reloading the app (spec 130 rule 7): the address is the only state kept here.
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())
window.addEventListener('popstate', emit)

export const currentPath = () => window.location.pathname.replace(/\/+$/, '') || '/'

/** Open another page. `replace` leaves no step to go back to. */
export function go(to: string, replace = false) {
  if (to !== currentPath()) {
    if (replace) window.history.replaceState(null, '', to)
    else window.history.pushState(null, '', to)
    window.scrollTo(0, 0)
  }
  emit()
}

export function usePath(): string {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l) }, currentPath)
}

/** A link to another page of the app. A modified click still opens a new tab. */
export function Link({ to, onClick, ...rest }: { to: string } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a href={to} {...rest} onClick={(e) => {
      onClick?.(e)
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
      e.preventDefault()
      go(to)
    }} />
  )
}
