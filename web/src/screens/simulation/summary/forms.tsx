import { type ReactNode, useEffect, useState } from 'react'
import { request } from '../../../services/api'
import type { LoadedSystem, Session } from '../../../state/session'
import { PROLIF_VERSION } from '../tools/prolif'

/**
 * Parameter forms for the master summary, one per analysis. Each offers the
 * same settings, with the same defaults, as the tool's own page; `toParams`
 * turns the form into the body the tool's endpoint takes. The server then
 * checks it with that endpoint's own rules.
 */

export type Values = Record<string, string | boolean>
export interface FormCtx {
  session: Session
  info: LoadedSystem | null
}
interface FormProps {
  v: Values
  set: (patch: Values) => void
  ctx: FormCtx
}
export interface FormSpec {
  defaults: (ctx: FormCtx) => Values
  Form?: (p: FormProps) => ReactNode
  toParams: (v: Values, ctx: FormCtx) => Record<string, unknown>
  /** One line under the form, e.g. what the PDF shows instead of an HTML map. */
  note?: string
}

/* ── small controls, styled like the tool pages ───────────────────── */

const fieldCls =
  'px-2 py-[5px] rounded-[6px] border border-[#363840] bg-base text-xs text-ink outline-none focus:border-leaf'

function Label({ text, children }: { text: string; children: ReactNode }) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: the control is passed in as children
    <label className="flex flex-col gap-1 text-[11px] text-ink-muted">
      {text}
      {children}
    </label>
  )
}

function Text({
  v,
  set,
  k,
  label,
  width = 'w-[320px]',
  mono = true,
  placeholder,
}: FormProps & { k: string; label: string; width?: string; mono?: boolean; placeholder?: string }) {
  return (
    <Label text={label}>
      <input
        value={String(v[k] ?? '')}
        placeholder={placeholder}
        onChange={(e) => set({ [k]: e.target.value })}
        className={`${fieldCls} ${width} ${mono ? 'font-mono' : ''}`}
      />
    </Label>
  )
}

function Num(
  p: FormProps & {
    k: string
    label: string
    step?: number
    min?: number
    max?: number
    placeholder?: string
  },
) {
  const { v, set, k, label, step, min, max, placeholder } = p
  return (
    <Label text={label}>
      <input
        type="number"
        step={step}
        min={min}
        max={max}
        placeholder={placeholder}
        value={String(v[k] ?? '')}
        onChange={(e) => set({ [k]: e.target.value })}
        className={`${fieldCls} w-24`}
      />
    </Label>
  )
}

function Check({ v, set, k, label }: FormProps & { k: string; label: string }) {
  return (
    <label className="flex items-center gap-2 text-xs text-ink-soft">
      <input
        type="checkbox"
        checked={Boolean(v[k])}
        onChange={(e) => set({ [k]: e.target.checked })}
      />
      {label}
    </label>
  )
}

