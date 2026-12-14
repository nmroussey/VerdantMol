import { useEffect, useState } from 'react'
import { useToolRun } from '../../hooks/useToolRun'
import { request } from '../../services/api'
import { downloadCsvRows } from '../../services/exporters'
import { useStore } from '../../state/session'
import { Button } from '../../ui/Button'
import { HowGenerated } from '../../ui/HowGenerated'
import { PdfSummaryButton } from '../../ui/PdfSummaryButton'
import { StatCard } from '../../ui/StatCard'

interface MacroReport {
  n_frames: number
  n_chains: number
  kind: string
  summary: Partial<
    Record<'mass_kda' | 'pI' | 'charge_7_4' | 'gravy' | 'rg_mean' | 'rama_outliers_pct', number>
  > & { pka_set?: string }
  residues: {
    index: number
    resid: number
    name: string
    code: string
    chain: number
    type: string
  }[]
  ptms: { code: string; name: string; modification: string; count: number }[]
  secondary: { sequence: string; dssp: string; counts: Record<'H' | 'E' | 'C', number> } | null
  disulfides: { a: string; b: string; distance: number }[]
  binding_site: string[] | null
}

interface Protonation {
  ph: number
  n_frames: number
  source: string
  rows: {
    resid: number
    residue: string
    pka_first: number
    pka_last: number
    state_first: string
    state_last: string
    changes: boolean
  }[]
}

const card = 'bg-card border border-line rounded-2xl p-4 mb-4'
const small = 'px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent'
const SS_COLOR = { H: '#5CC25C', E: '#8C6BF7', C: '#6B6E78' } as const
const SS_NAME = { H: 'Helix', E: 'Sheet', C: 'Loop' } as const
type SsKey = keyof typeof SS_COLOR
type Residue = MacroReport['residues'][number]
type Tab = 'composition' | 'structure' | 'titration'

function Csv({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className={small} onClick={onClick}>
      ↓ CSV
    </button>
  )
}

/** Every residue as one square, coloured by secondary structure. Click for details. */
function SequenceMap({ report }: { report: MacroReport }) {
  const [picked, setPicked] = useState<number | null>(null)
  const site = new Set(report.binding_site ?? [])
  const bridged = new Set(report.disulfides.flatMap((d) => [d.a, d.b]))
  let position = 0
  const cells = report.residues
    .filter((x) => x.type === 'protein' || x.type === 'nucleic')
    .map((x) => {
      const ss = x.type === 'protein' ? report.secondary?.dssp[position++] : undefined
      const id = `${x.name}${x.resid}`
      return { ...x, id, ss: (ss ?? 'C') as SsKey, near: site.has(id), linked: bridged.has(id) }
    })
  const chosen = cells.find((c) => c.index === picked)
  if (cells.length === 0) return null
  return (
    <div className={card}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="text-[13px] font-semibold">Sequence map</div>
        <div className="flex flex-wrap gap-3 text-[11px] text-ink-muted">
          {report.secondary &&
            (['H', 'E', 'C'] as const).map((k) => (
              <span key={k} style={{ color: SS_COLOR[k] }}>
                ■ {SS_NAME[k]}
              </span>
            ))}
          {site.size > 0 && <span className="text-tide-ink">□ touches the ligand</span>}
          {bridged.size > 0 && <span className="text-amber-ink">▁ disulfide</span>}
        </div>
      </div>
      <div className="flex flex-wrap items-start gap-4">
        <div className="flex flex-1 basis-[420px] flex-wrap content-start gap-[3px]">
          {cells.map((c) => (
            <button
              key={c.index}
              type="button"
              title={`${c.name} ${c.resid}`}
              aria-label={`${c.name} ${c.resid}`}
              aria-pressed={c.index === picked}
              onClick={() => setPicked(c.index)}
              className={`h-6 w-5 rounded-[4px] p-0 font-mono text-[11px] leading-none text-base border-2 ${
                c.index === picked ? 'border-ink' : c.near ? 'border-cyan' : 'border-transparent'
              }`}
              style={{
                background: SS_COLOR[c.ss],
                boxShadow: c.linked ? 'inset 0 -4px 0 #E8BD7D' : undefined,
              }}
            >
              {c.code}
            </button>
          ))}
        </div>
        <ResidueDetail residue={chosen} report={report} />
      </div>
    </div>
  )
}

