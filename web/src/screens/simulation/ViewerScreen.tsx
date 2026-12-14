import { useNavigate } from 'react-router-dom'
import { PageFrame } from '../../shell/PageFrame'
import { useStore } from '../../state/session'
import { NotYetRebuilt } from './NotYetRebuilt'
import { Viewer3D } from './Viewer3D'

const name = (p?: string | null) => (p ? (p.split('/').pop() ?? p) : '—')

/** Viewer page: a line about the loaded run above the 3D view. */
export function ViewerScreen() {
  const navigate = useNavigate()
  const { session, trajInfo } = useStore()
  const info = trajInfo?.summary
  return (
    <PageFrame currentTab="viewer" returnTo="/simulation/load">
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]">
        <span className="font-mono text-ink" title={session?.pdbPath}>
          {name(session?.pdbPath)}
        </span>
        <span className="font-mono text-leaf" title={session?.dcdPath ?? ''}>
          {name(session?.dcdPath)}
        </span>
        <span className="text-ink-muted">
          {trajInfo?.nFrames ?? '—'} frames
          {info && ` · ${info.n_atoms.toLocaleString()} atoms`}
          {info && ` · ${info.protein_residues} protein residues`}
          {info &&
            info.ligands.length > 0 &&
            ` · ligand ${info.ligands.map((l) => l.resname).join(', ')}`}
          {info?.ions.map((i) => ` · ${i.count} ${i.label} (${i.resname})`).join('')}
          {info && info.water_residues > 0 && ` · ${info.water_residues.toLocaleString()} waters`}
        </span>
        <button
          type="button"
          onClick={() => navigate('/simulation/load')}
          className="ml-auto px-2.5 py-1 rounded-md border border-line bg-card-raised text-ink-soft hover:text-ink"
        >
          Open another run
        </button>
      </div>
      <div className="flex gap-5 items-start">
        {session ? (
          <Viewer3D session={session} nFrames={trajInfo?.nFrames ?? 1} />
        ) : (
          <NotYetRebuilt what="3D viewer" wave={4} />
        )}
      </div>
    </PageFrame>
  )
}
