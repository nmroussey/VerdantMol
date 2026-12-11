import { useEffect, useState } from 'react'
import { useToolRun } from '../../hooks/useToolRun'
import { request } from '../../services/api'
import { downloadCsvRows } from '../../services/exporters'
import { useStore } from '../../state/session'
import { Button } from '../../ui/Button'
import { HowGenerated } from '../../ui/HowGenerated'
import { SeriesChart } from '../../ui/SeriesChart'

interface LigandReport {
  resname: string
  charge_used: number
  smiles: string
  inchikey: string
  svg: string | null
  framework_svg: string | null
  scaffold_svg: string | null
  properties: Record<string, number>
  ro5: { rule: string; value: number; pass: boolean }[]
  ro5_violations: number
  filters: { name: string; criteria: string; pass: boolean; hits: string[] }[]
}

const card = 'bg-surface border border-border rounded-xl p-4 mb-4'
const small = 'px-2 py-0.5 rounded border border-border text-[11px] text-text-2 bg-transparent'
const band = (k: string, v: number) =>
  k === 'QED'
    ? v >= 0.67
      ? '(high)'
      : v >= 0.34
        ? '(moderate)'
        : '(low)'
    : k === 'SA score'
      ? v <= 3
        ? '(easy)'
        : v <= 6
          ? '(moderate)'
          : '(hard)'
      : ''

