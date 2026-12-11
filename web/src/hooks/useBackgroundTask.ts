import { useCallback, useEffect, useRef, useState } from 'react'
import { tasks } from '../services/api'
import { useStore } from '../state/session'

export interface BackgroundTaskOptions {
  /** Name used in messages, e.g. "Ion–water RDF". */
  label?: string
  clearResult?: boolean
}

const FIRST_POLL_MS = 400
const MAX_POLL_MS = 2000

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * Runs a server-side background task and polls it until it finishes.
 * The page stays responsive, and the task keeps going while the tool's
 * panel is hidden; its result shows when the panel is visible again.
 */
export function useBackgroundTask<T>() {
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const ticket = useRef(0)
  const alive = useRef(true)
  const epoch = useStore((s) => s.resultEpoch)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    if (epoch === 0) return
    ticket.current += 1
    setResult(null)
    setError(null)
    setRunning(false)
  }, [epoch])

  const run = useCallback(
    async (tool: string, params: Record<string, unknown>, options: BackgroundTaskOptions = {}) => {
      const mine = ++ticket.current
      const current = () => alive.current && mine === ticket.current
      const label = options.label ?? tool
      setRunning(true)
      setError(null)
      if (options.clearResult) setResult(null)
      try {
        const { id } = await tasks.start(tool, params)
        let wait = FIRST_POLL_MS
        for (;;) {
          await pause(wait)
          if (!current()) return
          const state = await tasks.state<T>(id)
          if (state.state === 'succeeded') {
            if (current()) setResult(state.result ?? null)
            break
          }
          if (state.state === 'failed') {
            throw new Error(state.error || `${label} failed.`)
          }
          wait = Math.min(MAX_POLL_MS, Math.round(wait * 1.5))
        }
      } catch (e) {
        if (current()) setError(e instanceof Error ? e.message : String(e))
      } finally {
        if (current()) setRunning(false)
      }
    },
    [],
  )

  return { running, result, error, run, setError }
}
