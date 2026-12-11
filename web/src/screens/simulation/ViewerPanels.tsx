import { useState } from 'react'

export type Rep = 'cartoon' | 'stick' | 'sphere' | 'line' | 'surface'
export interface ViewObject {
  id: number
  name: string
  selection: string
  engine: 'builtin' | 'pymol'
  serials: number[]
  rep: Rep
  color: string
  visible: boolean
}
export interface Residue {
  chain: string
  resi: number
  resn: string
  serials: number[]
}

const ONE: Record<string, string> = {
  ALA: 'A',
  ARG: 'R',
  ASN: 'N',
  ASP: 'D',
  CYS: 'C',
  CYX: 'C',
  GLN: 'Q',
  GLU: 'E',
  GLY: 'G',
  HIS: 'H',
  HID: 'H',
  HIE: 'H',
  HIP: 'H',
  ILE: 'I',
  LEU: 'L',
  LYS: 'K',
  MET: 'M',
  PHE: 'F',
  PRO: 'P',
  SER: 'S',
  THR: 'T',
  TRP: 'W',
  TYR: 'Y',
  VAL: 'V',
}
export const COLORS = ['#228B22', '#01DAF4', '#6236F1', '#E8BD7D', '#F2777A', '#DDDEE4']
const field = 'bg-field border border-border rounded px-2 py-1 text-[12px] text-text'
const small =
  'px-2 py-0.5 rounded border border-border text-[11px] text-text-2 hover:text-text bg-transparent'

/** Residues of the polymer, in file order, from PDB text. */
export function residuesOf(pdb: string): Residue[] {
  const out: Residue[] = []
  for (const l of pdb.split('\n')) {
    if (!l.startsWith('ATOM') && !l.startsWith('HETATM')) continue
    const resn = l.slice(17, 20).trim()
    if (!(resn in ONE)) continue
    const chain = l.slice(21, 22).trim()
    const resi = Number(l.slice(22, 26))
    const last = out[out.length - 1]
    if (last && last.resi === resi && last.chain === chain)
      last.serials.push(Number(l.slice(6, 11)))
    else out.push({ chain, resi, resn, serials: [Number(l.slice(6, 11))] })
  }
  return out
}

export function SequenceStrip({
  residues,
  onPick,
}: {
  residues: Residue[]
  onPick: (r: Residue) => void
}) {
  return (
    <div className="bg-panel border border-border rounded-lg px-3 py-2">
      <div className="text-[11px] text-text-3 mb-1">
        Sequence · click a residue to add it as an object
      </div>
      <div className="flex flex-wrap font-mono text-[11px] leading-5">
        {residues.map((r, i) => (
          <button
            key={`${r.chain}${r.resi}`}
            type="button"
            title={`${r.resn}${r.resi}${r.chain ? ` chain ${r.chain}` : ''}`}
            onClick={() => onPick(r)}
            className={`w-[11px] text-center bg-transparent text-text-2 hover:text-leaf hover:bg-surface-2 ${i % 10 === 9 ? 'mr-1.5' : ''}`}
          >
            {ONE[r.resn]}
          </button>
        ))}
      </div>
    </div>
  )
}

export function ObjectsPanel({
  objects,
  onAdd,
  onChange,
  onRemove,
  error,
}: {
  objects: ViewObject[]
  onAdd: (selection: string, engine: 'builtin' | 'pymol') => void
  onChange: (o: ViewObject) => void
  onRemove: (id: number) => void
  error: string | null
}) {
  const [sel, setSel] = useState('')
  const [engine, setEngine] = useState<'builtin' | 'pymol'>('builtin')
  const examples =
    engine === 'pymol'
      ? 'e.g. byres (resn LIG around 4.5) and polymer'
      : 'e.g. resname LIG or (protein and resid 188 to 195)'
  return (
    <div className="bg-panel border border-field rounded-xl p-4 text-[12px] flex flex-col gap-2">
      <div className="text-[11px] font-semibold text-text-3">Objects</div>
      <div className="flex gap-1">
        {(['builtin', 'pymol'] as const).map((e) => (
          <button
            key={e}
            type="button"
            className={`${small} ${engine === e ? 'text-leaf border-leaf' : ''}`}
            onClick={() => setEngine(e)}
          >
            {e === 'builtin' ? 'MDTraj' : 'PyMOL>'}
          </button>
        ))}
      </div>
      <form
        className="flex gap-1"
        onSubmit={(e) => {
          e.preventDefault()
          if (sel.trim()) onAdd(sel.trim(), engine)
        }}
      >
        <input
          className={`${field} flex-1 min-w-0 font-mono`}
          value={sel}
          placeholder={examples}
          onChange={(e) => setSel(e.target.value)}
        />
        <button type="submit" className={small}>
          Add
        </button>
      </form>
      {error && <div className="text-danger-text text-[11px]">{error}</div>}
      {objects.map((o) => (
        <div key={o.id} className="border border-border rounded-md p-2 flex flex-col gap-1">
          <div className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={o.visible}
              onChange={(e) => onChange({ ...o, visible: e.target.checked })}
              aria-label="Visible"
            />
            <span className="font-mono truncate flex-1" title={o.selection}>
              {o.name}
            </span>
            <span className="text-text-4">{o.serials.length}</span>
            <button
              type="button"
              className="text-text-3 hover:text-danger-text bg-transparent"
              onClick={() => onRemove(o.id)}
              aria-label="Remove"
            >
              ×
            </button>
          </div>
          <div className="flex items-center gap-1">
            <select
              className={field}
              value={o.rep}
              onChange={(e) => onChange({ ...o, rep: e.target.value as Rep })}
            >
              {['stick', 'sphere', 'line', 'cartoon', 'surface'].map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
            {COLORS.map((c) => (
              <button
                key={c}
                type="button"
                aria-label={`Colour ${c}`}
                onClick={() => onChange({ ...o, color: c })}
                className={`w-4 h-4 rounded-full border ${o.color === c ? 'border-text' : 'border-transparent'}`}
                style={{ background: c }}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
