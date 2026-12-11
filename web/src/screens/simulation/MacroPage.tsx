import { useEffect, useState } from 'react'
import { useToolRun } from '../../hooks/useToolRun'
import { request } from '../../services/api'
import { downloadCsvRows } from '../../services/exporters'
import { useStore } from '../../state/session'
import { Button } from '../../ui/Button'
import { HowGenerated } from '../../ui/HowGenerated'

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

const card = 'bg-surface border border-border rounded-xl p-4 mb-4'
const small = 'px-2 py-0.5 rounded border border-border text-[11px] text-text-2 bg-transparent'
const SS_COLOR = { H: '#5CC25C', E: '#8C6BF7', C: '#6B6E78' } as const
const SS_NAME = { H: 'Helix', E: 'Sheet', C: 'Loop' } as const

function Head({ title, onCsv }: { title: string; onCsv?: () => void }) {
  return (
    <div className="flex justify-between items-center mb-2">
      <div className="text-[13px] font-semibold">{title}</div>
      {onCsv && (
        <button type="button" className={small} onClick={onCsv}>
          ↓ CSV
        </button>
      )}
    </div>
  )
}

function verdict(s: MacroReport['summary']) {
  const g = s.gravy ?? 0
  const hyd =
    g < 0 ? 'hydrophilic, likely soluble' : 'hydrophobic, may aggregate or sit in a membrane'
  const q = s.charge_7_4 ?? 0
  return `GRAVY ${g.toFixed(2)} — ${hyd} · Net charge ${q > 0 ? '+' : ''}${q.toFixed(2)} at pH 7.4 · Ramachandran outliers ${s.rama_outliers_pct}% (φ > 0°, non-terminal, frame 0)`
}

