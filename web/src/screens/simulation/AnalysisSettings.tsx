import type { ReactNode } from 'react'
import { useStore } from '../../state/session'
import { LigandResnamePicker } from './tools/LigandResnamePicker'

const fileName = (p?: string | null) => (p ? (p.split('/').pop() ?? p) : '')

function Row({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-6 items-start py-4 border-t border-line first:border-t-0 first:pt-0">
      <div>
        <div className="text-[13px] font-semibold text-ink">{title}</div>
        <p className="mt-1 text-[12px] leading-relaxed text-ink-muted">{hint}</p>
      </div>
      <div className="pt-0.5">{children}</div>
    </div>
  )
}

/**
 * Analysis settings: the session-wide values every analysis tool reads
 * (stride and ligand residue name), plus what is loaded.
 */
export function AnalysisSettings({ onOpenAssistant }: { onOpenAssistant: () => void }) {
  const { session, setSession, trajInfo } = useStore()
  if (!session) return null

  return (
    <div className="max-w-[760px] flex flex-col gap-4">
      <div className="rounded-2xl border border-line bg-panel px-6 py-5">
        <Row
          title="Stride"
          hint="Read every Nth frame. Higher is faster and coarser; 1 uses every frame. Tools and the master summary use it unless their own settings change it."
        >
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Lower stride"
              disabled={session.stride <= 1}
              onClick={() => setSession({ ...session, stride: Math.max(1, session.stride - 1) })}
              className="h-8 w-8 rounded-full border border-line bg-card text-ink-soft hover:border-line-strong disabled:opacity-40"
            >
              −
            </button>
            <input
              type="number"
              min={1}
              aria-label="Stride"
              value={session.stride}
              onChange={(e) =>
                setSession({
                  ...session,
                  stride: Math.max(1, Number.parseInt(e.target.value, 10) || 1),
                })
              }
              className="w-20 px-2 py-1.5 text-center text-[13px] border border-line rounded-lg bg-card text-ink outline-none font-mono"
            />
            <button
              type="button"
              aria-label="Raise stride"
              onClick={() => setSession({ ...session, stride: session.stride + 1 })}
              className="h-8 w-8 rounded-full border border-line bg-card text-ink-soft hover:border-line-strong"
            >
              +
            </button>
            {trajInfo && trajInfo.nFrames > 0 && (
              <span className="ml-2 text-[12px] text-ink-faint">
                {Math.ceil(trajInfo.nFrames / session.stride)} of {trajInfo.nFrames} frames
              </span>
            )}
          </div>
        </Row>
        <Row
          title="Ligand residue"
          hint="The residue name every ligand tool uses (Interaction Map, Valence Check, ligand RMSD and the rest)."
        >
          <LigandResnamePicker showMissingNote />
        </Row>
        <Row
          title="Loaded files"
          hint="Change them from Back, on the load page. Loading new files resets results."
        >
          <div className="flex flex-col gap-1.5 font-mono text-[12px] text-ink-soft min-w-0">
            <span className="truncate" title={session.pdbPath}>
              {fileName(session.pdbPath)}
            </span>
            {session.dcdPath && (
              <span className="truncate" title={session.dcdPath}>
                {fileName(session.dcdPath)}
              </span>
            )}
            <span className="font-sans text-ink-faint">
              Frames aligned to frame 0: {session.align ? 'yes' : 'no'}
            </span>
          </div>
        </Row>
        <Row
          title="Assistant model"
          hint="How can I help? can run with no model, a small local model, or a provider you choose."
        >
          <button
            type="button"
            onClick={onOpenAssistant}
            className="px-3 py-1.5 rounded-full border border-line bg-card text-[12px] text-ink-soft hover:border-cyan hover:text-cyan"
          >
            Choose it in How can I help? →
          </button>
        </Row>
      </div>
    </div>
  )
}
