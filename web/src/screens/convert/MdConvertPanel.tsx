import { useState } from 'react'
import { type ConvertResult, files, mdconvert } from '../../services/api'
import { Button } from '../../ui/Button'

interface FormatChoice {
  id: string
  label: string
  ext: string
  blurb: string
}

const FAMILIES: { family: string; formats: FormatChoice[] }[] = [
  {
    family: 'CHARMM / NAMD',
    formats: [
      { id: 'dcd', label: 'DCD', ext: 'dcd', blurb: 'Binary frames written by NAMD and CHARMM' },
    ],
  },
  {
    family: 'GROMACS',
    formats: [
      { id: 'xtc', label: 'XTC', ext: 'xtc', blurb: 'Small, lossy-precision GROMACS frames' },
      { id: 'trr', label: 'TRR', ext: 'trr', blurb: 'Full-precision GROMACS frames' },
      { id: 'gro', label: 'GRO', ext: 'gro', blurb: 'GROMACS text coordinates' },
    ],
  },
  {
    family: 'AMBER',
    formats: [
      { id: 'netcdf', label: 'NetCDF', ext: 'nc', blurb: 'NetCDF frames, as written by AMBER' },
      { id: 'mdcrd', label: 'MDCRD', ext: 'mdcrd', blurb: 'Plain-text AMBER frames' },
    ],
  },
  {
    family: 'Other',
    formats: [
      { id: 'hdf5', label: 'HDF5', ext: 'h5', blurb: 'One HDF5 file holding topology and frames' },
      { id: 'pdb', label: 'PDB', ext: 'pdb', blurb: 'One MODEL block per frame' },
      { id: 'lammpstrj', label: 'LAMMPS', ext: 'lammpstrj', blurb: 'Text dump from LAMMPS' },
      { id: 'xyz', label: 'XYZ', ext: 'xyz', blurb: 'Element and x, y, z per atom' },
    ],
  },
]

const ALL_FORMATS = FAMILIES.flatMap((f) => f.formats)
const SELECTION_DOCS = 'https://mdtraj.org/1.9.4/atom_selection.html'

const sectionLabel = 'text-[12px] text-text-3 mb-1 font-medium'
const smallNote = 'text-[11px] text-text-4 mt-1'
const field =
  'w-full px-2.5 py-1.5 rounded-lg border border-border bg-bg text-[13px] text-text outline-none focus:border-leaf'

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

  const chosen = ALL_FORMATS.find((f) => f.id === format) ?? ALL_FORMATS[1]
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

  return (
    <div>
      <h2 className="font-display text-[20px] font-semibold text-text">MDConvert</h2>
      <p className="text-[13px] text-text-3 mt-1 mb-5">
        Convert a trajectory between formats, running MDTraj
      </p>

      <div className="bg-surface border border-border rounded-xl p-[22px] flex flex-col gap-5">
        <div>
          <div className={sectionLabel}>Input file</div>
          <div className={`${field} font-mono text-[12px] min-h-[32px] truncate`} title={source}>
            {source ? source.split('/').pop() : ''}
          </div>
          <div className={smallNote}>
            {inputPath
              ? `Topology: ${pdbPath ? pdbPath.split('/').pop() : 'none chosen — pick a PDB'}`
              : pdbPath
                ? 'Using the topology PDB (no trajectory chosen)'
                : 'Using the topology PDB (no trajectory chosen)'}
          </div>
        </div>

        <div>
          <div className={sectionLabel}>Output format</div>
          <div className="flex flex-col gap-2">
            {FAMILIES.map((fam) => (
              <div key={fam.family}>
                <div className="text-[10px] uppercase tracking-[0.04em] text-text-5 mb-1">
                  {fam.family}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {fam.formats.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setFormat(f.id)}
                      className={`px-3 py-1 rounded-md border text-[12px] ${
                        f.id === format
                          ? 'bg-mint border-mint-border text-mint-text font-semibold'
                          : 'bg-bg border-border text-text-2 hover:text-text'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="text-[12px] text-text-3 mt-2">{chosen.blurb}</div>
        </div>

        <div>
          <div className={sectionLabel}>Output filename (optional)</div>
          <div className="flex items-center gap-1.5">
            <input
              value={outName}
              onChange={(e) => setOutName(e.target.value)}
              placeholder={`${source ? stem(source) : ''}_converted`}
              className={`${field} font-mono text-[12px]`}
            />
            <span className="font-mono text-[12px] text-text-3">.{chosen.ext}</span>
          </div>
          <div className={smallNote}>Saved to ~/VerdantMol_outputs/</div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <label>
            <div className={sectionLabel}>Stride</div>
            <input
              type="number"
              min={1}
              value={stride}
              onChange={(e) => setStride(e.target.value)}
              className={field}
            />
            <div className={smallNote}>Write every Nth frame</div>
          </label>
          <label>
            <div className={sectionLabel}>Start frame</div>
            <input
              type="number"
              min={1}
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className={field}
            />
          </label>
          <label>
            <div className={sectionLabel}>Stop frame</div>
            <input
              type="number"
              min={1}
              value={stop}
              placeholder="end"
              onChange={(e) => setStop(e.target.value)}
              className={field}
            />
          </label>
        </div>

        <div>
          <div className={`${sectionLabel} flex items-center gap-2`}>
            Atom selection
            <a
              href={SELECTION_DOCS}
              target="_blank"
              rel="noreferrer"
              className="px-1.5 py-px rounded border border-border text-[10px] text-text-3 hover:text-text"
            >
              syntax ref
            </a>
          </div>
          <input
            value={selection}
            onChange={(e) => setSelection(e.target.value)}
            placeholder="MDTraj selection, e.g. protein; empty = every atom"
            className={`${field} font-mono text-[12px]`}
          />
        </div>

        <div>
          <Button variant="secondary" disabled={!pdbPath || running} onClick={() => void convert()}>
            {running ? 'Writing file…' : 'Convert trajectory'}
          </Button>
        </div>

        {problem && (
          <div className="rounded-lg bg-danger border border-[#5a2626] px-3 py-2 text-[12px] text-danger-text">
            {problem}
          </div>
        )}
        {result && (
          <div className="rounded-lg bg-mint border border-mint-border/50 px-3 py-2.5 text-[12px] text-mint-text flex flex-col gap-1">
            <div className="font-semibold">Wrote {result.output_name}</div>
            <div className="font-mono text-[11px] text-text-2 break-all">{result.output_path}</div>
            <div className="text-text-2">
              {result.n_frames} frames · {result.n_atoms.toLocaleString()} atoms · {result.size_mb}{' '}
              MB
            </div>
            <a
              href={files.outputUrl(result.output_path)}
              className="self-start underline text-mint-text"
            >
              ↓ Download
            </a>
          </div>
        )}
      </div>
    </div>
  )
}
