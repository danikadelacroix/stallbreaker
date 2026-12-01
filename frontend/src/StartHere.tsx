import { useState } from 'react'
import type { ReactNode } from 'react'

/** A short first-visit guide. Closed once, it stays closed on this browser (spec 115 rule 9). Each role has its own. */
export function StartHere({ id = 'sb-guide-manager-121', children }: { id?: string; children?: ReactNode }) {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(id) !== 'closed' } catch { return true } })
  if (!open) return null
  const close = () => { try { localStorage.setItem(id, 'closed') } catch { /* closes for this visit only */ } setOpen(false) }
  return (
    <section className="guide" aria-label="Start here">
      <div>
        <p className="eyebrow">Start here</p>
        {children ?? (
          <>
            <p>For a clean rehearsal, press <strong>Reset day</strong>, then report RO-1013’s gasket kit as Pooja in the Technician tab.</p>
            <ol>
              <li>Find the <strong>Reported missing</strong> entry in <strong>Needs you</strong> and press <strong>See the options</strong>.</li>
              <li>Compare the plan to waiting for the same supplier, then approve it. Parts can now record a refusal.</li>
              <li>Approve the replacement plan Parts sends back. Parts can then record receipt.</li>
            </ol>
          </>
        )}
      </div>
      <button type="button" className="ghost" onClick={close}>Got it</button>
    </section>
  )
}
