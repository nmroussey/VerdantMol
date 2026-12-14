import { type ComponentType, useEffect, useState } from 'react'
import { PageFrame } from '../../shell/PageFrame'
import { type Session, useStore } from '../../state/session'
import { HowGenerated } from '../../ui/HowGenerated'
import { AnalysisSettings } from './AnalysisSettings'
import { HowCanIHelp } from './assistant/HowCanIHelp'
import { LigandPage } from './LigandPage'
import { MacroPage } from './MacroPage'
import { NotYetRebuilt } from './NotYetRebuilt'
import { fits, NEEDS_MESSAGE, type Needs } from './summary/availability'
import { MasterSummary } from './summary/MasterSummary'
import { ContactMapTab } from './tools/ContactMapTab'
import { IonRdfTab } from './tools/IonRdfTab'
import { useAutoResolveLigand } from './tools/LigandResnamePicker'
import { RamachandranTab } from './tools/RamachandranTab'
import { ComTool, RgTool, RmsdTool, RmsfTool, SasaTool } from './tools/StabilityTools'
import {
  AngleTool,
  ChiTool,
  ClusteringTool,
  DihedralTool,
  DsspTool,
  InteractionMapTool,
  NativeContactsTool,
  PhiPsiTool,
  PkaTrajectoryTool,
  ValenceTool,
} from './tools/StructureTools'

type ToolPanel = ComponentType<{ session: Session; stride: number }>

interface ToolEntry {
  id: string
  label: string
  needs?: Needs
  /** The working panel, or the rebuild wave that brings it back. */
  panel: ToolPanel | { wave: number }
  /** The panel draws its own "?" script button. */
  ownHelp?: boolean
}

/** The three entries of the left column. Settings has its own page below. */
const WORKSPACE: { id: string; label: string; hint: string; glyph: string }[] = [
  {
    id: 'assistant',
    label: 'How can I help?',
    hint: 'Ask which tools fit',
    glyph: '✦',
  },
  {
    id: 'summary',
    label: 'Create master summary file',
    hint: 'Every chart in one PDF',
    glyph: '▤',
  },
  { id: 'settings', label: 'Settings', hint: 'Stride, ligand, files', glyph: '⚙' },
]

const WORKSPACE_PANELS: Record<string, ToolPanel> = {
  assistant: HowCanIHelp,
  summary: MasterSummary,
}

/** Analysis categories, shown as tabs across the top of the page. */
const CATEGORIES: { group: string; blurb?: string; tools: ToolEntry[] }[] = [
  {
    group: 'Motion',
    tools: [
      { id: 'rmsd', label: 'RMSD', panel: RmsdTool },
      { id: 'rmsf', label: 'RMSF', panel: RmsfTool },
      { id: 'cluster', label: 'Clustering', panel: ClusteringTool },
    ],
  },
  {
    group: 'Shape',
    tools: [
      { id: 'rg', label: 'Radius of Gyration', panel: RgTool },
      { id: 'sasa', label: 'SASA', panel: SasaTool },
      { id: 'com', label: 'COM Distance', panel: ComTool },
    ],
  },
  {
    group: 'Torsions',
    tools: [
      { id: 'angle', label: 'Angle', panel: AngleTool },
      { id: 'chi', label: 'Chi Analysis', needs: 'protein', panel: ChiTool },
      { id: 'dihedral', label: 'Dihedral', panel: DihedralTool },
      { id: 'dssp', label: 'DSSP', needs: 'protein', panel: DsspTool },
      { id: 'phipsi', label: 'Phi/Psi', needs: 'protein', panel: PhiPsiTool },
      { id: 'rama', label: 'Ramachandran Plot', needs: 'protein', panel: RamachandranTab },
    ],
  },
  {
    group: 'Contacts',
    tools: [
      { id: 'contacts', label: 'Contact Map', panel: ContactMapTab },
      {
        id: 'prolif',
        label: 'Interaction Map · ProLIF',
        needs: 'ligand',
        panel: InteractionMapTool,
      },
      { id: 'rdf', label: 'Ion–Water RDF', needs: 'water', panel: IonRdfTab },
      { id: 'native', label: 'Native Contacts', panel: NativeContactsTool },
    ],
  },
  {
    group: 'Chemistry',
    tools: [
      { id: 'pkatraj', label: 'pKa Trajectory', needs: 'protein', panel: PkaTrajectoryTool },
      { id: 'valence', label: 'Valence Check', needs: 'ligand', panel: ValenceTool },
    ],
  },
  // One page each, so these show a short description instead of tool chips.
  {
    group: 'Macromolecule',
    blurb: 'Sequence, mass, pI, charge, hydrophobicity, secondary structure and disulfides.',
    tools: [{ id: 'macro', label: 'Macromolecule overview', panel: MacroPage, ownHelp: true }],
  },
  {
    group: 'Ligand',
    blurb: 'Structure, properties, drug-likeness, pKa and how far the ligand moves in the run.',
    tools: [
      {
        id: 'ligand_info',
        label: 'Ligand information',
        needs: 'ligand',
        panel: LigandPage,
        ownHelp: true,
      },
    ],
  },
]