export function MacroPage() {
  const session = useStore((s) => s.session)
  const { running, result: r, error, run } = useToolRun<MacroReport>()
  const [showAll, setShowAll] = useState(false)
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
  const rows = r ? (showAll ? r.residues : r.residues.slice(0, 10)) : []
  const s = r?.summary ?? {}
  const tiles: [string, string][] =
    r?.secondary || s.mass_kda
      ? [
          ['Total mass', `${s.mass_kda} kDa`],
          ['pI', `${s.pI}`],
          ['Net charge (pH 7.4)', `${(s.charge_7_4 ?? 0) > 0 ? '+' : ''}${s.charge_7_4}`],
          ['GRAVY', `${s.gravy}`],
          ['Average Rg', `${s.rg_mean} Å`],
          ['Ramachandran outliers', `${s.rama_outliers_pct}%`],
        ]
      : []

  return (
    <div className="max-w-[980px]">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-[16px] font-semibold text-text">{name}</div>
          {r && (
            <div className="text-[12px] text-text-4">
              {r.kind} · {r.n_chains} chain{r.n_chains === 1 ? '' : 's'} · {r.n_frames} frames
            </div>
          )}
        </div>
        <HowGenerated tool="macro" />
      </div>
      {running && !r && <div className="text-[12px] text-text-3">Reading the system…</div>}
      {error && (
        <div className="mb-3 rounded-lg border border-[#5a2626] bg-danger px-3 py-2 text-[12px] text-danger-text">
          {error}
        </div>
      )}
      {r && (
        <>
          {tiles.length > 0 && (
            <div className={card}>
              <Head
                title="Global summary"
                onCsv={() =>
                  downloadCsvRows([['property', 'value'], ...tiles], 'macromolecule_summary.csv')
                }
              />
              <div className="grid grid-cols-3 gap-2 text-[12px]">
                {tiles.map(([k, v]) => (
                  <div key={k} className="bg-panel border border-border rounded-lg px-3 py-2">
                    <div className="text-text-3 text-[11px]">{k}</div>
                    <div className="text-text font-semibold">{v}</div>
                  </div>
                ))}
              </div>
              <div className="text-[11px] text-text-3 mt-2">{verdict(s)}</div>
              {s.pka_set && (
                <div className="text-[11px] text-text-4 mt-1">
                  pI and charge: Henderson–Hasselbalch with {s.pka_set}.
                </div>
              )}
            </div>
          )}

          <div className={card}>
            <Head
              title={`All non-solvent residues (${r.residues.length})`}
              onCsv={() =>
                downloadCsvRows(
                  [
                    ['index', 'resid', 'residue', 'code', 'chain', 'type'],
                    ...r.residues.map((x) => [x.index, x.resid, x.name, x.code, x.chain, x.type]),
                  ],
                  'residues.csv',
                )
              }
            />
            <table className="w-full text-[12px]">
              <thead className="text-text-3 text-left">
                <tr>
                  {['Index', 'Resid', 'Residue', 'Code', 'Chain', 'Type'].map((h) => (
                    <th key={h} className="font-medium py-1">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="font-mono">
                {rows.map((x) => (
                  <tr key={x.index} className="border-t border-border">
                    <td className="py-0.5">{x.index}</td>
                    <td>{x.resid}</td>
                    <td>{x.name}</td>
                    <td>{x.code}</td>
                    <td>{x.chain}</td>
                    <td className="font-sans text-text-3">{x.type}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.residues.length > 10 && (
              <button
                type="button"
                className={`${small} mt-2`}
                onClick={() => setShowAll(!showAll)}
              >
                {showAll ? 'Show fewer ↑' : `Show all ${r.residues.length} ↓`}
              </button>
            )}
          </div>

          <div className={card}>
            <Head title="Post-translational modifications" />
            {r.ptms.length === 0 ? (
              <div className="text-[12px] text-text-3">— No PTMs detected in this system</div>
            ) : (
              r.ptms.map((p) => (
                <div key={p.code} className="text-[12px] flex gap-3">
                  <span className="font-mono w-12">{p.code}</span>
                  <span className="w-48">{p.name}</span>
                  <span className="text-text-3 w-32">{p.modification}</span>
                  <span>×{p.count}</span>
                </div>
              ))
            )}
          </div>

          {r.secondary && (
            <div className={card}>
              <Head
                title="Secondary structure (frame 0, DSSP)"
                onCsv={() =>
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
              <div className="font-mono text-[12px] leading-5 break-all">
                {[...r.secondary.sequence].map((c, i) => {
                  const k = (r.secondary?.dssp[i] ?? 'C') as keyof typeof SS_COLOR
                  return (
                    // biome-ignore lint/suspicious/noArrayIndexKey: one span per sequence position
                    <span key={i} style={{ color: SS_COLOR[k] }}>
                      {c}
                    </span>
                  )
                })}
              </div>
              <div className="flex gap-4 mt-2 text-[11px]">
                {(['H', 'E', 'C'] as const).map((k) => (
                  <span key={k} style={{ color: SS_COLOR[k] }}>
                    ■ {SS_NAME[k]} {r.secondary?.counts[k]}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className={card}>
            <Head title="Disulfide bonds (CYX–CYX)" />
            {r.disulfides.length === 0 ? (
              <div className="text-[12px] text-text-3">
                — No disulfide bonds detected (no CYX pairs within 2.5 Å)
              </div>
            ) : (
              r.disulfides.map((d) => (
                <div key={`${d.a}-${d.b}`} className="text-[12px] font-mono">
                  {d.a} – {d.b} · {d.distance} Å
                </div>
              ))
            )}
          </div>

          {r.binding_site && (
            <div className={card}>
              <Head
                title="Ligand binding site (residues within 4.5 Å)"
                onCsv={() =>
                  downloadCsvRows(
                    [['residue'], ...(r.binding_site ?? []).map((x) => [x])],
                    'binding_site.csv',
                  )
                }
              />
              <div className="text-[12px] text-text-3 mb-1">{r.binding_site.length} contacts</div>
              <div className="flex flex-wrap gap-1">
                {r.binding_site.map((x) => (
                  <span
                    key={x}
                    className="px-2 py-0.5 rounded bg-panel border border-border text-[11px] font-mono"
                  >
                    {x}
                  </span>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {r?.kind === 'protein' && (
        <div className={card}>
          <Head
            title="pKa & Protonation State"
            onCsv={
              pka.result
                ? () =>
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
                : undefined
            }
          />
          <div className="flex items-center gap-2 mb-2 text-[11px] text-text-3">
            Reference pH
            <input
              type="number"
              step={0.1}
              value={ph}
              onChange={(e) => setPh(e.target.value)}
              className="w-20 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text"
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
              {pka.running ? 'Running PROPKA…' : 'Run pKa'}
            </Button>
          </div>
          {pka.error && <div className="text-[12px] text-danger-text">{pka.error}</div>}
          {pka.result && (
            <>
              <div className="text-[11px] text-text-3 mb-1">
                Source: {pka.result.source} · {pka.result.n_frames} frames · comparing frame 0 vs
                last frame
              </div>
              <table className="w-full text-[12px]">
                <thead className="text-text-3 text-left">
                  <tr>
                    {[
                      'Resid',
                      'Residue',
                      'pKa (frame 0)',
                      'pKa (last)',
                      'State (frame 0)',
                      'State (last)',
                      'Protonation change',
                    ].map((h) => (
                      <th key={h} className="font-medium py-1">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {pka.result.rows.map((x) => (
                    <tr key={`${x.residue}${x.resid}`} className="border-t border-border">
                      <td className="py-0.5 font-mono">{x.resid}</td>
                      <td>{x.residue}</td>
                      <td className="font-mono">{x.pka_first.toFixed(2)}</td>
                      <td className="font-mono">{x.pka_last.toFixed(2)}</td>
                      <td>{x.state_first}</td>
                      <td>{x.state_last}</td>
                      <td className={x.changes ? 'text-amber-text' : 'text-text-3'}>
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
    </div>
  )
}
