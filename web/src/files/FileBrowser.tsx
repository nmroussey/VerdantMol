import { useCallback, useEffect, useState } from 'react'
import { type FolderEntry, type FolderListing, files, type Place } from '../services/api'

/**
 * Local file browser shared by Load, the File Converter and MD Setup.
 *
 * Two ways to use it:
 *  - slots: `onTopology` / `onTrajectory` fill a topology and a trajectory
 *    slot; usable files get a "→ PDB" or "→ DCD" chip.
 *  - any file: `fileExts` + `onFile` for pages with their own slots
 *    (MD Setup takes a .pdb and an .sdf).
 *  - a folder: `onFolder` adds a "Use this folder" button for the folder
 *    being shown (the master summary's output location).
 */
export interface FileBrowserProps {
  onTopology?: (path: string) => void
  onTrajectory?: (path: string) => void
  topologyPath?: string
  trajectoryPath?: string
  /** Topology extensions for the PDB slot (default: pdb). */
  pdbExts?: string[]
  /** Trajectory extensions for the DCD slot (default: dcd). */
  trajExts?: string[]
  fileExts?: string[]
  onFile?: (path: string) => void
  filePath?: string
  /** Folder to open first (default: last folder visited, else home). */
  startPath?: string
  onFolder?: (path: string) => void
  folderPath?: string
}

type Slot = { tag: string; tone: 'pdb' | 'traj' | 'file'; pick: (path: string) => void }

let lastFolder = ''

const TOPOLOGY_ICON_EXTS = new Set(['pdb', 'psf', 'prmtop', 'parm7', 'gro', 'cif', 'mol2', 'sdf'])
const TRAJECTORY_ICON_EXTS = new Set([
  'dcd',
  'xtc',
  'trr',
  'nc',
  'netcdf',
  'h5',
  'mdcrd',
  'lammpstrj',
])

function iconFor(entry: FolderEntry): string {
  if (entry.is_dir) return '📁'
  if (TRAJECTORY_ICON_EXTS.has(entry.ext)) return '🧬'
  if (TOPOLOGY_ICON_EXTS.has(entry.ext)) return '🔬'
  return '📄'
}

const chipTone = {
  pdb: { idle: 'bg-tide-wash text-tide-ink', on: 'bg-tide-ink text-[#0b2226]' },
  traj: { idle: 'bg-fern-wash text-fern-ink', on: 'bg-fern-ink text-[#0d260d]' },
  file: { idle: 'bg-fern-wash text-fern-ink', on: 'bg-fern-ink text-[#0d260d]' },
} as const

function crumbs(path: string): { label: string; path: string }[] {
  const parts = path.split('/').filter(Boolean)
  return parts.map((label, i) => ({ label, path: `/${parts.slice(0, i + 1).join('/')}` }))
}

