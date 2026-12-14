import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { API_ROOT as BASE } from '../../services/api'
import { PageFrame } from '../../shell/PageFrame'
import { Button } from '../../ui/Button'
import { useStore } from '../../state/session'
import { FileBrowser as FsBrowser } from '../../files/FileBrowser'

const labelCls = 'text-[12px] text-ink-muted mb-1 font-medium'
const inputCls =
  'w-full px-2.5 py-1.5 rounded-lg border border-line bg-base text-[13px] text-ink outline-none focus:border-[#5CC25C] disabled:opacity-50'
const cardCls = 'bg-card border border-line rounded-xl p-[20px] flex flex-col gap-3.5'
const cardTitleCls = 'font-display text-[14px] font-semibold text-ink'

interface BuildResult {
  name: string
  n_atoms: number
  n_waters: number
  n_ions: number
  box_nm: number[]
  charge: number
  ligands: string[]
  out_dir: string
  build_seconds: number
}
interface TestResult {
  platform: string
  energy_initial: number
  energy_minimised: number
  energy_after_md: number
  temperature_k: number
  ns_per_day: number
  production_hours: number | null
  stable: boolean
}
interface Status {
  running: boolean
  stages_done: string[]
  latest: Record<string, string>
  log_tail: string[]
  has_trajectory: boolean
  pdb_path: string
  dcd_path: string | null
  folder: string
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}/api/md${path}`, {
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

type Opts = {
  protein_ff: string
  water: string
  ligand_ff: string
  box_shape: string
  padding_nm: string
  ionic_strength_m: string
  keep_crystal_waters: boolean
  temperature_k: string
  pressure_bar: string
  timestep_fs: string
  hmr: boolean
  cutoff_nm: string
  min_steps: string
  heat_ps: string
  equil_ns: string
  restraint_k: string
  production_ns: string
  report_ps: string
  checkpoint_ps: string
  platform: string
}

const DEFAULTS: Opts = {
  protein_ff: 'amber14',
  water: 'tip3p',
  ligand_ff: 'openff',
  box_shape: 'dodecahedron',
  padding_nm: '1.0',
  ionic_strength_m: '0.15',
  keep_crystal_waters: true,
  temperature_k: '300',
  pressure_bar: '1',
  timestep_fs: '4',
  hmr: true,
  cutoff_nm: '1.0',
  min_steps: '5000',
  heat_ps: '100',
  equil_ns: '1',
  restraint_k: '1000',
  production_ns: '100',
  report_ps: '100',
  checkpoint_ps: '1000',
  platform: 'auto',
}

const STAGES = ['minimise', 'heat', 'equilibrate', 'production']

function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: React.ReactNode
}) {
  return (
    <label className="flex flex-col">
      <span className={labelCls}>{label}</span>
      {children}
      {hint && <span className="text-[11px] text-ink-muted mt-1">{hint}</span>}
    </label>
  )
}

/** MD Setup module: build an OpenMM simulation from a prepared receptor
 *  (and optional ligand), test it on this machine, then run it here or
 *  download the folder to run on a GPU machine. */
export function MdSetupPage() {
  const navigate = useNavigate()
  const { setSession, setAppMode, clearResultCaches } = useStore()
  const [receptor, setReceptor] = useState('')
  const [ligand, setLigand] = useState('')
  const [name, setName] = useState('')
  const [o, setO] = useState<Opts>(DEFAULTS)
  const [busy, setBusy] = useState<'build' | 'run' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [built, setBuilt] = useState<BuildResult | null>(null)
  const [test, setTest] = useState<TestResult | null>(null)
  const [status, setStatus] = useState<Status | null>(null)

  const set = <K extends keyof Opts>(k: K, v: Opts[K]) => setO((p) => ({ ...p, [k]: v }))
  const runName =
    name.trim() ||
    receptor
      .split('/')
      .pop()
      ?.replace(/\.pdb$/i, '') ||
    ''

  // The 4 fs timestep needs hydrogen mass repartitioning.
  useEffect(() => {
    if (!o.hmr && Number(o.timestep_fs) > 2) set('timestep_fs', '2')
  }, [o.hmr, o.timestep_fs])

  const options = useMemo(() => {
    const num = (s: string) => (s.trim() === '' ? null : Number(s))
    return {
      protein_ff: o.protein_ff,
      water: o.water,
      ligand_ff: o.ligand_ff,
      box_shape: o.box_shape,
      padding_nm: num(o.padding_nm),
      ionic_strength_m: num(o.ionic_strength_m),
      keep_crystal_waters: o.keep_crystal_waters,
      temperature_k: num(o.temperature_k),
      pressure_bar: num(o.pressure_bar),
      timestep_fs: num(o.timestep_fs),
      hmr: o.hmr,
      cutoff_nm: num(o.cutoff_nm),
      min_steps: num(o.min_steps),
      heat_ps: num(o.heat_ps),
      equil_ns: num(o.equil_ns),
      restraint_k: num(o.restraint_k),
      production_ns: num(o.production_ns),
      report_ps: num(o.report_ps),
      checkpoint_ps: num(o.checkpoint_ps),
      platform: o.platform,
    }
  }, [o])

  const refresh = useCallback(async () => {
    if (!built) return
    try {
      setStatus(await post<Status>('/status', { name: built.name }))
    } catch {
      /* folder may not exist yet */
    }
  }, [built])

  useEffect(() => {
    refresh()
    if (!status?.running) return
    const id = window.setInterval(refresh, 3000)
    return () => window.clearInterval(id)
  }, [refresh, status?.running])

  const buildAndTest = async () => {
    setBusy('build')
    setError(null)
    setBuilt(null)
    setTest(null)
    setStatus(null)
    try {
      const b = await post<BuildResult>('/build', {
        receptor_pdb: receptor,
        ligand_sdf: ligand || null,
        name: runName,
        options,
      })
      setBuilt(b)
      setTest(await post<TestResult>('/test', { name: b.name, steps: 1000 }))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const run = async () => {
    if (!built) return
    setBusy('run')
    setError(null)
    try {
      await post('/run', { name: built.name })
      await refresh()
      setStatus((s) => (s ? { ...s, running: true } : s))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const stop = async () => {
    if (!built) return
    await post('/stop', { name: built.name }).catch(() => {})
    refresh()
  }

  const openInAnalysis = () => {
    if (!status?.dcd_path) return
    clearResultCaches()
    setSession({
      pdbPath: status.pdb_path,
      dcdPath: status.dcd_path,
      jobName: built?.name,
      jobType: 'traj',
      ligName: 'UNK',
      align: true,
      stride: 1,
    })
    setAppMode('traj')
    navigate('/simulation/viewer')
  }

  const fmtHours = (h: number | null) =>
    h == null ? '—' : h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : `${h.toFixed(1)} h`
  const prodPct = status?.latest?.stage === 'production' ? status.latest['Progress (%)'] : null

  return (
    <PageFrame title="MD Setup" noTabs returnTo="/">
      <div className="flex gap-5 h-full min-h-0">
        <div className="w-[400px] shrink-0 flex flex-col gap-3 min-h-0">
          <div className="bg-card border border-line rounded-xl p-4 text-[13px] flex flex-col gap-2">
            <div className="font-display text-[14px] font-semibold text-ink">Prepared system</div>
            <Field label="Receptor PDB (protonated)">
              <input
                className={`${inputCls} font-mono text-[12px]`}
                placeholder="pick a .pdb from the file list, or paste a path"
                value={receptor}
                onChange={(e) => setReceptor(e.target.value)}
              />
            </Field>
            <Field label="Ligand SDF in its bound pose (optional)">
              <div className="flex gap-1.5">
                <input
                  className={`${inputCls} font-mono text-[12px]`}
                  placeholder="none: protein only"
                  value={ligand}
                  onChange={(e) => setLigand(e.target.value)}
                />
                {ligand && (
                  <Button size="sm" variant="ghost" onClick={() => setLigand('')}>
                    ✕
                  </Button>
                )}
              </div>
            </Field>
          </div>
          <div className="flex-1 min-h-0 overflow-hidden">
            <FsBrowser
              fileExts={['pdb', 'sdf']}
              onFile={(p) =>
                p.toLowerCase().endsWith('.sdf') ? setLigand(p) : setReceptor(p)
              }
              filePath={receptor}
            />
          </div>
        </div>

        <div className="flex-1 min-w-0 overflow-y-auto pr-1">
          <div className="max-w-[860px] flex flex-col gap-4 pb-8">
            <div>
              <div className="font-display text-[20px] font-semibold text-ink">MD Setup</div>
              <div className="text-[13px] text-ink-muted mt-1">
                Build an OpenMM simulation: force field, water box and ions, then minimise, heat,
                equilibrate and run production. Test it here, run it here, or download it to run on
                a GPU machine.
              </div>
            </div>

            <div className={cardCls}>
              <div className={cardTitleCls}>Force field</div>
              <div className="grid grid-cols-3 gap-3">
                <Field label="Protein / nucleic">
                  <select
                    className={inputCls}
                    value={o.protein_ff}
                    onChange={(e) => set('protein_ff', e.target.value)}
                  >
                    <option value="amber14">Amber14 (ff14SB)</option>
                    <option value="amber19">Amber ff19SB</option>
                    <option value="charmm36">CHARMM36</option>
                  </select>
                </Field>
                <Field label="Water">
                  <select
                    className={inputCls}
                    value={o.water}
                    onChange={(e) => set('water', e.target.value)}
                  >
                    <option value="tip3p">TIP3P</option>
                    <option value="opc" disabled={o.protein_ff === 'charmm36'}>
                      OPC
                    </option>
                    <option value="tip4pew" disabled={o.protein_ff === 'charmm36'}>
                      TIP4P-Ew
                    </option>
                  </select>
                </Field>
                <Field label="Ligand">
                  <select
                    className={inputCls}
                    value={o.ligand_ff}
                    onChange={(e) => set('ligand_ff', e.target.value)}
                    disabled={!ligand}
                  >
                    <option value="openff">OpenFF Sage 2.2</option>
                    <option value="gaff2">GAFF 2.11</option>
                  </select>
                </Field>
              </div>
            </div>

            <div className={cardCls}>
              <div className={cardTitleCls}>Solvent box</div>
              <div className="grid grid-cols-3 gap-3">
                <Field label="Box shape">
                  <select
                    className={inputCls}
                    value={o.box_shape}
                    onChange={(e) => set('box_shape', e.target.value)}
                  >
                    <option value="dodecahedron">Rhombic dodecahedron</option>
                    <option value="cube">Cube</option>
                  </select>
                </Field>
                <Field label="Padding (nm)" hint="Solute to box edge">
                  <input
                    className={inputCls}
                    type="number"
                    step={0.1}
                    min={0.8}
                    value={o.padding_nm}
                    onChange={(e) => set('padding_nm', e.target.value)}
                  />
                </Field>
                <Field label="Salt NaCl (M)" hint="Neutralised as well">
                  <input
                    className={inputCls}
                    type="number"
                    step={0.05}
                    min={0}
                    value={o.ionic_strength_m}
                    onChange={(e) => set('ionic_strength_m', e.target.value)}
                  />
                </Field>
              </div>
              <label className="flex items-center gap-2 text-[13px] text-ink-soft">
                <input
                  type="checkbox"
                  checked={o.keep_crystal_waters}
                  onChange={(e) => set('keep_crystal_waters', e.target.checked)}
                />
                Keep crystal waters from the receptor PDB
              </label>
            </div>

            <div className={cardCls}>
              <div className={cardTitleCls}>Protocol</div>
              <div className="grid grid-cols-4 gap-3">
                <Field label="Temperature (K)">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.temperature_k}
                    onChange={(e) => set('temperature_k', e.target.value)}
                  />
                </Field>
                <Field label="Pressure (bar)">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.pressure_bar}
                    onChange={(e) => set('pressure_bar', e.target.value)}
                  />
                </Field>
                <Field label="Timestep (fs)">
                  <select
                    className={inputCls}
                    value={o.timestep_fs}
                    onChange={(e) => set('timestep_fs', e.target.value)}
                  >
                    <option value="2">2</option>
                    <option value="4" disabled={!o.hmr}>
                      4 (needs HMR)
                    </option>
                  </select>
                </Field>
                <Field label="Cutoff (nm)">
                  <input
                    className={inputCls}
                    type="number"
                    step={0.1}
                    value={o.cutoff_nm}
                    onChange={(e) => set('cutoff_nm', e.target.value)}
                  />
                </Field>
              </div>
              <label className="flex items-center gap-2 text-[13px] text-ink-soft">
                <input
                  type="checkbox"
                  checked={o.hmr}
                  onChange={(e) => set('hmr', e.target.checked)}
                />
                Hydrogen mass repartitioning (allows a 4 fs timestep)
              </label>
              <div className="grid grid-cols-4 gap-3">
                <Field label="Minimisation steps">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.min_steps}
                    onChange={(e) => set('min_steps', e.target.value)}
                  />
                </Field>
                <Field label="Heating, NVT (ps)" hint="50 K → target">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.heat_ps}
                    onChange={(e) => set('heat_ps', e.target.value)}
                  />
                </Field>
                <Field label="Equilibration, NPT (ns)" hint="Restraints eased off">
                  <input
                    className={inputCls}
                    type="number"
                    step={0.1}
                    value={o.equil_ns}
                    onChange={(e) => set('equil_ns', e.target.value)}
                  />
                </Field>
                <Field label="Restraint (kJ/mol/nm²)" hint="Solute heavy atoms">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.restraint_k}
                    onChange={(e) => set('restraint_k', e.target.value)}
                  />
                </Field>
              </div>
              <div className="grid grid-cols-4 gap-3">
                <Field label="Production (ns)">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.production_ns}
                    onChange={(e) => set('production_ns', e.target.value)}
                  />
                </Field>
              </div>
            </div>

            <div className={cardCls}>
              <div className={cardTitleCls}>Output</div>
              <div className="grid grid-cols-4 gap-3">
                <Field label="Run name" hint="Folder in ~/VerdantMol_outputs/md">
                  <input
                    className={`${inputCls} font-mono`}
                    placeholder={runName || 'my_run'}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </Field>
                <Field label="Save frame every (ps)">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.report_ps}
                    onChange={(e) => set('report_ps', e.target.value)}
                  />
                </Field>
                <Field label="Checkpoint every (ps)">
                  <input
                    className={inputCls}
                    type="number"
                    value={o.checkpoint_ps}
                    onChange={(e) => set('checkpoint_ps', e.target.value)}
                  />
                </Field>
                <Field label="Platform">
                  <select
                    className={inputCls}
                    value={o.platform}
                    onChange={(e) => set('platform', e.target.value)}
                  >
                    <option value="auto">Auto (fastest)</option>
                    <option value="OpenCL">OpenCL (Mac GPU)</option>
                    <option value="CUDA">CUDA (NVIDIA)</option>
                    <option value="CPU">CPU</option>
                  </select>
                </Field>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Button
                onClick={buildAndTest}
                disabled={!receptor || busy !== null || !!status?.running}
              >
                {busy === 'build' ? 'Building and testing…' : 'Build & test →'}
              </Button>
              {!receptor && (
                <span className="text-[12px] text-ink-muted">Pick a receptor PDB first.</span>
              )}
            </div>

            {error && (
              <div className="px-3.5 py-2.5 bg-alert-wash rounded-lg text-alert-ink text-xs font-mono whitespace-pre-wrap">
                {error}
              </div>
            )}

            {built && (
              <div className={cardCls}>
                <div className={cardTitleCls}>System built</div>
                <div className="grid grid-cols-4 gap-2.5">
                  {(
                    [
                      ['Atoms', built.n_atoms.toLocaleString()],
                      ['Waters', built.n_waters.toLocaleString()],
                      ['Ions', built.n_ions],
                      ['Net charge', built.charge],
                    ] as const
                  ).map(([l, v]) => (
                    <div key={l} className="bg-base border border-line rounded-lg px-3 py-2">
                      <div className="text-[10px] text-ink-muted">{l}</div>
                      <div className="text-[15px] font-semibold text-ink">{v}</div>
                    </div>
                  ))}
                </div>
                <div className="text-[12px] text-ink-muted">
                  Box {built.box_nm.join(' × ')} nm
                  {built.ligands.length > 0 && (
                    <>
                      {' '}
                      · ligand <span className="font-mono">{built.ligands.join(', ')}</span>
                    </>
                  )}{' '}
                  · built in {built.build_seconds} s ·{' '}
                  <span className="font-mono">{built.out_dir}</span>
                </div>

                {busy === 'build' && !test && (
                  <div className="text-[13px] text-ink-muted">
                    Running a short test on this machine…
                  </div>
                )}
                {test && (
                  <div
                    className={`px-3.5 py-3 rounded-lg border ${
                      test.stable ? 'bg-[#173617] border-forest' : 'bg-alert-wash border-[#E87D7D]'
                    }`}
                  >
                    <div
                      className={`text-xs font-semibold mb-1.5 ${test.stable ? 'text-fern-ink' : 'text-alert-ink'}`}
                    >
                      {test.stable
                        ? '✓ Test run is stable'
                        : '✕ Test run is unstable: check the input structure'}
                    </div>
                    <div className="text-[12px] text-ink-soft flex flex-wrap gap-x-4 gap-y-1">
                      <span>Platform {test.platform}</span>
                      <span>
                        Energy {test.energy_initial.toLocaleString()} →{' '}
                        {test.energy_minimised.toLocaleString()} kJ/mol after minimising
                      </span>
                      <span>{test.temperature_k} K after 1,000 steps</span>
                      <span>
                        <b>{test.ns_per_day} ns/day</b> here · production ≈{' '}
                        {fmtHours(test.production_hours)}
                      </span>
                    </div>
                  </div>
                )}

                {test && (
                  <div className="flex items-center gap-2.5 flex-wrap">
                    {status?.running ? (
                      <Button variant="danger" onClick={stop}>
                        ■ Stop
                      </Button>
                    ) : status?.stages_done.includes('production') ? (
                      <span className="text-[13px] text-ink-muted">✓ Simulation complete</span>
                    ) : (
                      <Button onClick={run} disabled={busy !== null}>
                        {status?.stages_done.length ? '▶ Continue here' : '▶ Run here'}
                      </Button>
                    )}
                    <a
                      href={`${BASE}/api/md/download?name=${encodeURIComponent(built.name)}`}
                      className="px-3 py-[7px] rounded-lg border border-line bg-base text-[13px] text-ink-soft no-underline hover:text-ink"
                    >
                      ↓ Download folder (.zip)
                    </a>
                    {status?.has_trajectory && (
                      <Button variant="secondary" onClick={openInAnalysis}>
                        Open in Simulation Analysis →
                      </Button>
                    )}
                  </div>
                )}

                {status && (status.running || status.stages_done.length > 0) && (
                  <div className="flex flex-col gap-2">
                    <div className="flex gap-1.5">
                      {STAGES.map((s) => {
                        const done = status.stages_done.includes(s)
                        const active =
                          !done &&
                          status.running &&
                          STAGES.find((x) => !status.stages_done.includes(x)) === s
                        return (
                          <span
                            key={s}
                            className={`px-3 py-1 rounded-full text-[12px] border ${
                              done
                                ? 'border-forest bg-[#173617] text-fern-ink'
                                : active
                                  ? 'border-[#01DAF4] text-[#01DAF4]'
                                  : 'border-line text-ink-muted'
                            }`}
                          >
                            {done ? '✓ ' : active ? '● ' : ''}
                            {s}
                            {active && s === 'production' && prodPct ? ` ${prodPct}` : ''}
                          </span>
                        )
                      })}
                    </div>
                    {status.latest?.stage && (
                      <div className="text-[12px] text-ink-muted font-mono">
                        {status.latest.stage}: {Number(status.latest['Time (ps)']).toFixed(0)} ps ·{' '}
                        {Number(status.latest['Temperature (K)']).toFixed(1)} K ·{' '}
                        {status.latest['Speed (ns/day)']} ns/day · {status.latest['Time Remaining']}{' '}
                        left
                      </div>
                    )}
                    <pre className="font-mono text-[11px] text-ink-muted bg-base border border-line rounded-lg px-3 py-2 max-h-[160px] overflow-y-auto whitespace-pre-wrap">
                      {status.log_tail.join('\n')}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </PageFrame>
  )
}
