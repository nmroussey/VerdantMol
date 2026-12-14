import { useCallback, useEffect, useRef, useState } from 'react'
import { useStore } from '../state/session'

export interface ToolRunOptions {
  /** Hide the previous result while the new one is computed. */
  clearResult?: boolean
}

/** State for a tool that answers in one request: running flag, result, error. */
export function useToolRun<T>() {
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const ticket = useRef(0)
  const epoch = useStore((s) => s.resultEpoch)

  // A new system invalidates whatever this tool showed.
  useEffect(() => {
    if (epoch === 0) return
    ticket.current += 1
    setResult(null)
    setError(null)
    setRunning(false)
  }, [epoch])

  const run = useCallback(async (compute: () => Promise<T>, options: ToolRunOptions = {}) => {
    const mine = ++ticket.current
    setRunning(true)
    setError(null)
    if (options.clearResult) setResult(null)
    try {
      const value = await compute()
      if (mine === ticket.current) setResult(value)
    } catch (e) {
      if (mine === ticket.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (mine === ticket.current) setRunning(false)
    }
  }, [])

  return { running, result, error, run, setResult, setError }
}
