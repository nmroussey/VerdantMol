import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useBackgroundTask } from '../../../hooks/useBackgroundTask'
import {
  type AssistantAnswer,
  type AssistantFacts,
  type AssistantProvider,
  type AssistantSettings,
  assistant,
  tasks,
} from '../../../services/api'
import { type LoadedSystem, type Session, useStore } from '../../../state/session'
import { Button } from '../../../ui/Button'

const card = 'bg-card border border-line rounded-xl p-4 mb-4'
const fieldCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-leaf'
const note = 'text-[12px] text-ink-muted'

const PROVIDERS: { id: AssistantProvider; label: string; blurb: string }[] = [
  {
    id: 'rules',
    label: 'Built-in rules',
    blurb: 'No AI. Matches your words to tools. Nothing to install.',
  },
  {
    id: 'local',
    label: 'Local AI model',
    blurb: 'Gemma, on this computer. One download, then offline.',
  },
  {
    id: 'openai_compatible',
    label: 'Your own model server',
    blurb: 'Ollama, Docker Model Runner, LM Studio… (OpenAI-compatible address).',
  },
  { id: 'anthropic', label: 'Claude (API key)', blurb: 'Anthropic, with your own API key.' },
  { id: 'gemini', label: 'Gemini (API key)', blurb: 'Google, with your own (free) API key.' },
]

const EXAMPLES = [
  'I have a protein-ligand trajectory. What should I run first?',
  'Is my simulation stable?',
  'Does the ligand stay in the pocket?',
  'Which parts of the protein are flexible?',
]

const PAGE: Record<string, string> = {
  viewer: '/simulation/viewer',
  macro: '/simulation/macro',
  ligand: '/simulation/ligand',
  md: '/md',
  convert: '/convert',
}

const gb = (bytes: number) => `${(bytes / 1e9).toFixed(2)} GB`

export function factsFrom(info: LoadedSystem | null, session: Session): AssistantFacts | null {
  if (!info) return null
  const s = info.summary
  return {
    loaded: true,
    protein_residues: s.protein_residues,
    nucleic_residues: s.nucleic_residues,
    ligands: info.ligResnames,
    water_residues: s.water_residues,
    ions: s.ions.reduce((n, i) => n + i.count, 0),
    n_frames: session.dcdPath ? Math.max(info.nFrames, s.n_frames) : 1,
  }
}

/**
 * "How can I help?": the user describes their goal and gets suggestions of
 * which VerdantMol tools fit it and the loaded system. Suggestions only:
 * nothing runs until the user opens a tool and presses its own Run button.
 */
