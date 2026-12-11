import { useNavigate } from 'react-router-dom'
import { useStore } from '../state/session'

const SUBTABS = [
  { id: 'macro', label: 'Macromolecule', path: '/simulation/macro' },
  { id: 'ligand', label: 'Ligand', path: '/simulation/ligand' },
] as const

/** Sub-tabs of Simulation Analysis's "System information" tab. */
export function SystemSubTabs({ active }: { active: 'macro' | 'ligand' }) {
  const navigate = useNavigate()
  const { trajInfo } = useStore()
  const noLigand = trajInfo !== null && trajInfo.ligResnames.length === 0
  return (
    <div className="flex gap-1.5 mb-5">
      {SUBTABS.map((t) => {
        const disabled = t.id === 'ligand' && noLigand
        const on = t.id === active
        return (
          <button
            key={t.id}
            type="button"
            disabled={disabled}
            title={disabled ? 'No ligand detected in this system' : undefined}
            onClick={() => navigate(t.path)}
            className={`px-4 py-1.5 rounded-full border text-[13px] ${
              disabled
                ? 'border-border text-text-3 opacity-40 cursor-not-allowed'
                : on
                  ? 'border-[#5CC25C] bg-[#173617] text-text font-semibold cursor-pointer'
                  : 'border-border bg-surface text-text-2 hover:text-text cursor-pointer'
            }`}
          >
            {t.label}
          </button>
        )
      })}
    </div>
  )
}
