import { useEffect, useRef, useState } from 'react'
import { API_ROOT as BASE } from '../../../services/api'
import {
  ContactHeatmap,
  type ContactHeatmapHandle,
} from './ContactHeatmap'
import { downloadCsvRows } from '../../../services/exporters'
import type { Session } from '../../../state/session'
import { useToolRun as useSimpleTool } from '../../../hooks/useToolRun'
import { ToolLayout } from '../../../ui/ToolLayout'

type Mode = 'macro_macro' | 'macro_ligand'
type Scheme = 'heavy' | 'representative'

interface ContactMapResult {
  matrix: number[][]
  row_labels: string[]
  col_labels: string[]
  n_frames: number
  n_residues: number
  mode: Mode
  scheme: Scheme
  cutoff_ang: number
  top_contacts: { a: string; b: string; frequency: number }[]
  ligands: string[]
}

export interface ContactMapTabProps {
  session: Session
  stride: number
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const e = (await res.json().catch(() => ({}))) as { detail?: string }
    throw new Error(e.detail ?? `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

const inputCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-[#5CC25C]'
const pill = (active: boolean) =>
  `px-[14px] py-1 rounded-[20px] border border-line cursor-pointer text-xs ${
    active ? 'bg-fern-wash text-fern-ink font-semibold' : 'bg-base text-[#B4B8C0]'
  }`

/** Contact map: fraction of frames in which each pair is in contact,
 *  either residue × residue within the protein / nucleic acid, or
 *  ligand atom × residue. */
export function ContactMapTab({ session, stride }: ContactMapTabProps) {
  const { running, result, error, run } = useSimpleTool<ContactMapResult>()
  const [mode, setMode] = useState<Mode>('macro_macro')
  const [scheme, setScheme] = useState<Scheme>('heavy')
  const [cutoff, setCutoff] = useState('4.5')
  const [localStride, setLocalStride] = useState(String(stride || 1))
  const [selection, setSelection] = useState('')
  const [ligands, setLigands] = useState<string[]>([])
  const [ligand, setLigand] = useState('')
  const [minSep, setMinSep] = useState('3')
  const mapRef = useRef<ContactHeatmapHandle | null>(null)

  useEffect(() => {
    if (!session?.pdbPath) return
    postJson<{ ligands: string[] }>('/api/analysis/contact_ligands', { pdb_path: session.pdbPath })
      .then((d) => setLigands(d.ligands))
      .catch(() => setLigands([]))
  }, [session?.pdbPath])

  // Sensible cutoff per scheme: 4.5 Å between heavy atoms, 8 Å for Cα/P.
  const pickScheme = (s: Scheme) => {
    setScheme(s)
    setCutoff(s === 'heavy' ? '4.5' : '8')
  }

  const handleRun = () => {
    if (!session?.pdbPath) return
    const pdbPath = session.pdbPath
    run(
      () =>
        postJson<ContactMapResult>('/api/analysis/contact_frequency', {
          pdb_path: pdbPath,
          dcd_path: session.dcdPath,
          stride: Math.max(1, parseInt(localStride, 10) || 1),
          mode,
          scheme: mode === 'macro_ligand' ? 'heavy' : scheme,
          cutoff_ang: Number(cutoff) || 4.5,
          macro_selection: selection.trim(),
          ligand,
          min_seq_sep: Math.max(0, parseInt(minSep, 10) || 0),
        }),
      { clearResult: true },
    )
  }

  const handleCsv = () => {
    if (!result) return
    downloadCsvRows(
      [
        ['', ...result.col_labels],
        ...result.matrix.map((row, i) => [result.row_labels[i] ?? '', ...row]),
      ],
      `contact_map_${result.mode}.csv`,
    )
  }

  const handlePng = () => {
    const url = mapRef.current?.toPng()
    if (!url || !result) return
    const a = document.createElement('a')
    a.href = url
    a.download = `contact_map_${result.mode}.png`
    a.click()
  }

  const noLigand = mode === 'macro_ligand' && ligands.length === 0

  return (
    <ToolLayout
      about="Which parts touch, and how much of the time? Each square is the share of frames in which a pair comes within your distance: 1 is always, 0 is never."
      hasResult={!!result || running}
      inputs={
        <>
        <div>
          <div className="text-[11px] text-ink-muted mb-1.5 font-medium">Contacts between</div>
          <div className="flex gap-1.5">
            <button
              type="button"
              className={pill(mode === 'macro_macro')}
              onClick={() => setMode('macro_macro')}
            >
              Within the macromolecule
            </button>
            <button
              type="button"
              className={pill(mode === 'macro_ligand')}
              onClick={() => setMode('macro_ligand')}
            >
              With the ligand
            </button>
          </div>
        </div>

        <div className="flex gap-4 flex-wrap items-end">
          {mode === 'macro_macro' ? (
            <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
              Atoms used
              <select
                className={inputCls}
                value={scheme}
                onChange={(e) => pickScheme(e.target.value as Scheme)}
              >
                <option value="heavy">Nearest non-hydrogen atoms</option>
                <option value="representative">One atom per residue (faster)</option>
              </select>
            </label>
          ) : (
            <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
              Ligand
              <select
                className={inputCls}
                value={ligand}
                onChange={(e) => setLigand(e.target.value)}
                disabled={noLigand}
              >
                {noLigand ? (
                  <option value="">No ligand found</option>
                ) : (
                  <>
                    <option value="">All ligands ({ligands.join(', ')})</option>
                    {ligands.map((l) => (
                      <option key={l} value={l}>
                        {l}
                      </option>
                    ))}
                  </>
                )}
              </select>
            </label>
          )}
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Contact distance (Å)
            <input
              className={`${inputCls} w-[80px]`}
              type="number"
              min={1}
              max={30}
              step={0.5}
              value={cutoff}
              onChange={(e) => setCutoff(e.target.value)}
            />
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Use every Nth frame
            <input
              className={`${inputCls} w-[70px]`}
              type="number"
              min={1}
              value={localStride}
              onChange={(e) => setLocalStride(e.target.value)}
            />
          </label>
          {mode === 'macro_macro' && (
            <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
              Ignore neighbours closer than
              <input
                className={`${inputCls} w-[70px]`}
                type="number"
                min={0}
                value={minSep}
                onChange={(e) => setMinSep(e.target.value)}
              />
            </label>
          )}
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0] flex-1 min-w-[200px]">
            Only these atoms (optional)
            <input
              className={`${inputCls} font-mono`}
              placeholder="e.g. chainid 0 or resid 0 to 120"
              value={selection}
              onChange={(e) => setSelection(e.target.value)}
            />
          </label>
        </div>

        <div className="flex gap-2.5 items-center">
          <button
            type="button"
            onClick={handleRun}
            disabled={running || !session?.pdbPath || noLigand}
            className="px-4 py-1.5 rounded-[7px] border-0 bg-forest text-fern-ink font-semibold text-xs cursor-pointer disabled:opacity-50"
          >
            {running ? 'Computing…' : '▶ Run'}
          </button>
          {result && (
            <>
              <button
                type="button"
                onClick={handleCsv}
                className="px-3 py-[5px] rounded-md border border-line bg-base text-xs cursor-pointer"
              >
                ↓ CSV
              </button>
              <button
                type="button"
                onClick={handlePng}
                className="px-3 py-[5px] rounded-md border border-line bg-base text-xs cursor-pointer"
              >
                ↓ PNG
              </button>
              <span className="text-[11px] text-ink-muted">
                {result.n_frames} frames · cutoff {result.cutoff_ang} Å
                {result.mode === 'macro_macro' && ` · ${result.n_residues} residues`}
              </span>
            </>
          )}
        </div>
        </>
      }
    >

      {error && (
        <div className="px-[14px] py-2.5 bg-alert-wash rounded-lg text-alert-ink text-xs mb-3 font-mono">
          {error}
        </div>
      )}
      {running && (
        <div className="py-8 text-center text-[13px] text-ink-muted">
          Computing contact frequencies…
        </div>
      )}

      {result && (
        <div className="flex gap-4 items-start flex-wrap">
          <div className="bg-card border border-[#2A2C33] rounded-xl p-4 flex-1 min-w-[480px] max-w-[860px]">
            {result.matrix.length === 0 || (result.matrix[0]?.length ?? 0) === 0 ? (
              <div className="py-8 text-center text-[13px] text-ink-muted">
                No contacts within {result.cutoff_ang} Å in any frame.
              </div>
            ) : (
              <ContactHeatmap
                ref={mapRef}
                matrix={result.matrix}
                rowLabels={result.row_labels}
                colLabels={result.col_labels}
                xTitle="Residues"
                yTitle={result.mode === 'macro_ligand' ? 'Ligand atoms' : 'Residues'}
                named={result.mode === 'macro_ligand'}
              />
            )}
          </div>
          {result.top_contacts.length > 0 && (
            <div className="bg-card border border-[#2A2C33] rounded-xl p-4 w-[280px]">
              <div className="text-xs font-semibold text-ink mb-2">
                {result.mode === 'macro_ligand' ? 'Residues touching the ligand' : 'Top contacts'}
              </div>
              <div className="flex flex-col gap-1 max-h-[520px] overflow-y-auto">
                {result.top_contacts.map((t) => (
                  <div
                    key={`${t.a}-${t.b}`}
                    className="flex items-center gap-2 text-[11px] font-mono"
                  >
                    <span className="flex-1 truncate text-ink-soft">
                      {result.mode === 'macro_ligand' ? t.a : `${t.a} – ${t.b}`}
                    </span>
                    <span className="w-[60px] h-[6px] rounded bg-[#212228] overflow-hidden">
                      <span
                        className="block h-full bg-[#4292C6]"
                        style={{ width: `${t.frequency * 100}%` }}
                      />
                    </span>
                    <span className="w-[34px] text-right text-ink-muted">
                      {Math.round(t.frequency * 100)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </ToolLayout>
  )
}
