import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileBrowser } from '../../files/FileBrowser'
import { system } from '../../services/api'
import { AppShell } from '../../shell/AppShell'
import { useStore } from '../../state/session'

const labelCls = 'text-[11px] font-semibold text-text-3'
const fieldCls =
  'px-2.5 py-1.5 rounded-lg border border-border bg-bg text-[13px] text-text outline-none focus:border-mint-border'

function FileSlot({
  tag,
  tone,
  note,
  path,
  onPath,
}: {
  tag: string
  tone: 'pdb' | 'traj'
  note: string
  path: string
  onPath: (path: string) => void
}) {
  const [draft, setDraft] = useState('')
  const badge = tone === 'pdb' ? 'bg-sky text-sky-text' : 'bg-mint text-mint-text'
  return (
    <div
      className={`rounded-lg px-3 py-2.5 bg-panel border-[1.5px] ${
        path ? 'border-[#2a6f2a]' : 'border-[#2a2c33]'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className={`px-1.5 py-px rounded-[3px] text-[12px] font-semibold ${badge}`}>
          {tag}
        </span>
        {path && (
          <button
            type="button"
            aria-label={`Clear ${tag}`}
            onClick={() => onPath('')}
            className="bg-transparent border-0 text-text-4 hover:text-text text-[13px]"
          >
            ✕
          </button>
        )}
      </div>
      {path ? (
        <div className="mt-1 text-[13px] text-text truncate" title={path}>
          {path.split('/').pop()}
        </div>
      ) : (
        <div className="mt-1 text-[11px] text-text-5">{note}</div>
      )}
      <input
        aria-label={`${tag} path`}
        placeholder="or paste path..."
        value={path || draft}
        onChange={(e) => {
          setDraft(e.target.value)
          if (path) onPath('')
        }}
        onBlur={() => draft.trim() && onPath(draft.trim())}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && draft.trim()) onPath(draft.trim())
        }}
        className={`${fieldCls} mt-2 w-full text-[11px] ${path ? 'font-mono' : ''}`}
      />
    </div>
  )
}

/** Simulation Analysis entry: pick a topology (+ trajectory), then Load. */
export function LoadScreen() {
  const navigate = useNavigate()
  const { session, setSession, setTrajInfo, clearResultCaches, setAppMode } = useStore()
  const [pdb, setPdb] = useState(session?.pdbPath ?? '')
  const [dcd, setDcd] = useState(session?.dcdPath ?? '')
  const [ligand, setLigand] = useState(session?.ligName ?? 'LIG')
  const [align, setAlign] = useState(session?.align ?? false)
  const [stride, setStride] = useState(String(session?.stride ?? 1))
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const load = async () => {
    setBusy(true)
    setProblem(null)
    try {
      const summary = await system.open(pdb, dcd || null)
      clearResultCaches()
      setSession({
        pdbPath: summary.topology,
        dcdPath: summary.trajectory,
        ligName: ligand.trim() || 'LIG',
        align,
        stride: Math.max(1, Number.parseInt(stride, 10) || 1),
      })
      setTrajInfo({
        nFrames: summary.n_frames,
        ligResnames: summary.ligands.map((l) => l.resname),
        summary,
      })
      setAppMode('traj')
      navigate('/simulation/viewer')
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell title="Load trajectory" backOnly backPath="/">
      <div className="flex gap-5 h-full min-h-0">
        <div className="flex-1 min-w-0 min-h-0">
          <FileBrowser
            onTopology={setPdb}
            onTrajectory={setDcd}
            topologyPath={pdb}
            trajectoryPath={dcd}
          />
        </div>
        <aside className="w-[300px] shrink-0 bg-panel border border-field rounded-xl p-4 flex flex-col gap-4 overflow-y-auto">
          <div className="flex flex-col gap-2.5">
            <span className={labelCls}>Selected Files</span>
            <FileSlot tag="PDB" tone="pdb" note="None — required" path={pdb} onPath={setPdb} />
            <FileSlot tag="DCD" tone="traj" note="Optional" path={dcd} onPath={setDcd} />
          </div>
          <hr className="border-0 border-t border-border" />
          <div className="flex flex-col gap-3">
            <span className={labelCls}>Options</span>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-medium text-text-3">Ligand residue name</span>
              <input
                value={ligand}
                onChange={(e) => setLigand(e.target.value)}
                className={`${fieldCls} w-[100px]`}
              />
            </label>
            <label className="flex items-center gap-2 text-[12px] text-text">
              <input type="checkbox" checked={align} onChange={(e) => setAlign(e.target.checked)} />
              Align all frames to frame 0
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-medium text-text-3">Stride</span>
              <input
                type="number"
                min={1}
                value={stride}
                onChange={(e) => setStride(e.target.value)}
                className={`${fieldCls} w-[60px]`}
              />
            </label>
          </div>
          <hr className="border-0 border-t border-border" />
          {problem && (
            <div className="rounded-lg bg-danger border border-[#5a2626] px-3 py-2 text-[12px] text-danger-text">
              {problem}
            </div>
          )}
          <button
            type="button"
            disabled={!pdb || busy}
            onClick={() => void load()}
            className="w-full px-[14px] py-[7px] rounded-lg border-0 bg-accent text-white text-[13px] font-medium disabled:opacity-50"
          >
            {busy ? 'Checking…' : 'Load →'}
          </button>
        </aside>
      </div>
    </AppShell>
  )
}
