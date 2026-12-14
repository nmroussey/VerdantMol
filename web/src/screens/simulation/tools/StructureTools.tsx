import { useEffect, useRef, useState } from 'react'
import { useBackgroundTask } from '../../../hooks/useBackgroundTask'
import { useToolRun } from '../../../hooks/useToolRun'
import { API_ROOT, request, tasks } from '../../../services/api'
import { downloadCsvRows } from '../../../services/exporters'
import type { Session } from '../../../state/session'
import { Button } from '../../../ui/Button'
import { ScatterChart } from '../../../ui/ScatterChart'
import { SeriesChart } from '../../../ui/SeriesChart'
import { StatCard } from '../../../ui/StatCard'
import { TaskBanner } from '../../../ui/TaskBanner'
import { ToolLayout } from '../../../ui/ToolLayout'
import { PROLIF_DOCS, PROLIF_VERSION } from './prolif'

interface DsspResult {
  residues: string[]
  frames: number[]
  codes: string[]
  fractions: Record<'H' | 'E' | 'C', number>
}

const DSSP_COLOURS = { H: '#5CC25C', E: '#8C6BF7', C: '#363840' } as const
const DSSP_NAMES = { H: 'Helix', E: 'Sheet', C: 'Coil' } as const
const ROW_PX = 3

function DsspHeatmap({ data }: { data: DsspResult }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = canvas.current
    const ctx = c?.getContext('2d')
    if (!c || !ctx) return
    const w = c.width / data.frames.length
    data.codes.forEach((row, r) => {
      for (let f = 0; f < row.length; f++) {
        ctx.fillStyle = DSSP_COLOURS[row[f] as keyof typeof DSSP_COLOURS] ?? '#191A1E'
        ctx.fillRect(f * w, r * ROW_PX, Math.ceil(w), ROW_PX)
      }
    })
  }, [data])

  const savePng = () => {
    const url = canvas.current?.toDataURL('image/png')
    if (!url) return
    const a = document.createElement('a')
    a.href = url
    a.download = 'dssp.png'
    a.click()
  }
  const saveCsv = () =>
    downloadCsvRows(
      [
        ['residue', ...data.frames],
        ...data.residues.map((r, i) => [r, ...data.codes[i].split('')]),
      ],
      'dssp.csv',
    )

  return (
    <div className="bg-card border border-line rounded-xl p-4">
      <div className="flex items-center justify-between mb-2">
        <div className="text-[13px] font-semibold">
          {data.residues.length} residues · {data.frames.length} frames
        </div>
        <div className="flex gap-1.5">
          {[
            ['CSV', saveCsv],
            ['PNG', savePng],
          ].map(([label, fn]) => (
            <button
              key={label as string}
              type="button"
              onClick={fn as () => void}
              className="px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent"
            >
              {label as string}
            </button>
          ))}
        </div>
      </div>
      <div className="flex gap-4 mb-2 text-[12px] text-ink-soft">
        {(['H', 'E', 'C'] as const).map((k) => (
          <span key={k} className="flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ background: DSSP_COLOURS[k] }}
            />
            {DSSP_NAMES[k]} ({k}) {(100 * data.fractions[k]).toFixed(1)}%
          </span>
        ))}
      </div>
      <div className="flex justify-between text-[10px] text-ink-faint mb-1">
        <span>
          Rows: residues {data.residues[0]} (top) → {data.residues[data.residues.length - 1]}
        </span>
        <span>
          Columns: frames {data.frames[0]} → {data.frames[data.frames.length - 1]}
        </span>
      </div>
      <div className="max-h-[560px] overflow-y-auto">
        <canvas
          ref={canvas}
          width={900}
          height={data.residues.length * ROW_PX}
          className="flex-1 min-w-0"
          style={{
            width: '100%',
            height: data.residues.length * ROW_PX,
            imageRendering: 'pixelated',
          }}
        />
      </div>
    </div>
  )
}

