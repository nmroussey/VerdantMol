import { useState } from 'react'
import { type ConvertResult, files, mdconvert } from '../../services/api'
import { Button } from '../../ui/Button'

/** One output format MDTraj can write, tagged with the engine that uses it. */
interface FormatChoice {
  id: string
  label: string
  ext: string
  blurb: string
  engine: string
}

/** Flat list, most widely used formats first. */
const OUTPUT_FORMATS: FormatChoice[] = [
  {
    id: 'xtc',
    label: 'XTC',
    ext: 'xtc',
    engine: 'GROMACS',
    blurb: 'Small, lossy-precision GROMACS frames',
  },
  {
    id: 'dcd',
    label: 'DCD',
    ext: 'dcd',
    engine: 'CHARMM / NAMD',
    blurb: 'Binary frames written by NAMD and CHARMM',
  },
  {
    id: 'netcdf',
    label: 'NetCDF',
    ext: 'nc',
    engine: 'AMBER',
    blurb: 'NetCDF frames, as written by AMBER',
  },
  { id: 'pdb', label: 'PDB', ext: 'pdb', engine: 'Other', blurb: 'One MODEL block per frame' },
  {
    id: 'trr',
    label: 'TRR',
    ext: 'trr',
    engine: 'GROMACS',
    blurb: 'Full-precision GROMACS frames',
  },
  { id: 'gro', label: 'GRO', ext: 'gro', engine: 'GROMACS', blurb: 'GROMACS text coordinates' },
  { id: 'mdcrd', label: 'MDCRD', ext: 'mdcrd', engine: 'AMBER', blurb: 'Plain-text AMBER frames' },
  {
    id: 'hdf5',
    label: 'HDF5',
    ext: 'h5',
    engine: 'Other',
    blurb: 'One HDF5 file holding topology and frames',
  },
  { id: 'xyz', label: 'XYZ', ext: 'xyz', engine: 'Other', blurb: 'Element and x, y, z per atom' },
  {
    id: 'lammpstrj',
    label: 'LAMMPS',
    ext: 'lammpstrj',
    engine: 'Other',
    blurb: 'Text dump from LAMMPS',
  },
]
const DEFAULT_FORMAT = OUTPUT_FORMATS[0]
const SELECTION_DOCS = 'https://mdtraj.org/1.9.4/atom_selection.html'

const sectionLabel = 'text-[12px] text-ink-muted mb-1 font-medium'
const smallNote = 'text-[11px] text-ink-faint mt-1'
const field =
  'w-full px-2.5 py-1.5 rounded-lg border border-line bg-base text-[13px] text-ink outline-none focus:border-leaf'

const stem = (path: string) => (path.split('/').pop() ?? '').replace(/\.[^.]+$/, '')

