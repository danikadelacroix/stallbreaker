import { useRef, useState } from 'react'
import { dayIsShared, leaveSharedDay, shareLink } from '../api'

const Devices = () => (
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="2.5" y="5" width="12" height="9" rx="1.5" /><path d="M1 17.5h15" /><rect x="16.5" y="8.5" width="6" height="11" rx="1.5" />
  </svg>
)

/** "Use another device": a link and a QR code that open this day in another browser (spec 123 rules 5 to 7). */
export function ShareDay() {
  const [shared, setShared] = useState(dayIsShared)
  const [link, setLink] = useState('')
  const [code, setCode] = useState<{ size: number; path: string } | null>(null)
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLDialogElement>(null)

  const open = () => {
    const url = shareLink()  // from here on the day is marked as shared on this device
    setLink(url); setShared(true); setCopied(false)
    box.current?.showModal()
    // The QR encoder is only fetched when someone asks for the code.
    void import('qrcode-generator').then((qr) => {
      const made = qr.default(0, 'M')
      made.addData(url)
      made.make()
      const size = made.getModuleCount()
      let path = ''
      for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) if (made.isDark(r, c)) path += `M${c} ${r}h1v1h-1z`
      setCode({ size, path })
    }).catch(() => setCode(null))
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(link); setCopied(true) } catch { /* the link is in the box to copy by hand */ }
  }
  const leave = () => { leaveSharedDay(); window.location.assign('/demo') }

  return (
    <>
      <button type="button" className={`share-btn ${shared ? 'on' : ''}`} onClick={open}>
        <Devices /><span>{shared ? 'Shared day' : 'Use another device'}</span>
      </button>
      <dialog ref={box} className="share" aria-labelledby="share-h">
        <h2 id="share-h">Use this day on another device</h2>
        <p>Scan the code with a phone, or open the link on another laptop. Both devices then work on the same day: one person can be the technician while another is the service manager. What one does shows on the other within a few seconds.</p>
        <div className="share-code">
          {code
            ? (
              <svg viewBox={`-4 -4 ${code.size + 8} ${code.size + 8}`} role="img" aria-label="QR code that opens this day on another device" shapeRendering="crispEdges">
                <rect x="-4" y="-4" width={code.size + 8} height={code.size + 8} fill="#fff" /><path d={code.path} fill="#000" />
              </svg>
            )
            : <span className="muted small">Drawing the code…</span>}
        </div>
        <label className="share-link">The link<input readOnly value={link} onFocus={(e) => e.currentTarget.select()} /></label>
        <div className="actions">
          <button type="button" className="ghost" onClick={() => void copy()}>{copied ? 'Copied' : 'Copy the link'}</button>
          <button type="button" className="primary" onClick={() => box.current?.close()}>Done</button>
        </div>
        <p className="muted small">Anyone with this link can change this demo day, and only this one. It holds only the simulated shop.</p>
        <p className="small"><button type="button" className="link" onClick={leave}>Leave this shared day and start a day of my own</button></p>
      </dialog>
    </>
  )
}
