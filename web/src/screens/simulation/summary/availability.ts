import type { LoadedSystem } from '../../../state/session'

/** What a tool needs from the loaded system to be usable. */
export type Needs = 'protein' | 'nucleic' | 'ligand' | 'water'

export const NEEDS_MESSAGE: Record<Needs, string> = {
  protein: 'Needs a protein in the system',
  nucleic: 'Needs DNA or RNA in the system',
  ligand: 'Only available when the system has a ligand',
  water: 'Needs water and ions in the system',
}

export function fits(needs: Needs | undefined, info: LoadedSystem | null): boolean {
  if (!needs || !info) return true
  if (needs === 'protein') return info.summary.protein_residues > 0
  if (needs === 'nucleic') return info.summary.nucleic_residues > 0
  if (needs === 'water') return info.summary.water_residues > 0 && info.summary.ions.length > 0
  return info.ligResnames.length > 0
}

/** Needs of each analysis the master summary offers (same as the tool list). */
export const SUMMARY_NEEDS: Record<string, Needs | undefined> = {
  dssp: 'protein',
  phipsi: 'protein',
  chi: 'protein',
  prolif: 'ligand',
  rama: 'protein',
  pkatraj: 'protein',
  valence: 'ligand',
  rdf: 'water',
}

/** Why an analysis cannot run on this system, or null when it can. */
export function unavailable(
  tool: string,
  info: LoadedSystem | null,
  hasTrajectory: boolean,
): string | null {
  const needs = SUMMARY_NEEDS[tool]
  if (!fits(needs, info)) return NEEDS_MESSAGE[needs ?? 'protein']
  if (tool === 'cluster' && !hasTrajectory) return 'Needs a trajectory'
  return null
}