export function DsspTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<DsspResult>()
  const go = () =>
    run(
      () =>
        request<DsspResult>('/api/structure/dssp', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
        }),
      { clearResult: true },
    )
  return (
    <ToolLayout
      about="Where is the chain helical, sheet or coil, and does that change? One row per residue, one column per frame."
      hasResult={!!result}
      inputs={
        <>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      {error && (
        <div className="my-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink">
          {error}
        </div>
      )}
      {result && (
        <div className="mt-4">
          <DsspHeatmap data={result} />
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Phi/Psi and Chi ──────────────────────────────────────────────── */

interface Density {
  bin_centres: number[]
  hist: number[]
  grid: number[]
  kde: number[]
}
interface PhiPsiResult {
  frames: number[]
  residues: {
    label: string
    resid: number
    phi: number[]
    psi: number[]
    phi_density: Density
    psi_density: Density
  }[]
  missing: number[]
}
interface ChiResult {
  n_frames: number
  residues: {
    resid: number
    label: string
    chis: ({ chi: number; values: number[] } & Density)[]
    notes: string[]
  }[]
}

const PALETTE = [
  '#5CC25C',
  '#01DAF4',
  '#8C6BF7',
  '#E8BD7D',
  '#F07A7A',
  '#7AB8F0',
  '#D98CE0',
  '#A6D96A',
]
const parseResids = (text: string) =>
  text
    .split(/[\s,]+/)
    .map((t) => Number.parseInt(t, 10))
    .filter((n) => Number.isFinite(n))
const inputCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-leaf font-mono w-full'

function ErrorBox({ text }: { text: string | null }) {
  if (!text) return null
  return (
    <div className="my-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink">
      {text}
    </div>
  )
}

function DensityChart({
  title,
  d,
  fileBase,
  color,
}: {
  title: string
  d: Density
  fileBase: string
  color: string
}) {
  // KDE drawn on the histogram's 10° bins so both share the chart's x axis.
  const kdeAtBins = d.bin_centres.map((c) => d.kde[Math.round((c + 180) / 2)] ?? 0)
  return (
    <SeriesChart
      title={title}
      x={d.bin_centres}
      series={[
        { name: 'Histogram', values: d.hist, color: '#363840' },
        { name: 'KDE', values: kdeAtBins, color },
      ]}
      xLabel="Angle (°)"
      yLabel="Density (1/°)"
      fileBase={fileBase}
      height={200}
    />
  )
}

export function PhiPsiTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<PhiPsiResult>()
  const [resids, setResids] = useState('57 102 195')
  const go = () =>
    run(
      () =>
        request<PhiPsiResult>('/api/structure/phipsi', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
          resids: parseResids(resids),
        }),
      { clearResult: true },
    )
  return (
    <ToolLayout
      about="How does the backbone twist at residues you care about? Shows the φ and ψ angles over the run and where they cluster."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Residue numbers
            <input
              value={resids}
              onChange={(e) => setResids(e.target.value)}
              className={inputCls}
            />
          </label>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          {result.missing.length > 0 && (
            <div className="text-[12px] text-ink-muted mb-2">
              Skipped (no φ and ψ): {result.missing.join(', ')}
            </div>
          )}
          <ScatterChart
            title="Ramachandran Overview"
            sets={result.residues.map((r, i) => ({
              name: r.label,
              xs: r.phi,
              ys: r.psi,
              color: PALETTE[i % PALETTE.length],
            }))}
            xLabel="φ (°)"
            yLabel="ψ (°)"
            xRange={[-180, 180]}
            yRange={[-180, 180]}
            fileBase="ramachandran_overview"
          />
          {result.residues.map((r, i) => {
            const color = PALETTE[i % PALETTE.length]
            return (
              <div key={r.resid} className="mt-4">
                <div className="text-[14px] font-semibold text-ink mb-2">{r.label}</div>
                <DensityChart
                  title={`${r.label} — φ density`}
                  d={r.phi_density}
                  fileBase={`${r.label}_phi_density`}
                  color={color}
                />
                <DensityChart
                  title={`${r.label} — ψ density`}
                  d={r.psi_density}
                  fileBase={`${r.label}_psi_density`}
                  color={color}
                />
                <SeriesChart
                  title={`${r.label} — φ timeline`}
                  x={result.frames}
                  series={[{ name: 'φ', values: r.phi, color }]}
                  xLabel="Frame"
                  yLabel="φ (°)"
                  fileBase={`${r.label}_phi`}
                  height={200}
                />
                <SeriesChart
                  title={`${r.label} — ψ timeline`}
                  x={result.frames}
                  series={[{ name: 'ψ', values: r.psi, color }]}
                  xLabel="Frame"
                  yLabel="ψ (°)"
                  fileBase={`${r.label}_psi`}
                  height={200}
                />
                <ScatterChart
                  title={`${r.label} — Ramachandran`}
                  sets={[{ name: r.label, xs: r.phi, ys: r.psi, color }]}
                  xLabel="φ (°)"
                  yLabel="ψ (°)"
                  xRange={[-180, 180]}
                  yRange={[-180, 180]}
                  fileBase={`${r.label}_ramachandran`}
                  size={300}
                />
              </div>
            )
          })}
        </div>
      )}
    </ToolLayout>
  )
}