function ResidueDetail({
  residue: x,
  report,
}: {
  residue?: Residue & { id: string; ss: SsKey; near: boolean; linked: boolean }
  report: MacroReport
}) {
  if (!x)
    return (
      <div className="w-[190px] shrink-0 rounded-xl border border-dashed border-line p-3 text-[12px] text-ink-faint">
        Click a residue to see what is known about it.
      </div>
    )
  const bond = report.disulfides.find((d) => d.a === x.id || d.b === x.id)
  const facts: [string, string | number][] = [
    ['Number', x.resid],
    ['Chain', x.chain],
    ['Kind', x.type],
    ['Position in file', x.index],
  ]
  if (report.secondary && x.type === 'protein') facts.push(['Local shape', SS_NAME[x.ss]])
  if (x.near) facts.push(['Ligand', 'within 4.5 Å'])
  if (bond) facts.push(['Disulfide', `with ${bond.a === x.id ? bond.b : bond.a}`])
  return (
    <div className="w-[190px] shrink-0 rounded-xl border border-line bg-panel p-3 text-[12px]">
      <div className="font-display text-[18px] font-semibold mb-1.5">
        {x.name} {x.resid}
      </div>
      {facts.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-2 py-0.5">
          <span className="text-ink-muted">{k}</span>
          <span className="text-ink text-right">{v}</span>
        </div>
      ))}
    </div>
  )
}

function Composition({ r }: { r: MacroReport }) {
  const s = r.summary
  const q = s.charge_7_4 ?? 0
  const figures: [string, string][] = s.mass_kda
    ? [
        ['Mass', `${s.mass_kda} kDa`],
        ['Isoelectric point', `${s.pI}`],
        ['Net charge, pH 7.4', `${q > 0 ? '+' : ''}${q}`],
        ['Hydropathy (GRAVY)', `${s.gravy}`],
      ]
    : []
  const counts = new Map<string, number>()
  for (const x of r.residues) counts.set(x.name, (counts.get(x.name) ?? 0) + 1)
  const ranked = [...counts].sort((a, b) => b[1] - a[1])
  return (
    <div className={card}>
      {figures.length > 0 && (
        <>
          <div className="flex justify-between items-start gap-3 mb-2">
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              {figures.map(([k, v]) => (
                <StatCard key={k} label={k} value={v} />
              ))}
            </div>
            <Csv
              onClick={() =>
                downloadCsvRows([['property', 'value'], ...figures], 'macromolecule_summary.csv')
              }
            />
          </div>
          <p className="text-[11px] text-ink-faint mt-0 mb-3">
            {(s.gravy ?? 0) < 0
              ? 'On balance it prefers water.'
              : 'On balance it avoids water, so it may clump or sit in a membrane.'}{' '}
            {s.pka_set && `Charge figures use ${s.pka_set}.`}
          </p>
        </>
      )}
      <div className="text-[12px] text-ink-muted mb-1.5">How many of each residue</div>
      <div className="flex flex-wrap gap-1.5">
        {ranked.map(([name, n]) => (
          <span
            key={name}
            className="px-2 py-0.5 rounded-full bg-panel border border-line text-[11px] font-mono"
          >
            {name} <span className="text-leaf">{n}</span>
          </span>
        ))}
      </div>
    </div>
  )
}

function Structure({ r }: { r: MacroReport }) {
  const s = r.summary
  return (
    <div className={card}>
      <div className="flex flex-wrap gap-x-6 gap-y-2 mb-3">
        {r.secondary &&
          (['H', 'E', 'C'] as const).map((k) => (
            <StatCard key={k} label={`${SS_NAME[k]} residues`} value={r.secondary?.counts[k]} />
          ))}
        {s.rg_mean !== undefined && (
          <StatCard label="Average radius of gyration" value={s.rg_mean} unit="Å" />
        )}
        {s.rama_outliers_pct !== undefined && (
          <StatCard label="Unusual backbone angles" value={`${s.rama_outliers_pct}%`} />
        )}
      </div>
      <div className="text-[12px] font-semibold mb-1">Disulfide links</div>
      {r.disulfides.length === 0 ? (
        <div className="text-[12px] text-ink-muted">
          No pair of cysteine sulfurs is closer than 2.5 Å.
        </div>
      ) : (
        r.disulfides.map((d) => (
          <div key={`${d.a}-${d.b}`} className="text-[12px] font-mono">
            {d.a} and {d.b}, {d.distance} Å
          </div>
        ))
      )}
      {r.secondary && (
        <div className="mt-3">
          <Csv
            onClick={() =>
              downloadCsvRows(
                [
                  ['position', 'residue', 'dssp'],
                  ...[...(r.secondary?.sequence ?? '')].map((c, i) => [
                    i + 1,
                    c,
                    r.secondary?.dssp[i] ?? '',
                  ]),
                ],
                'secondary_structure.csv',
              )
            }
          />
        </div>
      )}
    </div>
  )
}

