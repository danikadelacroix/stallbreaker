import { useEffect, useRef, useState } from 'react'
import type { NoteReading, Order, Photo } from './types'
import { clock, photoUrl, readPhoto } from './api'
import { shrink } from './photo'

const CameraIcon = () => (
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" /><circle cx="12" cy="13" r="3.5" />
  </svg>
)

/** One picture, asked for from the server as the person signed in (spec 140 rule 8). */
function Picture({ id, alt, className }: { id: string; alt: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let alive = true
    setSrc(null); setFailed(false)
    photoUrl(id).then((url) => { if (alive) setSrc(url) }).catch(() => { if (alive) setFailed(true) })
    return () => { alive = false }
  }, [id])
  if (failed) return <span className={`ph-missing ${className ?? ''}`}>Could not load</span>
  return src ? <img className={className} src={src} alt={alt} /> : <span className={`ph-loading ${className ?? ''}`} aria-label="Loading the photo" />
}

/** A job's photos as small pictures. Tapping one opens it full size (spec 140 rule 7). */
export function Photos({ photos, roId }: { photos: Photo[]; roId: string }) {
  const [open, setOpen] = useState<Photo | null>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(null) }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])
  if (photos.length === 0) return null
  return (
    <>
      <ul className="ph-row">
        {photos.map((p, n) => (
          <li key={p.id}>
            <button type="button" className="ph-thumb" onClick={() => setOpen(p)} aria-label={`Open photo ${n + 1} of ${roId}`}>
              <Picture id={p.id} alt={`Photo ${n + 1} of ${roId}`} />
            </button>
          </li>
        ))}
      </ul>
      {open && (
        <div className="ph-full" role="dialog" aria-modal="true" aria-label={`Photo of ${roId}`} onClick={() => setOpen(null)}>
          <figure onClick={(e) => e.stopPropagation()}>
            <Picture id={open.id} alt={`Photo of ${roId}`} />
            <figcaption>
              <span>{roId} · added {clock(open.at_min)}{open.by ? ` by ${open.by}` : ''}</span>
              <button type="button" className="ghost" onClick={() => setOpen(null)}>Close</button>
            </figcaption>
          </figure>
        </div>
      )}
    </>
  )
}

interface JobPhotosProps {
  order: Order; busy: boolean
  /** A vision model is set up, so a label can be read (spec 140 rule 11). */
  reads: boolean
  /** Keep the picture with the job. True once the server has it. */
  onAdd: (roId: string, image: string) => Promise<boolean>
  /** The reading was confirmed: report that part missing. */
  onReport: (roId: string, partId: string) => Promise<boolean>
}

/** The technician's side of a job's photos: the pictures, a button to add one, and a way to have the label read (spec 140 rules 5, 11 to 14). */
export function JobPhotos({ order, busy, reads, onAdd, onReport }: JobPhotosProps) {
  const picker = useRef<HTMLInputElement>(null)
  const [working, setWorking] = useState<'adding' | 'reading' | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [reading, setReading] = useState<NoteReading | null>(null)
  const open = order.status !== 'done'
  const last = order.photos[order.photos.length - 1]

  const picked = async (file: File | undefined) => {
    if (!file) return
    setWorking('adding'); setProblem(null); setReading(null)
    try { await onAdd(order.id, await shrink(file)) } catch (e) { setProblem(e instanceof Error ? e.message : 'Could not add the photo') } finally { setWorking(null) }
  }
  const read = () => {
    setWorking('reading'); setProblem(null); setReading(null)
    readPhoto(last.id).then(setReading)
      .catch((e: unknown) => setProblem(e instanceof Error ? e.message : 'Could not read the photo'))
      .finally(() => setWorking(null))
  }
  if (!open && order.photos.length === 0) return null
  return (
    <div className="ph-job">
      <Photos photos={order.photos} roId={order.id} />
      {open && (
        <div className="ph-acts">
          <input ref={picker} type="file" accept="image/*" hidden onChange={(e) => { void picked(e.target.files?.[0]); e.target.value = '' }} />
          {order.photos.length < 3 && (
            <button type="button" className="ghost job-act" disabled={busy || working !== null} onClick={() => picker.current?.click()}>
              <CameraIcon /> {working === 'adding' ? 'Adding…' : order.photos.length ? 'Add another photo' : 'Add a photo'}
            </button>
          )}
          {reads && last && (
            <button type="button" className="ghost job-act" disabled={busy || working !== null} onClick={read} title="The photo is sent to an AI service to be read">
              {working === 'reading' ? 'Reading…' : 'Read the label · AI'}
            </button>
          )}
        </div>
      )}
      {problem && <p className="error" role="alert">{problem}</p>}
      {reading && (
        <div className={`reading ${reading.kind === 'unclear' ? 'unclear' : ''}`} role="status">
          {reading.kind === 'unclear' ? (
            <>
              <p className="eyebrow alert">Could not read this photo</p>
              <p>{reading.why_unclear}</p>
              <p className="muted small">Nothing was reported. The photo stays with the job. Use “Report missing” on the part instead.</p>
              <div className="actions"><button type="button" className="ghost" onClick={() => setReading(null)}>Close</button></div>
            </>
          ) : (
            <>
              <p className="eyebrow">Is this right?</p>
              <p className="understood"><strong>{reading.part_name} is missing or wrong</strong></p>
              <p className="muted small">The label reads “{reading.quote}”. Check it against the photo.</p>
              <div className="actions">
                <button type="button" className="ghost" disabled={busy} onClick={() => setReading(null)}>No, that is wrong</button>
                <button type="button" className="primary" disabled={busy} onClick={async () => { if (await onReport(reading.ro_id!, reading.part_id!)) setReading(null) }}>
                  Yes, send to the service manager
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
