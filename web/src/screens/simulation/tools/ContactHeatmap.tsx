import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'

/** Blues colour scale (white → navy), as in the classic contact map. */
const BLUES = [
  [247, 251, 255],
  [222, 235, 247],
  [198, 219, 239],
  [158, 202, 225],
  [107, 174, 214],
  [66, 146, 198],
  [33, 113, 181],
  [8, 81, 156],
  [8, 48, 107],
] as const

function blue(v: number): string {
  const x = Math.min(1, Math.max(0, v)) * (BLUES.length - 1)
  const i = Math.min(BLUES.length - 2, Math.floor(x))
  const t = x - i
  const a = BLUES[i] as readonly number[]
  const b = BLUES[i + 1] as readonly number[]
  const c = a.map((ai, k) => Math.round(ai + ((b[k] as number) - ai) * t))
  return `rgb(${c[0]},${c[1]},${c[2]})`
}

function niceStep(n: number): number {
  const raw = n / 6
  const p = 10 ** Math.floor(Math.log10(raw))
  for (const m of [1, 2, 5, 10]) if (raw <= m * p) return m * p
  return 10 * p
}

export interface ContactHeatmapHandle {
  /** PNG data URL of the drawn map. */
  toPng: () => string | null
}

interface ContactHeatmapProps {
  matrix: number[][]
  rowLabels: string[]
  colLabels: string[]
  xTitle: string
  yTitle: string
  /** Label every row/column by name (small maps) instead of index ticks. */
  named?: boolean
}

const TEXT = '#B4B8C0'
const TITLE = '#DDDEE4'
const FONT = '11px Inter Variable, Inter, sans-serif'

/** Canvas heatmap of contact frequencies (0–1) with axes, a colour bar
 *  and a hover readout. Row 0 is drawn at the bottom, like a plot. */
