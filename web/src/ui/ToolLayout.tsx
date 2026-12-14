import type { ReactNode } from 'react'

/**
 * Shared shape of an analysis tool: what it answers and its settings in a
 * narrow panel on the left, results on the right.
 */
export function ToolLayout({
  about,
  inputs,
  hasResult,
  children,
}: {
  about: ReactNode
  inputs: ReactNode
  hasResult: boolean
  children: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-start gap-5">
      <aside className="w-full shrink-0 flex flex-col gap-3.5 rounded-2xl border border-line bg-panel p-4 lg:w-[290px]">
        <p className="m-0 text-xs leading-relaxed text-ink-muted">{about}</p>
        {inputs}
      </aside>
      <div className="min-w-0 flex-1 basis-[360px]">
        {children}
        {!hasResult && (
          <div className="rounded-2xl border border-dashed border-line px-5 py-10 text-center text-xs text-ink-faint">
            Set things up on the left, then press Run. Charts and files appear here.
          </div>
        )}
      </div>
    </div>
  )
}
