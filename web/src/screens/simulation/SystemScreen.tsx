import { AppShell } from '../../shell/AppShell'
import { SystemSubTabs } from '../../shell/SystemSubTabs'
import { LigandPage } from './LigandPage'
import { MacroPage } from './MacroPage'

/** System information (Macromolecule · Ligand). */
export function SystemScreen({ part }: { part: 'macro' | 'ligand' }) {
  return (
    <AppShell active={part} backPath="/simulation/load">
      <SystemSubTabs active={part} />
      {part === 'ligand' ? <LigandPage /> : <MacroPage />}
    </AppShell>
  )
}
