import { type ComponentType, useState } from 'react'
import { AppShell } from '../../shell/AppShell'
import { type LoadedSystem, type Session, useStore } from '../../state/session'
import { HowGenerated } from '../../ui/HowGenerated'
import { NotYetRebuilt } from './NotYetRebuilt'
import { ContactMapTab } from './tools/ContactMapTab'
import { IonRdfTab } from './tools/IonRdfTab'
import { LigandResnamePicker, useAutoResolveLigand } from './tools/LigandResnamePicker'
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
  WatsonCrickTool,
} from './tools/StructureTools'

type Needs = 'protein' | 'nucleic' | 'ligand'
type ToolPanel = ComponentType<{ session: Session; stride: number }>

interface ToolEntry {
  id: string
  label: string
  needs?: Needs
  /** The working panel, or the rebuild wave that brings it back. */
  panel: ToolPanel | { wave: number }
}

const CATALOG: { group: string; tools: ToolEntry[] }[] = [
  {
    group: 'Stability',
    tools: [
      { id: 'rmsd', label: 'RMSD', panel: RmsdTool },
      { id: 'rmsf', label: 'RMSF', panel: RmsfTool },
      { id: 'rg', label: 'Radius of Gyration', panel: RgTool },
      { id: 'sasa', label: 'SASA', panel: SasaTool },
      { id: 'com', label: 'COM Distance', panel: ComTool },
      { id: 'cluster', label: 'Clustering', panel: ClusteringTool },
      { id: 'dssp', label: 'DSSP', needs: 'protein', panel: DsspTool },
      { id: 'phipsi', label: 'Phi/Psi', needs: 'protein', panel: PhiPsiTool },
      { id: 'chi', label: 'Chi Analysis', needs: 'protein', panel: ChiTool },
      { id: 'wc', label: 'Watson-Crick', needs: 'nucleic', panel: WatsonCrickTool },
    ],
  },
  {
    group: 'Interactions',
    tools: [
      { id: 'contacts', label: 'Contact Map', panel: ContactMapTab },
      { id: 'native', label: 'Native Contacts', panel: NativeContactsTool },
      {
        id: 'prolif',
        label: 'Interaction Map (ProLIF)',
        needs: 'ligand',
        panel: InteractionMapTool,
      },
      { id: 'rdf', label: 'Ion–Water RDF', panel: IonRdfTab },
    ],
  },
  {
    group: 'Other',
    tools: [
      { id: 'rama', label: 'Ramachandran Plot', needs: 'protein', panel: RamachandranTab },
      { id: 'pkatraj', label: 'pKa Trajectory', needs: 'protein', panel: PkaTrajectoryTool },
      { id: 'valence', label: 'Valence Check', needs: 'ligand', panel: ValenceTool },
      { id: 'dihedral', label: 'Dihedral', panel: DihedralTool },
      { id: 'angle', label: 'Angle', panel: AngleTool },
    ],
  },
]

const BADGE: Record<Needs, { text: string; cls: string }> = {
  protein: { text: 'Protein', cls: 'bg-amber text-amber-text' },
  ligand: { text: 'Ligand', cls: 'bg-lavender text-violet' },
  nucleic: { text: 'RNA/DNA', cls: 'bg-surface-2 text-text-5' },
}

const NEEDS_MESSAGE: Record<Needs, string> = {
  protein: 'Only available for protein systems',
  nucleic: 'Only available for nucleic acid systems',
  ligand: 'Only available when the system has a ligand',
}

function fits(needs: Needs | undefined, info: LoadedSystem | null): boolean {
  if (!needs || !info) return true
  if (needs === 'protein') return info.summary.protein_residues > 0
  if (needs === 'nucleic') return info.summary.nucleic_residues > 0
  return info.ligResnames.length > 0
}

const fileName = (p?: string | null) => (p ? (p.split('/').pop() ?? p) : '')

/** Analysis tab: tool sidebar with session settings, and the chosen tool. */
export function AnalysisScreen() {
  const { session, setSession, trajInfo } = useStore()
  const [current, setCurrent] = useState('rmsd')
  // Panels stay mounted once opened, so a running job keeps going and
  // its result is there when the user comes back to the tool.
  const [opened, setOpened] = useState<Set<string>>(() => new Set(['rmsd']))
  useAutoResolveLigand()

  if (!session) return null
  const choose = (id: string) => {
    setCurrent(id)
    setOpened((prev) => (prev.has(id) ? prev : new Set(prev).add(id)))
  }
  const files = [fileName(session.pdbPath), fileName(session.dcdPath)].filter(Boolean).join(' · ')

  return (
    <AppShell active="simple" backPath="/simulation/load">
      <div className="flex gap-4 items-start">
        <aside className="w-[180px] shrink-0 flex flex-col gap-3 sticky top-0">
          {CATALOG.map(({ group, tools }) => (
            <div key={group} className="bg-panel border border-field rounded-xl p-2">
              <div className="px-2.5 pt-1 pb-0.5 text-[10px] font-semibold text-[#2a686f]">
                {group}
              </div>
              {tools.map((t) => {
                const usable = fits(t.needs, trajInfo)
                const on = t.id === current
                return (
                  <button
                    key={t.id}
                    type="button"
                    disabled={!usable}
                    title={usable ? undefined : NEEDS_MESSAGE[t.needs ?? 'protein']}
                    onClick={() => choose(t.id)}
                    className={`w-full mb-0.5 flex items-center justify-between gap-1.5 px-2.5 py-[7px] rounded-[7px] border-0 text-left text-[13px] ${
                      on
                        ? 'bg-mint text-mint-text font-semibold'
                        : usable
                          ? 'bg-transparent text-[#cbcdd3] hover:bg-surface-2'
                          : 'bg-transparent text-text-5 opacity-60'
                    }`}
                  >
                    <span>{t.label}</span>
                    {t.needs && (
                      <span
                        className={`shrink-0 px-[5px] py-px rounded text-[9px] font-semibold ${BADGE[t.needs].cls}`}
                      >
                        {BADGE[t.needs].text}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          ))}
          <div className="bg-panel border border-field rounded-xl p-3 flex flex-col gap-3">
            <div className="text-[11px] font-medium text-text-4">Settings</div>
            <label className="text-xs text-text-3 flex items-center gap-2">
              <span>Stride</span>
              <input
                type="number"
                min={1}
                value={session.stride}
                onChange={(e) =>
                  setSession({
                    ...session,
                    stride: Math.max(1, Number.parseInt(e.target.value, 10) || 1),
                  })
                }
                className="w-16 px-2 py-[3px] text-xs border border-border rounded-md bg-surface text-text outline-none font-mono"
              />
            </label>
            <LigandResnamePicker stacked showMissingNote />
          </div>
        </aside>

        <section className="flex-1 min-w-0">
          {CATALOG.flatMap((g) => g.tools)
            .filter((t) => opened.has(t.id))
            .map((t) => {
              const Panel = typeof t.panel === 'function' ? t.panel : null
              return (
                <div key={t.id} hidden={t.id !== current}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="text-[16px] font-semibold text-text mb-1">{t.label}</div>
                    <HowGenerated tool={t.id} />
                  </div>
                  <div className="text-[12px] text-text-4 mb-3">{files}</div>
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
    </AppShell>
  )
}
