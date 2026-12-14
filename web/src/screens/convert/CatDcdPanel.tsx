import { useEffect, useMemo, useState } from 'react'
import {
  type CatDcdFileInfo,
  type CatDcdPlatform,
  catdcdInfo,
  catdcdPlatforms,
  catdcdRun,
} from '../../services/api'
import { Button } from '../../ui/Button'

const labelCls = 'text-[12px] text-ink-muted mb-1 font-medium'
const hintCls = 'text-[12px] text-ink-muted mt-1'
const inputCls =
  'w-full px-2.5 py-1.5 rounded-lg border border-line bg-base text-[13px] text-ink outline-none focus:border-[#5CC25C] disabled:opacity-50'
const cardCls = 'bg-card border border-line rounded-xl p-[22px] flex flex-col gap-4'
const cardTitleCls = 'font-display text-[14px] font-semibold text-ink'

/** Formats catdcd 4.0 reads and writes (its -<type> / -otype flags). */
const FORMATS = [
  { id: 'dcd', label: 'DCD (CHARMM/NAMD)' },
  { id: 'trr', label: 'TRR (GROMACS)' },
  { id: 'xtc', label: 'XTC (GROMACS)' },
  { id: 'pdb', label: 'PDB' },
  { id: 'crd', label: 'CRD (AMBER)' },
  { id: 'namdbin', label: 'NAMD binary' },
]

const PLATFORM_KEY = 'verdantmol.catdcd.platform'

type AtomMode = 'all' | 'selection' | 'indices'

interface CatDcdPanelProps {
  /** Trajectories to join, in order. */
  inputs: string[]
  onInputsChange: (inputs: string[]) => void
  /** Optional topology, needed only for an atom selection. */
  pdbPath: string
}

/** Parse "0 1 2, 5-9" into sorted unique 0-based indices. */
function parseIndices(text: string): number[] | null {
  const out = new Set<number>()
  for (const tok of text.split(/[\s,]+/).filter(Boolean)) {
    const m = tok.match(/^(\d+)(?:-(\d+))?$/)
    if (!m) return null
    const a = Number(m[1])
    const b = m[2] !== undefined ? Number(m[2]) : a
    for (let i = Math.min(a, b); i <= Math.max(a, b); i++) out.add(i)
  }
  return [...out].sort((x, y) => x - y)
}

/** CatDCD tab of the Converter module: VMD's catdcd, run with the
 *  bundled binary for the chosen OS or the built-in engine. Every
 *  catdcd option is a field, and the command line is shown live. */
