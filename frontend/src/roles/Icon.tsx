import type { RoleId } from '../types'

export type IconName = RoleId | 'check' | 'collapse' | 'schedule' | 'orders' | 'activity' | 'partscheck' | 'today' | 'stock' | 'customers' | 'team' | 'more' | 'bell' | 'chevron' | 'signout' | 'search' | 'arrow'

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
      {name === 'today' && <><rect x="3.5" y="3.5" width="7" height="9" rx="1.5" /><rect x="13.5" y="3.5" width="7" height="5" rx="1.5" /><rect x="13.5" y="11.5" width="7" height="9" rx="1.5" /><rect x="3.5" y="15.5" width="7" height="5" rx="1.5" /></>}
      {name === 'stock' && <><path d="M3.5 20.5v-16M20.5 20.5v-16M3.5 9.5h17M3.5 16.5h17" /><rect x="6.5" y="5.5" width="4" height="4" rx="0.8" /><rect x="13" y="12" width="4.5" height="4.5" rx="0.8" /></>}
      {name === 'customers' && <><circle cx="12" cy="8" r="3.6" /><path d="M4.5 20c.6-4 3.6-6 7.5-6s6.9 2 7.5 6" /></>}
      {name === 'team' && <><circle cx="9" cy="8.5" r="3.2" /><path d="M3 19.5c.5-3.4 2.8-5.2 6-5.2s5.5 1.8 6 5.2M15.5 5.6a3.2 3.2 0 0 1 0 5.8M17.6 14.7c1.9.7 3.1 2.3 3.4 4.8" /></>}
      {name === 'more' && <><circle cx="5.5" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="18.5" cy="12" r="1.2" /></>}
      {name === 'bell' && <path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 20.5a2.2 2.2 0 0 0 4 0" />}
      {name === 'chevron' && <path d="M7 10l5 5 5-5" />}
      {name === 'signout' && <path d="M14 5H7a1.5 1.5 0 0 0-1.5 1.5v11A1.5 1.5 0 0 0 7 19h7M10.5 12h9.5M17 8.5l3.5 3.5-3.5 3.5" />}
      {name === 'search' && <><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></>}
      {name === 'arrow' && <path d="M5 12h14M13.5 6.5 19 12l-5.5 5.5" />}
    </svg>
  )
}
