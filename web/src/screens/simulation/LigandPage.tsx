import { useEffect, useState } from 'react'
import { useToolRun } from '../../hooks/useToolRun'
import { request } from '../../services/api'
import { downloadCsvRows } from '../../services/exporters'
import { useStore } from '../../state/session'
import { Button } from '../../ui/Button'
import { HowGenerated } from '../../ui/HowGenerated'
import { PdfSummaryButton } from '../../ui/PdfSummaryButton'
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

const card = 'bg-card border border-line rounded-xl p-4 mb-4'
const small = 'px-2 py-0.5 rounded border border-line text-[11px] text-ink-soft bg-transparent'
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
        <div className="w-[220px] h-[220px] flex items-center justify-center text-[12px] text-ink-faint">
          No image
        </div>
      )}
      <div className="text-[11px] text-ink-muted">{label}</div>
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
    <div className="max-w-[1080px]">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-[16px] font-semibold text-ink">{lig}</div>
          <div className="text-[12px] text-ink-faint">frame 0</div>
        </div>
        <div className="flex items-start gap-2">
          <PdfSummaryButton
            disabled={!r}
            disabledReason={
              error ? 'This ligand could not be read' : 'Wait until the page has loaded'
            }
            body={{
              page: 'ligand',
              pdb_path: session.pdbPath,
              dcd_path: session.dcdPath ?? null,
              ligand: lig,
              charge: r?.charge_used ?? null,
              stride: Math.max(1, Number.parseInt(stride, 10) || 1),
            }}
          />
          <HowGenerated tool="ligand" />
        </div>
      </div>
      {running && !r && <div className="text-[12px] text-ink-muted">Working out the molecule…</div>}
      {error && (
        <div className="mb-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink">
          {error}
        </div>
      )}
      {r && (
        <div className="flex flex-wrap items-start gap-4">
          <div className={`${card} flex flex-col gap-3 lg:sticky lg:top-0 lg:w-[290px] shrink-0`}>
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
            <div className="flex flex-col gap-3 text-[12px]">
              {[
                ['SMILES', r.smiles],
                ['InChIKey', r.inchikey],
              ].map(([k, v]) => (
                <div key={k}>
                  <div className="text-ink-muted mb-0.5">{k}</div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-ink break-all">{v}</span>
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
              <div className="border-t border-line pt-3">
                <div className="text-ink-muted mb-1">
                  Drawing look wrong? Bonds are guessed from the 3D shape and the total charge, so
                  you can give the charge here.
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="number"
                    value={charge}
                    onChange={(e) => setCharge(e.target.value)}
                    placeholder={String(r.charge_used)}
                    className="w-20 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink"
                  />
                  <Button
                    onClick={() => void load(charge === '' ? null : Number(charge))}
                    disabled={running}
                  >
                    Apply
                  </Button>
                  <span className="text-ink-muted">
                    Using {r.charge_used > 0 ? `+${r.charge_used}` : r.charge_used}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="min-w-0 flex-1 basis-[420px]">
            <div className={card}>
              <div className="flex justify-between items-center mb-2">
                <div className="text-[13px] font-semibold">Properties and rule checks</div>
                <div className="flex gap-1.5">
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
                    ↓ Values
                  </button>
                  <button
                    type="button"
                    className={small}
                    onClick={() =>
                      downloadCsvRows(
                        [
                          ['rule', 'criteria', 'value', 'result', 'alerts'],
                          ...r.ro5.map((x) => [
                            x.rule,
                            x.rule,
                            x.value,
                            x.pass ? 'Pass' : 'Fail',
                            '',
                          ]),
                          ...r.filters.map((f) => [
                            f.name,
                            f.criteria,
                            '',
                            f.pass ? 'Pass' : 'Fail',
                            f.hits.join('; '),
                          ]),
                        ],
                        `${lig}_rule_checks.csv`,
                      )
                    }
                  >
                    ↓ Checks
                  </button>
                </div>
              </div>
              <table className="w-full text-[12px]">
                <tbody>
                  {Object.entries(r.properties).map(([k, v]) => (
                    <tr key={k} className="border-t border-line">
                      <td className="py-1 text-ink-muted">{k}</td>
                      <td className="font-mono text-right">{v}</td>
                      <td className="pl-2 text-ink-faint w-24">{band(k, v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="text-[12px] font-semibold mt-4 mb-1">
                Rule of five:{' '}
                {r.ro5_violations <= 1
                  ? 'within the usual oral-drug range'
                  : 'outside the usual range'}{' '}
                ({r.ro5_violations} broken)
              </div>
              <table className="w-full text-[12px]">
                <tbody>
                  {r.ro5.map((x) => (
                    <tr key={x.rule} className="border-t border-line">
                      <td className="py-1 text-ink-soft">{x.rule}</td>
                      <td className="font-mono text-right">{x.value}</td>
                      <td className={`pl-2 w-24 ${x.pass ? 'text-fern-ink' : 'text-alert-ink'}`}>
                        {x.pass ? '✓ met' : '✕ broken'}
                      </td>
                    </tr>
                  ))}
                  {r.filters.map((f) => (
                    <tr key={f.name} className="border-t border-line">
                      <td className="py-1 text-ink-soft">{f.name}</td>
                      <td className="text-ink-faint text-right">
                        {f.criteria}
                        {f.hits.length > 0 && ` (${f.hits.join(', ')})`}
                      </td>
                      <td className={`pl-2 w-24 ${f.pass ? 'text-fern-ink' : 'text-alert-ink'}`}>
                        {f.pass ? '✓ clear' : '✕ flagged'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <details className={card}>
              <summary className="cursor-pointer text-[13px] font-semibold">Ring skeleton</summary>
              <div className="mt-3 flex flex-wrap gap-6">
                <Svg svg={r.scaffold_svg} label="Bemis–Murcko scaffold" />
                <Svg svg={r.framework_svg} label="Generic framework" />
              </div>
            </details>

            <details className={card}>
              <summary className="cursor-pointer text-[13px] font-semibold">
                Protonation (pKa)
              </summary>
              <div className="mt-3">
                <LigandPka session={session} lig={lig} />
              </div>
            </details>

            <details className={card}>
              <summary className="cursor-pointer text-[13px] font-semibold">
                Movement during the run
              </summary>
              <div className="mt-3">
                <p className="mt-0 text-[11px] text-ink-muted">
                  Ligand drift from the loaded structure after lining up the backbone. Equivalent
                  atoms are not swapped.
                </p>
                <div className="flex items-center gap-2 mb-2 text-[11px] text-ink-muted">
                  Use every Nth frame
                  <input
                    type="number"
                    min={1}
                    value={stride}
                    onChange={(e) => setStride(e.target.value)}
                    className="w-16 px-2 py-[4px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink"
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
                    {rmsd.running ? 'Running…' : '▶ Run'}
                  </Button>
                </div>
                {rmsd.error && <div className="text-[12px] text-alert-ink">{rmsd.error}</div>}
                {rmsd.result && (
                  <SeriesChart
                    title={`${lig} RMSD`}
                    x={rmsd.result.frames}
                    series={[{ name: 'Ligand RMSD', values: rmsd.result.rmsd, color: '#5CC25C' }]}
                    xLabel="Frame"
                    yLabel="RMSD (Å)"
                    fileBase={`${lig}_rmsd`}
                  >
                    <div className="text-[11px] text-ink-muted mt-1">
                      min {rmsd.result.stats.min.toFixed(3)} · max{' '}
                      {rmsd.result.stats.max.toFixed(3)} · mean {rmsd.result.stats.mean.toFixed(3)}{' '}
                      Å · {rmsd.result.frames.length} frames
                    </div>
                  </SeriesChart>
                )}
              </div>
            </details>
          </div>
        </div>
      )}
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
    <div>
      <div className="text-[11px] text-ink-muted mb-2">
        Estimates which atoms take or give a proton, using the pkasolver neural network. It cannot
        score amidines such as benzamidine.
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
        {running ? 'Predicting…' : '▶ Run'}
      </Button>
      {error && <div className="mt-2 text-[12px] text-alert-ink">{error}</div>}
      {result && (
        <div className="mt-3 flex gap-6 items-start">
          <img
            alt="Ionisable sites"
            className="w-[220px] h-[220px]"
            src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(result.svg)}`}
          />
          <div className="text-[12px]">
            {result.sites.length === 0 ? (
              <div className="text-ink-muted">{result.note}</div>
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