function Pills({ v, set, k, options }: FormProps & { k: string; options: [string, string][] }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map(([id, label]) => (
        <button
          key={id}
          type="button"
          onClick={() => set({ [k]: id })}
          className={`px-3 py-1 rounded-full border border-line text-xs ${
            v[k] === id ? 'bg-fern-wash text-fern-ink font-semibold' : 'bg-base text-ink-soft'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

function Row({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-end gap-3">{children}</div>
}

const ints = (text: unknown) =>
  String(text ?? '')
    .split(/[\s,]+/)
    .map((t) => Number.parseInt(t, 10))
    .filter((n) => Number.isFinite(n))
const num = (text: unknown, fallback: number) => {
  const n = Number(text)
  return String(text ?? '').trim() === '' || !Number.isFinite(n) ? fallback : n
}
const optInt = (text: unknown) =>
  String(text ?? '').trim() === '' ? null : Number.parseInt(String(text), 10)
const lig = (ctx: FormCtx) => ctx.session.ligName ?? ''

/* ── per-tool forms ───────────────────────────────────────────────── */

const GROUPS: [string, string][] = [
  ['protein', 'Protein'],
  ['nucleic', 'Nucleic acid'],
  ['ligand', 'Ligand'],
  ['resids', 'Residue numbers'],
  ['custom', 'Selection text'],
]

function ComGroup(p: FormProps & { side: 'a' | 'b' }) {
  const kind = p.v[`${p.side}_kind`]
  return (
    <div className="flex flex-col gap-1.5">
      <div className="text-[11px] text-ink-muted">Atom set {p.side === 'a' ? 1 : 2}</div>
      <Pills {...p} k={`${p.side}_kind`} options={GROUPS} />
      {(kind === 'resids' || kind === 'custom') && (
        <Text
          {...p}
          k={`${p.side}_value`}
          label=""
          width="w-[360px]"
          placeholder={kind === 'resids' ? 'e.g. 57 102 195' : 'selection string, e.g. resname HIS'}
        />
      )}
    </div>
  )
}

interface LigandAtom {
  index: number
  label: string
  element: string
}

function GeometryForm(p: FormProps & { need: number }) {
  const { v, set, ctx, need } = p
  const [atoms, setAtoms] = useState<LigandAtom[]>([])
  const name = lig(ctx)
  useEffect(() => {
    let live = true
    if (!name) return
    request<{ atoms: LigandAtom[] }>('/api/structure/ligand_atoms', {
      pdb_path: ctx.session.pdbPath,
      ligand: name,
    })
      .then((r) => live && setAtoms(r.atoms))
      .catch(() => live && setAtoms([]))
    return () => {
      live = false
    }
  }, [ctx.session.pdbPath, name])
  const slots = Array.from({ length: need }, (_, i) => i)
  return (
    <div className="flex flex-col gap-2">
      <Pills
        {...p}
        k="mode"
        options={[
          ['picker', 'Ligand atoms'],
          ['manual', 'Type selections'],
        ]}
      />
      {v.mode === 'picker' ? (
        atoms.length === 0 ? (
          <div className="text-[12px] text-ink-muted">
            No ligand atoms for “{name || '—'}”; switch to typed selections.
          </div>
        ) : (
          <Row>
            {slots.map((i) => (
              <Label key={i} text={`Atom ${i + 1}`}>
                <select
                  value={String(v[`atom${i}`] ?? '')}
                  onChange={(e) => set({ [`atom${i}`]: e.target.value })}
                  className={`${fieldCls} font-mono`}
                >
                  <option value="">—</option>
                  {atoms.map((a) => (
                    <option key={a.index} value={a.index}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </Label>
            ))}
          </Row>
        )
      ) : (
        slots.map((i) => (
          <Text
            key={i}
            {...p}
            k={`sel${i}`}
            label={`Atom ${i + 1}`}
            placeholder={`e.g. resname ${name || 'LIG'} and name N1`}
          />
        ))
      )}
      {need === 4 && v.mode === 'picker' && (
        <div className="text-[11px] text-amber-ink">
          Pick the four atoms in a row along the bonds.
        </div>
      )}
      <Check {...p} k="degrees" label="Show degrees" />
    </div>
  )
}

const DihedralForm = (p: FormProps) => <GeometryForm {...p} need={4} />
const AngleForm = (p: FormProps) => <GeometryForm {...p} need={3} />

function geometry(need: number): FormSpec {
  return {
    defaults: () => ({ mode: 'picker', degrees: true }),
    Form: need === 4 ? DihedralForm : AngleForm,
    toParams: (v) => {
      const slots = Array.from({ length: need }, (_, i) => i)
      return v.mode === 'picker'
        ? {
            atoms: slots
              .map((i) => v[`atom${i}`])
              .filter((x) => x !== '' && x !== undefined)
              .map(Number),
            degrees: v.degrees,
          }
        : {
            selections: slots.map((i) => String(v[`sel${i}`] ?? '')).filter((s) => s.trim()),
            degrees: v.degrees,
          }
    },
  }
}

interface IonCandidate {
  resname: string
  atom: string
  label: string
  count: number
  multi_atom: boolean
}
interface WaterCandidate {
  resname: string
  oxygen: string
}

function RdfForm(p: FormProps) {
  const { v, set, ctx } = p
  const [ions, setIons] = useState<IonCandidate[]>([])
  const [waters, setWaters] = useState<WaterCandidate[]>([])
  useEffect(() => {
    let live = true
    request<{ ions: IonCandidate[]; waters: WaterCandidate[] }>('/api/analysis/ion_candidates', {
      pdb_path: ctx.session.pdbPath,
    })
      .then((r) => {
        if (!live) return
        setIons(r.ions)
        setWaters(r.waters)
      })
      .catch(() => live && setIons([]))
    return () => {
      live = false
    }
  }, [ctx.session.pdbPath])
  // Start on the first ion found, as the tool's page does.
  const first = ions[0]
  useEffect(() => {
    if (!v.ion && first) set({ ion: `${first.resname}|${first.multi_atom ? first.atom : ''}` })
  }, [first, v.ion, set])
  return (
    <Row>
      <Label text="Ion">
        <select
          value={String(v.ion ?? '')}
          onChange={(e) => set({ ion: e.target.value })}
          className={`${fieldCls} font-mono`}
        >
          {ions.length === 0 && <option value="">no ions found</option>}
          {ions.map((i) => (
            <option
              key={`${i.resname}|${i.atom}`}
              value={`${i.resname}|${i.multi_atom ? i.atom : ''}`}
            >
              {i.label} ({i.resname}, {i.count})
            </option>
          ))}
        </select>
      </Label>
      <Label text="Water">
        <select
          value={String(v.water_res ?? '')}
          onChange={(e) => set({ water_res: e.target.value })}
          className={`${fieldCls} font-mono`}
        >
          <option value="">every water</option>
          {waters.map((w) => (
            <option key={w.resname} value={w.resname}>
              {w.resname}
            </option>
          ))}
        </select>
      </Label>
      <Num {...p} k="r_max" label="r max (Å)" step={0.5} />
      <Num {...p} k="bin" label="Bin (Å)" step={0.01} />
      <Num {...p} k="stride" label="Use every Nth frame" min={1} />
    </Row>
  )
}

export const FORMS: Record<string, FormSpec> = {
  rmsd: {
    defaults: () => ({
      atoms: 'backbone',
      selection: 'protein and name CA',
      ref: 'pdb',
      ref_frame: '0',
      symmetry: false,
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2.5">
        <Pills
          {...p}
          k="atoms"
          options={[
            ['backbone', 'Backbone atoms'],
            ['custom', 'Atoms I choose'],
          ]}
        />
        {p.v.atoms === 'custom' && (
          <Text {...p} k="selection" label="Selection" width="w-[420px]" />
        )}
        <div className="text-[11px] text-ink-muted">Compare each frame with</div>
        <Pills
          {...p}
          k="ref"
          options={[
            ['pdb', 'The starting structure'],
            ['last', 'The final frame'],
            ['frame', 'A frame I pick'],
          ]}
        />
        {p.v.ref === 'frame' && <Num {...p} k="ref_frame" label="Frame" min={0} />}
        <Check {...p} k="symmetry" label="Count interchangeable ligand atoms as the same" />
      </div>
    ),
    toParams: (v) => ({
      selection: v.atoms === 'custom' ? v.selection : '',
      reference: v.ref,
      reference_frame: Number.parseInt(String(v.ref_frame), 10) || 0,
      symmetry: v.symmetry,
    }),
  },
  rmsf: { defaults: () => ({}), toParams: () => ({}) },
  rg: {
    defaults: () => ({}),
    toParams: () => ({}),
    note: 'Macromolecule and, when set, the session ligand.',
  },
  sasa: {
    defaults: () => ({ resids: '57 102 189 195', include_ligand: false, buried: false }),
    Form: (p) => (
      <div className="flex flex-col gap-2">
        <Text {...p} k="resids" label="Residue numbers" />
        <Check {...p} k="include_ligand" label={`Add the ligand (${lig(p.ctx) || 'LIG'})`} />
        <Check
          {...p}
          k="buried"
          label="Also measure the area hidden where the ligand meets the macromolecule"
        />
      </div>
    ),
    toParams: (v) => ({
      resids: ints(v.resids),
      include_ligand: v.include_ligand,
      buried: v.buried,
    }),
  },
  com: {
    defaults: () => ({ a_kind: 'protein', a_value: '', b_kind: 'ligand', b_value: '' }),
    Form: (p) => (
      <div className="flex flex-col gap-3">
        <ComGroup {...p} side="a" />
        <ComGroup {...p} side="b" />
      </div>
    ),
    toParams: (v) => ({
      a_kind: v.a_kind,
      a_value: v.a_value,
      b_kind: v.b_kind,
      b_value: v.b_value,
    }),
  },
  cluster: {
    defaults: () => ({
      k: '5',
      method: 'kmeans',
      align: true,
      on: 'alignment',
      resids: '57 102 195',
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2.5">
        <Row>
          <Num {...p} k="k" label="Number of groups" min={2} max={20} />
          <Pills
            {...p}
            k="method"
            options={[
              ['kmeans', 'K-means'],
              ['hierarchical', 'Hierarchical'],
            ]}
          />
          <Check {...p} k="align" label="Superpose frames first" />
        </Row>
        <div className="flex items-center gap-2 text-xs text-ink-muted">
          Compare
          <Pills
            {...p}
            k="on"
            options={[
              ['alignment', 'Backbone'],
              ['ligand', 'Ligand'],
              ['resids', 'Residue numbers'],
            ]}
          />
        </div>
        {p.v.on === 'resids' && <Text {...p} k="resids" label="Residue numbers" />}
      </div>
    ),
    toParams: (v) => ({
      n_clusters: Math.min(20, Math.max(2, Number.parseInt(String(v.k), 10) || 5)),
      method: v.method,
      align: v.align,
      on: v.on,
      resids: ints(v.resids),
    }),
  },
  dssp: { defaults: () => ({}), toParams: () => ({}) },
  phipsi: {
    defaults: () => ({ resids: '57 102 195' }),
    Form: (p) => <Text {...p} k="resids" label="Residue numbers" />,
    toParams: (v) => ({ resids: ints(v.resids) }),
  },
  chi: {
    defaults: () => ({
      resids: '57 102 195',
      chi1: true,
      chi2: false,
      chi3: false,
      chi4: false,
      chi5: false,
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2">
        <Text {...p} k="resids" label="Residue numbers" />
        <div className="flex gap-3">
          {[1, 2, 3, 4, 5].map((n) => (
            <Check key={n} {...p} k={`chi${n}`} label={`χ${n}`} />
          ))}
        </div>
      </div>
    ),
    toParams: (v) => ({
      resids: ints(v.resids),
      which: [1, 2, 3, 4, 5].filter((n) => v[`chi${n}`]),
    }),
  },
  contacts: {
    defaults: (ctx) => ({
      mode: 'macro_macro',
      scheme: 'heavy',
      cutoff: '4.5',
      stride: String(ctx.session.stride || 1),
      selection: '',
      ligand: ctx.info?.ligResnames[0] ?? '',
      min_sep: '3',
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2.5">
        <Pills
          {...p}
          k="mode"
          options={[
            ['macro_macro', 'Within the macromolecule'],
            ['macro_ligand', 'With the ligand'],
          ]}
        />
        <Row>
          {p.v.mode === 'macro_macro' ? (
            <div className="flex flex-col gap-1 text-[11px] text-ink-muted">
              Atoms used
              <Pills
                {...p}
                k="scheme"
                options={[
                  ['heavy', 'Heavy atoms'],
                  ['representative', 'Cα / P'],
                ]}
                set={(patch) => p.set({ ...patch, cutoff: patch.scheme === 'heavy' ? '4.5' : '8' })}
              />
            </div>
          ) : (
            <Label text="Ligand">
              <select
                value={String(p.v.ligand)}
                onChange={(e) => p.set({ ligand: e.target.value })}
                className={`${fieldCls} font-mono`}
              >
                {(p.ctx.info?.ligResnames ?? []).map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </Label>
          )}
          <Num {...p} k="cutoff" label="Contact distance (Å)" step={0.5} />
          <Num {...p} k="stride" label="Use every Nth frame" min={1} />
          {p.v.mode === 'macro_macro' && (
            <Num {...p} k="min_sep" label="Ignore neighbours closer than" min={0} />
          )}
        </Row>
        <Text
          {...p}
          k="selection"
          label="Only these atoms (optional)"
          placeholder="e.g. resid 40 to 60"
        />
      </div>
    ),
    toParams: (v) => ({
      mode: v.mode,
      scheme: v.mode === 'macro_ligand' ? 'heavy' : v.scheme,
      cutoff_ang: num(v.cutoff, 4.5),
      stride: Math.max(1, Number.parseInt(String(v.stride), 10) || 1),
      macro_selection: String(v.selection).trim(),
      ligand: v.ligand,
      min_seq_sep: Math.max(0, Number.parseInt(String(v.min_sep), 10) || 0),
    }),
  },
  native: {
    defaults: () => ({ cutoff: '8', ref: '0' }),
    Form: (p) => (
      <Row>
        <Num {...p} k="cutoff" label="Contact distance (Å)" step={0.5} min={4} max={20} />
        <Num {...p} k="ref" label="Starting frame number" min={0} />
      </Row>
    ),
    toParams: (v) => ({
      cutoff_ang: num(v.cutoff, 8),
      ref_frame: Number.parseInt(String(v.ref), 10) || 0,
    }),
  },
  prolif: {
    defaults: (ctx) => ({
      job: 'both',
      ligand: lig(ctx) || 'LIG',
      first: '0',
      last: '',
      threshold: '0.3',
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2">
        <Label text="Output">
          <Pills
            {...p}
            k="job"
            options={[
              ['both', 'Map and plot'],
              ['map', 'Interaction map'],
              ['plot', 'Interaction plot'],
            ]}
          />
        </Label>
        <Row>
          <Text {...p} k="ligand" label="Ligand" width="w-24" />
          <Num {...p} k="first" label="First frame" min={0} />
          <Num {...p} k="last" label="Last frame" min={0} placeholder="all" />
          <Num {...p} k="threshold" label="Minimum share of frames" step={0.05} min={0} max={1} />
        </Row>
      </div>
    ),
    toParams: (v) => ({
      job: ['map', 'plot', 'both'].includes(String(v.job)) ? v.job : 'both',
      ligand: v.ligand,
      first: Math.max(0, num(v.first, 0)),
      last: optInt(v.last),
      threshold: Math.min(1, Math.max(0, num(v.threshold, 0.3))),
    }),
    note: `Map: a static picture of the ligand network (the interactive HTML stays on the tool page). Plot: the barcode and a frequency chart. ProLIF ${PROLIF_VERSION}.`,
  },
  rdf: {
    defaults: (ctx) => ({
      ion: '',
      water_res: '',
      water_atom: '',
      r_max: '10',
      bin: '0.05',
      stride: String(ctx.session.stride || 1),
    }),
    Form: (p) => <RdfForm {...p} />,
    toParams: (v) => {
      const [ion, atom] = String(v.ion ?? '').split('|')
      return {
        ion_resname: ion ?? '',
        ion_atom: atom ?? '',
        water_resname: v.water_res,
        water_atom: '', // empty: the water's oxygen
        r_max_ang: num(v.r_max, 10),
        bin_width_ang: num(v.bin, 0.05),
        stride: Math.max(1, Number.parseInt(String(v.stride), 10) || 1),
      }
    },
  },
  rama: {
    defaults: (ctx) => ({
      selection: 'protein',
      first: '',
      last: '',
      stride: String(ctx.session.stride || 1),
    }),
    Form: (p) => (
      <Row>
        <Text {...p} k="selection" label="Selection" width="w-[220px]" />
        <Num {...p} k="first" label="First frame" min={1} placeholder="1" />
        <Num {...p} k="last" label="Last frame" min={1} placeholder="all" />
        <Num {...p} k="stride" label="Use every Nth frame" min={1} />
      </Row>
    ),
    toParams: (v) => ({
      selection: String(v.selection).trim() || 'protein',
      first: optInt(v.first),
      last: optInt(v.last),
      stride: Math.max(1, Number.parseInt(String(v.stride), 10) || 1),
    }),
  },
  pkatraj: {
    defaults: () => ({ stride: '5', ph: '7.2' }),
    Form: (p) => (
      <Row>
        <Num {...p} k="stride" label="Use every Nth frame" min={1} max={100} />
        <Num {...p} k="ph" label="Solution pH" step={0.1} min={0} max={14} />
      </Row>
    ),
    toParams: (v) => ({
      stride: Math.min(100, Math.max(1, num(v.stride, 1))),
      ph: Math.min(14, Math.max(0, num(v.ph, 7.2))),
    }),
  },
  valence: {
    defaults: (ctx) => ({
      ligand_selection: `resname ${lig(ctx) || 'LIG'}`,
      macro_selection: 'protein or nucleic',
    }),
    Form: (p) => (
      <div className="flex flex-col gap-2">
        <Text {...p} k="ligand_selection" label="Ligand atoms" />
        <Text {...p} k="macro_selection" label="Protein or nucleic atoms" />
      </div>
    ),
    toParams: (v) => ({ ligand_selection: v.ligand_selection, macro_selection: v.macro_selection }),
  },
  dihedral: geometry(4),
  angle: geometry(3),
}
