import { useRef } from 'react'
import { downloadChartPng, downloadCsvRows } from '../services/exporters'
import { exportButtonStyle } from './chartChrome'

export interface PointSet {
  name: string
  xs: readonly number[]
  ys: readonly number[]
  color: string
}

interface ScatterChartProps {
  title: string
  sets: PointSet[]
  xLabel: string
  yLabel: string
  xRange: [number, number]
  yRange: [number, number]
  fileBase: string
  size?: number
}

const M = { top: 10, right: 12, bottom: 36, left: 46 }

/** Square scatter chart card with CSV/PNG export (e.g. a Ramachandran plot). */
export function ScatterChart({
  title,
  sets,
  xLabel,
  yLabel,
  xRange,
  yRange,
  fileBase,
  size = 340,
}: ScatterChartProps) {
  const card = useRef<HTMLDivElement>(null)
  const pw = size - M.left - M.right
  const ph = size - M.top - M.bottom
  const px = (v: number) => M.left + ((v - xRange[0]) / (xRange[1] - xRange[0])) * pw
  const py = (v: number) => M.top + ph * (1 - (v - yRange[0]) / (yRange[1] - yRange[0]))
  const ticks = [-180, -90, 0, 90, 180].filter((t) => t >= xRange[0] && t <= xRange[1])
  const csv = () =>
    downloadCsvRows(
      [['set', xLabel, yLabel], ...sets.flatMap((s) => s.xs.map((x, i) => [s.name, x, s.ys[i]]))],
      `${fileBase}.csv`,
    )
  return (
    <div
      ref={card}
      className="bg-surface border border-border rounded-xl p-4 mb-4 inline-block mr-4 align-top"
    >
      <div className="flex items-center justify-between gap-4 mb-2">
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
      {sets.length > 1 && (
        <div className="flex flex-wrap gap-3 mb-1 text-[11px] text-text-3">
          {sets.map((s) => (
            <span key={s.name} className="flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} />
              {s.name}
            </span>
          ))}
        </div>
      )}
      <svg width={size} height={size} role="img" aria-label={title}>
        <rect x={M.left} y={M.top} width={pw} height={ph} fill="#101014" stroke="#2c2e35" />
        {ticks.map((t) => (
          <g key={t}>
            <line x1={px(t)} x2={px(t)} y1={M.top} y2={M.top + ph} stroke="#2c2e35" />
            <line x1={M.left} x2={M.left + pw} y1={py(t)} y2={py(t)} stroke="#2c2e35" />
            <text x={px(t)} y={M.top + ph + 14} fill="#8a8c96" fontSize={10} textAnchor="middle">
              {t}
            </text>
            <text x={M.left - 6} y={py(t) + 3} fill="#8a8c96" fontSize={10} textAnchor="end">
              {t}
            </text>
          </g>
        ))}
        {sets.map((s) => (
          // One path per set: each point is a tiny circle drawn with two arcs.
          <path
            key={s.name}
            d={s.xs
              .map(
                (x, i) => `M${px(x) - 1.8},${py(s.ys[i])}a1.8,1.8 0 1,0 3.6,0a1.8,1.8 0 1,0 -3.6,0`,
              )
              .join('')}
            fill={s.color}
            fillOpacity={0.7}
          />
        ))}
        <text x={M.left + pw / 2} y={size - 4} fill="#8a8c96" fontSize={11} textAnchor="middle">
          {xLabel}
        </text>
        <text
          x={12}
          y={M.top + ph / 2}
          fill="#8a8c96"
          fontSize={11}
          textAnchor="middle"
          transform={`rotate(-90 12 ${M.top + ph / 2})`}
        >
          {yLabel}
        </text>
      </svg>
    </div>
  )
}