function ResidueTable({ r }: { r: MacroReport }) {
  const [showAll, setShowAll] = useState(false)
  const rows = showAll ? r.residues : r.residues.slice(0, 10)
  return (
    <details className={card}>
      <summary className="cursor-pointer text-[13px] font-semibold">
        Full residue table ({r.residues.length}) and modifications
      </summary>
      <div className="mt-3 flex justify-end">
        <Csv
          onClick={() =>
            downloadCsvRows(
              [
                ['index', 'resid', 'residue', 'code', 'chain', 'type'],
                ...r.residues.map((x) => [x.index, x.resid, x.name, x.code, x.chain, x.type]),
              ],
              'residues.csv',
            )
          }
        />
      </div>
      <table className="w-full text-[12px]">
        <thead className="text-ink-muted text-left">
          <tr>
            {['Number', 'Residue', 'Letter', 'Chain', 'Kind', 'Position'].map((h) => (
              <th key={h} className="font-medium py-1">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="font-mono">
          {rows.map((x) => (
            <tr key={x.index} className="border-t border-line">
              <td className="py-0.5">{x.resid}</td>
              <td>{x.name}</td>
              <td>{x.code}</td>
              <td>{x.chain}</td>
              <td className="font-sans text-ink-muted">{x.type}</td>
              <td>{x.index}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {r.residues.length > 10 && (
        <button type="button" className={`${small} mt-2`} onClick={() => setShowAll(!showAll)}>
          {showAll ? 'Show the first ten' : 'Show every residue'}
        </button>
      )}
      <div className="text-[12px] font-semibold mt-4 mb-1">Modified residues</div>
      {r.ptms.length === 0 ? (
        <div className="text-[12px] text-ink-muted">None recognised.</div>
      ) : (
        r.ptms.map((p) => (
          <div key={p.code} className="text-[12px] flex gap-3">
            <span className="font-mono w-12">{p.code}</span>
            <span className="w-48">{p.name}</span>
            <span className="text-ink-muted w-32">{p.modification}</span>
            <span>×{p.count}</span>
          </div>
        ))
      )}
    </details>
  )
}

export function MacroPage() {
  const session = useStore((s) => s.session)
  const { running, result: r, error, run } = useToolRun<MacroReport>()
  const [tab, setTab] = useState<Tab>('composition')
  const [ph, setPh] = useState('7.2')
  const pka = useToolRun<Protonation>()
  // biome-ignore lint/correctness/useExhaustiveDependencies: reload when the loaded files change
  useEffect(() => {
    if (!session) return
    void run(() =>
      request<MacroReport>('/api/structure/macro_info', {
        pdb_path: session.pdbPath,
        dcd_path: session.dcdPath ?? null,
        ligand: session.ligName ?? '',
      }),
    )
  }, [session?.pdbPath, session?.dcdPath])
  if (!session) return null
  const name = session.pdbPath.split('/').pop()
  const tabs: [Tab, string][] = [
    ['composition', 'Composition'],
    ['structure', 'Structure'],
  ]
  if (r?.kind === 'protein') tabs.push(['titration', 'Protonation'])
  return (
    <div className="max-w-[980px]">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-[16px] font-semibold text-ink">{name}</div>
          {r && (
            <div className="text-[12px] text-ink-faint">
              {r.kind} · {r.n_chains} chain{r.n_chains === 1 ? '' : 's'} · {r.n_frames} frames
            </div>
          )}
        </div>
        <div className="flex items-start gap-2">
          <PdfSummaryButton
            disabled={!r}
            disabledReason="Wait until the page has loaded"
            body={{
              page: 'macro',
              pdb_path: session.pdbPath,
              dcd_path: session.dcdPath ?? null,
              ligand: session.ligName ?? '',
              ph: Number(ph) || 7.2,
            }}
          />
          <HowGenerated tool="macro" />
        </div>
      </div>
      {running && !r && (
        <div className="text-[12px] text-ink-muted">Looking through the structure…</div>
      )}
      {error && (
        <div className="mb-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink">
          {error}
        </div>
      )}
      {r && (
        <>
          <SequenceMap report={r} />
          <div className="flex gap-1.5 mb-3" role="tablist" aria-label="Macromolecule details">
            {tabs.map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                onClick={() => setTab(id)}
                className={`px-3.5 py-1.5 rounded-full border text-[12px] ${
                  tab === id
                    ? 'border-forest bg-fern-wash text-fern-ink font-semibold'
                    : 'border-line bg-base text-ink-soft'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {tab === 'composition' && <Composition r={r} />}
          {tab === 'structure' && <Structure r={r} />}
          {r.kind === 'protein' && (
            <div className={card} hidden={tab !== 'titration'}>
              <div className="flex justify-between items-start gap-3 mb-2">
                <p className="m-0 text-[12px] text-ink-muted">
                  Which side chains gain or lose a proton between the first and last frame?
                </p>
                {pka.result && (
                  <Csv
                    onClick={() =>
                      downloadCsvRows(
                        [
                          [
                            'resid',
                            'residue',
                            'pKa frame 0',
                            'pKa last',
                            'state frame 0',
                            'state last',
                            'protonation change',
                          ],
                          ...(pka.result?.rows ?? []).map((x) => [
                            x.resid,
                            x.residue,
                            x.pka_first,
                            x.pka_last,
                            x.state_first,
                            x.state_last,
                            x.changes ? 'Yes' : 'No',
                          ]),
                        ],
                        'pka_protonation.csv',
                      )
                    }
                  />
                )}
              </div>
              <div className="flex items-center gap-2 mb-2 text-[11px] text-ink-muted">
                Solution pH
                <input
                  type="number"
                  step={0.1}
                  value={ph}
                  onChange={(e) => setPh(e.target.value)}
                  className="w-20 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink"
                />
                <Button
                  disabled={pka.running}
                  onClick={() =>
                    void pka.run(
                      () =>
                        request<Protonation>('/api/structure/protonation', {
                          pdb_path: session.pdbPath,
                          dcd_path: session.dcdPath ?? null,
                          ph: Number(ph) || 7.2,
                        }),
                      { clearResult: true },
                    )
                  }
                >
                  {pka.running ? 'Running PROPKA…' : '▶ Run'}
                </Button>
              </div>
              {pka.error && <div className="text-[12px] text-alert-ink">{pka.error}</div>}
              {pka.result && (
                <>
                  <div className="text-[11px] text-ink-muted mb-1">
                    {pka.result.source} over {pka.result.n_frames} frames, first compared with last
                  </div>
                  <table className="w-full text-[12px]">
                    <thead className="text-ink-muted text-left">
                      <tr>
                        {[
                          'No.',
                          'Residue',
                          'pKa, first frame',
                          'pKa, last frame',
                          'Protonation, first frame',
                          'Protonation, last frame',
                          'Changes?',
                        ].map((h) => (
                          <th key={h} className="font-medium py-1">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {pka.result.rows.map((x) => (
                        <tr key={`${x.residue}${x.resid}`} className="border-t border-line">
                          <td className="py-0.5 font-mono">{x.resid}</td>
                          <td>{x.residue}</td>
                          <td className="font-mono">{x.pka_first.toFixed(2)}</td>
                          <td className="font-mono">{x.pka_last.toFixed(2)}</td>
                          <td>{x.state_first}</td>
                          <td>{x.state_last}</td>
                          <td className={x.changes ? 'text-amber-ink' : 'text-ink-muted'}>
                            {x.changes ? 'Yes' : 'No'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>
          )}
          <ResidueTable r={r} />
        </>
      )}
    </div>
  )
}
