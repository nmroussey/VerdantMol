import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { AppShell } from '../../shell/AppShell'
import { useStore } from '../../state/session'

/** Simulation pages need a loaded system; otherwise offer the Load page. */
export function RequireSystem({ active, children }: { active: string; children: ReactNode }) {
  const session = useStore((s) => s.session)
  const navigate = useNavigate()
  if (session) return <>{children}</>
  return (
    <AppShell active={active} backPath="/">
      <div className="h-full grid place-items-center">
        <div className="flex flex-col items-center gap-3 text-ink-muted text-[13px]">
          No session loaded
          <button
            type="button"
            onClick={() => navigate('/simulation/load')}
            className="px-[14px] py-[7px] rounded-lg border-0 bg-forest text-white text-[13px] font-medium"
          >
            Load files
          </button>
        </div>
      </div>
    </AppShell>
  )
}
