import { useEffect, useState } from 'react'
import { API_ROOT, request } from '../services/api'

let known: Promise<string[]> | null = null
/** Tools that have a script, asked once per page load. */
function scriptTools(): Promise<string[]> {
  known ??= request<{ tools: string[] }>('/api/how')
    .then((r) => r.tools)
    .catch(() => {
      known = null // try again next time instead of remembering the failure
      return []
    })
  return known
}

/**
 * The "?" box at the top right of an analysis tool. Hovering explains it;
 * clicking downloads a commented Python script that reproduces the tool's
 * calculation from the command line.
 */
export function HowGenerated({ tool }: { tool: string }) {
  const [has, setHas] = useState(false)
  useEffect(() => {
    let live = true
    void scriptTools().then((t) => live && setHas(t.includes(tool)))
    return () => {
      live = false
    }
  }, [tool])
  if (!has) return null
  const href = `${API_ROOT}/api/how/${tool}`
  return (
    <div className="group relative shrink-0">
      <a
        href={href}
        download={`verdantmol_${tool}.py`}
        aria-label="How was this data generated? Download the Python script"
        className="flex h-7 w-7 items-center justify-center rounded-[7px] border border-line bg-panel text-[13px] font-semibold text-ink-soft no-underline hover:border-leaf hover:text-leaf"
      >
        ?
      </a>
      {/* pt-1.5 bridges the gap so the pointer can reach the link */}
      <div className="hidden group-hover:block group-focus-within:block absolute right-0 top-full z-20 pt-1.5">
        <div className="w-[260px] rounded-lg border border-line bg-card-raised p-3 text-[12px] text-ink-soft shadow-lg">
          <div className="mb-1 font-semibold text-ink">How was this data generated?</div>
          <p className="mb-2 text-ink-muted">
            Download a commented Python script that runs this same calculation on your own computer,
            step by step. Run it with <span className="font-mono">--help</span> to see every option.
          </p>
          <a href={href} download={`verdantmol_${tool}.py`} className="text-leaf no-underline">
            ↓ Download verdantmol_{tool}.py
          </a>
        </div>
      </div>
    </div>
  )
}
