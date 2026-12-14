import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileBrowser } from '../../files/FileBrowser'
import { files, system } from '../../services/api'
import { PageFrame } from '../../shell/PageFrame'
import { useStore } from '../../state/session'
import { Button } from '../../ui/Button'

const fieldCls =
  'px-2.5 py-1.5 rounded-lg border border-line bg-base text-[13px] text-ink outline-none focus:border-fern-edge'

const RECENT_KEY = 'verdantmol.recentRuns'
type Run = { pdb: string; dcd: string }
type Slot = 'pdb' | 'dcd'

const fileName = (p: string) => p.split('/').pop() ?? p

function recentRuns(): Run[] {
  try {
    const list = JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]')
    return Array.isArray(list) ? list.filter((r) => typeof r?.pdb === 'string') : []
  } catch {
    return []
  }
}

function remember(run: Run) {
  const others = recentRuns().filter((r) => r.pdb !== run.pdb || r.dcd !== run.dcd)
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify([run, ...others].slice(0, 5)))
  } catch {
    // Storage can be off (private windows); the list is only a convenience.
  }
}

function FileTarget({
  title,
  note,
  path,
  onPath,
  onBrowse,
}: {
  title: string
  note: string
  path: string
  onPath: (path: string) => void
  onBrowse: () => void
}) {
  const [draft, setDraft] = useState('')
  const commit = () => draft.trim() && onPath(draft.trim())
  return (
    <div
      className={`flex-1 basis-[300px] flex flex-col items-center gap-2.5 rounded-2xl px-5 py-7 text-center border-2 ${
        path ? 'border-forest bg-card' : 'border-dashed border-line bg-panel'
      }`}
    >
      <div className="font-display text-[17px] font-semibold text-ink">{title}</div>
      {path ? (
        <div className="max-w-full truncate font-mono text-[12px] text-leaf" title={path}>
          {fileName(path)}
        </div>
      ) : (
        <div className="text-[12px] text-ink-muted">{note}</div>
      )}
      <div className="flex gap-2">
        <Button variant="secondary" onClick={onBrowse}>
          Browse…
        </Button>
        {path && (
          <button
            type="button"
            onClick={() => {
              setDraft('')
              onPath('')
            }}
            className="bg-transparent border-0 text-[12px] text-ink-faint hover:text-ink"
          >
            Remove
          </button>
        )}
      </div>
      <input
        aria-label={`${title} file path`}
        placeholder="…or paste a full path and press Enter"
        value={path || draft}
        onChange={(e) => {
          setDraft(e.target.value)
          if (path) onPath('')
        }}
        onBlur={commit}
        onKeyDown={(e) => e.key === 'Enter' && commit()}
        className={`${fieldCls} w-full text-[11px] text-center`}
      />
    </div>
  )
}

/** Simulation Analysis entry: pick a structure (+ trajectory), then open them. */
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
  const [browsing, setBrowsing] = useState<Slot | null>(null)
  const [recent] = useState(recentRuns)

  const fillExample = async () => {
    setProblem(null)
    try {
      const { places } = await files.places()
      const place = places.find((p) => p.label === 'Trypsin example')
      if (!place) throw new Error('The bundled example was not found.')
      const { entries } = await files.list(place.path)
      setPdb(entries.find((e) => e.ext === 'pdb')?.path ?? '')
      setDcd(entries.find((e) => e.ext === 'dcd')?.path ?? '')
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e))
    }
  }

  const load = async () => {
    setBusy(true)
    setProblem(null)
    try {
      const summary = await system.open(pdb, dcd || null)
      remember({ pdb, dcd })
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

  const pick = (slot: Slot) => (path: string) => {
    if (slot === 'pdb') setPdb(path)
    else setDcd(path)
    setBrowsing(null)
  }

  return (
    <PageFrame title="Open a run" noTabs returnTo="/">
      <div className="mx-auto w-full max-w-[860px] flex flex-col gap-4">
        <div className="flex flex-wrap gap-4">
          <FileTarget
            title="Structure"
            note="A .pdb file with the atoms (needed)"
            path={pdb}
            onPath={setPdb}
            onBrowse={() => setBrowsing('pdb')}
          />
          <FileTarget
            title="Trajectory"
            note="A .dcd file with the motion (if you have one)"
            path={dcd}
            onPath={setDcd}
            onBrowse={() => setBrowsing('dcd')}
          />
        </div>

        <details className="rounded-2xl border border-line bg-panel px-4 py-3">
          <summary className="cursor-pointer text-[13px] text-ink-soft">
            Reading options (ligand name, alignment, frame skipping)
          </summary>
          <div className="mt-3 flex flex-wrap items-end gap-5">
            <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
              Ligand residue name
              <input
                value={ligand}
                onChange={(e) => setLigand(e.target.value)}
                className={`${fieldCls} w-[100px]`}
              />
            </label>
            <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
              Use every Nth frame
              <input
                type="number"
                min={1}
                value={stride}
                onChange={(e) => setStride(e.target.value)}
                className={`${fieldCls} w-[80px]`}
              />
            </label>
            <label className="flex items-center gap-2 pb-1.5 text-[12px] text-ink">
              <input type="checkbox" checked={align} onChange={(e) => setAlign(e.target.checked)} />
              Line every frame up on the first
            </label>
          </div>
        </details>

        {problem && (
          <div className="rounded-lg bg-alert-wash border border-[#5a2626] px-3 py-2 text-[12px] text-alert-ink">
            {problem}
          </div>
        )}
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => void fillExample()}
            className="bg-transparent border-0 p-0 text-[12px] text-leaf underline"
          >
            Try the bundled trypsin example
          </button>
          <Button disabled={!pdb || busy} onClick={() => void load()}>
            {busy ? 'Checking…' : 'Open →'}
          </Button>
        </div>

        {recent.length > 0 && (
          <section>
            <h3 className="mb-2 text-[12px] font-semibold text-ink-muted">Opened recently</h3>
            <div className="flex flex-col gap-1">
              {recent.map((r) => (
                <button
                  key={`${r.pdb}|${r.dcd}`}
                  type="button"
                  title={`${r.pdb}\n${r.dcd}`}
                  onClick={() => {
                    setPdb(r.pdb)
                    setDcd(r.dcd)
                  }}
                  className="flex gap-3 rounded-lg border border-line bg-card px-3 py-2 text-left font-mono text-[11px] text-ink-soft hover:border-line-strong"
                >
                  <span className="truncate">{fileName(r.pdb)}</span>
                  <span className="truncate text-ink-faint">{r.dcd && fileName(r.dcd)}</span>
                </button>
              ))}
            </div>
          </section>
        )}
      </div>

      {browsing && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Choose a file"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6"
        >
          <div className="flex h-[80vh] w-full max-w-[680px] flex-col gap-2 rounded-2xl border border-line bg-base p-3">
            <div className="flex items-center justify-between">
              <span className="text-[13px] font-semibold text-ink">
                Choose a {browsing === 'pdb' ? 'structure (.pdb)' : 'trajectory (.dcd)'}
              </span>
              <button
                type="button"
                onClick={() => setBrowsing(null)}
                className="bg-transparent border-0 text-[12px] text-ink-soft hover:text-ink"
              >
                Close ✕
              </button>
            </div>
            <div className="min-h-0 flex-1">
              <FileBrowser
                onTopology={browsing === 'pdb' ? pick('pdb') : undefined}
                onTrajectory={browsing === 'dcd' ? pick('dcd') : undefined}
                topologyPath={pdb}
                trajectoryPath={dcd}
              />
            </div>
          </div>
        </div>
      )}
    </PageFrame>
  )
}
