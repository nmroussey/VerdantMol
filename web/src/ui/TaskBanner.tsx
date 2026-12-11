export interface TaskBannerProps {
  running: boolean
  error: string | null
  done: boolean
  label: string
}

/** One-line status for a background task: computing, finished or failed. */
export function TaskBanner({ running, error, done, label }: TaskBannerProps) {
  if (running) {
    return (
      <div className="my-3 flex items-center gap-2 rounded-lg border border-border bg-panel px-3 py-2 text-[12px] text-text-2">
        <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-leaf border-t-transparent" />
        Computing {label}… You can switch tools; it keeps running.
      </div>
    )
  }
  if (error) {
    return (
      <div className="my-3 rounded-lg border border-[#5a2626] bg-danger px-3 py-2 text-[12px] text-danger-text whitespace-pre-wrap">
        {error}
      </div>
    )
  }
  if (done) {
    return (
      <div className="my-3 rounded-lg border border-mint-border/50 bg-mint px-3 py-2 text-[12px] text-mint-text">
        {label} finished. Result is ready below.
      </div>
    )
  }
  return null
}
