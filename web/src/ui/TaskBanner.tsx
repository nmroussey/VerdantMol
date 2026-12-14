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
      <div className="my-3 flex items-center gap-2 rounded-lg border border-line bg-panel px-3 py-2 text-[12px] text-ink-soft">
        <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-leaf border-t-transparent" />
        Computing {label}… You can switch tools; it keeps running.
      </div>
    )
  }
  if (error) {
    return (
      <div className="my-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink whitespace-pre-wrap">
        {error}
      </div>
    )
  }
  if (done) {
    return (
      <div className="my-3 rounded-lg border border-fern-edge/50 bg-fern-wash px-3 py-2 text-[12px] text-fern-ink">
        {label} finished. Result is ready below.
      </div>
    )
  }
  return null
}
