import type { RoleId } from '../types'

/** Line drawings for the three roles, and two small marks. */
export function Icon({ name, size = 22 }: { name: RoleId | 'check' | 'collapse'; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {name === 'technician' && <path d="M15.5 3.5a4.5 4.5 0 0 0-4.2 6.1l-7 7a1.9 1.9 0 0 0 2.7 2.7l7-7a4.5 4.5 0 0 0 6.1-4.2l-2.6 2.6-2.7-.6-.6-2.7z" />}
      {name === 'manager' && <><rect x="5" y="4.5" width="14" height="16" rx="2" /><rect x="9" y="3" width="6" height="3.5" rx="1" /><path d="M9 13.5l2.2 2.2 4.3-4.7" /></>}
      {name === 'parts' && <><path d="M12 3.2l7.5 4.2v9.2L12 20.8l-7.5-4.2V7.4z" /><path d="M4.5 7.4 12 11.6l7.5-4.2M12 11.6v9.2" /></>}
      {name === 'check' && <path d="M5 12.5l4.5 4.5L19 7.5" />}
      {name === 'collapse' && <path d="M14.5 6l-6 6 6 6" />}
    </svg>
  )
}
