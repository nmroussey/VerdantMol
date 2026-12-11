import { type ReactNode, useState } from 'react'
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
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text outline-none focus:border-leaf'
const f3 = (v: number) => v.toFixed(3)

function Description({ children }: { children: ReactNode }) {
  return <p className="text-xs text-text-3 mb-[14px] max-w-[760px]">{children}</p>
}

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
          className={`px-3 py-1 rounded-full border border-border text-xs ${
            id === value ? 'bg-mint text-mint-text font-semibold' : 'bg-bg text-text-2'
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
    <div className="flex gap-3 mb-4">
      <StatCard label={`Mean ${label}`} value={stats.mean.toFixed(digits)} unit={unit} />
      <StatCard label={`Max ${label}`} value={stats.max.toFixed(digits)} unit={unit} />
      <StatCard label={`Min ${label}`} value={stats.min.toFixed(digits)} unit={unit} />
    </div>
  )
}

function Problem({ text }: { text: string | null }) {
  if (!text) return null
  return (
    <div className="my-3 rounded-lg border border-[#5a2626] bg-danger px-3 py-2 text-[12px] text-danger-text">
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
    <div>
      <Description>Root mean square deviation of atoms relative to a reference frame.</Description>
      <div className="flex flex-col gap-3 mb-4">
        <Pills
          options={[
            ['backbone', 'Whole backbone'],
            ['custom', 'Custom selection'],
          ]}
          value={atoms}
          onChange={setAtoms}
        />
        {atoms === 'custom' && (
          <input
            value={selection}
            onChange={(e) => setSelection(e.target.value)}
            className={`${field} font-mono w-[420px]`}
          />
        )}
        <div>
          <div className="text-[11px] text-text-3 mb-1">Reference frame</div>
          <Pills
            options={[
              ['pdb', 'PDB'],
              ['last', 'Last frame'],
              ['frame', 'Custom'],
            ]}
            value={ref}
            onChange={setRef}
          />
          <div className="text-[11px] text-text-4 mt-1">
            {ref === 'pdb'
              ? 'RMSD vs PDB / frame 0 (default)'
              : ref === 'last'
                ? 'RMSD vs the last frame'
                : 'RMSD vs the frame below'}
          </div>
          {ref === 'frame' && (
            <input
              type="number"
              min={0}
              value={refFrame}
              onChange={(e) => setRefFrame(e.target.value)}
              className={`${field} w-24 mt-1.5`}
            />
          )}
        </div>
        <div className="flex items-center gap-4">
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run RMSD'}
          </Button>
          <label className="flex items-center gap-2 text-xs text-text-2">
            <input
              type="checkbox"
              checked={symmetry}
              onChange={(e) => setSymmetry(e.target.checked)}
            />
            Symmetry correction (ligand)
          </label>
        </div>
      </div>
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
              <div className="text-[12px] text-mint-text mb-1">
                ✓ {sym.n_permutations} symmetry permutations found
              </div>
              <button
                type="button"
                onClick={() => setShowPerms((v) => !v)}
                className="bg-transparent border-0 p-0 text-[12px] text-text-2 mb-2"
              >
                {showPerms ? '▾' : '▸'} Symmetry permutations ({sym.n_permutations} total,{' '}
                {sym.n_permutations - 1} non-identity)
              </button>
              {showPerms && (
                <div className="bg-panel border border-border rounded-lg p-3 mb-3 text-[11px] font-mono text-text-2">
                  <button
                    type="button"
                    className="mb-2 px-2 py-0.5 rounded border border-border text-[11px] text-text-2 bg-transparent"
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
                title="Ligand RMSD — Overlay"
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
              <div className="flex items-center gap-3 mb-3 text-[11px] text-text-3">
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
                  className="px-2 py-0.5 rounded border border-border text-[11px] text-text-2 bg-transparent"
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
                title="Ligand RMSD — Corrected"
                x={result.frames}
                series={[{ name: 'Corrected', values: sym.rmsd_corrected, color: GREEN }]}
                xLabel="Frame"
                yLabel="RMSD (Å)"
                fileBase="ligand_rmsd_corrected"
              />
              <SeriesChart
                title="Ligand RMSD — Uncorrected"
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
    </div>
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
    <div>
      <Description>
        Per-residue root mean square fluctuation — Cα atoms (protein) or P atoms (nucleic).
      </Description>
      <Button onClick={() => void go()} disabled={running}>
        {running ? 'Running…' : '▶ Run RMSF'}
      </Button>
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
          <div className="bg-surface border border-border rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="text-[13px] font-semibold">Per-residue RMSF (sorted by value)</div>
              <button
                type="button"
                className="px-2 py-0.5 rounded border border-border text-[11px] text-text-2 bg-transparent"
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
                <thead className="text-text-3 text-left">
                  <tr>
                    <th className="font-medium py-1">Residue</th>
                    <th className="font-medium">Resid</th>
                    <th className="font-medium">RMSF (Å)</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  {ranked.map((r) => (
                    <tr key={`${r.residue}-${r.resid}`} className="border-t border-border">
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
    </div>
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
    <div>
      <Description>
        Radius of gyration over trajectory frames — mass-weighted and unweighted, for macromolecule
        and ligand.
      </Description>
      <Button onClick={() => void go()} disabled={running}>
        {running ? 'Running…' : '▶ Run Radius of Gyration'}
      </Button>
      <Problem text={error} />
      {result && (
        <div className="mt-4">
          <div className="flex gap-3 mb-4">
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
    </div>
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
      <div className="text-[11px] text-text-3 mt-1">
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
    <div>
      <Description>
        SASA per frame for selected residues. Enter PDB residue numbers (resSeq).
      </Description>
      <div className="flex flex-col gap-2.5 mb-3">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          Residue IDs
          <input
            value={resids}
            onChange={(e) => setResids(e.target.value)}
            className={`${field} font-mono w-[320px]`}
          />
        </label>
        <label className="flex items-center gap-2 text-xs text-text-2">
          <input
            type="checkbox"
            checked={withLigand}
            onChange={(e) => setWithLigand(e.target.checked)}
          />
          Include ligand ({lig})
        </label>
        <label className="flex items-center gap-2 text-xs text-text-2">
          <input type="checkbox" checked={buried} onChange={(e) => setBuried(e.target.checked)} />
          Buried surface area (BSA) macro–ligand interface
        </label>
        <div>
          <Button onClick={() => void go()} disabled={running}>
            ▶ Run SASA
          </Button>
        </div>
      </div>
      <TaskBanner running={running} error={error} done={!!result} label="SASA" />
      {result && (
        <div className="mt-2">
          {result.residues.map((r) =>
            r.missing || !r.values || !r.stats ? (
              <div key={r.resid} className="text-[12px] text-text-3 mb-2">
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
    </div>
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
  ['nucleic', 'Nucleic'],
  ['ligand', 'Ligand'],
  ['resids', 'Resid group'],
  ['custom', 'Custom'],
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
      <div className="text-[11px] text-text-3">Selection {name}</div>
      <Pills options={GROUPS} value={kind} onChange={onKind} />
      {(kind === 'resids' || kind === 'custom') && (
        <input
          value={value}
          placeholder={kind === 'resids' ? 'e.g. 57 102 195' : 'selection string, e.g. resname HIS'}
          onChange={(e) => onValue(e.target.value)}
          className={`${field} font-mono w-[360px]`}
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
    <div>
      <Description>Center-of-mass distance between two selections over time.</Description>
      <div className="flex flex-col gap-3 mb-3">
        <GroupPicker name="A" kind={aKind} value={aValue} onKind={setAKind} onValue={setAValue} />
        <GroupPicker name="B" kind={bKind} value={bValue} onKind={setBKind} onValue={setBValue} />
        <div>
          <Button onClick={() => void go()} disabled={running}>
            {running ? 'Running…' : '▶ Run COM Distance'}
          </Button>
        </div>
      </div>
      <Problem text={error} />
      {result && (
        <div className="mt-2">
          <StatRow label="distance" stats={result.stats} digits={2} />
          <div className="text-[12px] text-text-3 mb-3 flex flex-col gap-0.5">
            <span>A: {describe(result.a)}</span>
            <span>B: {describe(result.b)}</span>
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
    </div>
  )
}