export function FileBrowser({
  onTopology,
  onTrajectory,
  topologyPath,
  trajectoryPath,
  pdbExts = ['pdb'],
  trajExts = ['dcd'],
  fileExts,
  onFile,
  filePath,
  startPath,
  onFolder,
  folderPath,
}: FileBrowserProps) {
  const [places, setPlaces] = useState<Place[]>([])
  const [listing, setListing] = useState<FolderListing | null>(null)
  const [typed, setTyped] = useState('')
  const [problem, setProblem] = useState<string | null>(null)

  const open = useCallback(async (path: string) => {
    try {
      const next = await files.list(path)
      setListing(next)
      setTyped(next.path)
      setProblem(null)
      lastFolder = next.path
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e))
    }
  }, [])

  useEffect(() => {
    files
      .places()
      .then((r) => setPlaces(r.places))
      .catch(() => setPlaces([]))
    void open(startPath ?? lastFolder)
  }, [open, startPath])

  const slotFor = (entry: FolderEntry): Slot | null => {
    if (entry.is_dir) return null
    if (fileExts && onFile) {
      return fileExts.includes(entry.ext)
        ? {
            tag: entry.ext.toUpperCase(),
            tone: entry.ext === 'pdb' ? 'pdb' : 'file',
            pick: onFile,
          }
        : null
    }
    if (onTopology && pdbExts.includes(entry.ext))
      return { tag: 'PDB', tone: 'pdb', pick: onTopology }
    if (onTrajectory && trajExts.includes(entry.ext))
      return { tag: 'DCD', tone: 'traj', pick: onTrajectory }
    return null
  }

  const isChosen = (path: string) =>
    path === topologyPath || path === trajectoryPath || path === filePath

  return (
    <div className="h-full flex flex-col gap-2.5 bg-panel border border-field rounded-xl p-3 min-h-0">
      <div className="flex flex-wrap gap-1.5">
        {places.map((p) => {
          const on = listing?.path === p.path
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => void open(p.path)}
              className={`px-[9px] py-[3px] rounded-[5px] border text-[11px] font-medium ${
                on
                  ? 'bg-fern-wash border-[#2a6f2a] text-fern-ink'
                  : 'bg-card-raised border-[#2a2c33] text-ink-soft hover:text-ink'
              }`}
            >
              {p.label}
            </button>
          )
        })}
      </div>

      <form
        className="flex gap-1"
        onSubmit={(e) => {
          e.preventDefault()
          void open(typed)
        }}
      >
        <input
          aria-label="Folder path"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          className="flex-1 min-w-0 px-2.5 py-1.5 rounded-md border border-field bg-panel font-mono text-[11px] text-ink outline-none focus:border-leaf"
        />
        <button
          type="submit"
          className="px-2.5 py-1.5 rounded-md border border-field bg-card-raised text-[12px] text-ink"
        >
          Go
        </button>
      </form>

      {listing && (
        <div className="flex items-center flex-wrap gap-0.5 text-[11px] text-ink-faint">
          <button
            type="button"
            aria-label="Go up"
            disabled={!listing.parent}
            onClick={() => listing.parent && void open(listing.parent)}
            className="px-1 bg-transparent border-0 text-ink-faint hover:text-ink disabled:opacity-40"
          >
            ↑
          </button>
          {crumbs(listing.path).map((c, i, all) => (
            <span key={c.path} className="flex items-center gap-0.5">
              {i > 0 && <span className="opacity-60">/</span>}
              <button
                type="button"
                onClick={() => void open(c.path)}
                className={`px-0.5 py-px bg-transparent border-0 ${
                  i === all.length - 1
                    ? 'text-[#cbcdd3] font-semibold'
                    : 'text-ink-faint hover:text-ink'
                }`}
              >
                {c.label}
              </button>
            </span>
          ))}
        </div>
      )}

      {listing && onFolder && (
        <button
          type="button"
          onClick={() => onFolder(listing.path)}
          className={`self-start px-2.5 py-1 rounded-md border-0 text-[12px] font-semibold ${
            folderPath === listing.path ? chipTone.file.on : chipTone.file.idle
          }`}
        >
          {folderPath === listing.path ? '✓ Using this folder' : '→ Use this folder'}
        </button>
      )}

      {problem && <div className="text-[12px] text-alert-ink">{problem}</div>}

      <div className="flex-1 min-h-0 overflow-y-auto flex flex-col gap-0.5">
        {listing?.entries.length === 0 && (
          <div className="text-[12px] text-ink-faint p-2">This folder is empty.</div>
        )}
        {listing?.entries.map((entry) => {
          const slot = slotFor(entry)
          const chosen = isChosen(entry.path)
          const usable = entry.is_dir || slot !== null
          return (
            // biome-ignore lint/a11y/noStaticElementInteractions: the chip button is the keyboard path; the row click is a shortcut
            // biome-ignore lint/a11y/useKeyWithClickEvents: same as above
            <div
              key={entry.path}
              onClick={() => (entry.is_dir ? void open(entry.path) : slot?.pick(entry.path))}
              className={`flex items-center gap-2 px-2.5 py-1.5 rounded-md border ${
                chosen ? 'bg-[#16301a] border-[#2a6f2a]' : 'bg-panel border-card-raised'
              } ${usable ? 'cursor-pointer hover:border-line-strong' : 'cursor-default'}`}
            >
              <span className="text-[13px]">{iconFor(entry)}</span>
              <span
                title={entry.path}
                className={`flex-1 min-w-0 truncate text-[12px] ${
                  entry.is_dir
                    ? 'text-[#cbcdd3] font-medium'
                    : slot
                      ? 'text-ink-soft'
                      : 'text-ink-faint opacity-70'
                }`}
              >
                {entry.name}
              </span>
              {slot && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation()
                    slot.pick(entry.path)
                  }}
                  className={`px-2 py-[3px] rounded border-0 text-[12px] font-semibold ${
                    chosen ? chipTone[slot.tone].on : chipTone[slot.tone].idle
                  }`}
                >
                  {chosen ? '✓' : '→'} {slot.tag}
                </button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
