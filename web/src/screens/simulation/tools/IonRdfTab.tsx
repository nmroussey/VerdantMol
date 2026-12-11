import { useEffect, useRef, useState } from 'react'
import { API_ROOT as BASE } from '../../../services/api'
import { BandChart } from '../../../ui/BandChart'
import { exportButtonStyle as dlBtnStyle } from '../../../ui/chartChrome'
import { TaskBanner as JobStatusBanner } from '../../../ui/TaskBanner'
import { StatCard } from '../../../ui/StatCard'
import { downloadChartPng, downloadCsvRows } from '../../../services/exporters'
import type { Session } from '../../../state/session'
import { useBackgroundTask as useAsyncJob } from '../../../hooks/useBackgroundTask'

interface IonCandidate {
  resname: string
  atom: string
  count: number
  element: string | null
  charge: number | null
  label: string
  /** What matched: 'residue name', 'atom name', 'element' or 'single atom'. */
  source: string
  /** The residue name holds several ion atom names (e.g. a merged ION group). */
  multi_atom: boolean
}

interface OtherResidue {
  resname: string
  count: number
  n_atoms: number
}

interface KnownGroup {
  label: string
  names: string[]
}

interface Candidates {
  ions: IonCandidate[]
  others?: OtherResidue[]
  waters: WaterCandidate[]
  known_names?: KnownGroup[]
}

interface WaterCandidate {
  resname: string
  count: number
  oxygen: string
  atom_names: string[]
}

interface IonEntry {
  label: string
  atom_index: number
  g: number[]
  n: number[]
  first_peak_r: number | null
  first_peak_g: number | null
  cn: number | null
}

interface RdfResult {
  ion_resname: string
  ion_atom?: string
  water_resname: string
  water_atom: string
  n_ions: number
  n_water_atoms: number
  n_frames: number
  periodic: boolean
  bin_width_ang: number
  r_max_ang: number
  r: number[]
  r_edge: number[]
  g_mean: number[]
  g_std: number[]
  n_mean: number[]
  n_std: number[]
  summary: {
    first_peak_r: number | null
    first_peak_g: number | null
    first_min_r: number | null
    cn_mean: number | null
    cn_std: number | null
  }
  ions: IonEntry[]
  warnings: string[]
}

export interface IonRdfTabProps {
  session: Session
  stride: number
}

const inputCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text outline-none focus:border-[#5CC25C]'

const fmt = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined ? '—' : v.toFixed(d)

/** Radial distribution function of water around each ion of one type, with
 *  the mean and standard deviation across ions and the first-shell
 *  coordination number. */
export function IonRdfTab({ session, stride }: IonRdfTabProps) {
  const { running, result, error, run, setError } = useAsyncJob<RdfResult>()
  const [ions, setIons] = useState<IonCandidate[] | null>(null)
  const [waters, setWaters] = useState<WaterCandidate[]>([])
  const [scanError, setScanError] = useState<string | null>(null)
  const [others, setOthers] = useState<OtherResidue[]>([])
  const [knownNames, setKnownNames] = useState<KnownGroup[]>([])
  const [showNames, setShowNames] = useState(false)
  // Selected ion: residue name + atom name ('' = every ion atom of the residue).
  const [ion, setIon] = useState('')
  const [ionAtom, setIonAtom] = useState('')
  const [manual, setManual] = useState(false)
  const [waterRes, setWaterRes] = useState('')
  const [waterAtom, setWaterAtom] = useState('')
  const [rMax, setRMax] = useState('10')
  const [bin, setBin] = useState('0.05')
  const [localStride, setLocalStride] = useState(String(stride || 1))
  const [showTraces, setShowTraces] = useState(false)
  const [showCn, setShowCn] = useState(false)
  const [highlight, setHighlight] = useState<number | null>(null)
  const [showHelp, setShowHelp] = useState(false)
  const gCardRef = useRef<HTMLDivElement | null>(null)
  const nCardRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => setLocalStride(String(stride || 1)), [stride])

  useEffect(() => {
    if (!session?.pdbPath) return
    setIons(null)
    setScanError(null)
    fetch(`${BASE}/api/simple/ion_candidates`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pdb_path: session.pdbPath }),
    })
      .then(async (r) => {
        if (r.status === 404)
          throw new Error(
            'The analysis server is older than this page and has no ion scan yet. Restart VerdantMol (./start.sh) and reload.',
          )
        if (!r.ok)
          throw new Error(((await r.json().catch(() => ({}))) as { detail?: string }).detail)
        return r.json() as Promise<Candidates>
      })
      .then((d) => {
        setIons(d.ions)
        setOthers(d.others ?? [])
        setKnownNames(d.known_names ?? [])
        setWaters(d.waters)
        const first = d.ions[0]
        setManual(!first)
        setIon(first?.resname ?? '')
        setIonAtom(first?.multi_atom ? first.atom : '')
        setWaterRes('')
        setWaterAtom(d.waters[0]?.oxygen ?? '')
      })
      .catch((e: unknown) => {
        setIons([])
        setScanError(e instanceof Error && e.message ? e.message : 'Could not read the topology.')
      })
  }, [session?.pdbPath])

  const waterAtomOptions = Array.from(
    new Set(
      (waterRes ? waters.filter((w) => w.resname === waterRes) : waters).flatMap(
        (w) => w.atom_names,
      ),
    ),
  )

  const handleRun = async () => {
    if (!session?.pdbPath || !ion.trim()) return
    setHighlight(null)
    if (!waters.length) {
      setError('No water found in this topology. Load a solvated topology to compute an RDF.')
      return
    }
    await run(
      'ion_rdf',
      {
        pdb_path: session.pdbPath,
        dcd_path: session.dcdPath,
        stride: Math.max(1, parseInt(localStride, 10) || 1),
        ion_resname: ion.trim(),
        ion_atom: ionAtom.trim(),
        water_resname: waterRes,
        water_atom: waterAtom,
        r_max_ang: Number(rMax) || 10,
        bin_width_ang: Number(bin) || 0.05,
      },
      { label: 'Ion–water RDF', clearResult: true },
    )
  }

  const base = result
    ? `rdf_${result.ion_resname}${result.ion_atom ? `_${result.ion_atom}` : ''}_${result.water_atom}`
    : 'rdf'

  const csvMean = () => {
    if (!result) return
    downloadCsvRows(
      [
        ['r_A', 'g_mean', 'g_std', 'r_edge_A', 'n_mean', 'n_std'],
        ...result.r.map((r, i) => [
          r,
          result.g_mean[i],
          result.g_std[i],
          result.r_edge[i],
          result.n_mean[i],
          result.n_std[i],
        ]),
      ],
      `${base}_mean.csv`,
    )
  }

  const csvPerIon = () => {
    if (!result) return
    downloadCsvRows(
      [
        [
          'r_A',
          ...result.ions.map((i) => `g_${i.label}`),
          ...result.ions.map((i) => `n_${i.label}`),
        ],
        ...result.r.map((r, k) => [
          r,
          ...result.ions.map((i) => i.g[k]),
          ...result.ions.map((i) => i.n[k]),
        ]),
      ],
      `${base}_per_ion.csv`,
    )
  }

  const csvSummary = () => {
    if (!result) return
    const s = result.summary
    downloadCsvRows(
      [
        ['ion', 'first_peak_r_A', 'first_peak_g', 'cn_at_first_min'],
        ...result.ions.map((i) => [i.label, i.first_peak_r, i.first_peak_g, i.cn]),
        ['mean', s.first_peak_r, s.first_peak_g, s.cn_mean],
        ['std', '', '', s.cn_std],
        ['first_min_r_A', s.first_min_r, '', ''],
      ],
      `${base}_summary.csv`,
    )
  }

  const markers = result
    ? [
        ...(result.summary.first_peak_r !== null
          ? [
              {
                x: result.summary.first_peak_r,
                label: `peak ${fmt(result.summary.first_peak_r)} Å`,
              },
            ]
          : []),
        ...(result.summary.first_min_r !== null
          ? [
              {
                x: result.summary.first_min_r,
                label: `min ${fmt(result.summary.first_min_r)} Å`,
                color: '#B4B8C0',
              },
            ]
          : []),
      ]
    : []

  const selected = manual
    ? undefined
    : ions?.find((i) => i.resname === ion && (!i.multi_atom || i.atom === ionAtom))
  const selectedCount = selected
    ? selected.multi_atom
      ? selected.count
      : (ions ?? []).filter((i) => i.resname === ion).reduce((n, i) => n + i.count, 0)
    : null

  return (
    <div>
      <div className="flex items-center gap-2 mb-1">
        <div className="font-display text-[15px] font-semibold text-text">
          Ion–water radial distribution
        </div>
        <button
          type="button"
          onClick={() => setShowHelp((v) => !v)}
          className="w-[18px] h-[18px] rounded-full border border-text-3 text-text-3 text-[11px] leading-none cursor-pointer"
          aria-label="What is an RDF?"
        >
          ?
        </button>
      </div>
      {showHelp && (
        <p className="text-xs text-text-3 mb-3 max-w-[760px]">
          g(r) is the density of water oxygens at distance r from an ion, relative to the bulk
          density (1 far from the ion). It is computed for every ion of the chosen type, then
          averaged; the band is ± one standard deviation across ions. The first peak is the first
          hydration shell, and the coordination number (CN) is the mean number of water oxygens
          within the first minimum after that peak.
        </p>
      )}

      <div className="bg-surface border border-border rounded-xl p-4 mb-4 flex flex-col gap-3.5">
        <div>
          <div className="text-[11px] text-text-3 mb-1.5 font-medium flex items-center gap-2">
            Ions found in the topology
            <button
              type="button"
              onClick={() => setShowNames((v) => !v)}
              className="text-[10px] text-[#5CC25C] underline cursor-pointer font-normal"
            >
              {showNames ? 'hide recognised names' : 'which names are recognised?'}
            </button>
          </div>
          {showNames && (
            <div className="text-[11px] text-text-3 mb-2.5 bg-bg border border-border rounded-lg p-2.5 max-w-[760px]">
              <div className="mb-1.5">
                An atom counts as an ion when its residue is not water, protein or nucleic acid,
                every atom in that residue looks ionic, and its residue name, atom name or element
                matches one below. Case and charge marks are ignored (Na+, na, NA1, MG2, Zn2+ all
                match). Any other single-atom residue is listed too, marked “?”.
              </div>
              <div className="grid gap-x-3 gap-y-0.5" style={{ gridTemplateColumns: 'auto 1fr' }}>
                {knownNames.map((g) => (
                  <div key={g.label} className="contents">
                    <span className="text-[#B4B8C0]">{g.label}</span>
                    <span className="font-mono">{g.names.join(' ')}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {ions === null && !scanError && (
            <div className="text-xs text-text-3">Scanning residues…</div>
          )}
          {scanError && <div className="text-xs text-danger-text">{scanError}</div>}
          {ions !== null && ions.length === 0 && !scanError && (
            <div className="text-xs text-[#E8BD7D]">
              No ions recognised in {session.pdbPath?.split('/').pop()}. Pick one of the other
              residues below, or type the ion's residue name.
            </div>
          )}
          <div className="flex gap-1.5 flex-wrap">
            {ions?.map((i) => {
              const active = !manual && i.resname === ion && (!i.multi_atom || i.atom === ionAtom)
              return (
                <button
                  key={`${i.resname}:${i.atom}`}
                  type="button"
                  onClick={() => {
                    setManual(false)
                    setIon(i.resname)
                    setIonAtom(i.multi_atom ? i.atom : '')
                  }}
                  title={
                    i.source === 'single atom'
                      ? 'Not a known ion name: listed because it is a single-atom, non-water residue'
                      : `Matched by ${i.source}`
                  }
                  className={`px-3 py-1 rounded-[20px] border cursor-pointer text-xs flex items-center gap-1.5 ${
                    active
                      ? 'bg-mint text-mint-text font-semibold border-[#228B22]'
                      : 'bg-bg text-[#B4B8C0] border-border'
                  }`}
                >
                  <span className="font-mono">
                    {i.resname}
                    {i.multi_atom ? `:${i.atom}` : ''}
                  </span>
                  <span className={active ? '' : 'text-text-3'}>{i.label}</span>
                  <span
                    className={`text-[10px] px-1.5 rounded-full ${
                      active ? 'bg-[#0F2A0F] text-[#7DE87D]' : 'bg-[#212228] text-text-3'
                    }`}
                  >
                    ×{i.count}
                  </span>
                  {i.source === 'single atom' && <span className="text-[10px]">?</span>}
                </button>
              )
            })}
            {ions !== null && !scanError && (
              <button
                type="button"
                onClick={() => {
                  setManual(true)
                  setIon(others[0]?.resname ?? '')
                  setIonAtom('')
                }}
                className={`px-3 py-1 rounded-[20px] border cursor-pointer text-xs ${
                  manual
                    ? 'bg-mint text-mint-text font-semibold border-[#228B22]'
                    : 'bg-bg text-[#B4B8C0] border-border border-dashed'
                }`}
              >
                Other residue…
              </button>
            )}
          </div>
          {manual && ions !== null && !scanError && (
            <div className="flex gap-4 flex-wrap items-end mt-3">
              <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
                Residue name
                <input
                  className={`${inputCls} w-[120px] font-mono`}
                  list="ion-rdf-other-residues"
                  placeholder="e.g. NA"
                  value={ion}
                  onChange={(e) => setIon(e.target.value)}
                />
                <datalist id="ion-rdf-other-residues">
                  {others.map((o) => (
                    <option key={o.resname} value={o.resname}>
                      {`${o.count}× · ${o.n_atoms} atom${o.n_atoms === 1 ? '' : 's'}`}
                    </option>
                  ))}
                </datalist>
              </label>
              <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
                Atom name (optional)
                <input
                  className={`${inputCls} w-[120px] font-mono`}
                  placeholder="one atom per residue"
                  value={ionAtom}
                  onChange={(e) => setIonAtom(e.target.value)}
                />
              </label>
              {others.length > 0 && (
                <div className="text-[11px] text-text-3 max-w-[460px]">
                  Other non-water, non-polymer residues:{' '}
                  {others.map((o, k) => (
                    <span key={o.resname}>
                      {k > 0 && ', '}
                      <button
                        type="button"
                        className="font-mono text-[#B4B8C0] underline cursor-pointer"
                        onClick={() => setIon(o.resname)}
                      >
                        {o.resname}
                      </button>{' '}
                      ({o.count}×, {o.n_atoms} atom{o.n_atoms === 1 ? '' : 's'})
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          {ions !== null && waters.length === 0 && !scanError && (
            <div className="text-[11px] text-[#E8BD7D] mt-2">
              No water in this topology (it may have been stripped). Load a solvated topology and
              trajectory to compute an RDF.
            </div>
          )}
        </div>

        <div className="flex gap-4 flex-wrap items-end">
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Water residue
            <select
              className={inputCls}
              value={waterRes}
              onChange={(e) => {
                setWaterRes(e.target.value)
                const w = waters.find((x) => x.resname === e.target.value) ?? waters[0]
                if (w) setWaterAtom(w.oxygen)
              }}
              disabled={!waters.length}
            >
              <option value="">
                All water{waters.length ? ` (${waters.map((w) => w.resname).join(', ')})` : ''}
              </option>
              {waters.map((w) => (
                <option key={w.resname} value={w.resname}>
                  {w.resname} ({w.count})
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Water atom
            <select
              className={`${inputCls} font-mono`}
              value={waterAtom}
              onChange={(e) => setWaterAtom(e.target.value)}
              disabled={!waters.length}
            >
              {waterAtomOptions.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            r max (Å)
            <input
              className={`${inputCls} w-[70px]`}
              type="number"
              min={1}
              max={30}
              step={1}
              value={rMax}
              onChange={(e) => setRMax(e.target.value)}
            />
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Bin (Å)
            <input
              className={`${inputCls} w-[70px]`}
              type="number"
              min={0.01}
              max={1}
              step={0.01}
              value={bin}
              onChange={(e) => setBin(e.target.value)}
            />
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Stride
            <input
              className={`${inputCls} w-[70px]`}
              type="number"
              min={1}
              value={localStride}
              onChange={(e) => setLocalStride(e.target.value)}
            />
          </label>
        </div>

        <div className="flex gap-2.5 items-center">
          <button
            type="button"
            onClick={handleRun}
            disabled={running || !ion.trim() || !waters.length}
            className="px-4 py-1.5 rounded-[7px] border-0 bg-accent text-mint-text font-semibold text-xs cursor-pointer disabled:opacity-50"
          >
            {running
              ? 'Computing…'
              : `▶ Run RDF${ion.trim() ? ` for ${ion.trim()}${ionAtom.trim() ? `:${ionAtom.trim()}` : ''}` : ''}`}
          </button>
          {selected && selectedCount !== null && (
            <span className="text-[11px] text-text-3">
              {selectedCount} {selected.label} ion{selectedCount === 1 ? '' : 's'} vs water{' '}
              <span className="font-mono">{waterAtom || 'O'}</span>
            </span>
          )}
        </div>
      </div>

      <JobStatusBanner running={running} error={error} done={!!result} label="Ion–water RDF" />

      {result && (
        <div className="mt-4">
          {result.warnings.map((w) => (
            <div key={w} className="text-[11px] text-[#E8BD7D] mb-2">
              {w}
            </div>
          ))}
          <div className="flex gap-2 mb-3 flex-wrap">
            <StatCard
              label="First peak"
              value={fmt(result.summary.first_peak_r)}
              unit="Å"
              sub={`g = ${fmt(result.summary.first_peak_g)}`}
            />
            <StatCard label="First minimum" value={fmt(result.summary.first_min_r)} unit="Å" />
            <StatCard
              label="Coordination number"
              value={fmt(result.summary.cn_mean)}
              sub={`± ${fmt(result.summary.cn_std)} across ions`}
            />
            <StatCard
              label="Ions"
              value={result.n_ions}
              sub={`${result.n_frames} frames · ${result.n_water_atoms} ${result.water_atom}`}
            />
          </div>

          <div ref={gCardRef} className="bg-[#17181C] border border-[#363840] rounded-lg p-3 mb-3">
            <div className="flex justify-between items-center mb-2 gap-2 flex-wrap">
              <div className="text-xs font-medium">
                g(r) —{' '}
                <span className="font-mono">
                  {result.ion_resname}
                  {result.ion_atom ? `:${result.ion_atom}` : ''}–{result.water_atom}
                </span>{' '}
                <span className="text-[10px] text-text-3 font-normal">
                  mean ± std over {result.n_ions} ion{result.n_ions === 1 ? '' : 's'}
                </span>
              </div>
              <div data-no-export className="flex gap-1 items-center flex-wrap">
                <label className="text-[11px] text-[#B4B8C0] flex items-center gap-1 mr-2 cursor-pointer">
                  <input
                    type="checkbox"
                    className="accent-accent"
                    checked={showTraces}
                    onChange={(e) => setShowTraces(e.target.checked)}
                  />
                  Individual ions
                </label>
                <button type="button" onClick={csvMean} style={dlBtnStyle}>
                  CSV mean
                </button>
                <button type="button" onClick={csvPerIon} style={dlBtnStyle}>
                  CSV per ion
                </button>
                <button
                  type="button"
                  onClick={() => downloadChartPng(gCardRef.current, `${base}.png`)}
                  style={dlBtnStyle}
                >
                  PNG
                </button>
              </div>
            </div>
            <BandChart
              x={result.r}
              mean={result.g_mean}
              spread={result.g_std}
              traces={showTraces || highlight !== null ? result.ions.map((i) => i.g) : undefined}
              highlight={highlight}
              markers={markers}
              refY={1}
              xLabel="r (Å)"
              yLabel="g(r)"
            />
            <div className="flex gap-3 mt-1 text-[10px] text-text-3">
              <span>
                <span style={{ color: '#228B22' }}>━</span> mean
              </span>
              <span>
                <span style={{ color: '#228B22', opacity: 0.5 }}>█</span> ± 1 std
              </span>
              {(showTraces || highlight !== null) && (
                <span>
                  <span style={{ color: '#01DAF4' }}>━</span> individual ions
                </span>
              )}
            </div>
          </div>

          <label className="text-[11px] text-[#B4B8C0] flex items-center gap-1 mb-2 cursor-pointer">
            <input
              type="checkbox"
              className="accent-accent"
              checked={showCn}
              onChange={(e) => setShowCn(e.target.checked)}
            />
            Show running coordination number n(r)
          </label>
          {showCn && (
            <div
              ref={nCardRef}
              className="bg-[#17181C] border border-[#363840] rounded-lg p-3 mb-3"
            >
              <div className="flex justify-between items-center mb-2">
                <div className="text-xs font-medium">
                  n(r) — water oxygens within r{' '}
                  <span className="text-[10px] text-text-3 font-normal">mean ± std</span>
                </div>
                <div data-no-export className="flex gap-1">
                  <button
                    type="button"
                    onClick={() => downloadChartPng(nCardRef.current, `${base}_cn.png`)}
                    style={dlBtnStyle}
                  >
                    PNG
                  </button>
                </div>
              </div>
              <BandChart
                x={result.r_edge}
                mean={result.n_mean}
                spread={result.n_std}
                traces={showTraces || highlight !== null ? result.ions.map((i) => i.n) : undefined}
                highlight={highlight}
                markers={markers.filter((m) => m.label.startsWith('min'))}
                xLabel="r (Å)"
                yLabel="n(r)"
                height={200}
              />
            </div>
          )}

          <div className="bg-[#17181C] border border-[#363840] rounded-lg p-3">
            <div className="flex justify-between items-center mb-2">
              <div className="text-xs font-medium">
                Per ion{' '}
                <span className="text-[10px] text-text-3 font-normal">
                  click a row to highlight it · CN counted to the mean curve's first minimum
                </span>
              </div>
              <button type="button" onClick={csvSummary} style={dlBtnStyle}>
                CSV
              </button>
            </div>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-text-3 text-[11px] text-left">
                  <th className="font-medium py-1">Ion</th>
                  <th className="font-medium py-1">First peak (Å)</th>
                  <th className="font-medium py-1">g(peak)</th>
                  <th className="font-medium py-1">CN</th>
                </tr>
              </thead>
              <tbody>
                {result.ions.map((i, k) => (
                  <tr
                    key={i.label}
                    onClick={() => setHighlight((h) => (h === k ? null : k))}
                    className={`cursor-pointer border-t border-[#26282E] ${
                      highlight === k ? 'bg-[#173617] text-[#7DE87D]' : 'hover:bg-[#1C1D22]'
                    }`}
                  >
                    <td className="py-1 font-mono">{i.label}</td>
                    <td className="py-1">{fmt(i.first_peak_r)}</td>
                    <td className="py-1">{fmt(i.first_peak_g)}</td>
                    <td className="py-1">{fmt(i.cn)}</td>
                  </tr>
                ))}
                <tr className="border-t border-[#363840] font-semibold">
                  <td className="py-1">Mean ± std</td>
                  <td className="py-1">{fmt(result.summary.first_peak_r)}</td>
                  <td className="py-1">{fmt(result.summary.first_peak_g)}</td>
                  <td className="py-1">
                    {fmt(result.summary.cn_mean)} ± {fmt(result.summary.cn_std)}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
