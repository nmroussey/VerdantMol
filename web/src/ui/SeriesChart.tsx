import { type ReactNode, useRef } from 'react'
import { downloadChartPng, downloadCsvRows } from '../services/exporters'
import { exportButtonStyle } from './chartChrome'

export interface Series {
  name: string
  values: readonly number[]
  color: string
}

interface SeriesChartProps {
  title: string
  x: readonly number[]
  series: Series[]
  xLabel: string
  yLabel: string
  /** Bars instead of lines (per-residue charts). */
  bars?: boolean
  /** Category labels for bars, shown under each bar when few. */
  categories?: readonly string[]
  fileBase: string
  height?: number
  children?: ReactNode
}

const W = 720
const M = { top: 12, right: 14, bottom: 38, left: 54 }

function ticks(lo: number, hi: number, n: number): number[] {
  const span = hi - lo || 1
  const raw = span / n
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => span / s <= n) ?? mag * 10
  const out: number[] = []
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step)
    out.push(+v.toFixed(10))
  return out
}

/** Chart card: title, CSV and PNG buttons, and a line or bar chart. */
export function SeriesChart({
  title,
  x,
  series,
  xLabel,
  yLabel,
  bars,
  categories,
  fileBase,
  height = 240,
  children,
}: SeriesChartProps) {
  const card = useRef<HTMLDivElement>(null)
  const n = x.length
  const all = series.flatMap((s) => s.values)
  const yMax = Math.max(...all, 0) * 1.08 || 1
  const yMin = bars ? 0 : Math.min(0, ...all)
  const pw = W - M.left - M.right
  const ph = height - M.top - M.bottom
  const xMin = bars ? 0 : (x[0] ?? 0)
  const xMax = bars ? n : (x[n - 1] ?? 1)
  const px = (v: number) => M.left + ((v - xMin) / (xMax - xMin || 1)) * pw
  const py = (v: number) => M.top + ph * (1 - (v - yMin) / (yMax - yMin || 1))

  const csv = () =>
    downloadCsvRows(
      [
        [bars ? 'label' : xLabel, ...series.map((s) => `${s.name} (${yLabel})`)],
        ...x.map((xv, i) => [categories?.[i] ?? xv, ...series.map((s) => s.values[i])]),
      ],
      `${fileBase}.csv`,
    )

  return (
    <div ref={card} className="bg-surface border border-border rounded-xl p-4 mb-4">
      <div className="flex items-center justify-between mb-2">
        <div className="text-[13px] font-semibold text-text">{title}</div>
        <div className="flex gap-1.5">
          <button type="button" style={exportButtonStyle} onClick={csv}>
            CSV
          </button>
          <button
            type="button"
            style={exportButtonStyle}
            onClick={() => void downloadChartPng(card.current, `${fileBase}.png`)}
          >
            PNG
          </button>
        </div>
      </div>
      {series.length > 1 && (
        <div className="flex gap-3 text-[11px] text-text-3 mb-1">
          {series.map((s) => (
            <span key={s.name} className="flex items-center gap-1">
              <span className="inline-block w-3 h-[3px] rounded" style={{ background: s.color }} />
              {s.name}
            </span>
          ))}
        </div>
      )}
      <svg viewBox={`0 0 ${W} ${height}`} width="100%" role="img" aria-label={title}>
        {ticks(yMin, yMax, 5).map((t) => (
          <g key={`y${t}`}>
            <line x1={M.left} x2={W - M.right} y1={py(t)} y2={py(t)} stroke="#2c2e35" />
            <text x={M.left - 6} y={py(t) + 3} textAnchor="end" fontSize={10} fill="#8a8f99">
              {+t.toFixed(2)}
            </text>
          </g>
        ))}
        {!bars &&
          ticks(xMin, xMax, 8).map((t) => (
            <text
              key={`x${t}`}
              x={px(t)}
              y={height - M.bottom + 14}
              textAnchor="middle"
              fontSize={10}
              fill="#8a8f99"
            >
              {t}
            </text>
          ))}
        {bars
          ? series.map((s) =>
              s.values.map((v, i) => (
                <rect
                  // biome-ignore lint/suspicious/noArrayIndexKey: one bar per position
                  key={i}
                  x={px(i) + 1}
                  y={py(v)}
                  width={Math.max(1, pw / n - 2)}
                  height={py(0) - py(v)}
                  fill={s.color}
                >
                  <title>{`${categories?.[i] ?? x[i]}: ${v.toFixed(3)}`}</title>
                </rect>
              )),
            )
          : series.map((s) => (
              <path
                key={s.name}
                fill="none"
                stroke={s.color}
                strokeWidth={1.6}
                d={s.values
                  .map((v, i) => `${i ? 'L' : 'M'}${px(x[i] ?? 0).toFixed(1)} ${py(v).toFixed(1)}`)
                  .join('')}
              />
            ))}
        {bars &&
          n <= 40 &&
          categories?.map((c, i) => (
            <text
              key={c}
              transform={`translate(${px(i) + pw / n / 2} ${height - M.bottom + 8}) rotate(-50)`}
              textAnchor="end"
              fontSize={8}
              fill="#8a8f99"
            >
              {c}
            </text>
          ))}
        <line x1={M.left} x2={W - M.right} y1={M.top + ph} y2={M.top + ph} stroke="#3a3d45" />
        <text x={M.left + pw / 2} y={height - 4} textAnchor="middle" fontSize={11} fill="#b4b8c0">
          {xLabel}
        </text>
        <text
          transform={`translate(14 ${M.top + ph / 2}) rotate(-90)`}
          textAnchor="middle"
          fontSize={11}
          fill="#b4b8c0"
        >
          {yLabel}
        </text>
      </svg>
      {children}
    </div>
  )
}