export function CatDcdPanel({ inputs, onInputsChange, pdbPath }: CatDcdPanelProps) {
  const [platforms, setPlatforms] = useState<CatDcdPlatform[]>([])
  const [detected, setDetected] = useState('')
  const [platform, setPlatform] = useState(() => localStorage.getItem(PLATFORM_KEY) ?? '')
  const [engine, setEngine] = useState<'binary' | 'builtin'>('binary')
  const [info, setInfo] = useState<CatDcdFileInfo[]>([])
  const [inputType, setInputType] = useState('dcd')
  const [outputType, setOutputType] = useState('dcd')
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  const [stride, setStride] = useState('1')
  const [atomMode, setAtomMode] = useState<AtomMode>('all')
  const [selection, setSelection] = useState('')
  const [indicesText, setIndicesText] = useState('')
  const [outputName, setOutputName] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<Awaited<ReturnType<typeof catdcdRun>> | null>(null)

  useEffect(() => {
    catdcdPlatforms()
      .then((d) => {
        setPlatforms(d.platforms)
        setDetected(d.detected)
        setPlatform((p) => p || d.detected)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  useEffect(() => {
    if (platform) localStorage.setItem(PLATFORM_KEY, platform)
  }, [platform])

  const chosen = platforms.find((p) => p.id === platform)
  const binaryOk = !!chosen?.runnable
  const effectiveEngine = binaryOk ? engine : 'builtin'

  useEffect(() => {
    if (inputs.length === 0 || inputType !== 'dcd') {
      setInfo([])
      return
    }
    let cancelled = false
    catdcdInfo(inputs)
      .then((d) => {
        if (!cancelled) setInfo(d.files)
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      cancelled = true
    }
  }, [inputs, inputType])

  const total = info.reduce((n, f) => n + f.n_frames, 0)
  const atomCounts = new Set(info.map((f) => f.n_atoms))
  const indices = atomMode === 'indices' ? parseIndices(indicesText) : []
  const defaultName = inputs[0]
    ? `${inputs[0]
        .split('/')
        .pop()
        ?.replace(/\.[^.]+$/, '')}_catdcd`
    : 'joined'
  const outName = (() => {
    const n = outputName.trim() || defaultName
    return n.toLowerCase().endsWith(`.${outputType}`) ? n : `${n}.${outputType}`
  })()

  const command = useMemo(() => {
    const exe = effectiveEngine === 'binary' && chosen?.binary ? `bin/${chosen.binary}` : 'catdcd'
    const parts = [exe, '-o', `~/VerdantMol_outputs/${outName}`]
    if (outputType !== 'dcd') parts.push('-otype', outputType)
    if (atomMode !== 'all') parts.push('-i', 'index.txt')
    if (first) parts.push('-first', first)
    if (last) parts.push('-last', last)
    if (Number(stride) > 1) parts.push('-stride', stride)
    for (const p of inputs) {
      if (inputType !== 'dcd') parts.push(`-${inputType}`)
      parts.push(p.split('/').pop() ?? p)
    }
    if (inputs.length === 0) parts.push('<input files>')
    return parts.join(' ')
  }, [
    effectiveEngine,
    chosen,
    outName,
    outputType,
    atomMode,
    first,
    last,
    stride,
    inputs,
    inputType,
  ])

  const move = (i: number, delta: number) => {
    const j = i + delta
    if (j < 0 || j >= inputs.length) return
    const next = [...inputs]
    const a = next[i] as string
    next[i] = next[j] as string
    next[j] = a
    onInputsChange(next)
  }

  const blocker = (() => {
    if (inputs.length === 0) return 'Add input files first.'
    if (atomCounts.size > 1) return "Atom counts differ, so these can't be joined."
    if (atomMode === 'selection' && !pdbPath) return 'An atom selection needs a topology PDB.'
    if (atomMode === 'selection' && !selection.trim()) return 'Type an atom selection.'
    if (atomMode === 'indices' && (!indices || indices.length === 0))
      return 'Atom indices should look like "0 1 2" or "0-99, 120".'
    if (effectiveEngine === 'builtin' && (inputType !== 'dcd' || outputType !== 'dcd'))
      return 'The built-in engine only reads and writes DCD.'
    return null
  })()

  const run = async () => {
    setRunning(true)
    setError(null)
    setResult(null)
    try {
      setResult(
        await catdcdRun({
          inputs,
          first: first ? parseInt(first, 10) : null,
          last: last ? parseInt(last, 10) : null,
          stride: Math.max(1, parseInt(stride, 10) || 1),
          pdb_path: pdbPath || null,
          atom_selection: atomMode === 'selection' ? selection.trim() : '',
          atom_indices: atomMode === 'indices' ? (indices ?? []) : [],
          output_name: outName,
          platform: platform || null,
          engine: effectiveEngine,
          input_type: inputType,
          output_type: outputType,
        }),
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRunning(false)
    }
  }

  const platformNote = (p: CatDcdPlatform) =>
    p.runnable ? '' : p.available ? ' (can’t run here)' : ' (no binary)'

  return (
    <div>
      <div className="mb-5">
        <div className="font-display text-[20px] font-semibold text-ink">CatDCD</div>
        <div className="text-[13px] text-ink-muted mt-1">
          Join trajectories, keep a frame window and stride, and strip atoms with VMD's{' '}
          <code className="font-mono bg-[#212228] px-[5px] py-px rounded-[3px]">catdcd</code>
        </div>
      </div>

      <div className="flex flex-col gap-4">
        {/* Engine */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Engine</div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className={labelCls}>Select your OS</div>
              <select
                className={inputCls}
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
              >
                {platforms.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                    {p.id === detected ? ' · detected' : ''}
                    {platformNote(p)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <div className={labelCls}>Run with</div>
              <div className="flex gap-2">
                {(['binary', 'builtin'] as const).map((e) => (
                  <button
                    key={e}
                    type="button"
                    disabled={e === 'binary' && !binaryOk}
                    onClick={() => setEngine(e)}
                    className={`flex-1 px-2.5 py-1.5 rounded-lg border text-[13px] disabled:opacity-40 disabled:cursor-not-allowed ${
                      effectiveEngine === e
                        ? 'border-[#5CC25C] bg-[#173617] text-ink'
                        : 'border-line bg-base text-ink-soft'
                    }`}
                  >
                    {e === 'binary' ? 'catdcd binary' : 'Built-in'}
                  </button>
                ))}
              </div>
            </div>
          </div>
          {chosen && (
            <div
              className={`text-[12px] px-3 py-2 rounded-lg ${
                binaryOk ? 'bg-[#173617] text-fern-ink' : 'bg-[#3a2a12] text-[#F0C070]'
              }`}
            >
              {binaryOk ? (
                <>
                  Using <span className="font-mono">bin/{chosen.binary}</span>
                </>
              ) : chosen.available ? (
                <>
                  The bundled {chosen.label} binary can't run on this machine ({chosen.reason}). The
                  built-in engine will run instead.
                </>
              ) : (
                <>
                  No catdcd binary is bundled for {chosen.label}. Add one under{' '}
                  <span className="font-mono">server/verdantmol_api/bin</span>; the built-in engine will run
                  instead.
                </>
              )}
            </div>
          )}
        </div>

        {/* Inputs */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Input files</div>
          <div>
            <div className={labelCls}>Joined in this order</div>
            {inputs.length === 0 ? (
              <div className="px-2.5 py-2 rounded-lg border border-dashed border-line text-[13px] text-ink-muted">
                Add files with "→ DCD" in the browser on the left.
              </div>
            ) : (
              <div className="flex flex-col gap-1.5">
                {inputs.map((p, i) => {
                  const f = info.find((x) => x.path === p)
                  return (
                    <div
                      key={p}
                      className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-base border border-line"
                    >
                      <span className="font-mono text-[12px] text-ink-muted w-5">{i + 1}</span>
                      <span className="font-mono text-[12px] text-ink truncate flex-1" title={p}>
                        {p.split('/').pop()}
                      </span>
                      {f && (
                        <span className="font-mono text-[11px] text-ink-muted">
                          {f.n_frames} frames · {f.n_atoms} atoms
                        </span>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => move(i, -1)}
                        disabled={i === 0}
                      >
                        ↑
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => move(i, 1)}
                        disabled={i === inputs.length - 1}
                      >
                        ↓
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => onInputsChange(inputs.filter((x) => x !== p))}
                      >
                        ✕
                      </Button>
                    </div>
                  )
                })}
                {info.length > 0 && (
                  <div className="text-[12px] text-ink-muted">
                    {total} frames in total
                    {atomCounts.size > 1 && (
                      <span className="text-[#E87D7D]"> · atom counts differ</span>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="w-1/2 pr-1.5">
            <div className={labelCls}>Input format</div>
            <select
              className={inputCls}
              value={inputType}
              onChange={(e) => setInputType(e.target.value)}
            >
              {FORMATS.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Frames */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Frames</div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <div className={labelCls}>First frame (-first)</div>
              <input
                className={inputCls}
                type="number"
                min={1}
                placeholder="1"
                value={first}
                onChange={(e) => setFirst(e.target.value)}
              />
            </div>
            <div>
              <div className={labelCls}>Last frame (-last)</div>
              <input
                className={inputCls}
                type="number"
                min={1}
                placeholder={total ? String(total) : 'end'}
                value={last}
                onChange={(e) => setLast(e.target.value)}
              />
            </div>
            <div>
              <div className={labelCls}>Stride (-stride)</div>
              <input
                className={inputCls}
                type="number"
                min={1}
                value={stride}
                onChange={(e) => setStride(e.target.value)}
              />
            </div>
          </div>
          <div className={`${hintCls} -mt-2`}>
            Counted across all inputs, starting at 1; both ends are kept.
          </div>
        </div>

        {/* Atoms */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Atoms (-i)</div>
          <div className="flex gap-4 text-[13px] text-ink-soft">
            {(
              [
                ['all', 'Keep all atoms'],
                ['selection', 'Selection'],
                ['indices', 'Atom indices'],
              ] as const
            ).map(([id, label]) => (
              <label key={id} className="flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="catdcd-atoms"
                  checked={atomMode === id}
                  onChange={() => setAtomMode(id)}
                />
                {label}
              </label>
            ))}
          </div>
          {atomMode === 'selection' && (
            <div>
              <input
                className={`${inputCls} font-mono`}
                placeholder={
                  pdbPath ? 'e.g. protein or resname LIG' : 'Pick a topology PDB on the left first'
                }
                disabled={!pdbPath}
                value={selection}
                onChange={(e) => setSelection(e.target.value)}
              />
              <div className={hintCls}>
                Written to an index file for catdcd, using the topology chosen on the left.
              </div>
            </div>
          )}
          {atomMode === 'indices' && (
            <div>
              <input
                className={`${inputCls} font-mono`}
                placeholder="e.g. 0-3220 or 0 1 2 5"
                value={indicesText}
                onChange={(e) => setIndicesText(e.target.value)}
              />
              <div className={hintCls}>0-based, separated by spaces or commas; ranges allowed.</div>
            </div>
          )}
        </div>

        {/* Output */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Output (-o)</div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className={labelCls}>File name</div>
              <input
                className={`${inputCls} font-mono`}
                placeholder={`${defaultName}.${outputType}`}
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
              />
            </div>
            <div>
              <div className={labelCls}>Output format (-otype)</div>
              <select
                className={inputCls}
                value={outputType}
                onChange={(e) => setOutputType(e.target.value)}
              >
                {FORMATS.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className={`${hintCls} -mt-2`}>Saved in ~/VerdantMol_outputs.</div>
        </div>

        {/* Command */}
        <div className={cardCls}>
          <div className={cardTitleCls}>Command</div>
          <pre className="font-mono text-[12px] text-ink-soft bg-base border border-line rounded-lg px-3 py-2.5 whitespace-pre-wrap break-all">
            {command}
          </pre>
          {effectiveEngine === 'builtin' && (
            <div className={`${hintCls} -mt-2`}>
              The built-in engine does the same thing as this command without the binary.
            </div>
          )}
          <div className="flex items-center gap-3">
            <Button onClick={run} disabled={running || !!blocker}>
              {running ? 'Running…' : 'Run CatDCD →'}
            </Button>
            {blocker && <span className="text-[12px] text-ink-muted">{blocker}</span>}
          </div>

          {error && (
            <div className="px-3.5 py-2.5 bg-alert-wash rounded-lg text-alert-ink text-xs font-mono whitespace-pre-wrap">
              {error}
            </div>
          )}
          {result && (
            <div className="px-3.5 py-3 bg-[#173617] border border-forest rounded-lg">
              <div className="text-xs font-semibold text-fern-ink mb-1">
                ✓ Written with the{' '}
                {result.engine === 'binary' ? 'catdcd binary' : 'built-in engine'}
              </div>
              <div className="text-[12px] font-mono text-ink-soft break-all">
                {result.output_path}
              </div>
              <div className="text-[12px] text-ink-muted mt-1.5 flex gap-3.5">
                {result.n_frames != null && <span>{result.n_frames} frames</span>}
                {result.n_atoms != null && <span>{result.n_atoms} atoms</span>}
                <span>{result.size_mb} MB</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