export function HowCanIHelp({ session }: { session: Session; stride: number }) {
  const info = useStore((s) => s.trajInfo)
  const requestTool = useStore((s) => s.requestTool)
  const navigate = useNavigate()
  const facts = factsFrom(info, session)
  const [settings, setSettings] = useState<AssistantSettings | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [showSent, setShowSent] = useState(false)
  const [sent, setSent] = useState<{ system: string; user: string } | null>(null)
  const ask = useBackgroundTask<AssistantAnswer>()
  const [elapsed, setElapsed] = useState(0)

  const refresh = () =>
    assistant
      .settings()
      .then(setSettings)
      .catch((e) => {
        const text = e instanceof Error ? e.message : String(e)
        setLoadError(
          /not found/i.test(text)
            ? 'The analysis server is older than this page. Stop VerdantMol (Ctrl-C), run ./start.sh again, then reload.'
            : text,
        )
      })

  // biome-ignore lint/correctness/useExhaustiveDependencies: load once
  useEffect(() => {
    void refresh()
  }, [])

  useEffect(() => {
    if (!ask.running) return
    const t0 = Date.now()
    setElapsed(0)
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [ask.running])

  if (loadError) return <div className={`${card} text-alert-ink text-[13px]`}>{loadError}</div>
  if (!settings) return <div className={note}>Loading…</div>

  const provider = settings.provider
  const leaves = settings.leaves_machine[provider]
  const ready = providerReady(settings)
  const choose = async (p: AssistantProvider) => setSettings(await assistant.save({ provider: p }))

  const submit = () => {
    const q = question.trim()
    if (!q || ask.running) return
    void ask.run(
      'assistant_ask',
      { question: q, facts, provider },
      { label: 'The assistant', clearResult: true },
    )
  }

  const open = (tool: string, place: string) => {
    if (place === 'analysis') requestTool(tool)
    else navigate(PAGE[place] ?? '/simulation/analysis')
  }
  const result = ask.result
  const summaryPicks = result?.suggestions.filter((s) => s.in_summary).map((s) => s.tool) ?? []

  return (
    <div className="max-w-[860px]">
      <p className="text-[13px] text-ink-soft mb-3">
        Describe what you want to learn from your simulation and get suggestions of which tools to
        use. The assistant only suggests: nothing runs until you open a tool and press its own Run
        button.
      </p>

      <div className={card}>
        <div className="text-[13px] font-semibold text-ink mb-2">Who answers</div>
        <div className="flex flex-wrap gap-2 mb-3">
          {PROVIDERS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => void choose(p.id)}
              title={p.blurb}
              className={`px-3 py-[6px] rounded-lg border text-[12px] ${
                p.id === provider
                  ? 'bg-fern-wash text-fern-ink border-fern-edge font-semibold'
                  : 'bg-transparent text-ink-soft border-line hover:border-line-strong'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className={`${note} mb-2`}>{PROVIDERS.find((p) => p.id === provider)?.blurb}</div>
        <PrivacyLine leaves={leaves} provider={provider} />
        {provider === 'local' && (
          <LocalModel settings={settings} onChange={setSettings} refresh={refresh} />
        )}
        {provider === 'openai_compatible' && (
          <OwnServer settings={settings} onChange={setSettings} />
        )}
        {provider === 'anthropic' && (
          <KeyForm kind="anthropic" settings={settings} onChange={setSettings} />
        )}
        {provider === 'gemini' && (
          <KeyForm kind="gemini" settings={settings} onChange={setSettings} />
        )}
      </div>

      <div className={card}>
        <div className="text-[13px] font-semibold text-ink mb-1">Your question</div>
        <div className={`${note} mb-2`}>
          The assistant also knows what is loaded:{' '}
          <span className="text-ink-soft">{describeFacts(facts)}</span>
        </div>
        <textarea
          value={question}
          maxLength={600}
          rows={3}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit()
          }}
          placeholder="e.g. Does the ligand stay bound, and which residues hold it?"
          className={`${fieldCls} w-full text-[13px] resize-y`}
        />
        <div className="flex flex-wrap gap-1.5 mt-2 mb-3">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setQuestion(ex)}
              className="px-2 py-[3px] rounded-md border border-line text-[11px] text-ink-muted hover:text-ink hover:border-line-strong"
            >
              {ex}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <Button onClick={submit} disabled={!question.trim() || ask.running || !ready}>
            {ask.running ? `Thinking… ${elapsed}s` : 'Ask'}
          </Button>
          {!ready && (
            <span className={note}>
              Finish setting up “{PROVIDERS.find((p) => p.id === provider)?.label}” above first.
            </span>
          )}
          {ready && leaves && (
            <button
              type="button"
              className="text-[12px] text-leaf bg-transparent border-0 p-0"
              onClick={async () => {
                setShowSent((v) => !v)
                setSent(await assistant.preview(question, facts))
              }}
            >
              {showSent ? 'Hide' : 'See exactly what will be sent'}
            </button>
          )}
          {ask.running && provider === 'local' && (
            <span className={note}>
              The local model usually takes about 20 s (longer the first time).
            </span>
          )}
        </div>
        {showSent && sent && (
          <pre className="mt-3 max-h-[260px] overflow-auto rounded-lg bg-base border border-line p-3 text-[11px] text-ink-muted whitespace-pre-wrap">
            {sent.system}
            {'\n\n'}
            {sent.user}
          </pre>
        )}
        {ask.error && (
          <div className="mt-3 text-[13px] text-alert-ink">
            {ask.error}{' '}
            {provider !== 'rules' && (
              <button
                type="button"
                className="text-leaf bg-transparent border-0 p-0"
                onClick={() =>
                  void ask.run(
                    'assistant_ask',
                    { question: question.trim(), facts, provider: 'rules' },
                    {
                      clearResult: true,
                    },
                  )
                }
              >
                Try the built-in rules instead
              </button>
            )}
          </div>
        )}
      </div>

      {result && (
        <div className={card}>
          <div className="flex items-center gap-2 mb-2 flex-wrap">
            <span
              className={`px-2 py-px rounded text-[11px] font-semibold ${
                result.provider === 'rules'
                  ? 'bg-card-raised text-ink-soft'
                  : 'bg-amber-wash text-amber-ink'
              }`}
            >
              {result.provider === 'rules'
                ? 'Rule-based suggestion'
                : 'AI suggestion: may be wrong'}
            </span>
            <span className={note}>
              {result.provider_label} · {result.seconds} s ·{' '}
              {result.left_machine ? 'sent off this computer' : 'answered on this computer'}
            </span>
          </div>
          {result.answer && (
            <p className="text-[13px] text-ink mb-3 whitespace-pre-wrap">{result.answer}</p>
          )}
          {result.suggestions.length === 0 && (
            <div className={note}>No tool suggestions for this question.</div>
          )}
          <div className="flex flex-col gap-2">
            {result.suggestions.map((s, i) => (
              <div
                key={s.tool}
                className="flex items-start gap-3 rounded-lg border border-line bg-base p-3"
              >
                <div className="text-[12px] font-semibold text-ink-faint w-4 pt-[2px]">{i + 1}</div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-ink">{s.label}</div>
                  <div className="text-[11px] text-ink-faint mb-1">{s.where}</div>
                  <div className="text-[12px] text-ink-soft">{s.why}</div>
                </div>
                <Button size="sm" variant="secondary" onClick={() => open(s.tool, s.place)}>
                  Open
                </Button>
              </div>
            ))}
          </div>
          {summaryPicks.length > 0 && (
            <div className="mt-3 flex items-center gap-3 flex-wrap">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => requestTool('summary', summaryPicks)}
              >
                Tick {summaryPicks.length === 1 ? 'it' : `these ${summaryPicks.length}`} in the
                master summary
              </Button>
              <span className={note}>
                Opens “Create master summary file” with them ticked; you still press Run.
              </span>
            </div>
          )}
          {result.dropped.length > 0 && (
            <div className={`${note} mt-3`}>
              Left out {result.dropped.length} suggestion{result.dropped.length > 1 ? 's' : ''} that
              named a tool VerdantMol doesn't have or that doesn't fit this system.
            </div>
          )}
          <div className={`${note} mt-3`}>
            Check each tool's own description before relying on a suggestion.
          </div>
        </div>
      )}
    </div>
  )
}

function providerReady(s: AssistantSettings): boolean {
  switch (s.provider) {
    case 'local':
      return s.local.runtime_installed && s.local.model_installed
    case 'anthropic':
      return Boolean(s.anthropic.key)
    case 'gemini':
      return Boolean(s.gemini.key)
    case 'openai_compatible':
      return Boolean(s.openai_compatible.url && s.openai_compatible.model)
    default:
      return true
  }
}

function describeFacts(f: AssistantFacts | null): string {
  if (!f) return 'nothing yet.'
  const parts: string[] = []
  if (f.protein_residues) parts.push(`protein (${f.protein_residues} residues)`)
  if (f.nucleic_residues) parts.push(`DNA/RNA (${f.nucleic_residues} residues)`)
  parts.push(f.ligands.length ? `ligand ${f.ligands.join(', ')}` : 'no ligand')
  parts.push(f.water_residues ? 'water' : 'no water')
  parts.push(f.ions ? `${f.ions} ions` : 'no ions')
  parts.push(f.n_frames > 1 ? `${f.n_frames} frames` : 'one structure')
  return `${parts.join(', ')}. No file names, paths or coordinates are shared.`
}

function PrivacyLine({ leaves, provider }: { leaves: boolean; provider: AssistantProvider }) {
  if (!leaves)
    return (
      <div className="flex items-center gap-2 text-[12px] text-fern-ink mb-2">
        <span aria-hidden="true">●</span>
        Everything stays on this computer: your question is not sent anywhere.
      </div>
    )
  const who =
    provider === 'anthropic'
      ? 'Anthropic'
      : provider === 'gemini'
        ? 'Google'
        : 'the server at that address'
  return (
    <div className="rounded-lg border border-[#6b5420] bg-amber-wash text-amber-ink text-[12px] p-2.5 mb-2">
      Your question leaves this computer: it is sent to {who}, together with the short system
      description and VerdantMol's tool list (no files, paths or coordinates).
      {provider === 'gemini' &&
        " On Google's free tier, Google may use what you send to improve its products; don't include anything confidential."}
    </div>
  )
}

function LocalModel({
  settings,
  onChange,
  refresh,
}: {
  settings: AssistantSettings
  onChange: (s: AssistantSettings) => void
  refresh: () => Promise<void>
}) {
  const m = settings.local
  const [agree, setAgree] = useState(false)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)
  useEffect(
    () => () => {
      alive.current = false
    },
    [],
  )

  if (!m.runtime_installed)
    return (
      <div className="text-[12px] text-ink-soft mt-2">
        The local AI runtime is not installed (it is optional and takes a few minutes to build).
        Stop VerdantMol with Ctrl-C and start it once with:
        <pre className="my-2 rounded-md bg-base border border-line px-3 py-2 font-mono text-[12px] text-ink">
          VERDANTMOL_ASSISTANT=1 ./start.sh
        </pre>
        Later runs of <span className="font-mono">./start.sh</span> keep it. Then come back here to
        download the model.
      </div>
    )

  if (m.model_installed)
    return (
      <div className="flex items-center gap-3 text-[12px] text-ink-soft mt-2 flex-wrap">
        <span className="text-fern-ink">Ready: {m.name}</span>
        <span className="text-ink-faint">
          {gb(m.size)} in {m.folder}
        </span>
        <button
          type="button"
          className="text-alert-ink bg-transparent border-0 p-0 text-[12px]"
          onClick={async () => onChange(await assistant.deleteModel())}
        >
          Delete the model
        </button>
      </div>
    )

  const start = async () => {
    setError(null)
    setProgress({ done: 0, total: m.size })
    try {
      const { id } = await tasks.start('assistant_download', {})
      for (;;) {
        await new Promise((r) => setTimeout(r, 700))
        if (!alive.current) return
        const st = await tasks.state<{ installed: boolean }>(id)
        if (st.progress) setProgress(st.progress as { done: number; total: number })
        if (st.state === 'succeeded') break
        if (st.state === 'failed') throw new Error(st.error || 'The download failed.')
      }
      await refresh()
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (alive.current) setProgress(null)
    }
  }

  return (
    <div className="mt-2 text-[12px] text-ink-soft">
      <div className="rounded-lg border border-line bg-base p-3 mb-2">
        <div className="font-semibold text-ink mb-1">{m.name}</div>
        <div>
          Download: <b>{gb(m.size)}</b> ({m.file}) from {m.source}
        </div>
        <div>
          Licence:{' '}
          <a href={m.licence_url} target="_blank" rel="noreferrer" className="text-leaf">
            {m.licence}
          </a>{' '}
          ·{' '}
          <a href={m.card_url} target="_blank" rel="noreferrer" className="text-leaf">
            model card
          </a>
        </div>
        <div>Saved to: {m.folder} (outside VerdantMol's folder; delete it any time)</div>
        <div className="text-ink-faint mt-1">
          Needs about 3 GB of free memory while answering. After the download it works offline.
        </div>
      </div>
      {progress ? (
        <div className="flex items-center gap-3">
          <div className="flex-1 h-2 rounded bg-card-raised overflow-hidden">
            <div
              className="h-full bg-forest"
              style={{ width: `${Math.min(100, (100 * progress.done) / progress.total)}%` }}
            />
          </div>
          <span className="font-mono text-[11px]">
            {gb(progress.done)} / {gb(progress.total)}
          </span>
          <Button size="sm" variant="ghost" onClick={() => void assistant.cancel()}>
            Cancel
          </Button>
        </div>
      ) : (
        <div className="flex items-center gap-3 flex-wrap">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />I
            agree to download {gb(m.size)} from Hugging Face
          </label>
          <Button size="sm" disabled={!agree} onClick={() => void start()}>
            Download the model
          </Button>
        </div>
      )}
      {error && <div className="mt-2 text-alert-ink">{error}</div>}
    </div>
  )
}

function OwnServer({
  settings,
  onChange,
}: {
  settings: AssistantSettings
  onChange: (s: AssistantSettings) => void
}) {
  const o = settings.openai_compatible
  const [url, setUrl] = useState(o.url)
  const [model, setModel] = useState(o.model)
  const [key, setKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const save = async () => {
    setError(null)
    try {
      onChange(
        await assistant.save({
          openai_url: url,
          openai_model: model,
          ...(key ? { openai_key: key } : {}),
        }),
      )
      setKey('')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }
  return (
    <div className="mt-2 grid grid-cols-[110px_1fr] gap-2 items-center text-[12px] text-ink-soft">
      <span>Address</span>
      <input className={fieldCls} value={url} onChange={(e) => setUrl(e.target.value)} />
      <span>Model name</span>
      <input
        className={fieldCls}
        value={model}
        placeholder="e.g. gemma4:e2b (as your server names it)"
        onChange={(e) => setModel(e.target.value)}
      />
      <span>Key (optional)</span>
      <input
        className={fieldCls}
        type="password"
        value={key}
        placeholder={o.key ? `saved (${o.key})` : 'only if your server needs one'}
        onChange={(e) => setKey(e.target.value)}
      />
      <span />
      <div className="flex items-center gap-3">
        <Button size="sm" onClick={() => void save()}>
          Save
        </Button>
        <span className="text-ink-faint">
          Ollama: http://localhost:11434/v1 · Docker Model Runner: http://localhost:12434/engines/v1
        </span>
      </div>
      {error && <div className="col-span-2 text-alert-ink">{error}</div>}
    </div>
  )
}

function KeyForm({
  kind,
  settings,
  onChange,
}: {
  kind: 'anthropic' | 'gemini'
  settings: AssistantSettings
  onChange: (s: AssistantSettings) => void
}) {
  const saved = settings[kind]
  const [key, setKey] = useState('')
  const [model, setModel] = useState(saved.model)
  const [error, setError] = useState<string | null>(null)
  const link =
    kind === 'anthropic'
      ? {
          href: 'https://console.anthropic.com/settings/keys',
          text: 'Create a key in the Anthropic Console',
        }
      : { href: 'https://aistudio.google.com/apikey', text: 'Get a free key in Google AI Studio' }
  const save = async (update: Record<string, string>) => {
    setError(null)
    try {
      onChange(await assistant.save(update))
      setKey('')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }
  return (
    <div className="mt-2 grid grid-cols-[110px_1fr] gap-2 items-center text-[12px] text-ink-soft">
      <span>API key</span>
      <input
        className={fieldCls}
        type="password"
        autoComplete="off"
        value={key}
        placeholder={saved.key ? `saved (${saved.key})` : 'paste your key'}
        onChange={(e) => setKey(e.target.value)}
      />
      <span>Model</span>
      <input className={fieldCls} value={model} onChange={(e) => setModel(e.target.value)} />
      <span />
      <div className="flex items-center gap-3 flex-wrap">
        <Button
          size="sm"
          onClick={() =>
            void save({ [`${kind}_model`]: model, ...(key ? { [`${kind}_key`]: key } : {}) })
          }
        >
          Save
        </Button>
        {saved.key && (
          <button
            type="button"
            className="text-alert-ink bg-transparent border-0 p-0 text-[12px]"
            onClick={() => void save({ [`${kind}_key`]: '' })}
          >
            Remove the saved key
          </button>
        )}
        <a href={link.href} target="_blank" rel="noreferrer" className="text-leaf">
          {link.text}
        </a>
      </div>
      <div className="col-span-2 text-ink-faint">
        The key is saved only on this computer, in {settings.config_file} (readable by you only),
        and is never shown again in full.
      </div>
      {error && <div className="col-span-2 text-alert-ink">{error}</div>}
    </div>
  )
}
