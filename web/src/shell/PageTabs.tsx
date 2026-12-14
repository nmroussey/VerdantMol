import { useLocation, useNavigate } from 'react-router-dom'

const SIMULATION_PAGES = [
  { id: 'viewer', label: 'Viewer', path: '/simulation/viewer' },
  { id: 'analysis', label: 'Analysis', path: '/simulation/analysis' },
]

/** A page-local tab, rendered after the module's standard pages.
 *  Opt-in via AppShell's tabsExtra so it only appears on the page
 *  that passes it. */
export interface ExtraTab {
  id: string
  label: string
  active: boolean
  onClick: () => void
}

interface PageTabsProps {
  title?: string
  active?: string
  /** Hide the Simulation Analysis page tabs (load pages and the
   *  other modules). */
  backOnly?: boolean
  backPath: string
  /** Overrides the Back button with an in-page action. */
  onBack?: () => void
  extraTabs?: ExtraTab[]
}

function Tab({
  label,
  on,
  disabled,
  title,
  onClick,
}: {
  label: string
  on: boolean
  disabled?: boolean
  title?: string
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={`px-3.5 py-3 -mb-px bg-transparent border-0 border-b-2 text-[14px] font-medium transition-colors ${
        disabled
          ? 'border-transparent text-ink-muted opacity-40 cursor-not-allowed'
          : on
            ? 'border-[#5CC25C] text-ink cursor-pointer'
            : 'border-transparent text-ink-muted hover:text-ink cursor-pointer'
      }`}
    >
      {label}
    </button>
  )
}

export function PageTabs({ title, active, backOnly, backPath, onBack, extraTabs }: PageTabsProps) {
  const navigate = useNavigate()
  const location = useLocation()
  const pages = backOnly ? [] : SIMULATION_PAGES
  const hasTabs = pages.length > 0 || (extraTabs?.length ?? 0) > 0

  return (
    <div className="flex items-center gap-1.5 px-6 border-b border-line bg-base shrink-0 min-h-[48px]">
      <button
        type="button"
        onClick={() => (onBack ? onBack() : navigate(backPath))}
        className="mr-3 flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-line bg-card text-[12px] text-ink-soft cursor-pointer hover:border-line-strong hover:text-ink transition-colors"
      >
        <span aria-hidden="true">←</span> Back
      </button>
      {pages.map((p) => {
        return (
          <Tab
            key={p.id}
            label={p.label}
            on={active ? active === p.id : location.pathname === p.path}
            onClick={() => navigate(p.path)}
          />
        )
      })}
      {extraTabs?.map((t) => (
        <Tab key={t.id} label={t.label} on={t.active} onClick={t.onClick} />
      ))}
      {title && !hasTabs && (
        <span className="font-display text-[15px] font-semibold text-ink truncate">{title}</span>
      )}
    </div>
  )
}
