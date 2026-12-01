import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { Landing } from './Landing.tsx'
import { RolePicker } from './roles/RolePicker.tsx'
import { TechnicianView } from './roles/TechnicianView.tsx'
import { PartsView } from './roles/PartsView.tsx'
import { joinFromAddress } from './api.ts'

// The landing page at /, the role picker at /demo, and one view per role under it (specs 115, 116).
// A link from another device carries the day to join (spec 123 rule 6).
const joined = joinFromAddress()
const path = window.location.pathname.replace(/\/+$/, '')
const page = path === '/demo' ? <RolePicker joined={joined} />
  : path === '/demo/manager' ? <App />
  : path === '/demo/technician' ? <TechnicianView />
  : path === '/demo/parts' ? <PartsView />
  : <Landing />

createRoot(document.getElementById('root')!).render(<StrictMode>{page}</StrictMode>)
