import type { Ref } from 'react'

export interface BandChartProps {
  x: readonly number[]
  mean: readonly number[]
  /** Half-width of the shaded band around the mean (e.g. one std). */
  spread?: readonly number[]
  /** Individual series, drawn thin behind the mean. */
  traces?: readonly (readonly number[])[]
  /** Index into `traces` to draw on top in the trace colour. */
  highlight?: number | null
  xLabel?: string
  yLabel?: string
  color?: string
  traceColor?: string
  /** Vertical guides, e.g. first peak and first minimum. */
  markers?: readonly { x: number; label: string; color?: string }[]
  /** Dashed horizontal reference, e.g. g(r) = 1. */
  refY?: number
  height?: number
  ref?: Ref<SVGSVGElement>
}

const WIDTH = 640
const MARGIN = { top: 14, right: 16, bottom: 36, left: 56 }

/** Pick about `count` round tick values covering [lo, hi]. */
function niceTicks(lo: number, hi: number, count: number): number[] {
  const span = hi - lo || 1
  const raw = span / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) ?? mag * 10
  const out: number[] = []
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) {
    out.push(Number(v.toFixed(10)))
  }
  return out
}

function tickText(v: number): string {
  if (v === 0) return '0'
  const a = Math.abs(v)
  return a >= 100
    ? v.toFixed(0)
    : a >= 10
      ? v.toFixed(1).replace(/\.0$/, '')
      : String(+v.toFixed(2))
}

/** Mean line with a ± band, optional per-series traces and guides. */
export function BandChart({
  x,
  mean,
  spread,
  traces,
  highlight = null,
  xLabel = '',
  yLabel = '',
  color = '#228B22',
  traceColor = '#01DAF4',
  markers = [],
  refY,
  height = 260,
  ref,
}: BandChartProps) {
  const n = Math.min(x.length, mean.length)
  if (n === 0) return null

  const plotW = WIDTH - MARGIN.left - MARGIN.right
  const plotH = height - MARGIN.top - MARGIN.bottom
  const xMin = x[0] ?? 0
  const xMax = x[n - 1] ?? 1

  const upper = mean.slice(0, n).map((m, i) => m + (spread?.[i] ?? 0))
  const lower = mean.slice(0, n).map((m, i) => Math.max(0, m - (spread?.[i] ?? 0)))
  const candidates = [...upper, refY ?? 0, ...(traces ?? []).flatMap((t) => t.slice(0, n))]
  const yTop = Math.max(...candidates, 0) * 1.05 || 1

  const px = (v: number) => MARGIN.left + ((v - xMin) / (xMax - xMin || 1)) * plotW
  const py = (v: number) => MARGIN.top + plotH * (1 - v / yTop)
  const path = (ys: readonly number[]) =>
    ys
      .slice(0, n)
      .map((v, i) => `${i === 0 ? 'M' : 'L'}${px(x[i] ?? 0).toFixed(1)} ${py(v).toFixed(1)}`)
      .join('')

  const band = spread
    ? `${path(upper)}${lower
        .map((v, i) => [i, v] as const)
        .reverse()
        .map(([i, v]) => `L${px(x[i] ?? 0).toFixed(1)} ${py(v).toFixed(1)}`)
        .join('')}Z`
    : null

  const xTicks = niceTicks(xMin, xMax, 8)
  const yTicks = niceTicks(0, yTop, 5)

  return (
    <svg
      ref={ref}
      viewBox={`0 0 ${WIDTH} ${height}`}
      width="100%"
      role="img"
      aria-label={`${yLabel} versus ${xLabel}`}
      style={{ display: 'block', fontFamily: 'Inter Variable, system-ui, sans-serif' }}
    >
      {yTicks.map((t) => (
        <g key={`y${t}`}>
          <line x1={MARGIN.left} x2={WIDTH - MARGIN.right} y1={py(t)} y2={py(t)} stroke="#2c2e35" />
          <text x={MARGIN.left - 6} y={py(t) + 3} textAnchor="end" fontSize={10} fill="#8a8f99">
            {tickText(t)}
          </text>
        </g>
      ))}
      {xTicks.map((t) => (
        <text
          key={`x${t}`}
          x={px(t)}
          y={height - MARGIN.bottom + 14}
          textAnchor="middle"
          fontSize={10}
          fill="#8a8f99"
        >
          {tickText(t)}
        </text>
      ))}
      <line
        x1={MARGIN.left}
        x2={WIDTH - MARGIN.right}
        y1={MARGIN.top + plotH}
        y2={MARGIN.top + plotH}
        stroke="#3a3d45"
      />

      {refY !== undefined && (
        <line
          x1={MARGIN.left}
          x2={WIDTH - MARGIN.right}
          y1={py(refY)}
          y2={py(refY)}
          stroke="#8a8f99"
          strokeDasharray="4 4"
        />
      )}

      {band && <path d={band} fill={color} fillOpacity={0.22} stroke="none" />}

      {traces?.map((t, i) =>
        i === highlight ? null : (
          <path
            // biome-ignore lint/suspicious/noArrayIndexKey: traces have no identity beyond position
            key={i}
            d={path(t)}
            fill="none"
            stroke={traceColor}
            strokeOpacity={0.25}
            strokeWidth={0.8}
          />
        ),
      )}

      <path d={path(mean)} fill="none" stroke={color} strokeWidth={2} />

      {highlight !== null && traces?.[highlight] && (
        <path d={path(traces[highlight])} fill="none" stroke={traceColor} strokeWidth={1.6} />
      )}

      {markers.map((m, i) => (
        <g key={`${m.label}${m.x}`}>
          <line
            x1={px(m.x)}
            x2={px(m.x)}
            y1={MARGIN.top}
            y2={MARGIN.top + plotH}
            stroke={m.color ?? '#5CC25C'}
            strokeDasharray="3 3"
          />
          <text
            x={px(m.x) + 4}
            y={MARGIN.top + 10 + i * 11}
            fontSize={9}
            fill={m.color ?? '#5CC25C'}
          >
            {m.label}
          </text>
        </g>
      ))}

      <text
        x={MARGIN.left + plotW / 2}
        y={height - 6}
        textAnchor="middle"
        fontSize={11}
        fill="#b4b8c0"
      >
        {xLabel}
      </text>
      <text
        transform={`translate(14 ${MARGIN.top + plotH / 2}) rotate(-90)`}
        textAnchor="middle"
        fontSize={11}
        fill="#b4b8c0"
      >
        {yLabel}
      </text>
    </svg>
  )
}