// Tools are alphabetical inside each category (by their shown name), so a
// new tool lands in order wherever it is added above.
for (const c of CATEGORIES)
  c.tools.sort((a, b) => a.label.localeCompare(b.label, 'en', { sensitivity: 'base' }))

const ALL_TOOLS = CATEGORIES.flatMap((c) => c.tools)
const groupOf = (id: string) => CATEGORIES.find((c) => c.tools.some((t) => t.id === id))?.group

/** Left-column pages and analysis tools, in one list for mounting. */
const PAGES: ToolEntry[] = [
  ...WORKSPACE.filter((w) => w.id in WORKSPACE_PANELS).map((w) => ({
    id: w.id,
    label: w.label,
    panel: WORKSPACE_PANELS[w.id],
  })),
  ...ALL_TOOLS,
]

const BADGE: Record<Needs, { text: string; cls: string }> = {
  protein: { text: 'Needs protein', cls: 'bg-amber-wash text-amber-ink' },
  ligand: { text: 'Needs ligand', cls: 'bg-iris-wash text-violet' },
  nucleic: { text: 'Needs RNA/DNA', cls: 'bg-card-raised text-ink-dim' },
  water: { text: 'Needs water', cls: 'bg-tide-wash text-tide-ink' },
}

const fileName = (p?: string | null) => (p ? (p.split('/').pop() ?? p) : '')

/**
 * Analysis tab. Categories run as tabs across the top, with the chosen
 * category's tools as chips beneath them; a left column holds the assistant,
 * the master summary and the session settings.
 */