export function ChiTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<ChiResult>()
  const [resids, setResids] = useState('57 102 195')
  const [which, setWhich] = useState<number[]>([1])
  const [open, setOpen] = useState<Set<number>>(new Set())
  const toggle = (n: number) =>
    setWhich((w) => (w.includes(n) ? w.filter((x) => x !== n) : [...w, n].sort()))
  const go = () =>
    run(
      () =>
        request<ChiResult>('/api/structure/chi', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
          resids: parseResids(resids),
          which,
        }),
      { clearResult: true },
    ).then(() => setOpen(new Set(parseResids(resids))))
  return (
    <ToolLayout
      about="Which positions do side chains prefer? Peaks in each χ angle are the rotamers a residue visits."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Residue numbers
            <input
              value={resids}
              onChange={(e) => setResids(e.target.value)}
              className={inputCls}
            />
          </label>
          <div className="flex flex-wrap gap-3 text-xs text-ink-soft">
            {[1, 2, 3, 4, 5].map((n) => (
              <label key={n} className="flex items-center gap-1.5">
                <input type="checkbox" checked={which.includes(n)} onChange={() => toggle(n)} />χ{n}
              </label>
            ))}
          </div>
          <Button onClick={() => void go()} disabled={running || which.length === 0}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          <div className="text-[12px] text-ink-muted mb-2">
            {result.residues.length} residues · click a residue to expand / collapse
          </div>
          {result.residues.map((r, i) => (
            <div key={r.resid} className="mb-2">
              <button
                type="button"
                onClick={() =>
                  setOpen((s) => {
                    const next = new Set(s)
                    next.has(r.resid) ? next.delete(r.resid) : next.add(r.resid)
                    return next
                  })
                }
                className="bg-transparent border-0 p-0 text-[13px] font-semibold text-ink"
              >
                {open.has(r.resid) ? '▾' : '▸'} {r.label}
              </button>
              {open.has(r.resid) && (
                <div className="mt-2">
                  {r.notes.map((n) => (
                    <div key={n} className="text-[12px] text-ink-muted mb-1">
                      {n}
                    </div>
                  ))}
                  {r.chis.map((c) => (
                    <DensityChart
                      key={c.chi}
                      title={`${r.label} — χ${c.chi}`}
                      d={c}
                      fileBase={`${r.label}_chi${c.chi}`}
                      color={PALETTE[i % PALETTE.length]}
                    />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Clustering ───────────────────────────────────────────────────── */

interface ClusterResult {
  pc_variance: [number, number]
  pc1: number[]
  pc2: number[]
  labels: number[]
  frames: number[]
  clusters: { cluster: number; population: number; representative: number; frames: number[] }[]
  n_residues: number
  residues_preview: string[]
  align_atoms: string
}

async function downloadFrames(
  session: Session,
  frames: number[],
  fmt: 'pdb' | 'dcd',
  name: string,
) {
  const res = await fetch(`${API_ROOT}/api/structure/cluster/export`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      pdb_path: session.pdbPath,
      dcd_path: session.dcdPath ?? null,
      frames,
      fmt,
      name,
    }),
  })
  if (!res.ok) return
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = `${name}.${fmt}`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function ClusteringTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<ClusterResult>()
  const [k, setK] = useState('5')
  const [method, setMethod] = useState<'kmeans' | 'hierarchical'>('kmeans')
  const [align, setAlign] = useState(true)
  const [on, setOn] = useState<'alignment' | 'ligand' | 'resids'>('alignment')
  const [resids, setResids] = useState('57 102 195')
  const [focus, setFocus] = useState<number | null>(null)
  const go = () =>
    run(
      () =>
        request<ClusterResult>('/api/structure/cluster', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
          n_clusters: Math.min(20, Math.max(2, Number.parseInt(k, 10) || 5)),
          method,
          align,
          on,
          ligand: session.ligName ?? '',
          resids: parseResids(resids),
        }),
      { clearResult: true },
    ).then(() => setFocus(null))
  const pill = (active: boolean) =>
    `px-3 py-1 rounded-full border border-line text-xs ${active ? 'bg-fern-wash text-fern-ink font-semibold' : 'bg-base text-ink-soft'}`
  const base =
    session.pdbPath
      .split('/')
      .pop()
      ?.replace(/\.[^.]+$/, '') ?? 'system'
  return (
    <ToolLayout
      about="Which shapes does the run keep returning to? Similar frames are grouped, and each group gets one typical frame."
      hasResult={!!result}
      inputs={
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-soft">
            <label className="flex items-center gap-2">
              Number of groups
              <input
                type="number"
                min={2}
                max={20}
                value={k}
                onChange={(e) => setK(e.target.value)}
                className={`${inputCls} w-16`}
              />
            </label>
            {(['kmeans', 'hierarchical'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMethod(m)}
                className={pill(method === m)}
              >
                {m === 'kmeans' ? 'K-means' : 'Hierarchical'}
              </button>
            ))}
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={align} onChange={(e) => setAlign(e.target.checked)} />
              Superpose frames first
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
            Compare
            {(
              [
                ['alignment', 'Backbone'],
                ['ligand', 'Ligand'],
                ['resids', 'Residue numbers'],
              ] as const
            ).map(([id, label]) => (
              <button key={id} type="button" onClick={() => setOn(id)} className={pill(on === id)}>
                {label}
              </button>
            ))}
          </div>
          {on === 'resids' && (
            <input
              value={resids}
              onChange={(e) => setResids(e.target.value)}
              className={inputCls}
            />
          )}
          <Button onClick={() => void go()} disabled={running || !session.dcdPath}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          <div className="flex gap-3 mb-3 text-[12px] text-ink-soft">
            <span>PC1 {result.pc_variance[0]}%</span>
            <span>PC2 {result.pc_variance[1]}%</span>
            <span>{result.clusters.length} clusters</span>
          </div>
          <div className="text-[12px] text-ink-muted mb-3">
            Clustered on {result.n_residues} residues: {result.residues_preview.join(' ')}
            {result.n_residues > result.residues_preview.length ? ' …' : ''}
          </div>
          <ScatterChart
            title="PCA (coloured by cluster)"
            sets={result.clusters.map((c, i) => {
              const idx = result.labels.flatMap((l, f) => (l === c.cluster ? [f] : []))
              const dim = focus !== null && focus !== c.cluster
              return {
                name: `Cluster ${c.cluster}`,
                xs: idx.map((f) => result.pc1[f]),
                ys: idx.map((f) => result.pc2[f]),
                color: dim ? '#2c2e35' : PALETTE[i % PALETTE.length],
              }
            })}
            xLabel="PC1 (Å)"
            yLabel="PC2 (Å)"
            xRange={[Math.min(...result.pc1) * 1.1, Math.max(...result.pc1) * 1.1]}
            yRange={[Math.min(...result.pc2) * 1.1, Math.max(...result.pc2) * 1.1]}
            fileBase="cluster_pca"
            size={380}
          />
          <div className="bg-card border border-line rounded-xl p-4 mb-4">
            <div className="text-[13px] font-semibold mb-2">
              Cluster population (click to highlight)
            </div>
            <div className="flex items-end gap-2 h-[140px]">
              {result.clusters.map((c, i) => (
                <button
                  key={c.cluster}
                  type="button"
                  onClick={() => setFocus((f) => (f === c.cluster ? null : c.cluster))}
                  className="flex flex-col items-center justify-end h-full bg-transparent border-0 p-0 text-[10px] text-ink-muted"
                  style={{ width: 40 }}
                >
                  <span>{c.population}</span>
                  <span
                    style={{
                      height: `${(100 * c.population) / Math.max(...result.clusters.map((x) => x.population))}%`,
                      width: 28,
                      background: PALETTE[i % PALETTE.length],
                      opacity: focus === null || focus === c.cluster ? 1 : 0.3,
                      borderRadius: 3,
                    }}
                  />
                  <span>{c.cluster}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="bg-card border border-line rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="text-[13px] font-semibold">Clusters</div>
              <button
                type="button"
                className="px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent"
                onClick={() =>
                  downloadCsvRows(
                    [
                      ['frame', 'cluster', 'pc1_A', 'pc2_A'],
                      ...result.frames.map((f, i) => [
                        f,
                        result.labels[i],
                        result.pc1[i],
                        result.pc2[i],
                      ]),
                    ],
                    'clusters.csv',
                  )
                }
              >
                ↓ CSV
              </button>
            </div>
            <table className="w-full text-[12px]">
              <thead className="text-ink-muted text-left">
                <tr>
                  <th className="font-medium py-1">Cluster</th>
                  <th className="font-medium">Population</th>
                  <th className="font-medium">Representative frame</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {result.clusters.map((c) => (
                  <tr key={c.cluster} className="border-t border-line">
                    <td className="py-1">{c.cluster}</td>
                    <td>{c.population}</td>
                    <td>{c.representative}</td>
                    <td className="text-right space-x-2">
                      <button
                        type="button"
                        className="bg-transparent border-0 p-0 text-leaf text-[12px]"
                        onClick={() =>
                          void downloadFrames(
                            session,
                            [c.representative],
                            'pdb',
                            `${base}_cluster${c.cluster}_rep`,
                          )
                        }
                      >
                        ↓ PDB
                      </button>
                      <button
                        type="button"
                        className="bg-transparent border-0 p-0 text-leaf text-[12px]"
                        onClick={() =>
                          void downloadFrames(
                            session,
                            c.frames,
                            'dcd',
                            `${base}_cluster${c.cluster}`,
                          )
                        }
                      >
                        ↓ DCD
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <CompareClusters session={session} stride={stride} result={result} />
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Native contacts ──────────────────────────────────────────────── */

interface NativeResult {
  frames: number[]
  q: number[]
  stats: { mean: number; min: number; max: number }
  n_contacts: number
  atom_kind: string
}

export function NativeContactsTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<NativeResult>()
  const [cutoff, setCutoff] = useState('8')
  const [ref, setRef] = useState('0')
  const go = () =>
    run(
      () =>
        request<NativeResult>('/api/structure/native', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
          cutoff_ang: Number(cutoff) || 8,
          ref_frame: Number.parseInt(ref, 10) || 0,
        }),
      { clearResult: true },
    )
  return (
    <ToolLayout
      about="How much of the starting fold survives? Q is the share of starting contacts still present: 1 is all, 0 is none."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Contact distance (Å)
            <input
              type="number"
              min={4}
              max={20}
              step={0.5}
              value={cutoff}
              onChange={(e) => setCutoff(e.target.value)}
              className={`${inputCls} w-24`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Starting frame number
            <input
              type="number"
              min={0}
              value={ref}
              onChange={(e) => setRef(e.target.value)}
              className={`${inputCls} w-24`}
            />
          </label>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          <div className="flex flex-wrap gap-x-6 gap-y-2 mb-4">
            <StatCard label="Mean Q" value={result.stats.mean.toFixed(3)} />
            <StatCard label="Min Q" value={result.stats.min.toFixed(3)} />
            <StatCard label="Max Q" value={result.stats.max.toFixed(3)} />
            <StatCard label="Starting contacts" value={result.n_contacts} sub={result.atom_kind} />
          </div>
          <SeriesChart
            title="Fraction of native contacts Q(t)"
            x={result.frames}
            series={[{ name: 'Q', values: result.q, color: '#5CC25C' }]}
            xLabel="Frame"
            yLabel="Q"
            fileBase="native_contacts"
          />
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Dihedral and Angle ───────────────────────────────────────────── */

interface LigandAtom {
  index: number
  label: string
  element: string
}
interface GeometryResult {
  frames: number[]
  values: number[]
  stats: { mean: number; min: number; max: number }
  atoms: string[]
  unit: string
}

interface PickerDrawing {
  svg: string
  size: number
  atoms: { index: number; x: number; y: number }[]
}

/** The ligand drawn in 2D; click an atom to fill the next free slot. */
function AtomDrawing({
  drawing,
  picked,
  onPick,
  names,
}: {
  drawing: PickerDrawing
  picked: (LigandAtom | null)[]
  onPick: (index: number) => void
  names: Record<number, string>
}) {
  const slot = (i: number) => picked.findIndex((p) => p?.index === i)
  return (
    <div
      className="relative rounded-lg border border-line bg-base"
      style={{ width: '100%', maxWidth: drawing.size, aspectRatio: '1' }}
    >
      <img
        alt="Ligand 2D structure"
        className="absolute inset-0 h-full w-full"
        src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(drawing.svg)}`}
      />
      <svg
        className="absolute inset-0 h-full w-full"
        viewBox={`0 0 ${drawing.size} ${drawing.size}`}
        role="img"
        aria-label="Clickable ligand atoms"
      >
        {drawing.atoms.map((a) => {
          const s = slot(a.index)
          return (
            // biome-ignore lint/a11y/useSemanticElements: an SVG circle cannot be a <button>
            <g
              key={a.index}
              role="button"
              tabIndex={0}
              onClick={() => onPick(a.index)}
              onKeyDown={(e) => e.key === 'Enter' && onPick(a.index)}
              className="cursor-pointer"
            >
              <title>{names[a.index] ?? a.index}</title>
              <circle
                cx={a.x}
                cy={a.y}
                r={9}
                fill={s >= 0 ? 'rgba(34,139,34,0.55)' : 'transparent'}
                stroke={s >= 0 ? '#5CC25C' : 'transparent'}
                className="hover:stroke-[#5CC25C]"
                strokeWidth={2}
              />
              {s >= 0 && (
                <text x={a.x + 10} y={a.y - 10} fontSize={11} fill="#5CC25C" fontWeight={700}>
                  {s + 1}
                </text>
              )}
            </g>
          )
        })}
      </svg>
    </div>
  )
}

function GeometryTool({
  session,
  stride,
  kind,
}: {
  session: Session
  stride: number
  kind: 'angle' | 'dihedral'
}) {
  const need = kind === 'angle' ? 3 : 4
  const { running, result, error, run } = useToolRun<GeometryResult>()
  const [mode, setMode] = useState<'picker' | 'manual'>('picker')
  const [ligAtoms, setLigAtoms] = useState<LigandAtom[]>([])
  const [drawing, setDrawing] = useState<PickerDrawing | null>(null)
  const [picked, setPicked] = useState<(LigandAtom | null)[]>(Array(need).fill(null))
  const [manual, setManual] = useState<string[]>(Array(need).fill(''))
  const [degrees, setDegrees] = useState(true)
  const lig = session.ligName ?? ''
  useEffect(() => {
    let live = true
    if (!lig) return
    request<{ atoms: LigandAtom[]; drawing: PickerDrawing | null }>('/api/structure/ligand_atoms', {
      pdb_path: session.pdbPath,
      ligand: lig,
    })
      .then((r) => {
        if (!live) return
        setLigAtoms(r.atoms)
        setDrawing(r.drawing)
      })
      .catch(() => live && setLigAtoms([]))
    return () => {
      live = false
    }
  }, [session.pdbPath, lig])

  const pick = (a: LigandAtom) =>
    setPicked((p) => {
      const slot = p.findIndex((x) => x === null)
      return slot === -1 ? p : p.map((x, i) => (i === slot ? a : x))
    })
  const ready = mode === 'picker' ? picked.every(Boolean) : manual.every((m) => m.trim())
  const go = () =>
    run(
      () =>
        request<GeometryResult>('/api/structure/geometry', {
          pdb_path: session.pdbPath,
          dcd_path: session.dcdPath ?? null,
          stride,
          kind,
          atoms: mode === 'picker' ? picked.map((a) => a?.index) : [],
          selections: mode === 'manual' ? manual : [],
          degrees,
        }),
      { clearResult: true },
    )
  const chip = (a: LigandAtom) => (
    <button
      key={a.index}
      type="button"
      onClick={() => pick(a)}
      className="px-2 py-0.5 rounded-full border border-line bg-base text-[11px] font-mono text-ink-soft hover:border-leaf"
    >
      {a.label}
    </button>
  )
  const pill = (active: boolean) =>
    `px-3 py-1 rounded-full border border-line text-xs ${active ? 'bg-fern-wash text-fern-ink font-semibold' : 'bg-base text-ink-soft'}`
  return (
    <ToolLayout
      about={
        kind === 'dihedral'
          ? 'How does a twist change over time? Click four atoms in a row along the bonds, or type them.'
          : 'How does a bend change over time? Click any three atoms; the middle one is the corner.'
      }
      hasResult={!!result}
      inputs={
        <>
          <div className="flex gap-2 mb-3">
            <button
              type="button"
              className={pill(mode === 'picker')}
              onClick={() => setMode('picker')}
            >
              Click on the ligand
            </button>
            <button
              type="button"
              className={pill(mode === 'manual')}
              onClick={() => setMode('manual')}
            >
              Type selections
            </button>
          </div>
          {mode === 'picker' ? (
            <div className="flex flex-col gap-2 mb-3">
              {ligAtoms.length === 0 ? (
                <div className="text-[12px] text-ink-muted">
                  Nothing to draw for “{lig || '—'}”. Switch to typed selections.
                </div>
              ) : (
                <>
                  {drawing && (
                    <AtomDrawing
                      drawing={drawing}
                      picked={picked}
                      names={Object.fromEntries(ligAtoms.map((x) => [x.index, x.label]))}
                      onPick={(i) => {
                        const a = ligAtoms.find((x) => x.index === i)
                        if (a) pick(a)
                      }}
                    />
                  )}
                  <div className="text-[11px] text-ink-muted">{lig} atoms</div>
                  <div className="flex flex-wrap gap-1.5">
                    {ligAtoms.filter((a) => a.element !== 'H').map(chip)}
                  </div>
                  <div className="text-[11px] text-ink-muted">Hydrogens</div>
                  <div className="flex flex-wrap gap-1.5">
                    {ligAtoms.filter((a) => a.element === 'H').map(chip)}
                  </div>
                </>
              )}
              <div className="flex flex-wrap gap-1.5 text-[12px]">
                {picked.map((a, i) => (
                  <button
                    // biome-ignore lint/suspicious/noArrayIndexKey: fixed slots
                    key={i}
                    type="button"
                    onClick={() => setPicked((p) => p.map((x, k) => (k === i ? null : x)))}
                    className="px-2 py-1 rounded-[6px] border border-line bg-panel text-ink-soft font-mono min-w-[62px] text-left"
                    title="Click to remove"
                  >
                    {i + 1}. {a?.label ?? '…'}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-1.5 mb-3">
              {manual.map((m, i) => (
                <label
                  // biome-ignore lint/suspicious/noArrayIndexKey: fixed slots
                  key={i}
                  className="flex items-center gap-2 text-[11px] text-ink-muted"
                >
                  Atom {i + 1}
                  <input
                    value={m}
                    placeholder={`e.g. resname ${lig || 'LIG'} and name N1`}
                    onChange={(e) =>
                      setManual((v) => v.map((x, k) => (k === i ? e.target.value : x)))
                    }
                    className={inputCls}
                  />
                </label>
              ))}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={() => void go()} disabled={running || !ready}>
              {running ? 'Running…' : '▶ Run'}
            </Button>
            <label className="flex items-center gap-2 text-xs text-ink-soft">
              <input
                type="checkbox"
                checked={degrees}
                onChange={(e) => setDegrees(e.target.checked)}
              />
              Show degrees
            </label>
          </div>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          <div className="flex flex-wrap gap-x-6 gap-y-2 mb-4">
            <StatCard label="Mean" value={result.stats.mean.toFixed(2)} unit={result.unit} />
            <StatCard label="Min" value={result.stats.min.toFixed(2)} unit={result.unit} />
            <StatCard label="Max" value={result.stats.max.toFixed(2)} unit={result.unit} />
          </div>
          <SeriesChart
            title={`${kind === 'angle' ? 'Angle' : 'Dihedral'}: ${result.atoms.join(' – ')}`}
            x={result.frames}
            series={[{ name: kind, values: result.values, color: '#5CC25C' }]}
            xLabel="Frame"
            yLabel={`${kind === 'angle' ? 'Angle' : 'Dihedral'} (${result.unit})`}
            fileBase={kind}
          />
        </div>
      )}
    </ToolLayout>
  )
}

export const DihedralTool = (p: { session: Session; stride: number }) => (
  <GeometryTool {...p} kind="dihedral" />
)
export const AngleTool = (p: { session: Session; stride: number }) => (
  <GeometryTool {...p} kind="angle" />
)

/* ── Compare clusters ─────────────────────────────────────────────── */

type Metric =
  | 'rmsd'
  | 'lig_rmsd'
  | 'lig_sasa'
  | 'res_sasa'
  | 'macro_rg'
  | 'lig_rg'
  | 'com'
  | 'center'
const METRICS: [Metric, string][] = [
  ['rmsd', 'Backbone RMSD'],
  ['lig_rmsd', 'Ligand RMSD'],
  ['lig_sasa', 'Ligand SASA'],
  ['res_sasa', 'Residue-set SASA'],
  ['macro_rg', 'Macromolecule Rg'],
  ['lig_rg', 'Ligand Rg'],
  ['com', 'COM distance'],
  ['center', 'RMSD to typical frame*'],
]

async function runTask<T>(tool: string, params: Record<string, unknown>): Promise<T> {
  const { id } = await tasks.start(tool, params)
  for (let wait = 400; ; wait = Math.min(2000, wait * 1.5)) {
    await new Promise((r) => setTimeout(r, wait))
    const st = await tasks.state<T>(id)
    if (st.state === 'succeeded' && st.result) return st.result
    if (st.state === 'failed') throw new Error(st.error || `${tool} failed.`)
  }
}

/** One value per kept frame for the chosen metric, reusing the stability tools. */
/** Cα RMSD of each clustered frame to its own cluster's representative frame. */
async function centerSeries(session: Session, result: ClusterResult) {
  const rep = new Map(result.clusters.map((c) => [c.cluster, c.representative]))
  const r = await request<{ values: number[] }>('/api/structure/rmsd_to_center', {
    pdb_path: session.pdbPath,
    dcd_path: session.dcdPath ?? null,
    frames: result.frames,
    centers: result.labels.map((l) => rep.get(l) ?? 0),
  })
  return { values: r.values, unit: 'Å' }
}

async function metricSeries(metric: Metric, session: Session, stride: number, resids: number[]) {
  const base = { pdb_path: session.pdbPath, dcd_path: session.dcdPath ?? null, stride }
  const ligand = session.ligName ?? ''
  type Rg = { macro: { weighted: number[] } | null; ligand: { weighted: number[] } | null }
  switch (metric) {
    case 'rmsd':
    case 'lig_rmsd': {
      const r = await request<{ rmsd: number[]; ligand: { rmsd: number[] } | null }>(
        '/api/stability/rmsd',
        { ...base, ligand },
      )
      if (metric === 'rmsd') return { values: r.rmsd, unit: 'Å' }
      if (!r.ligand) throw new Error('No ligand in this system.')
      return { values: r.ligand.rmsd, unit: 'Å' }
    }
    case 'macro_rg':
    case 'lig_rg': {
      const r = await request<Rg>('/api/stability/rg', { ...base, ligand })
      const part = metric === 'macro_rg' ? r.macro : r.ligand
      if (!part) throw new Error('That group is not in this system.')
      return { values: part.weighted, unit: 'Å' }
    }
    case 'center':
      throw new Error('RMSD to Center needs the cluster result.')
    case 'com': {
      const r = await request<{ distance: number[] }>('/api/stability/com', {
        ...base,
        ligand,
        a_kind: 'protein',
        b_kind: 'ligand',
      })
      return { values: r.distance, unit: 'Å' }
    }
    case 'lig_sasa': {
      const r = await runTask<{ ligand: { values: number[] } }>('sasa', {
        ...base,
        ligand,
        include_ligand: true,
        resids: [],
      })
      return { values: r.ligand.values, unit: 'Å²' }
    }
    case 'res_sasa': {
      const r = await runTask<{ residues: { values?: number[] }[] }>('sasa', {
        ...base,
        ligand,
        resids,
      })
      const cols = r.residues.flatMap((x) => (x.values ? [x.values] : []))
      if (!cols.length) throw new Error('None of these residues was found.')
      return { values: cols[0].map((_, f) => cols.reduce((sum, c) => sum + c[f], 0)), unit: 'Å²' }
    }
  }
}

function CompareClusters({
  session,
  stride,
  result,
}: {
  session: Session
  stride: number
  result: ClusterResult
}) {
  const [metric, setMetric] = useState<Metric>('rmsd')
  const [resids, setResids] = useState('57 102 195')
  const {
    running,
    result: cmp,
    error,
    run,
  } = useToolRun<{ label: string; unit: string; groups: number[][] }>()
  const go = () =>
    run(
      async () => {
        const { values, unit } =
          metric === 'center'
            ? await centerSeries(session, result)
            : await metricSeries(metric, session, stride, parseResids(resids))
        const groups = result.clusters.map((c) =>
          result.labels.flatMap((l, f) => (l === c.cluster ? [values[f]] : [])),
        )
        return { label: METRICS.find((m) => m[0] === metric)?.[1] ?? metric, unit, groups }
      },
      { clearResult: true },
    )
  const all = cmp?.groups.flat() ?? []
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const bins = 20
  const width = (hi - lo) / bins || 1
  const centres = Array.from({ length: bins }, (_, i) => +(lo + width * (i + 0.5)).toFixed(3))
  const hist = (g: number[]) => {
    const h = Array(bins).fill(0)
    for (const v of g) h[Math.min(bins - 1, Math.floor((v - lo) / width))] += 1 / (g.length || 1)
    return h
  }
  return (
    <div className="bg-card border border-line rounded-xl p-4 mt-4">
      <div className="text-[13px] font-semibold mb-2">Compare clusters</div>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <select
          value={metric}
          onChange={(e) => setMetric(e.target.value as Metric)}
          className="px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink"
        >
          {METRICS.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        {metric === 'center' && (
          <span className="text-[11px] text-ink-muted">
            * Cα RMSD of each frame to its own cluster's representative frame
          </span>
        )}
        {metric === 'res_sasa' && (
          <input value={resids} onChange={(e) => setResids(e.target.value)} className={inputCls} />
        )}
        <Button onClick={() => void go()} disabled={running}>
          {running ? 'Computing…' : '▶ Compare'}
        </Button>
      </div>
      <ErrorBox text={error} />
      {cmp && (
        <>
          <SeriesChart
            title={`${cmp.label} by cluster`}
            x={centres}
            series={cmp.groups.map((g, i) => ({
              name: `Cluster ${i + 1}`,
              values: hist(g),
              color: PALETTE[i % PALETTE.length],
            }))}
            xLabel={`${cmp.label} (${cmp.unit})`}
            yLabel="Fraction of frames"
            fileBase={`compare_${metric}`}
            height={220}
          />
          <table className="w-full text-[12px]">
            <thead className="text-ink-muted text-left">
              <tr>
                <th className="font-medium py-1">Cluster</th>
                <th className="font-medium">Mean</th>
                <th className="font-medium">Min</th>
                <th className="font-medium">Max</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {cmp.groups.map((g, i) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: clusters are numbered by position
                <tr key={i} className="border-t border-line">
                  <td className="py-0.5">{i + 1}</td>
                  <td>{(g.reduce((a, b) => a + b, 0) / g.length).toFixed(2)}</td>
                  <td>{Math.min(...g).toFixed(2)}</td>
                  <td>{Math.max(...g).toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}

/* ── Valence check ────────────────────────────────────────────────── */

interface ValencePart {
  selection: string
  n_atoms: number
  problems: { residue: string; atom: string; element: string; valence: number; allowed: number }[]
}

export function ValenceTool({ session }: { session: Session; stride: number }) {
  const { running, result, error, run } = useToolRun<{
    ligand: ValencePart | null
    macro: ValencePart | null
  }>()
  const [lig, setLig] = useState(`resname ${session.ligName || 'LIG'}`)
  const [macro, setMacro] = useState('protein or nucleic')
  const go = () =>
    run(
      () =>
        request('/api/structure/valence', {
          pdb_path: session.pdbPath,
          ligand_selection: lig,
          macro_selection: macro,
        }),
      { clearResult: true },
    )
  const problems = [...(result?.ligand?.problems ?? []), ...(result?.macro?.problems ?? [])]
  return (
    <ToolLayout
      about="Is the chemistry sensible? Lists atoms that carry more bonds than their element allows, a common sign of a preparation mistake."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Ligand atoms
            <input value={lig} onChange={(e) => setLig(e.target.value)} className={inputCls} />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Protein or nucleic atoms
            <input value={macro} onChange={(e) => setMacro(e.target.value)} className={inputCls} />
          </label>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Checking…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <ErrorBox text={error} />
      {result && (
        <div className="mt-2">
          <div className="text-[12px] text-ink-muted mb-2">
            {result.ligand && `Ligand: ${result.ligand.n_atoms.toLocaleString()} atoms`}
            {result.ligand && result.macro && ' · '}
            {result.macro && `Macromolecule: ${result.macro.n_atoms.toLocaleString()} atoms`}
          </div>
          {problems.length === 0 ? (
            <div className="rounded-lg border border-fern-edge/50 bg-fern-wash px-3 py-2 text-[12px] text-fern-ink">
              ✓ No over-bonded atoms found
            </div>
          ) : (
            <table className="w-full text-[12px]">
              <thead className="text-ink-muted text-left">
                <tr>
                  {['Residue', 'Atom', 'Element', 'Explicit valence', 'Allowed'].map((h) => (
                    <th key={h} className="font-medium py-1">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="font-mono">
                {problems.map((p) => (
                  <tr key={`${p.residue}-${p.atom}`} className="border-t border-line">
                    <td className="py-0.5">{p.residue}</td>
                    <td>{p.atom}</td>
                    <td>{p.element}</td>
                    <td className="text-alert-ink">{p.valence}</td>
                    <td>{p.allowed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Interaction Map · ProLIF ─────────────────────────────────────── */

interface ProlifResult {
  n_frames: number
  threshold: number
  rows: { residue: string; interaction: string; frequency: number }[]
  html: string | null
  png: string | null
}

export function InteractionMapTool({ session, stride }: { session: Session; stride: number }) {
  const { running, result, error, run } = useBackgroundTask<ProlifResult>()
  const [job, setJob] = useState<'map' | 'plot' | 'both'>('map')
  const [lig, setLig] = useState(session.ligName || 'LIG')
  const [first, setFirst] = useState('0')
  const [last, setLast] = useState('')
  const [threshold, setThreshold] = useState('0.3')
  const go = () =>
    run(
      'prolif',
      {
        pdb_path: session.pdbPath,
        dcd_path: session.dcdPath ?? null,
        stride,
        ligand: lig,
        first: Math.max(0, Number(first) || 0),
        last: last === '' ? null : Number(last),
        threshold: Math.min(1, Math.max(0, Number(threshold) || 0)),
        job,
      },
      { label: 'Interaction Map', clearResult: true },
    )
  const save = (data: BlobPart, type: string, name: string) => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([data], { type }))
    a.download = name
    a.click()
    URL.revokeObjectURL(a.href)
  }
  return (
    <ToolLayout
      about=<>
        Which contacts does the ligand make, and how often? Only those seen in at least your chosen
        share of frames are kept. Definitions come from{' '}
        <a href={PROLIF_DOCS} target="_blank" rel="noreferrer" className="text-leaf underline">
          ProLIF {PROLIF_VERSION}
        </a>
        .
      </>
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Output
            <select
              value={job}
              onChange={(e) => setJob(e.target.value as 'map' | 'plot' | 'both')}
              className={inputCls}
            >
              <option value="map">Interactive map (HTML)</option>
              <option value="plot">Picture (PNG)</option>
              <option value="both">Both</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Ligand residue name
            <input
              value={lig}
              onChange={(e) => setLig(e.target.value)}
              className={`${inputCls} w-24`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            First frame
            <input
              type="number"
              min={0}
              value={first}
              onChange={(e) => setFirst(e.target.value)}
              className={`${inputCls} w-20`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Last frame
            <input
              type="number"
              min={0}
              value={last}
              placeholder="all"
              onChange={(e) => setLast(e.target.value)}
              className={`${inputCls} w-20`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Minimum share of frames (0 to 1)
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className={`${inputCls} w-20`}
            />
          </label>
          <Button onClick={() => void go()} disabled={running}>
            ▶ Run
          </Button>
        </>
      }
    >
      <TaskBanner running={running} error={error} done={!!result} label="Interaction Map" />
      {result && (
        <div className="mt-3">
          <div className="flex items-center justify-between mb-2">
            <div className="text-[12px] text-ink-muted">
              {result.n_frames} frames · {result.rows.length} interactions ≥ {result.threshold}
            </div>
            <div className="flex gap-2">
              {result.html && (
                <Button
                  onClick={() =>
                    save(result.html as string, 'text/html', `${lig}_interaction_map.html`)
                  }
                >
                  ↓ HTML
                </Button>
              )}
              {result.png && (
                <Button
                  onClick={() =>
                    save(
                      Uint8Array.from(atob(result.png as string), (c) => c.charCodeAt(0)),
                      'image/png',
                      `${lig}_interaction_plot.png`,
                    )
                  }
                >
                  ↓ PNG
                </Button>
              )}
              <Button
                onClick={() =>
                  downloadCsvRows(
                    [
                      ['residue', 'interaction', 'frequency'],
                      ...result.rows.map((x) => [x.residue, x.interaction, x.frequency]),
                    ],
                    `${lig}_interactions.csv`,
                  )
                }
              >
                ↓ CSV
              </Button>
            </div>
          </div>
          {result.html && (
            <div className="rounded-xl overflow-hidden border border-line bg-white mb-3">
              <div className="px-3 py-1.5 text-[12px] font-semibold text-[#191a1e] border-b border-[#ddd]">
                Interaction Map
              </div>
              <iframe
                title="Interaction Map"
                srcDoc={result.html}
                sandbox="allow-scripts"
                className="w-full h-[560px] bg-white"
              />
            </div>
          )}
          {result.png && (
            <img
              alt="Interaction plot"
              src={`data:image/png;base64,${result.png}`}
              className="rounded-xl bg-white mb-3 max-w-full"
            />
          )}
          <table className="w-full text-[12px]">
            <thead className="text-ink-muted text-left">
              <tr>
                <th className="font-medium py-1">Residue</th>
                <th className="font-medium">Interaction</th>
                <th className="font-medium">Frequency</th>
              </tr>
            </thead>
            <tbody>
              {result.rows.map((x) => (
                <tr key={`${x.residue}-${x.interaction}`} className="border-t border-line">
                  <td className="py-0.5 font-mono">{x.residue}</td>
                  <td>{x.interaction}</td>
                  <td className="font-mono">{x.frequency.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </ToolLayout>
  )
}

/* ── pKa Trajectory ───────────────────────────────────────────────── */

interface PkaTraj {
  ph: number
  frames: number[]
  residues: string[]
  pka: (number | null)[][]
}

/** Diverging colour around the pH: red below (acidic), blue above (basic). */
function pkaColour(v: number | null, ph: number, span: number) {
  if (v === null) return '#2a2b31'
  const t = Math.max(-1, Math.min(1, (v - ph) / span))
  const mix = (a: number, b: number) => Math.round(a + (b - a) * Math.abs(t))
  return t < 0
    ? `rgb(${mix(235, 214)},${mix(235, 72)},${mix(235, 72)})`
    : `rgb(${mix(235, 66)},${mix(235, 133)},${mix(235, 244)})`
}

export function PkaTrajectoryTool({ session }: { session: Session; stride: number }) {
  const { running, result, error, run } = useBackgroundTask<PkaTraj>()
  const [stride, setStride] = useState('5')
  const [ph, setPh] = useState('7.2')
  const canvas = useRef<HTMLCanvasElement>(null)
  const ROW = 14
  const LABEL = 70
  const span = result
    ? Math.max(1, ...result.pka.flat().map((v) => (v === null ? 0 : Math.abs(v - result.ph))))
    : 1
  useEffect(() => {
    const c = canvas.current
    if (!c || !result) return
    const w = Math.max(400, Math.min(900, result.frames.length * 4))
    c.width = LABEL + w
    c.height = result.residues.length * ROW + 24
    const ctx = c.getContext('2d')
    if (!ctx) return
    ctx.fillStyle = '#191a1e'
    ctx.fillRect(0, 0, c.width, c.height)
    const cw = w / result.frames.length
    ctx.font = '10px monospace'
    result.residues.forEach((name, r) => {
      ctx.fillStyle = '#a5a7b0'
      ctx.fillText(name, 4, r * ROW + 11)
      result.pka[r].forEach((v, f) => {
        ctx.fillStyle = pkaColour(v, result.ph, span)
        ctx.fillRect(LABEL + f * cw, r * ROW, Math.ceil(cw), ROW - 1)
      })
    })
    ctx.fillStyle = '#a5a7b0'
    ctx.fillText(`frame ${result.frames[0]}`, LABEL, c.height - 6)
    const end = `frame ${result.frames[result.frames.length - 1]}`
    ctx.fillText(end, c.width - ctx.measureText(end).width - 2, c.height - 6)
  }, [result, span])
  const go = () =>
    run(
      'pkatraj',
      {
        pdb_path: session.pdbPath,
        dcd_path: session.dcdPath ?? null,
        stride: Math.min(100, Math.max(1, Number(stride) || 1)),
        ph: Math.min(14, Math.max(0, Number(ph) || 7.2)),
      },
      { label: 'pKa Trajectory', clearResult: true },
    )
  const png = () => {
    const a = document.createElement('a')
    a.href = canvas.current?.toDataURL('image/png') ?? ''
    a.download = 'pka_trajectory.png'
    a.click()
  }
  return (
    <ToolLayout
      about="Could a residue change protonation during the run? PROPKA estimates each titratable pKa per frame. Red sits below your pH, blue above."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Use every Nth frame
            <input
              type="number"
              min={1}
              max={100}
              value={stride}
              onChange={(e) => setStride(e.target.value)}
              className={`${inputCls} w-20`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Solution pH
            <input
              type="number"
              min={0}
              max={14}
              step={0.1}
              value={ph}
              onChange={(e) => setPh(e.target.value)}
              className={`${inputCls} w-20`}
            />
          </label>
          <Button onClick={() => void go()} disabled={running}>
            ▶ Run
          </Button>
        </>
      }
    >
      <TaskBanner running={running} error={error} done={!!result} label="pKa Trajectory" />
      {result && (
        <div className="mt-3">
          <div className="flex items-center justify-between mb-2">
            <div className="text-[12px] text-ink-muted">
              {result.residues.length} titratable residues · {result.frames.length} frames · pH{' '}
              {result.ph}
            </div>
            <div className="flex gap-2">
              <Button onClick={png}>↓ PNG</Button>
              <Button
                onClick={() =>
                  downloadCsvRows(
                    [
                      ['residue', ...result.frames],
                      ...result.residues.map((r, i) => [r, ...result.pka[i].map((v) => v ?? '')]),
                    ],
                    'pka_trajectory.csv',
                  )
                }
              >
                ↓ CSV
              </Button>
            </div>
          </div>
          <div className="overflow-auto rounded-lg border border-line">
            <canvas ref={canvas} />
          </div>
          <div className="flex items-center gap-2 mt-2 text-[11px] text-ink-muted">
            <span>pKa {(result.ph - span).toFixed(1)}</span>
            <div
              className="h-2 w-40 rounded"
              style={{
                background: `linear-gradient(90deg, rgb(214,72,72), rgb(235,235,235), rgb(66,133,244))`,
              }}
            />
            <span>{(result.ph + span).toFixed(1)}</span>
            <span className="ml-2">centre = pH {result.ph}</span>
          </div>
        </div>
      )}
    </ToolLayout>
  )
}
