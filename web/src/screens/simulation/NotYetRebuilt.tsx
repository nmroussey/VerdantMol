/** Placeholder for a part of the app that a later rewrite wave brings back. */
export function NotYetRebuilt({ what, wave }: { what: string; wave: number }) {
  return (
    <div className="max-w-[620px] bg-panel border border-field rounded-xl p-5 text-[13px] text-text-2">
      <div className="font-display text-[15px] font-semibold text-text mb-1.5">{what}</div>
      This part of VerdantMol is being rewritten and returns in wave {wave} of the rebuild. The rest
      of the app works as usual.
    </div>
  )
}