export function AnalysisScreen({ initialTool = 'rmsd' }: { initialTool?: string }) {
  const { session, trajInfo } = useStore()
  const [current, setCurrent] = useState(initialTool)
  // The category whose tools show in the chip row. It stays put while a
  // left-column page is open, so going back is one click.
  const [category, setCategory] = useState(() => groupOf(initialTool) ?? 'Motion')
  // The tool last opened in each category, reopened when its tab is chosen.
  const [lastTool, setLastTool] = useState<Record<string, string>>({})
  // Panels stay mounted once opened, so a running job keeps going and
  // its result is there when the user comes back to the tool.
  const [opened, setOpened] = useState<Set<string>>(() => new Set([initialTool]))
  useAutoResolveLigand()
  const toolRequest = useStore((s) => s.toolRequest)
  const clearToolRequest = useStore((s) => s.clearToolRequest)

  const choose = (id: string) => {
    setCurrent(id)
    setOpened((prev) => (prev.has(id) ? prev : new Set(prev).add(id)))
    const group = groupOf(id)
    if (group) {
      setCategory(group)
      setLastTool((prev) => ({ ...prev, [group]: id }))
    }
  }

  const chooseCategory = (group: string) => {
    const tools = CATEGORIES.find((c) => c.group === group)?.tools ?? []
    const first = tools.find((t) => fits(t.needs, trajInfo)) ?? tools[0]
    choose(lastTool[group] ?? first.id)
  }

  // The assistant asked to open a tool. The master summary clears the
  // request itself once it has ticked the suggested analyses.
  // biome-ignore lint/correctness/useExhaustiveDependencies: react to new requests only
  useEffect(() => {
    if (!toolRequest) return
    if (PAGES.some((p) => p.id === toolRequest.tool)) choose(toolRequest.tool)
    if (!toolRequest.summaryPicks) clearToolRequest()
  }, [toolRequest])

  if (!session) return null
  const files = [fileName(session.pdbPath), fileName(session.dcdPath)].filter(Boolean)
  const activeGroup = groupOf(current)
  const shown = CATEGORIES.find((c) => c.group === category)
  const shownTools = shown?.tools ?? []

  return (
    <PageFrame currentTab="analysis" returnTo="/simulation/load">
      <div className="flex gap-6 items-start">
        {/* Left column: assistant, master summary, settings */}
        <nav
          aria-label="Analysis workspace"
          className="w-[214px] shrink-0 flex flex-col gap-2 sticky top-0"
        >
          {WORKSPACE.map((w) => {
            const on = w.id === current
            return (
              <button
                key={w.id}
                type="button"
                aria-current={on ? 'page' : undefined}
                onClick={() => choose(w.id)}
                className={`group flex items-center gap-3 p-2.5 rounded-2xl border text-left transition-colors ${
                  on
                    ? 'border-forest bg-card shadow-[inset_3px_0_0_#228b22]'
                    : 'border-transparent bg-transparent hover:border-line hover:bg-panel'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[15px] ${
                    on
                      ? 'bg-forest text-white'
                      : 'bg-card-raised text-leaf group-hover:text-fern-ink'
                  }`}
                >
                  {w.glyph}
                </span>
                <span className="min-w-0">
                  <span
                    className={`block text-[13px] font-semibold leading-tight ${on ? 'text-ink' : 'text-ink-soft'}`}
                  >
                    {w.label}
                  </span>
                  <span className="block mt-0.5 text-[11px] text-ink-faint truncate">{w.hint}</span>
                </span>
              </button>
            )
          })}
          <div className="mt-3 rounded-2xl border border-dashed border-line px-3.5 py-3 text-[11px] text-ink-faint flex flex-col gap-1">
            <span className="text-ink-muted font-medium">Session</span>
            <span>
              Stride <span className="font-mono text-ink-soft">{session.stride}</span>
              {' · '}Ligand{' '}
              <span className="font-mono text-ink-soft">{session.ligName || '—'}</span>
            </span>
            {trajInfo && <span>{trajInfo.nFrames} frames loaded</span>}
          </div>
        </nav>
        <div className="flex-1 min-w-0 flex flex-col gap-5">
          {/* Category tabs, with the chosen category's tools as chips below */}
          <div className="rounded-2xl border border-line bg-panel">
            <div
              className="flex flex-wrap items-end gap-1.5 px-3 pt-3"
              role="tablist"
              aria-label="Analysis categories"
            >
              {CATEGORIES.map(({ group, tools }) => {
                const on = group === activeGroup
                const browsing = !activeGroup && group === category
                const blocked = tools.find((t) => !fits(t.needs, trajInfo))
                const usable = !blocked || tools.length > 1
                return (
                  <button
                    key={group}
                    type="button"
                    role="tab"
                    aria-selected={on}
                    disabled={!usable}
                    title={usable ? undefined : NEEDS_MESSAGE[blocked?.needs ?? 'protein']}
                    onClick={() => chooseCategory(group)}
                    className={`-mb-px flex items-center gap-2.5 px-5 py-2.5 rounded-t-xl border border-b-0 font-display text-[15px] font-semibold transition-colors ${
                      on
                        ? 'bg-base border-line text-ink'
                        : !usable
                          ? 'bg-transparent border-transparent text-ink-dim'
                          : browsing
                            ? 'bg-transparent border-line text-ink-soft'
                            : 'bg-transparent border-transparent text-ink-muted hover:text-ink'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-2 w-2 rounded-full ${on ? 'bg-cyan' : 'bg-line-strong'}`}
                    />
                    {group}
                    {tools.length > 1 && (
                      <span
                        className={`min-w-[22px] px-1.5 rounded-full text-center text-[11px] font-mono font-medium ${
                          on ? 'bg-forest text-white' : 'bg-card-raised text-ink-faint'
                        }`}
                      >
                        {tools.length}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
            <div className="flex flex-wrap items-center gap-2 rounded-b-2xl border-t border-line bg-base px-4 py-3.5 min-h-[58px]">
              {shown?.blurb && <p className="text-[13px] text-ink-muted">{shown.blurb}</p>}
              {!shown?.blurb &&
                shownTools.map((t) => {
                  const usable = fits(t.needs, trajInfo)
                  const on = t.id === current
                  return (
                    <button
                      key={t.id}
                      type="button"
                      disabled={!usable}
                      aria-pressed={on}
                      title={usable ? undefined : NEEDS_MESSAGE[t.needs ?? 'protein']}
                      onClick={() => choose(t.id)}
                      className={`flex items-center gap-2 pl-3.5 pr-3 py-1.5 rounded-full text-[13px] transition-colors ${
                        on
                          ? 'border border-cyan bg-tide-wash text-tide-ink font-semibold'
                          : usable
                            ? 'border border-line bg-card text-ink-soft hover:border-line-strong hover:text-ink'
                            : 'border border-dashed border-line bg-transparent text-ink-dim'
                      }`}
                    >
                      {t.label}
                      {t.needs && (
                        <span
                          className={`px-1.5 py-px rounded-full text-[9px] font-semibold uppercase tracking-wide ${
                            usable ? BADGE[t.needs].cls : 'bg-card text-ink-dim'
                          }`}
                        >
                          {BADGE[t.needs].text}
                        </span>
                      )}
                    </button>
                  )
                })}
            </div>
          </div>

          <section className="flex-1 min-w-0">
            {current === 'settings' && (
              <>
                <div className="text-[11px] font-medium text-ink-faint mb-1">Workspace</div>
                <h2 className="text-[20px] font-semibold text-ink mb-1">Settings</h2>
                <p className="text-[12px] text-ink-faint mb-4">
                  Shared by every analysis tool on this page and by the master summary.
                </p>
                <AnalysisSettings onOpenAssistant={() => choose('assistant')} />
              </>
            )}
            {PAGES.filter((t) => opened.has(t.id)).map((t) => {
              const Panel = typeof t.panel === 'function' ? t.panel : null
              return (
                <div key={t.id} hidden={t.id !== current}>
                  <div className="flex items-start justify-between gap-3 mb-4">
                    <div className="min-w-0">
                      <div className="text-[11px] font-medium text-ink-faint mb-1">
                        {groupOf(t.id) ?? 'Workspace'}
                      </div>
                      <h2 className="text-[20px] font-semibold text-ink">{t.label}</h2>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {(t.ownHelp ? [] : files).map((f) => (
                          <span
                            key={f}
                            className="px-2 py-0.5 rounded-md bg-card border border-line font-mono text-[11px] text-ink-muted"
                          >
                            {f}
                          </span>
                        ))}
                      </div>
                    </div>
                    {!t.ownHelp && <HowGenerated tool={t.id} />}
                  </div>
                  {Panel ? (
                    <Panel session={session} stride={session.stride} />
                  ) : (
                    <NotYetRebuilt what={t.label} wave={(t.panel as { wave: number }).wave} />
                  )}
                </div>
              )
            })}
          </section>
        </div>
      </div>
    </PageFrame>
  )
}
