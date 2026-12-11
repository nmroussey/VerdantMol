import { useNavigate } from 'react-router-dom'
import { AppShell } from '../../shell/AppShell'
import { useStore } from '../../state/session'
import { NotYetRebuilt } from './NotYetRebuilt'
import { Viewer3D } from './Viewer3D'

const name = (p?: string | null) => (p ? (p.split('/').pop() ?? p) : '—')

/** Viewer page. Wave 1 shows the Loaded card; the 3D viewer is wave 4. */
export function ViewerScreen() {
  const navigate = useNavigate()
  const { session, trajInfo } = useStore()
  const info = trajInfo?.summary
  return (
    <AppShell active="viewer" backPath="/simulation/load">
      <div className="flex gap-5 items-start">
        <aside className="w-[260px] shrink-0 bg-panel border border-field rounded-xl p-4 text-[12px] flex flex-col gap-1.5">
          <div className="text-[11px] font-semibold text-text-3 mb-1">Loaded</div>
          <div className="font-mono text-text truncate" title={session?.pdbPath}>
            {name(session?.pdbPath)}
          </div>
          <div className="font-mono text-leaf truncate" title={session?.dcdPath ?? ''}>
            {name(session?.dcdPath)}
          </div>
          <div className="text-text-2">
            {trajInfo?.nFrames ?? '—'} frames
            {info && ` · ${info.n_atoms.toLocaleString()} atoms`}
          </div>
          {info && (
            <div className="text-text-3 leading-relaxed">
              {info.protein_residues} protein residues
              {info.ligands.length > 0 &&
                ` · ligand ${info.ligands.map((l) => l.resname).join(', ')}`}
              {info.ions.map((i) => ` · ${i.count} ${i.label} (${i.resname})`).join('')}
              {info.water_residues > 0 && ` · ${info.water_residues.toLocaleString()} waters`}
            </div>
          )}
          <button
            type="button"
            onClick={() => navigate('/simulation/load')}
            className="mt-2 self-start px-2.5 py-1 rounded-md border border-border bg-surface-2 text-text-2 hover:text-text"
          >
            Reload
          </button>
        </aside>
        {session ? (
          <Viewer3D session={session} nFrames={trajInfo?.nFrames ?? 1} />
        ) : (
          <NotYetRebuilt what="3D viewer" wave={4} />
        )}
      </div>
    </AppShell>
  )
}
