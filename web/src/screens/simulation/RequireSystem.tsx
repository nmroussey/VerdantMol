import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageFrame } from '../../shell/PageFrame'
import { useStore } from '../../state/session'
import { useAutoResolveLigand } from './tools/LigandResnamePicker'

/**
 * Simulation pages need a loaded system; otherwise offer the Load page.
 * Every page under it (the Viewer included, which is the first one opened)
 * also gets the ligand residue name resolved from the topology, so the
 * ligand is drawn and analysed without visiting Analysis first.
 */
export function RequireSystem({ active, children }: { active: string; children: ReactNode }) {
  const session = useStore((s) => s.session)
  const navigate = useNavigate()
  useAutoResolveLigand()
  if (session) return <>{children}</>
  return (
    <PageFrame currentTab={active} returnTo="/">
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
    </PageFrame>
  )
}
