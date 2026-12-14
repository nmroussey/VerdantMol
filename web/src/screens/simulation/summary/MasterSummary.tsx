import { useEffect, useRef, useState } from 'react'
import { FileBrowser } from '../../../files/FileBrowser'
import {
  type SummaryCheck,
  type SummaryItemState,
  type SummaryProgress,
  type SummaryResult,
  summary,
  tasks,
} from '../../../services/api'
import { type Session, useStore } from '../../../state/session'
import { Button } from '../../../ui/Button'
import { unavailable } from './availability'
import { FORMS, type FormCtx, type Values } from './forms'

interface Analysis {
  id: string
  label: string
  group: string
}

const fieldCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-leaf'
const card = 'bg-card border border-line rounded-xl p-4 mb-4'
const stepTitle = 'text-[13px] font-semibold text-ink mb-1'

const timestamp = () => {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `VerdantMol_summary_${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
}

const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

/**
 * Create master summary file: tick analyses, set each one's parameters, pick
 * where the output goes, then run them all as one background task. The
 * result is one PDF with a section per analysis, plus optional CSV / PNG files.
 */
export function MasterSummary({ session }: { session: Session; stride: number }) {
  const info = useStore((s) => s.trajInfo)
  const ctx: FormCtx = { session, info }
  const [analyses, setAnalyses] = useState<Analysis[]>([])
  const [picked, setPicked] = useState<string[]>([])
  const [values, setValues] = useState<Record<string, Values>>({})
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [outDir, setOutDir] = useState('')
  const [folder, setFolder] = useState(timestamp)
  const [saveCsv, setSaveCsv] = useState(false)
  const [savePng, setSavePng] = useState(false)
  const [browsing, setBrowsing] = useState(false)
  const [check, setCheck] = useState<SummaryCheck | null>(null)
  const [running, setRunning] = useState(false)
  const [progress, setProgress] = useState<SummaryProgress | null>(null)
  const [result, setResult] = useState<SummaryResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    summary
      .analyses()
      .then((r) => {
        setAnalyses(r.analyses)
        setOutDir((d) => d || r.default_output_dir)
      })
      .catch((e) => {
        const text = e instanceof Error ? e.message : String(e)
        // An API started before this tool existed answers 404 here.
        setError(
          /not found/i.test(text)
            ? 'The analysis server is older than this page and has no master summary yet. Stop VerdantMol (Ctrl-C) and run ./start.sh again, then reload.'
            : text,
        )
      })
    return () => {
      alive.current = false
    }
  }, [])

  const why = (id: string) => unavailable(id, info, Boolean(session.dcdPath))
  const valuesFor = (id: string) => values[id] ?? FORMS[id]?.defaults(ctx) ?? {}
  const toggle = (id: string) => {
    setCheck(null)
    if (picked.includes(id)) {
      setPicked((p) => p.filter((x) => x !== id))
      return
    }
    // Keep the PDF in the same order as the tool list.
    setPicked((p) => analyses.map((a) => a.id).filter((x) => x === id || p.includes(x)))
    setValues((v) => (v[id] ? v : { ...v, [id]: FORMS[id]?.defaults(ctx) ?? {} }))
    setOpen((o) => new Set(o).add(id))
  }
  const usable = analyses.filter((a) => !why(a.id))
  const groups = [...new Set(analyses.map((a) => a.group))]

  // Tick the analyses the "How can I help?" assistant suggested.
  const toolRequest = useStore((s) => s.toolRequest)
  const clearToolRequest = useStore((s) => s.clearToolRequest)
  // biome-ignore lint/correctness/useExhaustiveDependencies: apply each request once, when the list is known
  useEffect(() => {
    const wanted = toolRequest?.summaryPicks
    if (!wanted || !analyses.length) return
    const ids = analyses.map((a) => a.id).filter((id) => wanted.includes(id) && !why(id))
    setCheck(null)
    setPicked((p) => analyses.map((a) => a.id).filter((x) => ids.includes(x) || p.includes(x)))
    setValues((v) => {
      const next = { ...v }
      for (const id of ids) next[id] ??= FORMS[id]?.defaults(ctx) ?? {}
      return next
    })
    setOpen((o) => new Set([...o, ...ids]))
    clearToolRequest()
  }, [toolRequest, analyses])

  const body = () => ({
    pdb_path: session.pdbPath,
    dcd_path: session.dcdPath ?? null,
    stride: session.stride,
    ligand: session.ligName ?? '',
    analyses: picked.map((id) => ({
      tool: id,
      params: FORMS[id]?.toParams(valuesFor(id), ctx) ?? {},
    })),
    output_dir: outDir.trim(),
    folder_name: folder.trim(),
    save_csv: saveCsv,
    save_png: savePng,
  })

  const go = async () => {
    setError(null)
    setResult(null)
    setProgress(null)
    try {
      const params = body()
      const c = await summary.check(params)
      setCheck(c)
      if (Object.keys(c.problems).length || c.folder_problem) {
        setOpen((o) => new Set([...o, ...Object.keys(c.problems)]))
        return
      }
      setRunning(true)
      const { id } = await tasks.start('master_summary', params)
      for (let wait = 500; ; wait = Math.min(2000, Math.round(wait * 1.3))) {
        await pause(wait)
        if (!alive.current) return
        const st = await tasks.state<SummaryResult>(id)
        if (st.progress) setProgress(st.progress as unknown as SummaryProgress)
        if (st.state === 'succeeded') {
          setResult(st.result ?? null)
          setFolder(timestamp()) // a second run gets its own folder
          break
        }
        if (st.state === 'failed') throw new Error(st.error || 'The master summary failed.')
      }
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (alive.current) setRunning(false)
    }
  }

  const items: SummaryItemState[] = result?.items ?? progress?.items ?? []

  return (
    <div>
      <p className="text-xs text-ink-muted mb-[14px] max-w-[760px]">
        Run several analyses in one go. Tick the ones you want, set each one's parameters, choose
        where to save, and VerdantMol runs them one after another and gathers every chart into one
        PDF, with a section per analysis. If one analysis fails, the others still run and the PDF
        says what went wrong.
      </p>

      {/* ── 1. choose ─────────────────────────────────────────────── */}
      <div className={card}>
        <div className="flex items-center justify-between">
          <div className={stepTitle}>1 · Choose analyses</div>
          <div className="flex gap-3 text-[12px]">
            <button
              type="button"
              className="bg-transparent border-0 p-0 text-leaf"
              onClick={() => {
                for (const a of usable) if (!picked.includes(a.id)) toggle(a.id)
              }}
            >
              Select all available
            </button>
            <button
              type="button"
              className="bg-transparent border-0 p-0 text-ink-muted"
              onClick={() => setPicked([])}
            >
              Clear
            </button>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-4 mt-2">
          {groups.map((g) => (
            <div key={g}>
              <div className="text-[10px] font-semibold text-[#2a686f] mb-1">{g}</div>
              {analyses
                .filter((a) => a.group === g)
                .map((a) => {
                  const reason = why(a.id)
                  return (
                    <label
                      key={a.id}
                      title={reason ?? undefined}
                      className={`flex items-center gap-2 py-[3px] text-[13px] ${
                        reason ? 'text-ink-dim opacity-60' : 'text-[#cbcdd3]'
                      }`}
                    >
                      <input
                        type="checkbox"
                        disabled={Boolean(reason)}
                        checked={picked.includes(a.id)}
                        onChange={() => toggle(a.id)}
                      />
                      {a.label}
                    </label>
                  )
                })}
            </div>
          ))}
        </div>
      </div>

      {/* ── 2. parameters ─────────────────────────────────────────── */}
      {picked.length > 0 && (
        <div className={card}>
          <div className={stepTitle}>2 · Parameters</div>
          <div className="text-[11px] text-ink-faint mb-3">
            Every analysis uses the session's files, stride ({session.stride}) and ligand (
            {session.ligName || 'none'}) unless its own settings say otherwise.
          </div>
          {picked.map((id) => {
            const a = analyses.find((x) => x.id === id)
            const spec = FORMS[id]
            const problem = check?.problems[id]
            const isOpen = open.has(id)
            return (
              <div key={id} className="border-t border-line py-2.5">
                <button
                  type="button"
                  onClick={() =>
                    setOpen((o) => {
                      const next = new Set(o)
                      next.has(id) ? next.delete(id) : next.add(id)
                      return next
                    })
                  }
                  className="bg-transparent border-0 p-0 text-[13px] font-semibold text-ink"
                >
                  {isOpen ? '▾' : '▸'} {a?.label ?? id}
                  {!spec?.Form && (
                    <span className="ml-2 font-normal text-ink-faint text-[11px]">no settings</span>
                  )}
                </button>
                {isOpen && (
                  <div className="mt-2 ml-4 flex flex-col gap-2">
                    {spec?.Form && (
                      <spec.Form
                        v={valuesFor(id)}
                        set={(patch) => {
                          setCheck(null)
                          setValues((v) => ({ ...v, [id]: { ...valuesFor(id), ...patch } }))
                        }}
                        ctx={ctx}
                      />
                    )}
                    {spec?.note && <div className="text-[11px] text-ink-faint">{spec.note}</div>}
                  </div>
                )}
                {problem && <div className="mt-1.5 ml-4 text-[12px] text-alert-ink">{problem}</div>}
              </div>
            )
          })}
        </div>
      )}

      {/* ── 3. output ─────────────────────────────────────────────── */}
      <div className={card}>
        <div className={stepTitle}>3 · Output</div>
        <div className="flex flex-col gap-2.5 mt-2">
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Save in
            <div className="flex gap-2">
              <input
                value={outDir}
                onChange={(e) => {
                  setCheck(null)
                  setOutDir(e.target.value)
                }}
                className={`${fieldCls} font-mono w-[460px]`}
              />
              <Button variant="secondary" size="sm" onClick={() => setBrowsing((b) => !b)}>
                {browsing ? 'Done' : 'Browse…'}
              </Button>
            </div>
          </label>
          {browsing && (
            <div className="h-[300px] max-w-[620px]">
              <FileBrowser
                startPath={outDir}
                fileExts={[]}
                onFile={() => {}}
                onFolder={(p) => {
                  setCheck(null)
                  setOutDir(p)
                }}
                folderPath={outDir}
              />
            </div>
          )}
          <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
            Folder name
            <div className="flex gap-2 items-center">
              <input
                value={folder}
                onChange={(e) => {
                  setCheck(null)
                  setFolder(e.target.value)
                }}
                className={`${fieldCls} font-mono w-[360px]`}
              />
              <button
                type="button"
                onClick={() => setFolder(timestamp())}
                className="bg-transparent border-0 p-0 text-[12px] text-leaf"
              >
                ↻ New timestamp
              </button>
            </div>
          </label>
          <label className="flex items-center gap-2 text-xs text-ink-soft">
            <input
              type="checkbox"
              checked={saveCsv}
              onChange={(e) => setSaveCsv(e.target.checked)}
            />
            Also save the data as CSV files
          </label>
          <label className="flex items-center gap-2 text-xs text-ink-soft">
            <input
              type="checkbox"
              checked={savePng}
              onChange={(e) => setSavePng(e.target.checked)}
            />
            Also save every chart as its own PNG
          </label>
          <div className="text-[11px] text-ink-faint font-mono break-all">
            {(outDir || '…').replace(/\/$/, '')}/{folder || '…'}/{folder || '…'}.pdf
            {saveCsv && (
              <div>
                {(outDir || '…').replace(/\/$/, '')}/{folder || '…'}/csv/
              </div>
            )}
            {savePng && (
              <div>
                {(outDir || '…').replace(/\/$/, '')}/{folder || '…'}/png/
              </div>
            )}
          </div>
          {check?.folder_problem && (
            <div className="text-[12px] text-alert-ink">{check.folder_problem}</div>
          )}
        </div>
      </div>

      <Button onClick={() => void go()} disabled={running || picked.length === 0}>
        {running ? 'Running…' : `▶ Create master summary (${picked.length})`}
      </Button>
      {check && Object.keys(check.problems).length > 0 && (
        <div className="mt-2 text-[12px] text-alert-ink">
          Fix the settings marked in red above, then run again.
        </div>
      )}
      {error && (
        <div className="my-3 rounded-lg border border-[#5a2626] bg-alert-wash px-3 py-2 text-[12px] text-alert-ink whitespace-pre-wrap">
          {error}
        </div>
      )}

      {/* ── progress and result ───────────────────────────────────── */}
      {(running || result) && items.length > 0 && (
        <div className={`${card} mt-4`}>
          <div className={stepTitle}>Progress</div>
          {running && (
            <div className="text-[11px] text-ink-faint mb-2">
              You can switch tools; it keeps running.
            </div>
          )}
          <div className="flex flex-col gap-1 mt-1">
            {items.map((it) => (
              <div key={it.tool} className="flex items-start gap-2 text-[12px]">
                <span className="w-4 shrink-0 text-center">
                  {it.state === 'running' ? (
                    <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-leaf border-t-transparent" />
                  ) : it.state === 'done' ? (
                    <span className="text-fern-ink">✓</span>
                  ) : it.state === 'failed' ? (
                    <span className="text-alert-ink">✗</span>
                  ) : (
                    <span className="text-ink-dim">○</span>
                  )}
                </span>
                <span className={it.state === 'queued' ? 'text-ink-faint' : 'text-ink-soft'}>
                  {it.label}
                </span>
                <span className="text-ink-faint">
                  {it.state === 'done' &&
                    `${it.n_charts} chart${it.n_charts === 1 ? '' : 's'} · ${it.seconds}s`}
                  {it.state === 'running' && 'running…'}
                </span>
                {it.error && <span className="text-alert-ink">{it.error}</span>}
              </div>
            ))}
            {progress?.stage === 'pdf' && running && (
              <div className="flex items-center gap-2 text-[12px] text-ink-soft">
                <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-leaf border-t-transparent" />
                Writing the PDF…
              </div>
            )}
          </div>
        </div>
      )}

      {result && (
        <div
          className={`rounded-lg border px-3 py-3 text-[12px] ${
            result.n_failed
              ? 'border-[#6b5a2a] bg-amber-wash text-amber-ink'
              : 'border-fern-edge/50 bg-fern-wash text-fern-ink'
          }`}
        >
          <div className="font-semibold mb-1">
            Master summary ready · {result.pages} pages
            {result.n_failed > 0 &&
              ` · ${result.n_failed} analysis${result.n_failed === 1 ? '' : 'es'} failed (noted in the PDF)`}
          </div>
          <div className="font-mono text-[11px] break-all mb-2 text-ink-soft">{result.pdf}</div>
          <div className="flex gap-2">
            <a
              href={summary.fileUrl(result.pdf)}
              target="_blank"
              rel="noreferrer"
              className="px-[14px] py-[7px] text-[13px] rounded-lg bg-forest text-white no-underline"
            >
              ↓ Open PDF
            </a>
            <Button variant="secondary" onClick={() => void summary.reveal(result.folder)}>
              Show folder
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
