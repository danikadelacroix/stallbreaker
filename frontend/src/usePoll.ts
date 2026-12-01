import { useEffect, useEffectEvent } from 'react'

/** Run `work` every few seconds while the tab is visible, so one role sees what another did (spec 116 rule 3). */
export function usePoll(work: () => void | Promise<void>, ms = 4000) {
  const refresh = useEffectEvent(work)
  useEffect(() => {
    let running = false
    const poll = async () => {
      if (running || document.visibilityState !== 'visible') return
      running = true
      try { await refresh() } finally { running = false }
    }
    const id = window.setInterval(poll, ms)
    document.addEventListener('visibilitychange', poll)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', poll)
    }
  }, [ms])
}
