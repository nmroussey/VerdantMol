import { useEffect, useMemo, useRef, useState } from 'react'
import { API_ROOT as BASE } from '../../../services/api'
import { downloadCsvRows } from '../../../services/exporters'
import type { Session } from '../../../state/session'
import { useToolRun as useSimpleTool } from '../../../hooks/useToolRun'

type Cls = 'general' | 'glycine' | 'proline' | 'preproline'
type ClassFilter = 'all' | Exclude<Cls, 'general'>

interface RamaResidue {
  label: string
  position: number
  class: Cls
  pct_favoured: number
  pct_allowed: number
}

interface RamaResult {
  residues: RamaResidue[]
  frame_numbers: number[]
  phi: number[][]
  psi: number[][]
  grid_deg: number
  backgrounds: Record<Cls, string[]>
  summary: Record<string, { n_residues: number; pct_favoured: number; pct_allowed: number } | null>
  n_frames: number
}

interface RamachandranTabProps {
  session: Session
  stride: number
}

/** Jet colour map, t in [0, 1]. */
function jet(t: number): string {
  const c = (x: number) => Math.round(255 * Math.min(1, Math.max(0, x)))
  const r = 1.5 - Math.abs(4 * t - 3)
  const g = 1.5 - Math.abs(4 * t - 2)
  const b = 1.5 - Math.abs(4 * t - 1)
  return `rgb(${c(r)},${c(g)},${c(b)})`
}

const inputCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-bg text-xs text-text outline-none focus:border-[#5CC25C]'
const segBtn = (active: boolean) =>
  `px-3.5 py-1.5 text-xs border border-border cursor-pointer ${
    active ? 'bg-mint text-mint-text font-semibold' : 'bg-bg text-[#B4B8C0]'
  }`

const CLASS_LABEL: Record<ClassFilter, string> = {
  all: 'All residues',
  glycine: 'Glycine',
  proline: 'Proline',
  preproline: 'Pre-proline',
}

const SIZE = 460
const PAD_L = 58
const PAD_T = 64
const PAD_B = 50
const PAD_R = 16

/** Ramachandran plot over the trajectory: every residue's φ/ψ, coloured
 *  by sequence position, over approximate favoured/allowed regions.
 *  Total shows all frames; Animation steps through them. */
export function RamachandranTab({ session, stride }: RamachandranTabProps) {
  const { running, result, error, run } = useSimpleTool<RamaResult>()
  const [selection, setSelection] = useState('protein')
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  const [localStride, setLocalStride] = useState(String(stride || 1))
  const [view, setView] = useState<'total' | 'animation'>('animation')
  const [cls, setCls] = useState<ClassFilter>('all')
  const [frame, setFrame] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  const handleRun = () => {
    if (!session?.pdbPath) return
    const pdbPath = session.pdbPath
    setPlaying(false)
    setFrame(0)
    run(
      async () => {
        const res = await fetch(`${BASE}/api/simple/ramachandran`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            pdb_path: pdbPath,
            dcd_path: session.dcdPath,
            selection: selection.trim() || 'protein',
            first: first ? parseInt(first, 10) : null,
            last: last ? parseInt(last, 10) : null,
            stride: Math.max(1, parseInt(localStride, 10) || 1),
          }),
        })
        if (!res.ok) {
          const e = (await res.json().catch(() => ({}))) as { detail?: string }
          throw new Error(e.detail ?? `HTTP ${res.status}`)
        }
        return (await res.json()) as RamaResult
      },
      { clearResult: true },
    )
  }

  // Play: advance one frame every 120 ms, looping.
  useEffect(() => {
    if (!playing || !result) return
    const id = window.setInterval(() => setFrame((f) => (f + 1) % result.n_frames), 120)
    return () => window.clearInterval(id)
  }, [playing, result])

  const cols = useMemo(
    () =>
      result
        ? result.residues.flatMap((r, k) => (cls === 'all' || r.class === cls ? [k] : []))
        : [],
    [result, cls],
  )
  const nRes = result?.residues.length ?? 1
  const bgClass: Cls = cls === 'all' ? 'general' : cls

  const plotW = SIZE
  const toX = (phi: number) => PAD_L + ((phi + 180) / 360) * plotW
  const toY = (psi: number) => PAD_T + ((180 - psi) / 360) * plotW

  // Draw.
  useEffect(() => {
    const cv = canvasRef.current
    if (!cv || !result) return
    const W = PAD_L + plotW + PAD_R
    const H = PAD_T + plotW + PAD_B
    const dpr = window.devicePixelRatio || 1
    cv.width = W * dpr
    cv.height = H * dpr
    cv.style.width = `${W}px`
    cv.style.height = `${H}px`
    const ctx = cv.getContext('2d')
    if (!ctx) return
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, W, H)

    // Plot area and region background.
    ctx.fillStyle = '#16171B'
    ctx.fillRect(PAD_L, PAD_T, plotW, plotW)
    const g = result.grid_deg
    const cell = (g / 360) * plotW
    const rows = result.backgrounds[bgClass]
    rows.forEach((row, i) => {
      const psi = -180 + i * g
      for (let j = 0; j < row.length; j++) {
        const lv = row.charCodeAt(j) - 48
        if (!lv) continue
        ctx.fillStyle = lv === 2 ? '#3A3C44' : '#25262C'
        ctx.fillRect(PAD_L + j * cell, toY(psi + g), Math.ceil(cell), Math.ceil(cell))
      }
    })

    // Grid lines and ticks.
    ctx.strokeStyle = 'rgba(221,222,228,0.10)'
    ctx.lineWidth = 1
    ctx.font = '11px Inter Variable, Inter, sans-serif'
    ctx.fillStyle = '#B4B8C0'
    for (let v = -180; v <= 180; v += 45) {
      ctx.beginPath()
      ctx.moveTo(toX(v), PAD_T)
      ctx.lineTo(toX(v), PAD_T + plotW)
      ctx.moveTo(PAD_L, toY(v))
      ctx.lineTo(PAD_L + plotW, toY(v))
      ctx.strokeStyle = v === 0 ? 'rgba(221,222,228,0.25)' : 'rgba(221,222,228,0.10)'
      ctx.stroke()
      ctx.textAlign = 'center'
      ctx.textBaseline = 'top'
      ctx.fillText(String(v), toX(v), PAD_T + plotW + 5)
      ctx.textAlign = 'right'
      ctx.textBaseline = 'middle'
      ctx.fillText(String(v), PAD_L - 6, toY(v))
    }
    ctx.fillStyle = '#DDDEE4'
    ctx.font = '600 14px Inter Variable, Inter, sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'bottom'
    ctx.fillText('φ', PAD_L + plotW / 2, PAD_T + plotW + PAD_B - 6)
    ctx.save()
    ctx.translate(16, PAD_T + plotW / 2)
    ctx.rotate(-Math.PI / 2)
    ctx.textBaseline = 'middle'
    ctx.fillText('ψ', 0, 0)
    ctx.restore()

    // Position colour bar.
    const bx = PAD_L + 70
    const bw = plotW - 90
    for (let i = 0; i < bw; i++) {
      ctx.fillStyle = jet(i / bw)
      ctx.fillRect(bx + i, 14, 1.5, 14)
    }
    ctx.font = '12px Inter Variable, Inter, sans-serif'
    ctx.fillStyle = '#DDDEE4'
    ctx.textAlign = 'right'
    ctx.textBaseline = 'middle'
    ctx.fillText('Position', bx - 8, 21)
    ctx.fillStyle = '#B4B8C0'
    ctx.font = '11px Inter Variable, Inter, sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'top'
    const step = nRes > 400 ? 200 : nRes > 150 ? 100 : 50
    for (let p = step; p <= nRes; p += step) {
      ctx.fillText(String(p), bx + ((p - 1) / Math.max(1, nRes - 1)) * bw, 32)
    }

    // Points.
    const frames = view === 'total' ? result.phi.map((_, i) => i) : [frame]
    const r = view === 'total' ? 1.6 : 3.6
    ctx.globalAlpha = view === 'total' ? 0.55 : 1
    for (const f of frames) {
      const phiRow = result.phi[f] as number[]
      const psiRow = result.psi[f] as number[]
      for (const k of cols) {
        ctx.fillStyle = jet((k as number) / Math.max(1, nRes - 1))
        ctx.beginPath()
        ctx.arc(toX(phiRow[k] as number), toY(psiRow[k] as number), r, 0, Math.PI * 2)
        ctx.fill()
      }
    }
    ctx.globalAlpha = 1
  }, [result, view, frame, cols, bgClass, nRes, plotW])

  const onMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!result || view !== 'animation') return
    const rect = e.currentTarget.getBoundingClientRect()
    const mx = e.clientX - rect.left
    const my = e.clientY - rect.top
    let best = -1
    let bestD = 64
    const phiRow = result.phi[frame] as number[]
    const psiRow = result.psi[frame] as number[]
    for (const k of cols) {
      const d = (toX(phiRow[k] as number) - mx) ** 2 + (toY(psiRow[k] as number) - my) ** 2
      if (d < bestD) {
        bestD = d
        best = k
      }
    }
    if (best < 0) return setHover(null)
    const res = result.residues[best] as RamaResidue
    setHover({
      x: mx,
      y: my,
      text: `${res.label} · φ ${phiRow[best]}° ψ ${psiRow[best]}°`,
    })
  }

  const handleCsv = () => {
    if (!result) return
    const rows: (string | number)[][] = [['frame', 'residue', 'position', 'class', 'phi', 'psi']]
    result.frame_numbers.forEach((fn, f) => {
      result.residues.forEach((r, k) => {
        rows.push([
          fn,
          r.label,
          r.position,
          r.class,
          result.phi[f]?.[k] ?? '',
          result.psi[f]?.[k] ?? '',
        ])
      })
    })
    downloadCsvRows(rows, 'ramachandran.csv')
  }

  const handlePng = () => {
    const url = canvasRef.current?.toDataURL('image/png')
    if (!url) return
    const a = document.createElement('a')
    a.href = url
    a.download = `ramachandran_${cls}_${view}.png`
    a.click()
  }

  const stats = result?.summary[cls]
  const worst = result
    ? result.residues
        .filter((r) => cls === 'all' || r.class === cls)
        .sort((a, b) => a.pct_allowed - b.pct_allowed)
        .slice(0, 12)
    : []

  return (
    <div>
      <p className="text-xs text-text-3 mb-[14px] max-w-[760px]">
        Backbone φ/ψ of every selected residue, coloured by position in the sequence. Shaded areas
        are approximate favoured (lighter) and allowed regions for each residue class; they are a
        guide, not MolProbity's validated contours.
      </p>

      <div className="bg-surface border border-border rounded-xl p-4 mb-4 flex flex-col gap-3.5">
        <div className="flex gap-4 flex-wrap items-end">
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0] flex-1 min-w-[220px]">
            Residues
            <input
              className={`${inputCls} font-mono`}
              placeholder="protein, or e.g. chainid 0 and resid 10 to 120"
              value={selection}
              onChange={(e) => setSelection(e.target.value)}
            />
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            First frame
            <input
              className={`${inputCls} w-[80px]`}
              type="number"
              min={1}
              placeholder="1"
              value={first}
              onChange={(e) => setFirst(e.target.value)}
            />
          </label>
          <label className="text-xs flex flex-col gap-1 text-[#B4B8C0]">
            Last frame
            <input
              className={`${inputCls} w-[80px]`}
              type="number"
              min={1}
              placeholder="end"
              value={last}
              onChange={(e) => setLast(e.target.value)}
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
            disabled={running || !session?.pdbPath}
            className="px-4 py-1.5 rounded-[7px] border-0 bg-accent text-mint-text font-semibold text-xs cursor-pointer disabled:opacity-50"
          >
            {running ? 'Computing…' : '▶ Run'}
          </button>
          {result && (
            <>
              <button
                type="button"
                onClick={handleCsv}
                className="px-3 py-[5px] rounded-md border border-border bg-bg text-xs cursor-pointer"
              >
                ↓ CSV
              </button>
              <button
                type="button"
                onClick={handlePng}
                className="px-3 py-[5px] rounded-md border border-border bg-bg text-xs cursor-pointer"
              >
                ↓ PNG
              </button>
              <span className="text-[11px] text-text-3">
                {result.residues.length} residues · {result.n_frames} frames
              </span>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="px-[14px] py-2.5 bg-danger rounded-lg text-danger-text text-xs mb-3 font-mono">
          {error}
        </div>
      )}
      {running && (
        <div className="py-8 text-center text-[13px] text-text-3">
          Computing backbone dihedrals…
        </div>
      )}

      {result && (
        <div className="flex gap-4 items-start flex-wrap">
          <div className="bg-surface border border-[#2A2C33] rounded-xl p-4">
            <div className="relative">
              <canvas ref={canvasRef} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
              {hover && (
                <div
                  className="absolute pointer-events-none px-2 py-1 rounded-md bg-[#101014] border border-border text-[11px] font-mono text-text whitespace-nowrap"
                  style={{ left: hover.x + 12, top: hover.y + 12 }}
                >
                  {hover.text}
                </div>
              )}
            </div>

            {view === 'animation' && (
              <div className="flex items-center gap-2.5 mt-2" style={{ paddingLeft: PAD_L }}>
                <button
                  type="button"
                  onClick={() => setPlaying(true)}
                  className="w-8 h-8 rounded-md border border-border bg-bg text-text cursor-pointer"
                  aria-label="Play"
                >
                  ▶
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPlaying(false)
                    setFrame(0)
                  }}
                  className="w-8 h-8 rounded-md border border-border bg-bg text-text cursor-pointer"
                  aria-label="Stop"
                >
                  ■
                </button>
                <input
                  type="range"
                  min={0}
                  max={result.n_frames - 1}
                  value={frame}
                  onChange={(e) => {
                    setPlaying(false)
                    setFrame(Number(e.target.value))
                  }}
                  className="flex-1"
                />
                <span className="text-[11px] font-mono text-text-3 w-[76px] text-right">
                  frame {result.frame_numbers[frame]}
                </span>
              </div>
            )}

            <div className="flex gap-2.5 mt-3 flex-wrap" style={{ paddingLeft: PAD_L }}>
              <div className="flex rounded-lg overflow-hidden">
                <button
                  type="button"
                  className={`${segBtn(view === 'total')} rounded-l-lg`}
                  onClick={() => {
                    setPlaying(false)
                    setView('total')
                  }}
                >
                  Total
                </button>
                <button
                  type="button"
                  className={`${segBtn(view === 'animation')} rounded-r-lg border-l-0`}
                  onClick={() => setView('animation')}
                >
                  Animation
                </button>
              </div>
              {(['glycine', 'proline', 'preproline'] as const).map((c) => (
                <button
                  key={c}
                  type="button"
                  className={`${segBtn(cls === c)} rounded-lg`}
                  onClick={() => setCls(cls === c ? 'all' : c)}
                  title={cls === c ? 'Show all residues again' : undefined}
                >
                  {CLASS_LABEL[c]}
                </button>
              ))}
            </div>
          </div>

          <div className="bg-surface border border-[#2A2C33] rounded-xl p-4 w-[280px] flex flex-col gap-3">
            <div>
              <div className="text-xs font-semibold text-text mb-1.5">{CLASS_LABEL[cls]}</div>
              {stats ? (
                <div className="flex gap-2">
                  {(
                    [
                      ['Residues', stats.n_residues],
                      ['Favoured', `${stats.pct_favoured}%`],
                      ['Allowed', `${stats.pct_allowed}%`],
                    ] as const
                  ).map(([l, v]) => (
                    <div
                      key={l}
                      className="flex-1 bg-bg border border-border rounded-lg px-2 py-1.5"
                    >
                      <div className="text-[10px] text-text-3">{l}</div>
                      <div className="text-[14px] font-semibold text-text">{v}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-[12px] text-text-3">No residues of this class.</div>
              )}
            </div>
            {worst.length > 0 && (
              <div>
                <div className="text-[11px] text-text-3 mb-1">Least time in allowed regions</div>
                <div className="flex flex-col gap-1">
                  {worst.map((r) => (
                    <div key={r.position} className="flex items-center gap-2 text-[11px] font-mono">
                      <span
                        className="w-2 h-2 rounded-full shrink-0"
                        style={{ background: jet((r.position - 1) / Math.max(1, nRes - 1)) }}
                      />
                      <span className="flex-1 truncate text-text-2">{r.label}</span>
                      <span className="text-text-3">{r.pct_allowed}%</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
