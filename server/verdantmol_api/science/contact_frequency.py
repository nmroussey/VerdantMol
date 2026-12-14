"""Residue contact frequency maps.

The contact frequency of a pair is the fraction of trajectory frames in
which the pair is in contact, i.e. has at least one atom pair closer
than the cutoff. Two modes:

- macro/macro: residue x residue within the macromolecule (protein,
  nucleic acid, or both).
- macro/ligand: ligand heavy atom x macromolecule residue.

Contacts are found per frame with MDTraj's neighbour list, so the cost
grows with the number of atoms near each other rather than with every
atom pair, and periodic boxes are honoured (coordinates are wrapped into
the box first: the neighbour list misses pairs outside it).
"""

from pathlib import Path

import mdtraj as md
import numpy as np

# Residues treated as solvent or ions, never as ligands.
_SOLVENT = {"HOH", "WAT", "TIP3", "TIP4", "TIP5", "SOL", "SPC", "T3P", "T4P"}


def is_macro(res: md.core.topology.Residue) -> bool:
    """Whether a residue belongs to the macromolecule (protein or nucleic)."""
    return bool(res.is_protein or res.is_nucleic)


def is_ligand(res: md.core.topology.Residue) -> bool:
    """Whether a residue is a ligand: not polymer, solvent or a lone ion."""
    if is_macro(res) or res.is_water or res.name.upper() in _SOLVENT:
        return False
    heavy = [a for a in res.atoms if a.element is not None and a.element.symbol != "H"]
    return len(heavy) >= 2


def ligand_names(top: md.Topology) -> list[str]:
    """Distinct ligand residue names in a topology, in order of appearance."""
    seen: list[str] = []
    for r in top.residues:
        if is_ligand(r) and r.name not in seen:
            seen.append(r.name)
    return seen


def _label(res: md.core.topology.Residue, multi_chain: bool) -> str:
    """Short residue label such as ALA16, or A:ALA16 with several chains."""
    chain = getattr(res.chain, "chain_id", None) or str(res.chain.index)
    return f"{chain}:{res.name}{res.resSeq}" if multi_chain else f"{res.name}{res.resSeq}"


def _wrap_into_box(traj: md.Trajectory) -> None:
    """Put every atom inside the primary periodic box, in place.

    MDTraj's neighbour list silently misses pairs whose atoms lie outside the
    box (e.g. a protein centred on the origin with the ligand in another
    image), so coordinates are wrapped first. Minimum-image distances, and so
    contacts, are unchanged. Only rectangular boxes are wrapped.
    """
    if traj.unitcell_lengths is None or traj.unitcell_angles is None:
        return
    lengths = traj.unitcell_lengths
    if not (np.all(lengths > 0) and np.allclose(traj.unitcell_angles, 90.0)):
        return
    box = lengths[:, None, :]
    traj.xyz -= np.floor(traj.xyz / box) * box


def _heavy(res: md.core.topology.Residue) -> list[int]:
    """Indices of a residue's heavy (non-hydrogen) atoms."""
    return [a.index for a in res.atoms if a.element is not None and a.element.symbol != "H"]


def _representative(res: md.core.topology.Residue) -> list[int]:
    """Cα for amino acids, P (else C4') for nucleotides."""
    for name in ("CA", "P", "C4'"):
        idx = [a.index for a in res.atoms if a.name == name]
        if idx:
            return idx[:1]
    return []


