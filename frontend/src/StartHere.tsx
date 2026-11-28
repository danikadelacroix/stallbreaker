import { useState } from 'react'
import type { ReactNode } from 'react'

/** A short first-visit guide. Closed once, it stays closed on this browser (spec 115 rule 9). Each role has its own. */
export function StartHere({ id = 'sb-guide', children }: { id?: string; children?: ReactNode }) {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(id) !== 'closed' } catch { return true } })
  if (!open) return null
  const close = () => { try { localStorage.setItem(id, 'closed') } catch { /* closes for this visit only */ } setOpen(false) }
  return (
    <section className="guide" aria-label="Start here">
      <div>
        <p className="eyebrow">Start here</p>
        {children ?? (
          <>
            <p>It is 10:30 at Main Street, a simulated dealership: 40 repair orders, 10 technicians, 10 bays. Reset the day any time from the top bar.</p>
            <ol>
              <li>If the technician has reported RO-1013’s gasket kit, its plans are waiting above. If not, press <strong>See the options</strong> in the parts check below.</li>
              <li>Compare where the part can come from, press <strong>Show on the board</strong> to preview a plan, then approve one.</li>
              <li>Switch to the parts counter to follow the order. Move the demo clock to see ordered parts come due.</li>
            </ol>
          </>
        )}
      </div>
      <button type="button" className="ghost" onClick={close}>Got it</button>
    </section>
  )
}
