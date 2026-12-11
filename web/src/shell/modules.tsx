import type { ReactNode } from 'react'

/** The VerdantMol modules: id (matches store appMode), label,
 *  one-line summary, identity colour and icon. */
export interface ModuleDef {
  id: 'traj' | 'md' | 'convert'
  label: string
  summary: string
  color: string
  tint: string
  icon: ReactNode
}

const iconProps = {
  width: 24,
  height: 24,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
}

export const MODULES: ModuleDef[] = [
  {
    id: 'md',
    label: 'MD Setup',
    summary: 'Build, test and run OpenMM simulations from a prepared system',
    color: '#01DAF4',
    tint: 'rgba(1,218,244,0.12)',
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <circle cx="12" cy="12" r="2.5" />
        <ellipse cx="12" cy="12" rx="9" ry="3.5" />
        <ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(60 12 12)" />
        <ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(120 12 12)" />
      </svg>
    ),
  },
  {
    id: 'traj',
    label: 'Simulation Analysis',
    summary: 'Load a trajectory: viewer, RMSD/RMSF, contacts, ligand interactions',
    color: '#5CC25C',
    tint: 'rgba(34,139,34,0.18)',
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M3 17l5-6 4 4 5-8 4 5" />
      </svg>
    ),
  },
  {
    id: 'convert',
    label: 'File Converter',
    summary: 'MDConvert between trajectory formats; CatDCD to join, slice and strip DCDs',
    color: '#DDDEE4',
    tint: 'rgba(221,222,228,0.10)',
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M4 8h13l-3-3M20 16H7l3 3" />
      </svg>
    ),
  },
]

/** Which module a route belongs to. */
export function moduleForPath(pathname: string): ModuleDef['id'] | null {
  if (pathname.startsWith('/simulation')) return 'traj'
  if (pathname.startsWith('/convert')) return 'convert'
  if (pathname.startsWith('/md')) return 'md'
  return null
}

/** Where a module opens: its working page when data is loaded,
 *  otherwise its load page. */
export function moduleEntryPath(id: ModuleDef['id'], state: { hasSession: boolean }): string {
  if (id === 'traj') return state.hasSession ? '/simulation/viewer' : '/simulation/load'
  if (id === 'convert') return '/convert'
  return '/md'
}
