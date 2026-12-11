import type { ReactNode } from 'react'

export interface StatCardProps {
  label: string
  value: ReactNode
  unit?: string
  sub?: ReactNode
}

/** A stat tile above a chart: small label, large value, optional unit and note. */
export function StatCard({ label, value, unit, sub }: StatCardProps) {
  return (
    <div className="flex-1 min-w-[140px] bg-panel border border-border rounded-xl px-4 py-3">
      <div className="text-[11px] font-medium text-text-3 mb-1">{label}</div>
      <div className="font-display text-[22px] font-semibold text-text leading-tight">
        {value}
        {unit && <span className="ml-1 text-[13px] font-normal text-text-3">{unit}</span>}
      </div>
      {sub && <div className="text-[11px] text-text-3 mt-1">{sub}</div>}
    </div>
  )
}
