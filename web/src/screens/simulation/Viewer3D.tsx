import * as $3Dmol from '3dmol'
import { useCallback, useEffect, useRef, useState } from 'react'
import { API_ROOT, request } from '../../services/api'
import type { Session } from '../../state/session'
import { HowGenerated } from '../../ui/HowGenerated'
import {
  COLORS,
  ObjectsPanel,
  type Rep,
  type Residue,
  residuesOf,
  SequenceStrip,
  type ViewObject,
} from './ViewerPanels'

interface Picked {
  serial: number
  resn: string
  resi: number
  chain: string
  atom: string
  elem: string
  b: number
}
type Shape = ReturnType<$3Dmol.GLViewer['addCylinder']>

async function framePdb(session: Session, frame: number): Promise<string> {
  const r = await fetch(`${API_ROOT}/api/viewer/frame`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pdb_path: session.pdbPath, dcd_path: session.dcdPath ?? null, frame }),
  })
  if (!r.ok) throw new Error((await r.text()) || `Frame ${frame} could not be read.`)
  return r.text()
}

const btn =
  'px-2.5 py-1 rounded-md border border-line bg-card-raised text-[12px] text-ink-soft hover:text-ink'
const field = 'bg-field border border-line rounded px-2 py-1 text-[12px] text-ink'
const sub = (a: number[], b: number[]) => a.map((x, i) => x - b[i])
const dot = (a: number[], b: number[]) => a.reduce((s, x, i) => s + x * b[i], 0)
const norm = (a: number[]) => Math.sqrt(dot(a, a))

