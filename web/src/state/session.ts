import { create } from 'zustand'
import type { SystemSummary } from '../services/api'

/** What the user loaded in Simulation Analysis. Paths are local files. */
export interface Session {
  pdbPath: string
  dcdPath?: string | null
  /** Residue name of the ligand every ligand tool uses. */
  ligName?: string
  /** Read every Nth frame in analyses. */
  stride: number
  /** Superpose frames on frame 0 where a tool supports it. */
  align: boolean
  /** Set when the system came from an MD Setup run. */
  jobName?: string
  jobType?: string
}

export type AppMode = 'traj' | 'md' | 'convert'

/** Facts about the loaded system that pages read without asking again. */
export interface LoadedSystem {
  nFrames: number
  ligResnames: string[]
  summary: SystemSummary
}

interface WorkbenchState {
  appMode: AppMode | null
  session: Session | null
  trajInfo: LoadedSystem | null
  /** Bumped when cached results must be dropped (a new system). */
  resultEpoch: number
  /** An Analysis tool to open (set by the "How can I help?" assistant), and
   *  analyses to tick in the master summary when that tool is "summary". */
  toolRequest: { tool: string; summaryPicks?: string[] } | null
  setAppMode: (mode: AppMode) => void
  setSession: (session: Session | null) => void
  setTrajInfo: (info: LoadedSystem | null) => void
  clearResultCaches: () => void
  requestTool: (tool: string, summaryPicks?: string[]) => void
  clearToolRequest: () => void
}

export const useStore = create<WorkbenchState>((set) => ({
  appMode: null,
  session: null,
  trajInfo: null,
  resultEpoch: 0,
  toolRequest: null,
  setAppMode: (appMode) => set({ appMode }),
  setSession: (session) =>
    set((prev) =>
      prev.session && session && prev.session.pdbPath === session.pdbPath
        ? { session }
        : { session, trajInfo: session ? prev.trajInfo : null },
    ),
  setTrajInfo: (trajInfo) => set({ trajInfo }),
  clearResultCaches: () => set((prev) => ({ resultEpoch: prev.resultEpoch + 1 })),
  requestTool: (tool, summaryPicks) => set({ toolRequest: { tool, summaryPicks } }),
  clearToolRequest: () => set({ toolRequest: null }),
}))
