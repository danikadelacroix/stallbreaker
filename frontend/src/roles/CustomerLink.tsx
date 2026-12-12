import { useRef, useState } from 'react'
import { customerLink } from '../api'

/** The customer's own page for one car: a link and a QR code to give them (spec 156 rule 1). */
export function CustomerLink({ ro, customer }: { ro: string; customer: string }) {
  const [link, setLink] = useState('')
  const [code, setCode] = useState<{ size: number; path: string } | null>(null)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const box = useRef<HTMLDialogElement>(null)

  const open = () => {
    setCopied(false); setError(''); setCode(null)
    box.current?.showModal()
    customerLink(ro).then((url) => {
      setLink(url)
      return import('qrcode-generator').then((qr) => {
        const made = qr.default(0, 'M')
        made.addData(url)
        made.make()
        const size = made.getModuleCount()
        let path = ''
        for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) if (made.isDark(r, c)) path += `M${c} ${r}h1v1h-1z`
        setCode({ size, path })
      })
    }).catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(link); setCopied(true) } catch { /* the link is in the box to copy by hand */ }
  }
  return (
    <>
      <button type="button" className="ghost" onClick={open}>{customer}’s page</button>
      <dialog ref={box} className="share" aria-labelledby={`cl-${ro}`}>
        <h2 id={`cl-${ro}`}>{customer}’s page for {ro}</h2>
        <p>Scan it with their phone, or send them the link.</p>
        <div className="share-code">
          {code
            ? (
              <svg viewBox={`-4 -4 ${code.size + 8} ${code.size + 8}`} role="img" aria-label={`QR code that opens ${customer}’s page`} shapeRendering="crispEdges">
                <rect x="-4" y="-4" width={code.size + 8} height={code.size + 8} fill="#fff" /><path d={code.path} fill="#000" />
              </svg>
            )
            : <span className="muted small">{error || 'Making the link…'}</span>}
        </div>
        <label className="share-link">The link<input readOnly value={link} onFocus={(e) => e.currentTarget.select()} /></label>
        <div className="actions">
          <button type="button" className="ghost" disabled={!link} onClick={() => void copy()}>{copied ? 'Copied' : 'Copy the link'}</button>
          {link && <a className="ghost" href={link} target="_blank" rel="noreferrer">Open it</a>}
          <button type="button" className="primary" onClick={() => box.current?.close()}>Done</button>
        </div>
        <p className="muted small">Whoever has this link sees this car only.</p>
      </dialog>
    </>
  )
}