/** MDConvert: write the chosen trajectory (or the topology) in another format. */
export function MdConvertPanel({ pdbPath, inputPath }: { pdbPath: string; inputPath: string }) {
  const [format, setFormat] = useState('xtc')
  const [outName, setOutName] = useState('')
  const [stride, setStride] = useState('1')
  const [start, setStart] = useState('1')
  const [stop, setStop] = useState('')
  const [selection, setSelection] = useState('')
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<ConvertResult | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [step, setStep] = useState<0 | 1 | 2>(0)
  const [search, setSearch] = useState('')

  const chosen = OUTPUT_FORMATS.find((f) => f.id === format) ?? DEFAULT_FORMAT
  const source = inputPath || pdbPath

  const convert = async () => {
    setRunning(true)
    setProblem(null)
    setResult(null)
    try {
      setResult(
        await mdconvert.run({
          topology: pdbPath,
          trajectory: inputPath || null,
          format,
          output_name: outName.trim(),
          stride: Math.max(1, Number.parseInt(stride, 10) || 1),
          start: Math.max(1, Number.parseInt(start, 10) || 1),
          stop: stop.trim() ? Math.max(1, Number.parseInt(stop, 10) || 1) : null,
          selection: selection.trim(),
        }),
      )
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e))
    } finally {
      setRunning(false)
    }
  }

  const wanted = search.trim().toLowerCase()
  const listed = OUTPUT_FORMATS.filter((f) =>
    `${f.label} ${f.engine} ${f.blurb}`.toLowerCase().includes(wanted),
  )
  const every = Math.max(1, Number.parseInt(stride, 10) || 1)
  const range = `frame ${start || 1} to ${stop.trim() || 'the last one'}`
  const summary: [string, string][] = [
    ['From', source ? (source.split('/').pop() ?? '') : 'nothing chosen yet'],
    ['Into', `${chosen.label} (.${chosen.ext})`],
    ['Frames', every > 1 ? `${range}, keeping one in ${every}` : range],
    ['Atoms', selection.trim() || 'all of them'],
  ]

  return (
    <div>
      <h2 className="font-display text-[20px] font-semibold text-ink">MDConvert</h2>
      <p className="text-[13px] text-ink-muted mt-1 mb-4">
        Rewrite a run in the format your next program expects.
      </p>

      <ol className="flex gap-2 list-none p-0 mb-4">
        {['What to read', 'Which format', 'Save it'].map((name, i) => (
          <li key={name} className="flex-1">
            <button
              type="button"
              aria-current={step === i ? 'step' : undefined}
              onClick={() => setStep(i as 0 | 1 | 2)}
              className={`w-full flex items-center gap-2 px-3 py-2 rounded-xl border text-left text-[13px] ${
                step === i
                  ? 'border-forest bg-card text-ink font-semibold'
                  : 'border-line bg-panel text-ink-muted'
              }`}
            >
              <span
                className={`h-5 w-5 shrink-0 rounded-full text-center text-[11px] leading-5 ${
                  step === i ? 'bg-forest text-white' : 'bg-card-raised'
                }`}
              >
                {i + 1}
              </span>
              {name}
            </button>
          </li>
        ))}
      </ol>

      <div className="bg-card border border-line rounded-2xl p-[22px] flex flex-col gap-5">
        {step === 0 && (
          <>
            <div>
              <div className={sectionLabel}>Chosen in the file list</div>
              <div
                className={`${field} font-mono text-[12px] min-h-[32px] truncate`}
                title={source}
              >
                {source ? source.split('/').pop() : ''}
              </div>
              <div className={smallNote}>
                {inputPath
                  ? `Atom names come from ${pdbPath ? pdbPath.split('/').pop() : 'a PDB you still need to pick'}`
                  : 'With no trajectory picked, the PDB itself is converted'}
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              {(
                [
                  ['From frame', start, setStart, ''],
                  ['To frame', stop, setStop, 'last'],
                  ['Keep one in every', stride, setStride, ''],
                ] as const
              ).map(([label, value, set, hint]) => (
                <label key={label}>
                  <div className={sectionLabel}>{label}</div>
                  <input
                    type="number"
                    min={1}
                    value={value}
                    placeholder={hint}
                    onChange={(e) => set(e.target.value)}
                    className={field}
                  />
                </label>
              ))}
            </div>
            <label>
              <div className={sectionLabel}>Keep only these atoms</div>
              <input
                value={selection}
                onChange={(e) => setSelection(e.target.value)}
                placeholder="blank keeps everything; or e.g. protein"
                className={`${field} font-mono text-[12px]`}
              />
              <a
                href={SELECTION_DOCS}
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-leaf underline"
              >
                How to write a selection (MDTraj)
              </a>
            </label>
          </>
        )}

        {step === 1 && (
          <>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search formats, e.g. gromacs or text"
              aria-label="Search formats"
              className={field}
            />
            <div className="flex flex-col gap-1">
              {listed.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  aria-pressed={f.id === format}
                  onClick={() => setFormat(f.id)}
                  className={`flex items-baseline gap-3 px-3 py-2 rounded-lg border text-left ${
                    f.id === format
                      ? 'bg-fern-wash border-fern-edge'
                      : 'bg-base border-line hover:border-line-strong'
                  }`}
                >
                  <span className="w-16 shrink-0 text-[13px] font-semibold text-ink">
                    {f.label}
                  </span>
                  <span className="flex-1 text-[12px] text-ink-muted">{f.blurb}</span>
                  <span className="text-[10px] text-ink-dim">{f.engine}</span>
                </button>
              ))}
              {listed.length === 0 && (
                <div className="text-[12px] text-ink-muted">No format matches that.</div>
              )}
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <label>
              <div className={sectionLabel}>Name for the new file</div>
              <div className="flex items-center gap-1.5">
                <input
                  value={outName}
                  onChange={(e) => setOutName(e.target.value)}
                  placeholder={`${source ? stem(source) : ''}_converted`}
                  className={`${field} font-mono text-[12px]`}
                />
                <span className="font-mono text-[12px] text-ink-muted">.{chosen.ext}</span>
              </div>
              <div className={smallNote}>It goes into ~/VerdantMol_outputs/</div>
            </label>
            <dl className="m-0 rounded-xl border border-line bg-panel p-3 text-[12px]">
              {summary.map(([k, v]) => (
                <div key={k} className="flex gap-3 py-0.5">
                  <dt className="w-16 shrink-0 text-ink-muted">{k}</dt>
                  <dd className="m-0 text-ink break-all">{v}</dd>
                </div>
              ))}
            </dl>
            <div>
              <Button disabled={!pdbPath || running} onClick={() => void convert()}>
                {running ? 'Writing file…' : 'Convert'}
              </Button>
            </div>
          </>
        )}

        {problem && (
          <div className="rounded-lg bg-alert-wash border border-[#5a2626] px-3 py-2 text-[12px] text-alert-ink">
            {problem}
          </div>
        )}
        {result && (
          <div className="rounded-lg bg-fern-wash border border-fern-edge/50 px-3 py-2.5 text-[12px] text-fern-ink flex flex-col gap-1">
            <div className="font-semibold">Wrote {result.output_name}</div>
            <div className="font-mono text-[11px] text-ink-soft break-all">
              {result.output_path}
            </div>
            <div className="text-ink-soft">
              {result.n_frames} frames · {result.n_atoms.toLocaleString()} atoms · {result.size_mb}{' '}
              MB
            </div>
            <a
              href={files.outputUrl(result.output_path)}
              className="self-start underline text-fern-ink"
            >
              ↓ Download
            </a>
          </div>
        )}
        <div className="flex justify-between">
          <button
            type="button"
            disabled={step === 0}
            onClick={() => setStep((step - 1) as 0 | 1)}
            className="bg-transparent border-0 p-0 text-[12px] text-ink-soft disabled:invisible"
          >
            ← Previous step
          </button>
          {step < 2 && (
            <Button variant="secondary" onClick={() => setStep((step + 1) as 1 | 2)}>
              Next step →
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