function Svg({ svg, label }: { svg: string | null; label: string }) {
  return (
    <div className="flex flex-col items-center gap-1">
      {svg ? (
        <img
          alt={label}
          className="w-[220px] h-[220px]"
          src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`}
        />
      ) : (
        <div className="w-[220px] h-[220px] flex items-center justify-center text-[12px] text-text-4">
          No image
        </div>
      )}
      <div className="text-[11px] text-text-3">{label}</div>
    </div>
  )
}

function savePng(svg: string, name: string) {
  const img = new Image()
  img.onload = () => {
    const c = document.createElement('canvas')
    c.width = c.height = 640
    const ctx = c.getContext('2d')
    if (!ctx) return
    ctx.fillStyle = '#191a1e'
    ctx.fillRect(0, 0, 640, 640)
    ctx.drawImage(img, 0, 0, 640, 640)
    const a = document.createElement('a')
    a.href = c.toDataURL('image/png')
    a.download = name
    a.click()
  }
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

export function LigandPage() {
  const session = useStore((s) => s.session)
  const lig = session?.ligName || 'LIG'
  const { running, result: r, error, run } = useToolRun<LigandReport>()
  const [charge, setCharge] = useState('')
  const load = (q: number | null) =>
    session &&
    run(() =>
      request<LigandReport>('/api/structure/ligand_info', {
        pdb_path: session.pdbPath,
        ligand: lig,
        charge: q,
      }),
    )
  // biome-ignore lint/correctness/useExhaustiveDependencies: reload when the system or ligand changes
  useEffect(() => {
    void load(null)
  }, [session?.pdbPath, lig])

  const rmsd = useToolRun<{
    frames: number[]
    rmsd: number[]
    stats: { mean: number; min: number; max: number }
  }>()
  const [stride, setStride] = useState('1')

  if (!session) return null
  return (
    <div className="max-w-[980px]">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-[16px] font-semibold text-text">{lig}</div>
          <div className="text-[12px] text-text-4">frame 0</div>
        </div>
        <HowGenerated tool="ligand" />
      </div>
      {running && !r && <div className="text-[12px] text-text-3">Reading the ligand…</div>}
      {error && (
        <div className="mb-3 rounded-lg border border-[#5a2626] bg-danger px-3 py-2 text-[12px] text-danger-text">
          {error}
        </div>
      )}
      {r && (
        <>
          <div className={`${card} flex gap-6 items-start`}>
            <div className="flex flex-col items-center gap-2">
              <Svg svg={r.svg} label="2D structure" />
              {r.svg && (
                <button
                  type="button"
                  className={small}
                  onClick={() => savePng(r.svg as string, `${lig}_2d.png`)}
                >
                  ↓ PNG
                </button>
              )}
            </div>
            <div className="flex-1 flex flex-col gap-3 text-[12px]">
              {[
                ['SMILES', r.smiles],
                ['InChIKey', r.inchikey],
              ].map(([k, v]) => (
                <div key={k}>
                  <div className="text-text-3 mb-0.5">{k}</div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-text break-all">{v}</span>
                    <button
                      type="button"
                      className={small}
                      onClick={() => void navigator.clipboard.writeText(v)}
                    >
                      Copy
                    </button>
                  </div>
                </div>
              ))}
              <div className="border-t border-border pt-3">
                <div className="text-text-3 mb-1">
                  Net charge override: bond orders are perceived from 3D geometry and depend on the
                  net formal charge. Set it if the structure above looks wrong.
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    value={charge}
                    onChange={(e) => setCharge(e.target.value)}
                    placeholder={String(r.charge_used)}
                    className="w-20 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text"
                  />
                  <Button
                    onClick={() => void load(charge === '' ? null : Number(charge))}
                    disabled={running}
                  >
                    Apply
                  </Button>
                  <span className="text-text-3">
                    Currently used: {r.charge_used > 0 ? `+${r.charge_used}` : r.charge_used}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className={card}>
            <div className="text-[13px] font-semibold mb-2">
              Molecular framework &amp; Bemis–Murcko scaffold
            </div>
            <div className="flex gap-6">
              <Svg svg={r.framework_svg} label="Generic framework" />
              <Svg svg={r.scaffold_svg} label="Bemis–Murcko scaffold" />
            </div>
          </div>

          <div className={card}>
            <div className="flex justify-between mb-2">
              <div className="text-[13px] font-semibold">Physicochemical properties</div>
              <button
                type="button"
                className={small}
                onClick={() =>
                  downloadCsvRows(
                    [['property', 'value'], ...Object.entries(r.properties)],
                    `${lig}_properties.csv`,
                  )
                }
              >
                ↓ CSV
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2 text-[12px]">
              {Object.entries(r.properties).map(([k, v]) => (
                <div key={k} className="bg-panel border border-border rounded-lg px-3 py-2">
                  <div className="text-text-3 text-[11px]">{k}</div>
                  <div className="text-text font-semibold">
                    {v} <span className="font-normal text-text-3">{band(k, v)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className={card}>
            <div className="flex justify-between mb-2">
              <div className="text-[13px] font-semibold">Lipinski's Rule of Five</div>
              <button
                type="button"
                className={small}
                onClick={() =>
                  downloadCsvRows(
                    [['rule', 'value', 'pass'], ...r.ro5.map((x) => [x.rule, x.value, x.pass])],
                    `${lig}_ro5.csv`,
                  )
                }
              >
                ↓ CSV
              </button>
            </div>
            {r.ro5.map((x) => (
              <div key={x.rule} className="flex gap-3 text-[12px] py-0.5">
                <span className={x.pass ? 'text-mint-text' : 'text-danger-text'}>
                  {x.pass ? '✓' : '✕'}
                </span>
                <span className="w-24 text-text-2">{x.rule}</span>
                <span className="font-mono">{x.value}</span>
              </div>
            ))}
            <div className="mt-2 text-[12px] text-text-2">
              {r.ro5_violations <= 1 ? 'Passes Ro5 — drug-like' : 'Fails Ro5'} ({r.ro5_violations}{' '}
              violation
              {r.ro5_violations === 1 ? '' : 's'})
            </div>
          </div>

          <div className={card}>
            <div className="flex justify-between mb-2">
              <div className="text-[13px] font-semibold">Drug-likeness filters</div>
              <button
                type="button"
                className={small}
                onClick={() =>
                  downloadCsvRows(
                    [
                      ['filter', 'criteria', 'result', 'alerts'],
                      ...r.filters.map((f) => [
                        f.name,
                        f.criteria,
                        f.pass ? 'Pass' : 'Fail',
                        f.hits.join('; '),
                      ]),
                    ],
                    `${lig}_filters.csv`,
                  )
                }
              >
                ↓ CSV
              </button>
            </div>
            {r.filters.map((f) => (
              <div key={f.name} className="flex gap-3 text-[12px] py-0.5">
                <span className={`w-10 ${f.pass ? 'text-mint-text' : 'text-danger-text'}`}>
                  {f.pass ? 'Pass' : 'Fail'}
                </span>
                <span className="w-16 text-text">{f.name}</span>
                <span className="text-text-3">
                  {f.criteria}
                  {f.hits.length > 0 && ` — ${f.hits.join(', ')}`}
                </span>
              </div>
            ))}
          </div>
        </>
      )}

      <LigandPka session={session} lig={lig} />

      <div className={card}>
        <div className="text-[13px] font-semibold">Ligand RMSD vs frame 0 (Å)</div>
        <div className="text-[11px] text-text-3 mb-2">
          backbone-aligned · not symmetry corrected
        </div>
        <div className="flex items-center gap-2 mb-2 text-[11px] text-text-3">
          Stride
          <input
            type="number"
            min={1}
            value={stride}
            onChange={(e) => setStride(e.target.value)}
            className="w-16 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text"
          />
          <Button
            disabled={rmsd.running || !session.dcdPath}
            onClick={() =>
              void rmsd.run(() =>
                request('/api/structure/ligand_rmsd', {
                  pdb_path: session.pdbPath,
                  dcd_path: session.dcdPath ?? null,
                  stride: Math.max(1, Number(stride) || 1),
                  ligand: lig,
                }),
              )
            }
          >
            {rmsd.running ? 'Running…' : 'Run RMSD'}
          </Button>
        </div>
        {rmsd.error && <div className="text-[12px] text-danger-text">{rmsd.error}</div>}
        {rmsd.result && (
          <SeriesChart
            title={`${lig} RMSD`}
            x={rmsd.result.frames}
            series={[{ name: 'Ligand RMSD', values: rmsd.result.rmsd, color: '#5CC25C' }]}
            xLabel="Frame"
            yLabel="RMSD (Å)"
            fileBase={`${lig}_rmsd`}
          >
            <div className="text-[11px] text-text-3 mt-1">
              min {rmsd.result.stats.min.toFixed(3)} · max {rmsd.result.stats.max.toFixed(3)} · mean{' '}
              {rmsd.result.stats.mean.toFixed(3)} Å · {rmsd.result.frames.length} frames
            </div>
          </SeriesChart>
        )}
      </div>
    </div>
  )
}

interface PkaResult {
  smiles: string
  sites: { pka: number; atom_index: number; element: string }[]
  note: string | null
  svg: string
}

function LigandPka({ session, lig }: { session: { pdbPath: string }; lig: string }) {
  const { running, result, error, run } = useToolRun<PkaResult>()
  return (
    <div className={card}>
      <div className="text-[13px] font-semibold">Ligand pKa (pkasolver)</div>
      <div className="text-[11px] text-text-3 mb-2">
        Microstate pKa per ionisable atom from pkasolver, a graph neural network trained on measured
        pKa values. Known limit: amidines such as benzamidine get no pKa.
      </div>
      <Button
        disabled={running}
        onClick={() =>
          void run(
            () =>
              request<PkaResult>('/api/structure/ligand_pka', {
                pdb_path: session.pdbPath,
                ligand: lig,
              }),
            {
              clearResult: true,
            },
          )
        }
      >
        {running ? 'Predicting…' : 'Run pKa'}
      </Button>
      {error && <div className="mt-2 text-[12px] text-danger-text">{error}</div>}
      {result && (
        <div className="mt-3 flex gap-6 items-start">
          <img
            alt="Ionisable sites"
            className="w-[220px] h-[220px]"
            src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(result.svg)}`}
          />
          <div className="text-[12px]">
            {result.sites.length === 0 ? (
              <div className="text-text-3">{result.note}</div>
            ) : (
              <>
                <button
                  type="button"
                  className={`${small} mb-2`}
                  onClick={() =>
                    downloadCsvRows(
                      [
                        ['site', 'atom', 'pKa'],
                        ...result.sites.map((x, i) => [
                          i + 1,
                          `${x.element}${x.atom_index}`,
                          x.pka,
                        ]),
                      ],
                      `${lig}_pka.csv`,
                    )
                  }
                >
                  ↓ CSV
                </button>
                {result.sites.map((x, i) => (
                  <div key={x.atom_index} className="font-mono">
                    site {i + 1} · {x.element}
                    {x.atom_index} · pKa {x.pka.toFixed(2)}
                  </div>
                ))}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