export const ContactHeatmap = forwardRef<ContactHeatmapHandle, ContactHeatmapProps>(
  function ContactHeatmap({ matrix, rowLabels, colLabels, xTitle, yTitle, named }, ref) {
    const canvasRef = useRef<HTMLCanvasElement | null>(null)
    const wrapRef = useRef<HTMLDivElement | null>(null)
    const [width, setWidth] = useState(720)
    const [hover, setHover] = useState<{ x: number; y: number; r: number; c: number } | null>(null)

    useImperativeHandle(ref, () => ({
      toPng: () => canvasRef.current?.toDataURL('image/png') ?? null,
    }))

    useEffect(() => {
      const el = wrapRef.current
      if (!el) return
      const ro = new ResizeObserver(() => setWidth(Math.max(360, el.clientWidth)))
      ro.observe(el)
      return () => ro.disconnect()
    }, [])

    const nR = matrix.length
    const nC = matrix[0]?.length ?? 0
    const longest = (labels: string[]) => Math.max(0, ...labels.map((l) => l.length))
    const left = named ? Math.min(160, 14 + longest(rowLabels) * 6.5) + 26 : 64
    const bottom = named ? Math.min(140, 14 + longest(colLabels) * 6.5) + 26 : 56
    const top = 12
    const barW = 86
    const plotW = Math.max(120, width - left - barW - 10)
    const cell = Math.max(1, Math.min(plotW / nC, named ? 26 : 1e9))
    const plotWidth = cell * nC
    // Square cells, but keep tall maps (many ligand atoms) within reason.
    const cellH = named ? Math.min(26, Math.max(10, cell)) : cell
    const plotHeight = cellH * nR
    const height = top + plotHeight + bottom

    useEffect(() => {
      const cv = canvasRef.current
      if (!cv || nR === 0 || nC === 0) return
      const dpr = window.devicePixelRatio || 1
      cv.width = Math.round(width * dpr)
      cv.height = Math.round(height * dpr)
      cv.style.width = `${width}px`
      cv.style.height = `${height}px`
      const ctx = cv.getContext('2d')
      if (!ctx) return
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, width, height)

      // Cells (row 0 at the bottom).
      for (let r = 0; r < nR; r++) {
        const row = matrix[r] as number[]
        const y = top + plotHeight - (r + 1) * cellH
        for (let c = 0; c < nC; c++) {
          ctx.fillStyle = blue(row[c] as number)
          ctx.fillRect(left + c * cell, y, Math.ceil(cell), Math.ceil(cellH))
        }
      }

      ctx.font = FONT
      ctx.fillStyle = TEXT
      if (named) {
        ctx.textAlign = 'right'
        ctx.textBaseline = 'middle'
        rowLabels.forEach((l, r) => {
          ctx.fillText(l, left - 6, top + plotHeight - (r + 0.5) * cellH)
        })
        colLabels.forEach((l, c) => {
          ctx.save()
          ctx.translate(left + (c + 0.5) * cell, top + plotHeight + 6)
          ctx.rotate(-Math.PI / 2)
          ctx.fillText(l, 0, 0)
          ctx.restore()
        })
      } else {
        const sx = niceStep(nC)
        ctx.textAlign = 'center'
        ctx.textBaseline = 'top'
        for (let i = 0; i <= nC; i += sx)
          ctx.fillText(String(i), left + i * cell, top + plotHeight + 5)
        const sy = niceStep(nR)
        ctx.textAlign = 'right'
        ctx.textBaseline = 'middle'
        for (let i = 0; i <= nR; i += sy)
          ctx.fillText(String(i), left - 6, top + plotHeight - i * cellH)
      }

      // Axis titles.
      ctx.fillStyle = TITLE
      ctx.font = `600 12px Inter Variable, Inter, sans-serif`
      ctx.textAlign = 'center'
      ctx.textBaseline = 'bottom'
      ctx.fillText(xTitle, left + plotWidth / 2, height - 4)
      ctx.save()
      ctx.translate(14, top + plotHeight / 2)
      ctx.rotate(-Math.PI / 2)
      ctx.textBaseline = 'middle'
      ctx.fillText(yTitle, 0, 0)
      ctx.restore()

      // Colour bar.
      const bx = left + plotWidth + 22
      const bh = Math.min(plotHeight, 320)
      const by = top + (plotHeight - bh) / 2
      for (let i = 0; i < bh; i++) {
        ctx.fillStyle = blue(1 - i / bh)
        ctx.fillRect(bx, by + i, 16, 1.5)
      }
      ctx.font = FONT
      ctx.fillStyle = TEXT
      ctx.textAlign = 'left'
      ctx.textBaseline = 'middle'
      for (const v of [0, 0.2, 0.4, 0.6, 0.8, 1])
        ctx.fillText(v.toFixed(1), bx + 21, by + bh - v * bh)
      ctx.save()
      ctx.translate(bx + 62, by + bh / 2)
      ctx.rotate(-Math.PI / 2)
      ctx.textAlign = 'center'
      ctx.fillText('Frequency', 0, 0)
      ctx.restore()
    }, [
      matrix,
      rowLabels,
      colLabels,
      named,
      width,
      height,
      left,
      cell,
      cellH,
      plotWidth,
      plotHeight,
      nR,
      nC,
      xTitle,
      yTitle,
    ])

    const onMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
      const rect = e.currentTarget.getBoundingClientRect()
      const x = e.clientX - rect.left
      const y = e.clientY - rect.top
      const c = Math.floor((x - left) / cell)
      const r = Math.floor((top + plotHeight - y) / cellH)
      if (c >= 0 && c < nC && r >= 0 && r < nR) setHover({ x, y, r, c })
      else setHover(null)
    }

    return (
      <div ref={wrapRef} className="relative w-full">
        <canvas ref={canvasRef} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
        {hover && (
          <div
            className="absolute pointer-events-none px-2 py-1 rounded-md bg-[#101014] border border-border text-[11px] font-mono text-text whitespace-nowrap"
            style={{ left: hover.x + 12, top: hover.y + 12 }}
          >
            {rowLabels[hover.r]} · {colLabels[hover.c]} ·{' '}
            {((matrix[hover.r]?.[hover.c] ?? 0) * 100).toFixed(0)}%
          </div>
        )}
      </div>
    )
  },
)
