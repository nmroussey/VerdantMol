import type { ReactNode } from 'react'

export interface StatCardProps {
  label: string
  value: ReactNode
  unit?: string
  sub?: ReactNode
}

/** One figure in a result's summary line: "label value unit", with an optional note. */
export function StatCard({ label, value, unit, sub }: StatCardProps) {
  return (
    <div className="flex items-baseline gap-2 border-l-2 border-forest pl-2.5">
      <span className="text-[12px] text-ink-muted">{label}</span>
      <span className="font-mono text-[14px] font-semibold text-ink">
        {value}
        {unit && <span className="ml-1 text-[11px] font-normal text-ink-muted">{unit}</span>}
      </span>
      {sub && <span className="text-[11px] text-ink-faint">{sub}</span>}
    </div>
  )
}
