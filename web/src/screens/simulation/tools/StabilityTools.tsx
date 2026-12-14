import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useBackgroundTask } from '../../../hooks/useBackgroundTask'
import { useToolRun } from '../../../hooks/useToolRun'
import { request } from '../../../services/api'
import { downloadCsvRows } from '../../../services/exporters'
import type { Session } from '../../../state/session'
import { Button } from '../../../ui/Button'
import { SeriesChart } from '../../../ui/SeriesChart'
import { StatCard } from '../../../ui/StatCard'
import { TaskBanner } from '../../../ui/TaskBanner'
import { ToolLayout } from '../../../ui/ToolLayout'

/* ── shared bits ──────────────────────────────────────────────────── */

interface Stats {
  mean: number
  max: number
  min: number
}
interface ToolProps {
  session: Session
  stride: number
}

const GREEN = '#5CC25C'
const CYAN = '#01DAF4'
const VIOLET = '#8C6BF7'
const AMBER = '#E8BD7D'
const field =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-leaf'
const f3 = (v: number) => v.toFixed(3)

function Pills<T extends string>({
  options,
  value,
  onChange,
}: {
  options: [T, string][]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map(([id, label]) => (
        <button
          key={id}
          type="button"
          onClick={() => onChange(id)}
          className={`px-3 py-1 rounded-full border border-line text-xs ${
            id === value ? 'bg-fern-wash text-fern-ink font-semibold' : 'bg-base text-ink-soft'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

function StatRow({
  label,
  stats,
  unit = 'Å',
  digits = 3,
}: {
  label: string
  stats: Stats
  unit?: string
  digits?: number
}) {
  return (
    <div className="flex flex-wrap gap-x-6 gap-y-2 mb-4">
      <StatCard label={`Mean ${label}`} value={stats.mean.toFixed(digits)} unit={unit} />
      <StatCard label={`Max ${label}`} value={stats.max.toFixed(digits)} unit={unit} />
      <StatCard label={`Min ${label}`} value={stats.min.toFixed(digits)} unit={unit} />
    </div>
  )
}

function Problem({ text }: { text: string | null }) {
  if (!text) return null
  return (
    <div className="my-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink">
      {text}
    </div>
  )
}

const base = (s: Session) => ({ pdb_path: s.pdbPath, dcd_path: s.dcdPath ?? null })

/* ── RMSD ─────────────────────────────────────────────────────────── */

interface RmsdResult {
  frames: number[]
  rmsd: number[]
  stats: Stats
  fit_label: string
  ligand: null | {
    resname: string
    rmsd: number[]
    stats: Stats
    symmetry?: {
      n_permutations: number
      permutations: string[][]
      rmsd_corrected: number[]
      chosen_mapping: number[]
      stats_corrected: Stats
    }
  }
}

export function RmsdTool({ session, stride }: ToolProps) {
  const { running, result, error, run } = useToolRun<RmsdResult>()
  const [atoms, setAtoms] = useState<'backbone' | 'custom'>('backbone')
  const [selection, setSelection] = useState('protein and name CA')
  const [ref, setRef] = useState<'pdb' | 'last' | 'frame'>('pdb')
  const [refFrame, setRefFrame] = useState('0')
  const [symmetry, setSymmetry] = useState(false)
  const [showPerms, setShowPerms] = useState(false)

  const go = () =>
    run(
      () =>
        request<RmsdResult>('/api/stability/rmsd', {
          ...base(session),
          stride,
          selection: atoms === 'custom' ? selection : '',
          reference: ref,
          reference_frame: Number.parseInt(refFrame, 10) || 0,
          ligand: session.ligName ?? '',
          symmetry,
        }),
      { clearResult: true },
    )

  const lig = result?.ligand
  const sym = lig?.symmetry
  return (
    <ToolLayout
      about="Shows how far the structure has moved from a starting point, frame by frame. A curve that levels off suggests the run has settled."
      hasResult={!!result}
      inputs={
        <>
          <Pills
            options={[
              ['backbone', 'Backbone atoms'],
              ['custom', 'Atoms I choose'],
            ]}
            value={atoms}
            onChange={setAtoms}
          />
          {atoms === 'custom' && (
            <input
              aria-label="Atom selection"
              value={selection}
              onChange={(e) => setSelection(e.target.value)}
              className={`${field} font-mono w-full`}
            />
          )}
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Compare each frame with
            <select
              value={ref}
              onChange={(e) => setRef(e.target.value as 'pdb' | 'last' | 'frame')}
              className={field}
            >
              <option value="pdb">the starting structure</option>
              <option value="last">the final frame</option>
              <option value="frame">a frame I pick</option>
            </select>
          </label>
          {ref === 'frame' && (
            <input
              aria-label="Frame number"
              type="number"
              min={0}
              value={refFrame}
              onChange={(e) => setRefFrame(e.target.value)}
              className={`${field} w-24`}
            />
          )}
          <label className="flex items-start gap-2 text-xs text-ink-soft">
            <input
              type="checkbox"
              checked={symmetry}
              onChange={(e) => setSymmetry(e.target.checked)}
            />
            Count interchangeable ligand atoms as the same
          </label>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <Problem text={error} />
      {result && (
        <>
          <StatRow label="RMSD" stats={result.stats} />
          <SeriesChart
            title={result.fit_label === 'backbone' ? 'Backbone RMSD' : `RMSD (${result.fit_label})`}
            x={result.frames}
            series={[{ name: 'RMSD', values: result.rmsd, color: GREEN }]}
            xLabel="Frame"
            yLabel="RMSD (Å)"
            fileBase="rmsd"
          />
          {lig && !sym && (
            <SeriesChart
              title={`Ligand RMSD (${lig.resname})`}
              x={result.frames}
              series={[{ name: 'Ligand RMSD', values: lig.rmsd, color: VIOLET }]}
              xLabel="Frame"
              yLabel="RMSD (Å)"
              fileBase="ligand_rmsd"
            />
          )}
          {lig && sym && (
            <>
              <div className="text-[12px] text-fern-ink mb-1">
                ✓ {sym.n_permutations} symmetry permutations found
              </div>
              <button
                type="button"
                onClick={() => setShowPerms((v) => !v)}
                className="bg-transparent border-0 p-0 text-[12px] text-ink-soft mb-2"
              >
                {showPerms ? '▾' : '▸'} Symmetry permutations ({sym.n_permutations} total,{' '}
                {sym.n_permutations - 1} non-identity)
              </button>
              {showPerms && (
                <div className="bg-panel border border-line rounded-lg p-3 mb-3 text-[11px] font-mono text-ink-soft">
                  <button
                    type="button"
                    className="mb-2 px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent"
                    onClick={() =>
                      downloadCsvRows(
                        [
                          ['permutation', 'swaps'],
                          ...sym.permutations.map((p, i) => [i, p.join(' ') || 'identity']),
                        ],
                        'ligand_symmetry_permutations.csv',
                      )
                    }
                  >
                    ↓ CSV
                  </button>
                  {sym.permutations.map((p, i) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: listed in order found
                    <div key={i}>
                      {i}: {p.join('  ') || 'identity'}
                    </div>
                  ))}
                </div>
              )}
              <SeriesChart
                title="Ligand RMSD: both curves"
                x={result.frames}
                series={[
                  { name: 'Corrected', values: sym.rmsd_corrected, color: GREEN },
                  { name: 'Uncorrected', values: lig.rmsd, color: AMBER },
                ]}
                xLabel="Frame"
                yLabel="RMSD (Å)"
                fileBase="ligand_rmsd_overlay"
              />
              <SeriesChart
                title="Symmetry mapping chosen per frame (0 = identity)"
                x={result.frames}
                series={[{ name: 'Mapping', values: sym.chosen_mapping, color: VIOLET }]}
                xLabel="Frame"
                yLabel="Mapping"
                fileBase="ligand_symmetry_mapping"
                height={140}
              />
              <div className="flex items-center gap-3 mb-3 text-[11px] text-ink-muted">
                <span>
                  Frames won by each mapping:{' '}
                  {Array.from({ length: sym.n_permutations }, (_, i) => [
                    i,
                    sym.chosen_mapping.filter((m) => m === i).length,
                  ])
                    .filter(([, n]) => n > 0)
                    .map(([i, n]) => `${i}: ${n}`)
                    .join(' · ')}
                </span>
                <button
                  type="button"
                  className="px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent"
                  onClick={() =>
                    downloadCsvRows(
                      [
                        ['frame', 'uncorrected_A', 'corrected_A', 'mapping', 'swaps'],
                        ...result.frames.map((f, i) => [
                          f,
                          lig.rmsd[i],
                          sym.rmsd_corrected[i],
                          sym.chosen_mapping[i],
                          sym.permutations[sym.chosen_mapping[i]]?.join(' ') || 'identity',
                        ]),
                      ],
                      'ligand_symmetry_per_frame.csv',
                    )
                  }
                >
                  ↓ Per-frame CSV
                </button>
              </div>
              <SeriesChart
                title="Ligand RMSD with symmetry correction"
                x={result.frames}
                series={[{ name: 'Corrected', values: sym.rmsd_corrected, color: GREEN }]}
                xLabel="Frame"
                yLabel="RMSD (Å)"
                fileBase="ligand_rmsd_corrected"
              />
              <SeriesChart
                title="Ligand RMSD without symmetry correction"
                x={result.frames}
                series={[{ name: 'Uncorrected', values: lig.rmsd, color: AMBER }]}
                xLabel="Frame"
                yLabel="RMSD (Å)"
                fileBase="ligand_rmsd_uncorrected"
              />
            </>
          )}
        </>
      )}
    </ToolLayout>
  )
}

/* ── RMSF ─────────────────────────────────────────────────────────── */

interface RmsfResult {
  atom_kind: string
  residues: { residue: string; resid: number; rmsf: number }[]
  stats: Stats
}

export function RmsfTool({ session, stride }: ToolProps) {
  const navigate = useNavigate()
  const { running, result, error, run } = useToolRun<RmsfResult>()
  const go = () =>
    run(() => request<RmsfResult>('/api/stability/rmsf', { ...base(session), stride }), {
      clearResult: true,
    })
  const ranked = result ? [...result.residues].sort((a, b) => b.rmsf - a.rmsf) : []
  const top30 = ranked.slice(0, 30)
  return (
    <ToolLayout
      about="Which parts are floppy? A higher value means a residue wanders further from its average position. Proteins are measured at Cα, nucleic acids at P."
      hasResult={!!result}
      inputs={
        <Button onClick={() => void go()} disabled={running}>
          {running ? 'Running…' : '▶ Run'}
        </Button>
      }
    >
      <Problem text={error} />
      {result && (
        <div className="mt-4">
          <StatRow label="RMSF" stats={result.stats} digits={2} />
          <button
            type="button"
            onClick={() => navigate('/simulation/viewer')}
            className="mb-3 bg-transparent border-0 p-0 text-[12px] text-leaf"
          >
            Open in Viewer with RMSF coloring →
          </button>
          <SeriesChart
            title="Top 30 by RMSF"
            bars
            x={top30.map((_, i) => i)}
            categories={top30.map((r) => r.residue)}
            series={[{ name: 'RMSF', values: top30.map((r) => r.rmsf), color: GREEN }]}
            xLabel="Residue"
            yLabel="RMSF (Å)"
            fileBase="rmsf_top30"
          />
          <SeriesChart
            title={`RMSF per residue (${result.atom_kind === 'CA' ? 'Cα' : 'P'})`}
            x={result.residues.map((r) => r.resid)}
            series={[{ name: 'RMSF', values: result.residues.map((r) => r.rmsf), color: CYAN }]}
            xLabel="Residue number"
            yLabel="RMSF (Å)"
            fileBase="rmsf_per_residue"
          />
          <div className="bg-card border border-line rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="text-[13px] font-semibold">Per-residue RMSF (sorted by value)</div>
              <button
                type="button"
                className="px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent"
                onClick={() =>
                  downloadCsvRows(
                    [
                      ['residue', 'resid', 'rmsf_A'],
                      ...ranked.map((r) => [r.residue, r.resid, r.rmsf]),
                    ],
                    'rmsf.csv',
                  )
                }
              >
                CSV
              </button>
            </div>
            <div className="max-h-[320px] overflow-y-auto text-[12px]">
              <table className="w-full">
                <thead className="text-ink-muted text-left">
                  <tr>
                    <th className="font-medium py-1">Residue</th>
                    <th className="font-medium">Resid</th>
                    <th className="font-medium">RMSF (Å)</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  {ranked.map((r) => (
                    <tr key={`${r.residue}-${r.resid}`} className="border-t border-line">
                      <td className="py-0.5">{r.residue}</td>
                      <td>{r.resid}</td>
                      <td>{f3(r.rmsf)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </ToolLayout>
  )
}

/* ── Radius of gyration ───────────────────────────────────────────── */

interface RgPart {
  weighted: number[]
  unweighted: number[]
  stats_weighted: Stats
  stats_unweighted: Stats
}
interface RgResult {
  frames: number[]
  macro: RgPart | null
  ligand: (RgPart & { resname: string }) | null
}

function RgCharts({
  name,
  part,
  frames,
  file,
}: {
  name: string
  part: RgPart
  frames: number[]
  file: string
}) {
  return (
    <>
      <SeriesChart
        title={`${name} Rg — weighted vs unweighted`}
        x={frames}
        series={[
          { name: 'Mass-weighted', values: part.weighted, color: GREEN },
          { name: 'Unweighted', values: part.unweighted, color: CYAN },
        ]}
        xLabel="Frame"
        yLabel="Rg (Å)"
        fileBase={`${file}_rg`}
      />
      <SeriesChart
        title={`${name} Rg — mass-weighted`}
        x={frames}
        series={[{ name: 'Mass-weighted', values: part.weighted, color: GREEN }]}
        xLabel="Frame"
        yLabel="Rg (Å)"
        fileBase={`${file}_rg_weighted`}
      />
      <SeriesChart
        title={`${name} Rg — unweighted`}
        x={frames}
        series={[{ name: 'Unweighted', values: part.unweighted, color: CYAN }]}
        xLabel="Frame"
        yLabel="Rg (Å)"
        fileBase={`${file}_rg_unweighted`}
      />
    </>
  )
}

export function RgTool({ session, stride }: ToolProps) {
  const { running, result, error, run } = useToolRun<RgResult>()
  const go = () =>
    run(
      () =>
        request<RgResult>('/api/stability/rg', {
          ...base(session),
          stride,
          ligand: session.ligName ?? '',
        }),
      {
        clearResult: true,
      },
    )
  return (
    <ToolLayout
      about="Is the molecule staying packed? A radius that climbs means it is opening up. Given for the macromolecule and the ligand, with and without atomic mass."
      hasResult={!!result}
      inputs={
        <Button onClick={() => void go()} disabled={running}>
          {running ? 'Running…' : '▶ Run'}
        </Button>
      }
    >
      <Problem text={error} />
      {result && (
        <div className="mt-4">
          <div className="flex flex-wrap gap-x-6 gap-y-2 mb-4">
            {result.macro && (
              <StatCard
                label="Macro mean Rg"
                value={result.macro.stats_weighted.mean.toFixed(2)}
                unit="Å"
                sub={`unweighted ${result.macro.stats_unweighted.mean.toFixed(2)} Å`}
              />
            )}
            {result.ligand && (
              <StatCard
                label="Ligand mean Rg"
                value={result.ligand.stats_weighted.mean.toFixed(2)}
                unit="Å"
                sub={`unweighted ${result.ligand.stats_unweighted.mean.toFixed(2)} Å`}
              />
            )}
          </div>
          {result.macro && (
            <RgCharts
              name="Macromolecule"
              part={result.macro}
              frames={result.frames}
              file="macro"
            />
          )}
          {result.ligand && (
            <RgCharts
              name={`Ligand (${result.ligand.resname})`}
              part={result.ligand}
              frames={result.frames}
              file="ligand"
            />
          )}
        </div>
      )}
    </ToolLayout>
  )
}

/* ── SASA ─────────────────────────────────────────────────────────── */

interface SasaSeries {
  resid: number
  label: string
  missing?: boolean
  values?: number[]
  stats?: Stats
}
interface SasaResult {
  frames: number[]
  residues: SasaSeries[]
  ligand: { resname: string; values: number[]; stats: Stats } | null
  bsa: { values: number[]; stats: Stats } | null
}

function AreaChart({
  title,
  values,
  stats,
  frames,
  file,
}: {
  title: string
  values: number[]
  stats: Stats
  frames: number[]
  file: string
}) {
  return (
    <SeriesChart
      title={title}
      x={frames}
      series={[{ name: 'SASA', values, color: GREEN }]}
      xLabel="Frame"
      yLabel="Area (Å²)"
      fileBase={file}
    >
      <div className="text-[11px] text-ink-muted mt-1">
        Mean {stats.mean.toFixed(1)} · Max {stats.max.toFixed(1)} · Min {stats.min.toFixed(1)} Å²
      </div>
    </SeriesChart>
  )
}

export function SasaTool({ session, stride }: ToolProps) {
  const { running, result, error, run } = useBackgroundTask<SasaResult>()
  const [resids, setResids] = useState('57 102 189 195')
  const [withLigand, setWithLigand] = useState(false)
  const [buried, setBuried] = useState(false)
  const lig = session.ligName ?? 'LIG'
  const go = () =>
    run(
      'sasa',
      {
        ...base(session),
        stride,
        resids: resids
          .split(/[\s,]+/)
          .map((t) => Number.parseInt(t, 10))
          .filter((n) => Number.isFinite(n)),
        ligand: session.ligName ?? '',
        include_ligand: withLigand,
        buried,
      },
      { label: 'SASA', clearResult: true },
    )
  return (
    <ToolLayout
      about="How much of the surface can water reach? A shrinking area means a residue or the ligand is getting buried."
      hasResult={!!result}
      inputs={
        <>
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Residue numbers, as in the PDB
            <input
              value={resids}
              onChange={(e) => setResids(e.target.value)}
              className={`${field} font-mono w-full`}
            />
          </label>
          <label className="flex items-center gap-2 text-xs text-ink-soft">
            <input
              type="checkbox"
              checked={withLigand}
              onChange={(e) => setWithLigand(e.target.checked)}
            />
            Add the ligand ({lig})
          </label>
          <label className="flex items-start gap-2 text-xs text-ink-soft">
            <input type="checkbox" checked={buried} onChange={(e) => setBuried(e.target.checked)} />
            Also measure the area hidden where the ligand meets the macromolecule
          </label>
          <Button onClick={() => void go()} disabled={running}>
            ▶ Run
          </Button>
        </>
      }
    >
      <TaskBanner running={running} error={error} done={!!result} label="SASA" />
      {result && (
        <div className="mt-2">
          {result.residues.map((r) =>
            r.missing || !r.values || !r.stats ? (
              <div key={r.resid} className="text-[12px] text-ink-muted mb-2">
                No residue {r.resid} in this macromolecule.
              </div>
            ) : (
              <AreaChart
                key={r.resid}
                title={`SASA — ${r.label}`}
                values={r.values}
                stats={r.stats}
                frames={result.frames}
                file={`sasa_${r.label}`}
              />
            ),
          )}
          {result.ligand && (
            <AreaChart
              title={`SASA — ligand ${result.ligand.resname}`}
              values={result.ligand.values}
              stats={result.ligand.stats}
              frames={result.frames}
              file="sasa_ligand"
            />
          )}
          {result.bsa && (
            <AreaChart
              title="Buried surface area (macro–ligand)"
              values={result.bsa.values}
              stats={result.bsa.stats}
              frames={result.frames}
              file="bsa"
            />
          )}
        </div>
      )}
    </ToolLayout>
  )
}

/* ── COM distance ─────────────────────────────────────────────────── */

type GroupKind = 'protein' | 'nucleic' | 'ligand' | 'resids' | 'custom'
interface GroupSummary {
  n_atoms: number
  n_residues: number
  first: string[]
  more: number
}
interface ComResult {
  frames: number[]
  distance: number[]
  stats: Stats
  a: GroupSummary
  b: GroupSummary
}

const GROUPS: [GroupKind, string][] = [
  ['protein', 'Protein'],
  ['nucleic', 'Nucleic acid'],
  ['ligand', 'Ligand'],
  ['resids', 'Residue numbers'],
  ['custom', 'Selection text'],
]

function GroupPicker({
  name,
  kind,
  value,
  onKind,
  onValue,
}: {
  name: string
  kind: GroupKind
  value: string
  onKind: (k: GroupKind) => void
  onValue: (v: string) => void
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="text-[11px] text-ink-muted">Atom set {name}</div>
      <Pills options={GROUPS} value={kind} onChange={onKind} />
      {(kind === 'resids' || kind === 'custom') && (
        <input
          value={value}
          placeholder={kind === 'resids' ? 'e.g. 57 102 195' : 'selection string, e.g. resname HIS'}
          onChange={(e) => onValue(e.target.value)}
          className={`${field} font-mono w-full`}
        />
      )}
    </div>
  )
}

const describe = (g: GroupSummary) =>
  `${g.n_atoms} atoms · ${g.first.join(' ')}${g.more ? ` +${g.more} more` : ''}`

export function ComTool({ session, stride }: ToolProps) {
  const { running, result, error, run } = useToolRun<ComResult>()
  const [aKind, setAKind] = useState<GroupKind>('protein')
  const [aValue, setAValue] = useState('')
  const [bKind, setBKind] = useState<GroupKind>('ligand')
  const [bValue, setBValue] = useState('')
  const go = () =>
    run(
      () =>
        request<ComResult>('/api/stability/com', {
          ...base(session),
          stride,
          a_kind: aKind,
          a_value: aValue,
          b_kind: bKind,
          b_value: bValue,
          ligand: session.ligName ?? '',
        }),
      { clearResult: true },
    )
  return (
    <ToolLayout
      about="Are two parts drifting apart? Choose two sets of atoms to follow the distance between their centres."
      hasResult={!!result}
      inputs={
        <>
          <GroupPicker name="1" kind={aKind} value={aValue} onKind={setAKind} onValue={setAValue} />
          <GroupPicker name="2" kind={bKind} value={bValue} onKind={setBKind} onValue={setBValue} />
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run'}
          </Button>
        </>
      }
    >
      <Problem text={error} />
      {result && (
        <div className="mt-2">
          <StatRow label="distance" stats={result.stats} digits={2} />
          <div className="text-[12px] text-ink-muted mb-3 flex flex-col gap-0.5">
            <span>Set 1: {describe(result.a)}</span>
            <span>Set 2: {describe(result.b)}</span>
          </div>
          <SeriesChart
            title="COM distance"
            x={result.frames}
            series={[{ name: 'Distance', values: result.distance, color: GREEN }]}
            xLabel="Frame"
            yLabel="Distance (Å)"
            fileBase="com_distance"
          />
        </div>
      )}
    </ToolLayout>
  )
}
