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
              <li><strong>Needs you</strong>, on the left, lists what is waiting. If the technician has reported RO-1013’s gasket kit, its decision is first; if not, press <strong>See the options</strong> on RO-1013.</li>
              <li>The recommended plan shows what it costs next to what happens if nobody re-plans. Preview it on the board, compare the sources, then approve.</li>
              <li>Pick any job on the board for its details. Switch to the parts counter to follow the order, and move the demo clock to see parts come due.</li>
            </ol>
          </>
        )}
      </div>
      <button type="button" className="ghost" onClick={close}>Got it</button>
    </section>
  )
}
