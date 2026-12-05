import type { RoleId } from '../types'

export type IconName = RoleId | 'check' | 'collapse' | 'schedule' | 'orders' | 'activity' | 'partscheck' | 'bell' | 'chevron' | 'signout' | 'search' | 'arrow'

/** Line drawings: the three roles, the pages, and a few small marks. */
export function Icon({ name, size = 22 }: { name: IconName; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {name === 'technician' && <path d="M15.5 3.5a4.5 4.5 0 0 0-4.2 6.1l-7 7a1.9 1.9 0 0 0 2.7 2.7l7-7a4.5 4.5 0 0 0 6.1-4.2l-2.6 2.6-2.7-.6-.6-2.7z" />}
      {name === 'manager' && <><rect x="5" y="4.5" width="14" height="16" rx="2" /><rect x="9" y="3" width="6" height="3.5" rx="1" /><path d="M9 13.5l2.2 2.2 4.3-4.7" /></>}
      {name === 'parts' && <><path d="M12 3.2l7.5 4.2v9.2L12 20.8l-7.5-4.2V7.4z" /><path d="M4.5 7.4 12 11.6l7.5-4.2M12 11.6v9.2" /></>}
      {name === 'check' && <path d="M5 12.5l4.5 4.5L19 7.5" />}
      {name === 'collapse' && <path d="M14.5 6l-6 6 6 6" />}
      {name === 'schedule' && <><rect x="3.5" y="4.5" width="17" height="15" rx="2" /><path d="M3.5 9.5h17M7.5 13h5M11 16h6" /></>}
      {name === 'orders' && <path d="M8.5 6.5h11M8.5 12h11M8.5 17.5h11M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" />}
      {name === 'activity' && <><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>}
      {name === 'partscheck' && <><rect x="5" y="4.5" width="14" height="16" rx="2" /><path d="M9 3h6v3.5H9zM8.5 11h7M8.5 15h4.5" /></>}
      {name === 'bell' && <path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 20.5a2.2 2.2 0 0 0 4 0" />}
      {name === 'chevron' && <path d="M7 10l5 5 5-5" />}
      {name === 'signout' && <path d="M14 5H7a1.5 1.5 0 0 0-1.5 1.5v11A1.5 1.5 0 0 0 7 19h7M10.5 12h9.5M17 8.5l3.5 3.5-3.5 3.5" />}
      {name === 'search' && <><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></>}
      {name === 'arrow' && <path d="M5 12h14M13.5 6.5 19 12l-5.5 5.5" />}
    </svg>
  )
}
