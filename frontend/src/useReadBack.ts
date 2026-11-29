import { useEffect, useState } from 'react'

const KEY = 'sb-readback'

/** Says aloud what was understood from a spoken note, with the browser's own voice (spec 120 rules 6, 7). */
export function useReadBack() {
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
  const [on, setOn] = useState(() => { try { return localStorage.getItem(KEY) !== 'off' } catch { return true } })
  const stop = () => { if (supported) window.speechSynthesis.cancel() }
  useEffect(() => stop, [])  // eslint-disable-line react-hooks/exhaustive-deps -- stop speaking when the box goes away

  const say = (text: string) => {
    if (!supported || !on) return
    const words = new SpeechSynthesisUtterance(text)
    words.lang = 'en-IN'
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(words)
  }
  const toggle = () => {
    const next = !on
    setOn(next)
    try { localStorage.setItem(KEY, next ? 'on' : 'off') } catch { /* this visit only */ }
    if (!next) stop()
  }
  return { supported, on, say, stop, toggle }
}
