import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { SignIn } from './SignIn.tsx'
import { ActivityPage } from './ActivityPage.tsx'
import { TodayPage } from './TodayPage.tsx'
import { StockPage } from './StockPage.tsx'
import { CustomersPage } from './CustomersPage.tsx'
import { TechniciansPage } from './TechniciansPage.tsx'
import { TechnicianView } from './roles/TechnicianView.tsx'
import { PartsView } from './roles/PartsView.tsx'
import { joinFromAddress } from './api.ts'
import { currentPath, go, usePath } from './router.tsx'
import { HOME, signIn, useSession } from './session.ts'
import { roleOfPage } from './roles/roleInfo.ts'
import type { RoleId } from './types.ts'

// A link from another device carries the day to join (spec 123 rule 6); it opens on sign-in (spec 130 rule 4).
const joined = joinFromAddress()
// Addresses from before there was a sign-in still open the right place (spec 130 rule 4).
const old = /^\/demo(?:\/(manager|technician|parts))?$/.exec(currentPath())
if (old) {
  const role = old[1] as RoleId | undefined
  if (role) signIn(role)
  window.history.replaceState(null, '', role ? HOME[role] : '/')
}

/** Sign-in at /, and each person's own pages under /app (spec 130 rules 1 to 3, 6). */
function Root() {
  const path = usePath()
  const session = useSession()
  const pageRole = roleOfPage(path)
  const to = path === '/' ? (session && !joined ? HOME[session.role] : null)
    : !pageRole || !session ? '/'
    : pageRole !== session.role ? HOME[session.role] : null
  useEffect(() => { if (to) go(to, true) }, [to])
  if (to) return null
  if (path === '/' || !session) return <SignIn joined={joined} />
  if (session.role === 'technician') return <TechnicianView />
  if (session.role === 'parts') return path === '/app/stock' ? <StockPage /> : <PartsView page={path === '/app/parts-check' ? 'check' : 'orders'} />
  if (path === '/app/today') return <TodayPage />
  if (path === '/app/customers') return <CustomersPage />
  if (path === '/app/technicians') return <TechniciansPage />
  return path === '/app/activity' ? <ActivityPage /> : <App page={path === '/app/orders' ? 'orders' : 'schedule'} />
}

createRoot(document.getElementById('root')!).render(<StrictMode><Root /></StrictMode>)
