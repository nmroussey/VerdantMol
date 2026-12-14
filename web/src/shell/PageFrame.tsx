import type { ReactNode } from 'react'
import { type ExtraTab, PageTabs } from './PageTabs'
import { TopBar } from './TopBar'

export interface PageFrameProps {
  /** Shown in the second row when the page has no tabs. */
  title?: string
  /** Id of the Simulation Analysis tab to highlight. */
  currentTab?: string
  /** Show only the Back chip, without the Simulation Analysis tabs. */
  noTabs?: boolean
  /** Where the Back chip leads. */
  returnTo?: string
  /** Page-local tabs after the standard ones (e.g. MDConvert · CatDCD). */
  tabsExtra?: ExtraTab[]
  /** Let the page manage its own scrolling (two-column layouts). */
  fixedHeight?: boolean
  children: ReactNode
}

/** Page frame: top bar, the Back/tabs row, then the page body. */
export function PageFrame(props: PageFrameProps) {
  const scroll = props.fixedHeight ? 'overflow-hidden' : 'overflow-auto'
  return (
    <div className="h-screen flex flex-col bg-base text-ink overflow-hidden">
      <TopBar />
      <PageTabs
        title={props.title}
        currentTab={props.currentTab}
        noTabs={props.noTabs}
        returnTo={props.returnTo ?? '/'}
        extraTabs={props.tabsExtra}
      />
      <main className={`flex-1 min-h-0 px-6 py-5 ${scroll}`}>{props.children}</main>
    </div>
  )
}