/** 3D view of the loaded system with objects, measuring, alignment and density. */
export function Viewer3D({ session, nFrames }: { session: Session; nFrames: number }) {
  const host = useRef<HTMLDivElement>(null)
  const viewer = useRef<$3Dmol.GLViewer | null>(null)
  const [frame, setFrame] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [rep, setRep] = useState<Rep>('cartoon')
  const [picked, setPicked] = useState<Picked | null>(null)
  const [hover, setHover] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [objects, setObjects] = useState<ViewObject[]>([])
  const [objError, setObjError] = useState<string | null>(null)
  const [residues, setResidues] = useState<Residue[]>([])
  const [measuring, setMeasuring] = useState(false)
  const [measure, setMeasure] = useState<number[]>([])
  const [measureText, setMeasureText] = useState<string | null>(null)
  const measureShapes = useRef<Shape[]>([])
  const [aligned, setAligned] = useState<{ pdb: string; text: string } | null>(null)
  const [alignPath, setAlignPath] = useState('')
  const [alignMethod, setAlignMethod] = useState('align')
  const [vol, setVol] = useState<{ cube: string; max: number; label: string } | null>(null)
  const [volTarget, setVolTarget] = useState('water')
  const [iso, setIso] = useState(0.3)
  const [busy, setBusy] = useState<string | null>(null)
  const [drawer, setDrawer] = useState<'objects' | 'align' | 'density' | null>(null)
  const volShape = useRef<ReturnType<$3Dmol.GLViewer['addVolumetricData']> | null>(null)
  const first = useRef(true)
  const nextId = useRef(1)
  const lig = session.ligName ?? ''
  const paths = { pdb_path: session.pdbPath, dcd_path: session.dcdPath ?? null }

  const drawMeasure = useCallback(() => {
    const v = viewer.current
    if (!v) return
    for (const s of measureShapes.current) v.removeShape(s)
    measureShapes.current = []
    const atoms = measure.map((s) => v.selectedAtoms({ model: 0, serial: s })[0]).filter(Boolean)
    const p = atoms.map((a) => [a.x ?? 0, a.y ?? 0, a.z ?? 0])
    for (let i = 0; i + 1 < p.length; i++) {
      const [a, b] = [p[i], p[i + 1]]
      measureShapes.current.push(
        v.addCylinder({
          start: { x: a[0], y: a[1], z: a[2] },
          end: { x: b[0], y: b[1], z: b[2] },
          radius: 0.06,
          color: '#E8BD7D',
          dashed: true,
        }),
      )
    }
    const name = atoms.map((a) => `${a.resn}${a.resi}:${a.atom}`).join(' – ')
    if (p.length === 2) setMeasureText(`${name}  ${norm(sub(p[0], p[1])).toFixed(2)} Å`)
    else if (p.length === 3) {
      const [u, w] = [sub(p[0], p[1]), sub(p[2], p[1])]
      setMeasureText(
        `${name}  ${((Math.acos(dot(u, w) / (norm(u) * norm(w))) * 180) / Math.PI).toFixed(1)}°`,
      )
    } else setMeasureText(p.length ? `${name} …` : null)
  }, [measure])

  const style = useCallback(() => {
    const v = viewer.current
    if (!v) return
    const m0 = { model: 0 }
    v.setStyle(m0, {})
    v.removeAllSurfaces()
    if (rep === 'cartoon') v.setStyle({ ...m0, hetflag: false }, { cartoon: { color: 'spectrum' } })
    else if (rep === 'surface')
      v.addSurface(
        $3Dmol.SurfaceType.VDW,
        { opacity: 0.85, color: '#DDDEE4' },
        { ...m0, hetflag: false },
      )
    else
      v.setStyle(
        { ...m0, hetflag: false },
        { [rep]: { colorscheme: 'Jmol', radius: rep === 'sphere' ? undefined : 0.15 } },
      )
    v.setStyle({ ...m0, hetflag: true }, { sphere: { scale: 0.4, colorscheme: 'Jmol' } })
    // The ligand is drawn after the ions so its sticks win.
    if (lig)
      v.setStyle({ ...m0, resn: lig }, { stick: { colorscheme: 'greenCarbon', radius: 0.22 } })
    for (const o of objects) {
      if (!o.visible || !o.serials.length) continue
      const keep = new Set(o.serials)
      const sel = { ...m0, predicate: (a: $3Dmol.AtomSpec) => keep.has(a.serial ?? -1) }
      if (o.rep === 'surface')
        v.addSurface($3Dmol.SurfaceType.VDW, { opacity: 0.7, color: o.color }, sel)
      else
        v.addStyle(sel, {
          [o.rep]: o.rep === 'cartoon' ? { color: o.color } : { color: o.color, radius: 0.25 },
        })
    }
    if (aligned) v.setStyle({ model: 1 }, { cartoon: { color: '#6236F1', opacity: 0.75 } })
    v.setHoverable(
      {},
      true,
      (a: $3Dmol.AtomSpec) => setHover(`${a.resn}${a.resi} ${a.atom}`),
      () => setHover(null),
    )
    v.setClickable({ model: 0 }, true, (a: $3Dmol.AtomSpec) => {
      const p = {
        serial: a.serial ?? 0,
        resn: a.resn ?? '',
        resi: a.resi ?? 0,
        chain: a.chain ?? '',
        atom: a.atom ?? '',
        elem: a.elem ?? '',
        b: a.b ?? 0,
      }
      setPicked(p)
      setMeasure((m) => (m.length >= 3 ? [p.serial] : [...m, p.serial]))
    })
    drawMeasure()
    v.render()
  }, [rep, lig, objects, aligned, drawMeasure])

  useEffect(() => {
    if (!host.current || viewer.current) return
    viewer.current = $3Dmol.createViewer(host.current, {
      backgroundColor: '#101014',
      antialias: true,
    })
  }, [])

  useEffect(() => {
    let live = true
    framePdb(session, frame)
      .then((pdb) => {
        const v = viewer.current
        if (!live || !v) return
        v.removeAllModels()
        v.addModel(pdb, 'pdb')
        if (aligned) v.addModel(aligned.pdb, 'pdb')
        if (first.current) {
          setResidues(residuesOf(pdb))
          v.zoomTo({ model: 0 })
          first.current = false
        }
        style()
        setError(null)
      })
      .catch((e: Error) => live && setError(e.message))
    return () => {
      live = false
    }
  }, [session, frame, style, aligned])

  useEffect(() => {
    if (!measuring) setMeasure([])
  }, [measuring])

  useEffect(() => {
    const v = viewer.current
    if (!v) return
    if (volShape.current) v.removeShape(volShape.current as Shape)
    volShape.current = null
    if (vol)
      volShape.current = v.addVolumetricData(vol.cube, 'cube', {
        isoval: iso,
        color: '#01DAF4',
        opacity: 0.55,
      })
    v.render()
  }, [vol, iso])

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => setFrame((f) => (f + 1) % Math.max(1, nFrames)), 250)
    return () => clearInterval(t)
  }, [playing, nFrames])

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (['INPUT', 'SELECT'].includes((e.target as HTMLElement).tagName)) return
      if (e.key === 'ArrowRight') setFrame((f) => Math.min(nFrames - 1, f + 1))
      else if (e.key === 'ArrowLeft') setFrame((f) => Math.max(0, f - 1))
      else if (e.key === ' ') {
        e.preventDefault()
        setPlaying((p) => !p)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [nFrames])

  const addObject = (
    selection: string,
    engine: 'builtin' | 'pymol',
    serials?: number[],
    name?: string,
  ) => {
    const make = (s: number[]) => {
      const id = nextId.current++
      setObjects((os) => [
        ...os,
        {
          id,
          name: name ?? selection,
          selection,
          engine,
          serials: s,
          rep: 'stick',
          color: COLORS[(id - 1) % COLORS.length],
          visible: true,
        },
      ])
    }
    if (serials) return make(serials)
    setObjError(null)
    request<{ serials: number[] }>('/api/viewer/select', { ...paths, selection, engine })
      .then((r) =>
        r.serials.length ? make(r.serials) : setObjError(`'${selection}' matches no atoms.`),
      )
      .catch((e: Error) => setObjError(e.message))
  }

  const runAlign = () => {
    setBusy('align')
    request<{ rmsd: number; n_atoms: number; pdb: string }>('/api/viewer/align', {
      ...paths,
      target_path: alignPath,
      method: alignMethod,
    })
      .then((r) =>
        setAligned({
          pdb: r.pdb,
          text: `RMSD ${r.rmsd.toFixed(3)} Å over ${r.n_atoms} atoms (PyMOL ${alignMethod})`,
        }),
      )
      .catch((e: Error) => setAligned({ pdb: '', text: e.message }))
      .finally(() => setBusy(null))
  }
  const runVol = () => {
    setBusy('vol')
    request<{
      cube: string
      max: number
      peak_occupancy: number
      n_frames: number
      selection: string
    }>('/api/viewer/volmap', { ...paths, target: volTarget, ligand: lig || 'LIG', stride: 5 })
      .then((r) => {
        setVol({
          cube: r.cube,
          max: r.max,
          label: `${r.selection} · ${r.n_frames} frames · peak occupancy ${r.peak_occupancy.toFixed(2)} · isovalue is relative to the peak`,
        })
        setIso(0.3)
      })
      .catch((e: Error) => setVol({ cube: '', max: 0, label: e.message }))
      .finally(() => setBusy(null))
  }
  const download = (text: string, name: string) => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    a.download = name
    a.click()
  }
  const savePng = () => {
    const uri = viewer.current?.pngURI()
    if (!uri) return
    const a = document.createElement('a')
    a.href = uri
    a.download = `${(session.pdbPath.split('/').pop() ?? 'view').replace(/\.pdb$/i, '')}_frame${frame}.png`
    a.click()
  }

  useEffect(() => {
    if (!host.current) return
    const watch = new ResizeObserver(() => viewer.current?.resize())
    watch.observe(host.current)
    return () => watch.disconnect()
  }, [])

  return (
    <div className="flex-1 min-w-0 flex gap-4 items-start">
      <div className="flex-1 min-w-0 flex flex-col gap-2">
        <div
          className="relative rounded-xl border border-line overflow-hidden"
          style={{ height: 'calc(100vh - 330px)', minHeight: 440 }}
        >
          <div ref={host} className="absolute inset-0" />
          <div className="absolute top-2 left-2 z-10 flex flex-wrap items-center gap-1.5 rounded-xl border border-line bg-panel/90 p-1.5">
            <select
              aria-label="Drawing style"
              className="rounded-md border border-line bg-base px-2 py-1 text-[12px] text-ink"
              value={rep}
              onChange={(e) => setRep(e.target.value as Rep)}
            >
              {(['cartoon', 'stick', 'sphere', 'line', 'surface'] as Rep[]).map((r) => (
                <option key={r} value={r}>
                  {r[0].toUpperCase() + r.slice(1)}
                </option>
              ))}
            </select>
            <button
              type="button"
              className={`${btn} ${measuring ? 'text-amber-ink border-amber-wash' : ''}`}
              aria-pressed={measuring}
              onClick={() => setMeasuring((m) => !m)}
            >
              📏 Measure
            </button>
            <button type="button" className={btn} onClick={savePng}>
              📷 Picture
            </button>
            <span className="px-1 text-[11px] text-ink-muted">
              {measuring ? 'Two atoms: distance. Three: angle.' : 'Click any atom for details'}
            </span>
          </div>
          <div className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/60 text-[11px] font-mono text-ink">
            frame {frame}
          </div>
          {hover && (
            <div className="absolute bottom-2 left-2 px-2 py-0.5 rounded bg-black/60 text-[11px] font-mono text-ink">
              {hover}
            </div>
          )}
          {measuring && measureText && (
            <div className="absolute top-14 left-2 px-2 py-0.5 rounded bg-black/60 text-[12px] font-mono text-amber-ink">
              {measureText}
            </div>
          )}
        </div>
        {error && <div className="text-[12px] text-alert-ink">{error}</div>}
        <div className="flex items-center gap-2 text-[12px]">
          <button
            type="button"
            className={btn}
            onClick={() => setFrame(0)}
            aria-label="First frame"
          >
            ⏮
          </button>
          <button
            type="button"
            className={btn}
            onClick={() => setPlaying((p) => !p)}
            aria-label="Play or pause"
          >
            {playing ? '❚❚' : '▶'}
          </button>
          <button
            type="button"
            className={btn}
            onClick={() => setFrame(nFrames - 1)}
            aria-label="Last frame"
          >
            ⏭
          </button>
          <input
            type="range"
            min={0}
            max={Math.max(0, nFrames - 1)}
            value={frame}
            onChange={(e) => setFrame(Number(e.target.value))}
            className="flex-1 accent-[#228B22]"
          />
          <span className="font-mono text-ink-soft">
            {frame} / {nFrames}
          </span>
        </div>
        {picked && (
          <div className="bg-panel border border-line rounded-lg px-3 py-2 text-[12px] font-mono text-ink-soft">
            {picked.resn}
            {picked.resi} · chain {picked.chain || '—'} · atom {picked.atom} · {picked.elem} ·
            serial {picked.serial} · B {picked.b.toFixed(2)}
          </div>
        )}
        {residues.length > 0 && (
          <details>
            <summary className="cursor-pointer text-[12px] text-ink-muted">Sequence</summary>
            <SequenceStrip
              residues={residues}
              onPick={(r) =>
                addObject(`${r.resn}${r.resi}`, 'builtin', r.serials, `${r.resn}${r.resi}`)
              }
            />
          </details>
        )}
      </div>
      <div className={`shrink-0 flex flex-col gap-2 ${drawer ? 'w-[280px]' : 'w-[120px]'}`}>
        {(
          [
            ['objects', `Selections${objects.length ? ` (${objects.length})` : ''}`],
            ['align', 'Overlay'],
            ['density', 'Density'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-expanded={drawer === id}
            onClick={() => setDrawer((d) => (d === id ? null : id))}
            className={`rounded-lg border px-3 py-1.5 text-left text-[12px] ${
              drawer === id
                ? 'border-forest bg-fern-wash text-fern-ink font-semibold'
                : 'border-line bg-panel text-ink-soft hover:text-ink'
            }`}
          >
            {label}
          </button>
        ))}
        <div hidden={drawer !== 'objects'}>
          <ObjectsPanel
            objects={objects}
            onAdd={(s, e) => addObject(s, e)}
            onChange={(o) => setObjects((os) => os.map((x) => (x.id === o.id ? o : x)))}
            onRemove={(id) => setObjects((os) => os.filter((x) => x.id !== id))}
            error={objError}
          />
        </div>
        <div hidden={drawer !== 'align'}>
          <div className="bg-panel border border-field rounded-xl p-4 text-[12px] flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <div className="text-[11px] font-semibold text-ink-muted">
                Overlay another structure (PyMOL)
              </div>
              <HowGenerated tool="align" />
            </div>
            <input
              className={`${field} font-mono`}
              placeholder="full path to another .pdb"
              value={alignPath}
              onChange={(e) => setAlignPath(e.target.value)}
            />
            <div className="flex gap-1">
              <select
                className={field}
                value={alignMethod}
                onChange={(e) => setAlignMethod(e.target.value)}
              >
                <option value="align">by sequence (align)</option>
                <option value="super">by shape (super)</option>
                <option value="cealign">distant relatives (cealign)</option>
              </select>
              <button
                type="button"
                className={btn}
                disabled={!alignPath || busy === 'align'}
                onClick={runAlign}
              >
                {busy === 'align' ? '…' : 'Overlay'}
              </button>
            </div>
            {aligned && (
              <div className="text-ink-soft">
                {aligned.text}
                {aligned.pdb && (
                  <div className="flex gap-1 mt-1">
                    <button
                      type="button"
                      className={btn}
                      onClick={() => download(aligned.pdb, 'aligned.pdb')}
                    >
                      ↓ PDB
                    </button>
                    <button type="button" className={btn} onClick={() => setAligned(null)}>
                      Clear
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
        <div hidden={drawer !== 'density'}>
          <div className="bg-panel border border-field rounded-xl p-4 text-[12px] flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <div className="text-[11px] font-semibold text-ink-muted">
                Where things spend time
              </div>
              <HowGenerated tool="volmap" />
            </div>
            <div className="flex gap-1">
              <select
                className={field}
                value={volTarget}
                onChange={(e) => setVolTarget(e.target.value)}
              >
                <option value="water">Water oxygens</option>
                <option value="ligand">Ligand</option>
              </select>
              <button type="button" className={btn} disabled={busy === 'vol'} onClick={runVol}>
                {busy === 'vol' ? 'Computing…' : 'Compute'}
              </button>
            </div>
            {vol && (
              <>
                <div className="text-ink-soft">{vol.label}</div>
                {vol.cube && (
                  <>
                    <label className="flex items-center gap-2 text-ink-muted">
                      Level
                      <input
                        type="range"
                        min={0.02}
                        max={Math.max(0.05, vol.max)}
                        step={0.01}
                        value={iso}
                        onChange={(e) => setIso(Number(e.target.value))}
                        className="flex-1"
                      />
                      <span className="font-mono">{iso.toFixed(2)}</span>
                    </label>
                    <div className="flex gap-1">
                      <button
                        type="button"
                        className={btn}
                        onClick={() => download(vol.cube, `volmap_${volTarget}.cube`)}
                      >
                        ↓ .cube
                      </button>
                      <button type="button" className={btn} onClick={() => setVol(null)}>
                        Clear
                      </button>
                    </div>
                  </>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
