import type { ReactNode } from 'react'
import { type ExtraTab, PageTabs } from './PageTabs'
import { TopBar } from './TopBar'

export interface AppShellProps {
  /** Shown in the second row when the page has no tabs. */
  title?: string
  /** Which Simulation Analysis page tab is current. */
  active?: string
  /** Only the Back chip, no Simulation Analysis tabs. */
  backOnly?: boolean
  backPath?: string
  onBack?: () => void
  /** Page-local tabs after the standard ones (e.g. MDConvert · CatDCD). */
  tabsExtra?: ExtraTab[]
  /** Let the page manage its own scrolling (two-column layouts). */
  fixedHeight?: boolean
  children: ReactNode
}

/** Page frame: top bar, the Back/tabs row, then the page body. */
export function AppShell({
  title,
  active,
  backOnly,
  backPath = '/',
  onBack,
  tabsExtra,
  fixedHeight,
  children,
}: AppShellProps) {
  return (
    <div className="h-screen flex flex-col bg-base text-ink overflow-hidden">
      <TopBar />
      <PageTabs
        title={title}
        active={active}
        backOnly={backOnly}
        backPath={backPath}
        onBack={onBack}
        extraTabs={tabsExtra}
      />
      <main
        className={`flex-1 min-h-0 px-6 py-5 ${fixedHeight ? 'overflow-hidden' : 'overflow-auto'}`}
      >
        {children}
      </main>
    </div>
  )
}
