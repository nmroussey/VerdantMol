import { useEffect, useRef, useState } from 'react'
import { useStore } from '../../../state/session'

// Ligand residue names per topology path. The list is the non-polymer,
// non-solvent residues with at least two heavy atoms (so lone ions are left
// out), as /api/analysis/contact_ligands reports them.
const candidateCache = new Map<string, Promise<string[]>>()

function fetchLigandCandidates(pdbPath: string): Promise<string[]> {
  let p = candidateCache.get(pdbPath)
  if (!p) {
    p = fetch('/api/analysis/contact_ligands', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pdb_path: pdbPath }),
    })
      .then(async (r) => {
        if (!r.ok) throw new Error(await r.text())
        return ((await r.json()) as { ligands?: string[] }).ligands ?? []
      })
      .catch((e) => {
        candidateCache.delete(pdbPath)
        throw e
      })
    candidateCache.set(pdbPath, p)
  }
  return p
}

/** Ligand residue names found in the topology; null while loading or on error. */
export function useLigandCandidates(pdbPath?: string): string[] | null {
  const [candidates, setCandidates] = useState<string[] | null>(null)
  useEffect(() => {
    setCandidates(null)
    if (!pdbPath) return
    let alive = true
    fetchLigandCandidates(pdbPath)
      .then((c) => alive && setCandidates(c))
      .catch(() => alive && setCandidates(null))
    return () => {
      alive = false
    }
  }, [pdbPath])
  return candidates
}

/**
 * When the session's ligand name (LIG by default) is not in the topology and
 * exactly one ligand residue is, switch the session to that residue. Runs
 * once per topology so a name the user typed by hand is never overridden.
 */
export function useAutoResolveLigand(): void {
  const { session, setSession } = useStore()
  const candidates = useLigandCandidates(session?.pdbPath)
  const done = useRef<string | null>(null)
  useEffect(() => {
    if (!session?.pdbPath || candidates === null) return
    if (done.current === session.pdbPath) return
    done.current = session.pdbPath
    const current = session.ligName ?? ''
    if (candidates.length === 1 && !candidates.includes(current)) {
      setSession({ ...session, ligName: candidates[0] })
    }
  }, [session, candidates, setSession])
}

/**
 * Keep a selection string that was built from the ligand name in step with
 * it: when the ligand changes, `resname OLD` becomes `resname NEW`. A string
 * the user edited into something else is left alone.
 */
export function useFollowLigandSelection(
  ligName: string,
  setSelection: (update: (prev: string) => string) => void,
): void {
  const prevLig = useRef(ligName)
  useEffect(() => {
    const old = prevLig.current
    prevLig.current = ligName
    if (old === ligName) return
    setSelection((prev) => (prev.trim() === `resname ${old}` ? `resname ${ligName}` : prev))
  }, [ligName, setSelection])
}

const OTHER = '__other__'

const selectCls =
  'px-2 py-[3px] text-xs border border-line rounded-md bg-card text-ink outline-none font-mono'

export interface LigandResnamePickerProps {
  /** Show the "not found" note inline (for tabs that need the ligand). */
  showMissingNote?: boolean
  /** Lay the label above the control instead of beside it. */
  stacked?: boolean
}

/**
 * Picks the ligand residue name for the whole session. Lists the ligand
 * residues found in the topology, with "Other…" for a name typed by hand.
 * The choice is saved as session.ligName, so every analysis tab uses it.
 */
export function LigandResnamePicker({ showMissingNote, stacked }: LigandResnamePickerProps) {
  const { session, setSession } = useStore()
  const candidates = useLigandCandidates(session?.pdbPath)
  const current = session?.ligName ?? ''
  const inList = candidates?.includes(current) ?? false
  const [custom, setCustom] = useState(false)
  const [draft, setDraft] = useState(current)

  useEffect(() => setDraft(current), [current])

  if (!session) return null

  const setLig = (name: string) => {
    if (candidates?.includes(name)) setCustom(false)
    if (name === (session.ligName ?? '')) return
    setSession({ ...session, ligName: name })
  }

  const missing = candidates !== null && !inList && current !== ''
  const showText = custom || (candidates !== null && candidates.length === 0)
  const selectValue = custom ? OTHER : inList ? current : ''

  const control = (
    <div className="flex items-center gap-1.5 flex-wrap">
      {candidates === null ? (
        <span className="text-[11px] text-ink-muted">Detecting ligands…</span>
      ) : candidates.length > 0 ? (
        <select
          aria-label="Ligand residue name"
          className={selectCls}
          value={selectValue}
          onChange={(e) => {
            if (e.target.value === OTHER) {
              setCustom(true)
              setDraft(inList ? '' : current)
            } else if (e.target.value) {
              setCustom(false)
              setLig(e.target.value)
            }
          }}
        >
          {selectValue === '' && <option value="">Choose…</option>}
          {candidates.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
          <option value={OTHER}>Other…</option>
        </select>
      ) : null}
      {showText && (
        <input
          aria-label="Ligand residue name (typed)"
          value={draft}
          placeholder="e.g. UNK"
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => draft.trim() && setLig(draft.trim())}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && draft.trim()) setLig(draft.trim())
          }}
          className={`${selectCls} w-20`}
        />
      )}
    </div>
  )

  return (
    <div>
      <label
        className={`text-xs text-ink-muted flex ${stacked ? 'flex-col gap-1' : 'items-center gap-2'}`}
      >
        <span>Ligand residue</span>
        {control}
      </label>
      {showMissingNote && missing && (
        <div className="text-[11px] text-[#E8A67D] mt-1.5 leading-snug">
          {candidates.length === 0
            ? 'No ligand residues were detected in this topology. Type a residue name if there is one.'
            : custom
              ? `'${current}' is not one of the ligand residues detected here (${candidates.join(', ')}).`
              : `No residue named '${current}' in this topology. Choose the ligand's residue name above.`}
        </div>
      )}
    </div>
  )
}