def contact_frequency(
    pdb_path: str,
    dcd_path: str | None,
    *,
    mode: str = "macro_macro",
    scheme: str = "heavy",
    cutoff_ang: float = 4.5,
    stride: int = 1,
    macro_selection: str = "",
    ligand: str = "",
    min_seq_sep: int = 0,
    top_n: int = 25,
) -> dict:
    """Compute a contact frequency map.

    Args:
        pdb_path: Topology PDB.
        dcd_path: Trajectory, or None to use the PDB's frames.
        mode: "macro_macro" or "macro_ligand".
        scheme: "heavy" (closest heavy atoms) or "representative"
            (Cα / P only; macro_macro only).
        cutoff_ang: Contact distance cutoff in Å.
        stride: Keep every Nth frame.
        macro_selection: Optional MDTraj selection restricting the
            macromolecule atoms considered (e.g. "chainid 0").
        ligand: Ligand residue name for macro_ligand; empty means every
            ligand found.
        min_seq_sep: For macro_macro top contacts, skip pairs in the same
            chain closer than this in sequence.
        top_n: How many top pairs to list.

    Returns:
        Dict with matrix (rows x cols, frequencies 0-1), row_labels,
        col_labels, n_frames, mode, scheme, cutoff_ang, top_contacts and,
        for macro_ligand, ligands.

    Raises:
        ValueError: On an empty selection, no ligand, or a map too large.
    """
    top = md.load_topology(pdb_path)
    allowed: set[int] | None = None
    if macro_selection.strip():
        allowed = set(top.select(macro_selection.strip()).tolist())
        if not allowed:
            raise ValueError("The macromolecule selection matched no atoms.")

    # Atoms that stand for each macromolecule residue: all heavy atoms, or one atom per residue.
    macro_res = [r for r in top.residues if is_macro(r)]
    pick = _representative if scheme == "representative" and mode == "macro_macro" else _heavy
    macro_atoms: list[list[int]] = []
    kept_res = []
    for r in macro_res:
        idx = [i for i in pick(r) if allowed is None or i in allowed]
        if idx:
            kept_res.append(r)
            macro_atoms.append(idx)
    if not kept_res:
        raise ValueError("No protein or nucleic acid residues found.")

    multi_chain = len({r.chain.index for r in kept_res}) > 1

    lig_atoms: list[int] = []
    lig_names: list[str] = []
    if mode == "macro_ligand":
        lig_res = [r for r in top.residues if is_ligand(r) and (not ligand or r.name == ligand)]
        if not lig_res:
            found = ", ".join(ligand_names(top)) or "none"
            raise ValueError(f"No ligand found (ligands in this system: {found}).")
        multi_lig = len(lig_res) > 1
        for r in lig_res:
            for i in _heavy(r):
                lig_atoms.append(i)
                a = top.atom(i)
                lig_names.append(f"{r.name}{r.resSeq}:{a.name}" if multi_lig else a.name)
    elif len(kept_res) > 2000:
        raise ValueError(
            f"{len(kept_res)} residues is too many for one map; restrict it with a "
            "macromolecule selection (e.g. chainid 0)."
        )

    # Load only the atoms we need: far less memory with solvent present.
    flat_macro = [i for idx in macro_atoms for i in idx]
    wanted = np.array(sorted(set(flat_macro) | set(lig_atoms)), dtype=int)
    if dcd_path and Path(dcd_path).exists():
        traj = md.load(dcd_path, top=pdb_path, stride=max(1, stride), atom_indices=wanted)
    else:
        traj = md.load(pdb_path, atom_indices=wanted)
    _wrap_into_box(traj)
    # The loaded trajectory holds only `wanted`, so atom indices are renumbered.
    remap = {int(old): new for new, old in enumerate(wanted)}

    n_atoms = len(wanted)
    # Lookup tables from a loaded atom to its residue row or ligand atom row (-1 for neither).
    atom_to_res = np.full(n_atoms, -1, dtype=int)
    for ri, idx in enumerate(macro_atoms):
        for i in idx:
            atom_to_res[remap[i]] = ri
    atom_to_lig = np.full(n_atoms, -1, dtype=int)
    for li, i in enumerate(lig_atoms):
        atom_to_lig[remap[i]] = li

    n_res = len(kept_res)
    if mode == "macro_ligand":
        counts = np.zeros((len(lig_atoms), n_res), dtype=np.int32)
    else:
        counts = np.zeros((n_res, n_res), dtype=np.int32)

    cutoff_nm = cutoff_ang / 10.0
    for f in range(traj.n_frames):
        # Every atom pair within the cutoff in this frame, turned into residue pairs; np.unique
        # counts a pair once per frame however many atoms touch.
        neigh = md.compute_neighborlist(traj, cutoff_nm, frame=f)
        src = np.repeat(np.arange(n_atoms), [len(n) for n in neigh])
        dst = np.concatenate(neigh) if len(src) else np.array([], dtype=int)
        if mode == "macro_ligand":
            a = atom_to_lig[src]
            b = atom_to_res[dst]
            ok = (a >= 0) & (b >= 0)
            pairs = np.unique(np.stack([a[ok], b[ok]], axis=1), axis=0)
        else:
            a = atom_to_res[src]
            b = atom_to_res[dst]
            ok = (a >= 0) & (b >= 0) & (a != b)
            pairs = np.unique(np.stack([a[ok], b[ok]], axis=1), axis=0)
        if len(pairs):
            counts[pairs[:, 0], pairs[:, 1]] += 1

    freq = counts / max(1, traj.n_frames)
    if mode == "macro_macro":
        # The neighbour list reports a pair from one side only: mirror it, and a residue is always
        # in contact with itself.
        freq = np.maximum(freq, freq.T)
        np.fill_diagonal(freq, 1.0)

    res_labels = [_label(r, multi_chain) for r in kept_res]
    top_contacts = []
    if mode == "macro_ligand":
        # Columns: only residues that touch the ligand at some point.
        touched = np.where(freq.max(axis=0) > 0)[0]
        per_res = freq.max(axis=0)
        order = np.argsort(-per_res[touched])[:top_n]
        top_contacts = [
            {
                "a": res_labels[touched[k]],
                "b": "ligand",
                "frequency": round(float(per_res[touched[k]]), 3),
            }
            for k in order
        ]
        matrix = freq[:, touched]
        row_labels = lig_names
        col_labels = [res_labels[i] for i in touched]
    else:
        iu = np.triu_indices(n_res, k=1)
        vals = freq[iu]
        same_chain = np.array(
            [kept_res[i].chain.index == kept_res[j].chain.index for i, j in zip(*iu, strict=True)]
        )
        seps = np.abs(
            np.array([kept_res[i].index for i in iu[0]]) - np.array([kept_res[j].index for j in iu[1]])
        )
        # Neighbours along the chain are always in contact; min_seq_sep hides them from the top list
        # (adjacent residues are always hidden).
        keep = (vals > 0) & ~(same_chain & (seps < max(min_seq_sep, 1)))
        cand = np.where(keep)[0]
        order = cand[np.argsort(-vals[cand], kind="stable")][:top_n]
        top_contacts = [
            {
                "a": res_labels[iu[0][k]],
                "b": res_labels[iu[1][k]],
                "frequency": round(float(vals[k]), 3),
            }
            for k in order
        ]
        matrix = freq
        row_labels = col_labels = res_labels

    return {
        "matrix": np.round(matrix, 3).tolist(),
        "row_labels": row_labels,
        "col_labels": col_labels,
        "n_frames": int(traj.n_frames),
        "n_residues": n_res,
        "mode": mode,
        "scheme": scheme,
        "cutoff_ang": cutoff_ang,
        "top_contacts": top_contacts,
        "ligands": ligand_names(top),
    }
