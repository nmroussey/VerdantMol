"""Stability measures over a trajectory: RMSD, RMSF, radius of gyration,
SASA / buried surface area and centre-of-mass distance.

All lengths returned are in ångström (MDTraj works in nm; we multiply by 10)
and areas in Å². Frame numbers in results are 0-based trajectory indices of
the frames kept after striding.
"""

from __future__ import annotations

from dataclasses import dataclass

import mdtraj as md
import numpy as np
from rdkit import Chem
from rdkit.Chem import rdDetermineBonds

NM_TO_A = 10.0
NM2_TO_A2 = 100.0
_SOLVENT = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "SPC", "T3P", "H2O"}


# ── loading and selections ─────────────────────────────────────────────


@dataclass
class Loaded:
    """A run ready for analysis: unwrapped frames, the topology file's own
    coordinates, and each kept frame's original index.
    """

    traj: md.Trajectory
    reference: md.Trajectory  # the topology file's own coordinates
    frames: np.ndarray  # original frame index of every kept frame


def image_near_macro(traj: md.Trajectory) -> md.Trajectory:
    """Move every other residue (ligand, ions, water), whole, to its periodic image
    nearest the macromolecule's centre, in place (rectangular boxes). Without this a
    ligand that leaves the pocket jumps across the box between frames."""
    if traj.unitcell_lengths is None:
        return traj
    macro = macro_atoms(traj.topology)
    other = np.setdiff1d(np.arange(traj.n_atoms), macro)
    if macro.size == 0 or other.size == 0:
        return traj
    residue = np.array([a.residue.index for a in traj.topology.atoms])[other]
    _, group = np.unique(residue, return_inverse=True)
    sums = np.zeros((traj.n_frames, group.max() + 1, 3))
    np.add.at(sums, (slice(None), group), traj.xyz[:, other])
    centres = sums / np.bincount(group)[None, :, None]
    box = traj.unitcell_lengths[:, None, :]
    shift = box * np.round((centres - traj.xyz[:, macro].mean(axis=1)[:, None, :]) / box)
    traj.xyz[:, other] -= shift[:, group]
    return traj


def load(pdb_path: str, dcd_path: str | None, stride: int = 1) -> Loaded:
    """Load every stride-th frame and unwrap them, or use the PDB alone without a trajectory."""
    stride = max(1, int(stride))
    reference = md.load(pdb_path)
    if dcd_path:
        traj = image_near_macro(md.load(dcd_path, top=reference.topology, stride=stride))
        n_total = traj.n_frames
        frames = np.arange(n_total) * stride
    else:
        traj = reference
        frames = np.array([0])
    return Loaded(traj=traj, reference=reference[0], frames=frames)


def macro_atoms(top: md.Topology) -> np.ndarray:
    """Indices of every protein and nucleic acid atom."""
    return np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic], dtype=int)


def ligand_atoms(top: md.Topology, resname: str) -> np.ndarray:
    """Indices of the atoms of every residue with this name (none for an empty name)."""
    name = resname.strip()
    if not name:
        return np.array([], dtype=int)
    return np.array([a.index for a in top.atoms if a.residue.name == name], dtype=int)


def backbone_atoms(top: md.Topology) -> np.ndarray:
    """Protein backbone atoms, or the sugar-phosphate backbone for nucleic acids."""
    idx = top.select("backbone")
    if idx.size == 0:  # nucleic acids: sugar-phosphate backbone
        idx = top.select('name P or name "O5\'" or name "C5\'" or name "C4\'" or name "C3\'" or name "O3\'"')
    return idx


def select(top: md.Topology, text: str) -> np.ndarray:
    """Atoms matching an MDTraj selection; ValueError if it is invalid or matches nothing."""
    try:
        idx = top.select(text)
    except Exception as e:  # MDTraj raises several types for bad syntax
        raise ValueError(f"Selection not understood: '{text}' ({e})") from e
    if idx.size == 0:
        raise ValueError(f"The selection '{text}' matches no atoms.")
    return idx


def stats(values: np.ndarray) -> dict:
    """Mean, maximum and minimum of a series."""
    v = np.asarray(values, dtype=float)
    return {"mean": float(v.mean()), "max": float(v.max()), "min": float(v.min())}


# ── RMSD ───────────────────────────────────────────────────────────────


def _rmsd_no_fit(xyz: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Per-frame RMSD to the reference without superposing first."""
    return np.sqrt(((xyz - ref[None]) ** 2).sum(axis=2).mean(axis=1))


def ligand_molecule(top: md.Topology, atoms: np.ndarray, xyz_nm: np.ndarray) -> tuple[Chem.Mol, str]:
    """An RDKit molecule for the ligand, with bond orders from its 3D geometry.

    Topologies rarely carry ligand bond orders, so RDKit's DetermineBonds
    perceives them from the coordinates (hydrogens included). It needs the
    net charge, so we try the common ones; if none fits, we keep
    connectivity only (all single bonds).
    """
    lines = [
        f"{top.atom(int(a)).element.symbol} {x:.4f} {y:.4f} {z:.4f}"
        for a, (x, y, z) in zip(atoms, xyz_nm * NM_TO_A, strict=True)
    ]
    block = f"{len(lines)}\n\n" + "\n".join(lines)
    for charge in (0, 1, -1, 2, -2):
        mol = Chem.MolFromXYZBlock(block)
        try:
            rdDetermineBonds.DetermineBonds(mol, charge=charge)
        except Exception:  # RDKit raises ValueError/RuntimeError when no bond ordering fits
            continue
        return mol, f"bond orders perceived, net charge {charge:+d}"
    mol = Chem.MolFromXYZBlock(block)
    rdDetermineBonds.DetermineConnectivity(mol)
    return mol, "connectivity only (bond orders could not be perceived)"


def symmetry_mappings(mol: Chem.Mol, limit: int = 5000) -> list[list[int]]:
    """Atom relabellings that leave the molecule unchanged.

    Atoms are equivalent when RDKit's canonical ranking without tie-breaking
    gives them the same rank. The mappings are the molecule's matches onto
    itself (which keep elements, bonds and bond orders) in which every atom
    maps to an atom of the same canonical rank. The identity is included.
    """
    ranks = list(Chem.CanonicalRankAtoms(mol, breakTies=False))
    matches = mol.GetSubstructMatches(mol, uniquify=False, maxMatches=limit, useChirality=False)
    return [list(m) for m in matches if all(ranks[i] == ranks[j] for i, j in enumerate(m))]


def _ligand_near_reference(
    xyz: np.ndarray, box: np.ndarray | None, lig: np.ndarray, fit: np.ndarray, ref: np.ndarray
) -> np.ndarray:
    """Move the ligand, whole, to its periodic image nearest the spot it held in
    the reference, measured relative to the fit atoms (rectangular boxes).

    Per frame, the reference ligand centre is carried into that frame's own
    coordinates by the frame's best fit of `fit` onto the reference (Kabsch),
    and the ligand is shifted by whole box vectors to be as close to it as
    possible. A free ligand then gets its minimum-image distance from where it
    started, instead of a distance that depends on which side of the box it is.
    xyz: (frames, atoms, 3); box: (frames, 3) or None; ref: (atoms, 3)."""
    if box is None or lig.size == 0:
        return xyz
    p_c = xyz[:, fit].mean(axis=1)  # (frames, 3)
    q_c = ref[fit].mean(axis=0)
    p = xyz[:, fit] - p_c[:, None]
    q = ref[fit] - q_c
    h = np.einsum("fai,aj->fij", p, q)
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(np.einsum("fij,fjk->fik", u, vt)))
    u[:, :, -1] *= d[:, None]
    rot = np.einsum("fij,fjk->fik", u, vt)  # p @ rot ≈ q
    # Where the reference ligand centre sits in each frame's own coordinates.
    target = p_c + np.einsum("j,fij->fi", ref[lig].mean(axis=0) - q_c, rot)
    shift = box * np.round((xyz[:, lig].mean(axis=1) - target) / box)
    out = xyz.copy()
    out[:, lig] -= shift[:, None, :]
    return out


def rmsd(
    pdb_path: str,
    dcd_path: str | None,
    *,
    stride: int = 1,
    selection: str = "",
    reference: str = "pdb",
    reference_frame: int = 0,
    ligand: str = "",
    symmetry: bool = False,
) -> dict:
    """Backbone (or custom selection) RMSD and, if present, ligand RMSD.

    The ligand RMSD is measured after superposing on the same fit atoms, so
    it shows the ligand moving in the pocket. In a periodic box the ligand is
    first moved to its image nearest its reference position. With `symmetry`,
    the same ligand RMSD (same superposition, no refit of the ligand) is taken
    per frame as the minimum over the ligand's symmetric relabellings (RDKit
    canonical ranks), so corrected is never above uncorrected.
    """
    data = load(pdb_path, dcd_path, stride)
    traj, top = data.traj, data.traj.topology
    fit = select(top, selection) if selection.strip() else backbone_atoms(top)
    if fit.size == 0:
        raise ValueError("No backbone atoms found; use a custom selection.")

    if reference == "last":
        ref = traj[-1]
    elif reference == "frame":
        if not 0 <= reference_frame < traj.n_frames:
            raise ValueError(f"Reference frame must be between 0 and {traj.n_frames - 1}.")
        ref = traj[reference_frame]
    else:
        # "PDB / frame 0": the trajectory's first frame, which is the
        # prepared structure the run started from.
        ref = traj[0] if dcd_path else data.reference

    lig = ligand_atoms(top, ligand)
    traj.xyz = _ligand_near_reference(traj.xyz, traj.unitcell_lengths, lig, fit, ref.xyz[0])
    aligned = traj.superpose(ref, atom_indices=fit, ref_atom_indices=fit)
    main = _rmsd_no_fit(aligned.xyz[:, fit], ref.xyz[0, fit]) * NM_TO_A
    out: dict = {
        "frames": data.frames.tolist(),
        "rmsd": main.tolist(),
        "stats": stats(main),
        "n_fit_atoms": int(fit.size),
        "fit_label": selection.strip() or "backbone",
        "reference": reference,
        "ligand": None,
    }

    if lig.size:
        plain = _rmsd_no_fit(aligned.xyz[:, lig], ref.xyz[0, lig]) * NM_TO_A
        lig_out: dict = {
            "resname": ligand,
            "n_atoms": int(lig.size),
            "rmsd": plain.tolist(),
            "stats": stats(plain),
        }
        if symmetry:
            # Symmetry-corrected ligand RMSD: the same superposed coordinates
            # as the uncorrected one (no refit of the ligand), and each frame
            # keeps the smallest RMSD over the symmetric relabellings of the
            # reference. The identity is one of them, so corrected <= uncorrected.
            ref_lig = ref.xyz[0, lig]
            mol, perception = ligand_molecule(top, lig, ref_lig)
            perms = symmetry_mappings(mol)
            # One row per mapping; the smallest RMSD per frame wins, and its row
            # index records which relabelling of the symmetric atoms that was.
            all_rmsd = np.stack([_rmsd_no_fit(aligned.xyz[:, lig], ref_lig[p]) for p in perms])
            chosen = all_rmsd.argmin(axis=0)
            best = all_rmsd.min(axis=0) * NM_TO_A
            names = [top.atom(int(a)).name for a in lig]
            lig_out["symmetry"] = {
                "n_permutations": len(perms),
                "method": f"RDKit canonical-rank equivalence; {perception}",
                "permutations": [
                    [f"{names[i]}→{names[j]}" for i, j in enumerate(p) if i != j] for p in perms
                ],
                "rmsd_corrected": best.tolist(),
                "chosen_mapping": chosen.astype(int).tolist(),
                "stats_corrected": stats(best),
            }
        out["ligand"] = lig_out
    return out


# ── RMSF ───────────────────────────────────────────────────────────────


def rmsf(pdb_path: str, dcd_path: str | None, *, stride: int = 1) -> dict:
    """Per-residue RMSF of Cα (protein) or P (nucleic) atoms, in Å,
    after superposing every frame on the first on those atoms."""
    data = load(pdb_path, dcd_path, stride)
    traj, top = data.traj, data.traj.topology
    atoms = top.select("protein and name CA")
    kind = "CA"
    if atoms.size == 0:
        atoms, kind = top.select("name P"), "P"
    if atoms.size == 0:
        raise ValueError("No Cα or P atoms: RMSF needs a protein or nucleic acid.")
    aligned = traj.superpose(traj, 0, atom_indices=atoms)
    xyz = aligned.xyz[:, atoms]
    values = np.sqrt(((xyz - xyz.mean(axis=0)) ** 2).sum(axis=2).mean(axis=0)) * NM_TO_A
    residues = [top.atom(int(a)).residue for a in atoms]
    rows = [
        {
            "residue": f"{r.name}{r.resSeq}",
            "resname": r.name,
            "resid": int(r.resSeq),
            "chain": r.chain.index,
            "rmsf": float(v),
        }
        for r, v in zip(residues, values, strict=True)
    ]
    return {"atom_kind": kind, "n_frames": traj.n_frames, "residues": rows, "stats": stats(values)}


# ── radius of gyration ─────────────────────────────────────────────────


def _rg(traj: md.Trajectory, atoms: np.ndarray) -> dict:
    """Mass-weighted and plain radius of gyration in Å per frame for some atoms."""
    part = traj.atom_slice(atoms)
    masses = np.array([a.element.mass for a in part.topology.atoms])
    weighted = md.compute_rg(part, masses=masses) * NM_TO_A
    plain = md.compute_rg(part) * NM_TO_A
    return {
        "weighted": weighted.tolist(),
        "unweighted": plain.tolist(),
        "stats_weighted": stats(weighted),
        "stats_unweighted": stats(plain),
        "n_atoms": int(atoms.size),
    }


def radius_of_gyration(pdb_path: str, dcd_path: str | None, *, stride: int = 1, ligand: str = "") -> dict:
    """Radius of gyration per frame of the macromolecule and, if named, the ligand."""
    data = load(pdb_path, dcd_path, stride)
    top = data.traj.topology
    macro = macro_atoms(top)
    lig = ligand_atoms(top, ligand)
    if macro.size == 0 and lig.size == 0:
        raise ValueError("Neither a macromolecule nor the ligand was found.")
    return {
        "frames": data.frames.tolist(),
        "macro": _rg(data.traj, macro) if macro.size else None,
        "ligand": {"resname": ligand, **_rg(data.traj, lig)} if lig.size else None,
    }


# ── SASA and buried surface area ───────────────────────────────────────


def _residue_sasa(traj: md.Trajectory) -> np.ndarray:
    """Solvent-accessible surface area per residue and frame, in Å² (Shrake-Rupley)."""
    return md.shrake_rupley(traj, mode="residue") * NM2_TO_A2


def sasa(
    pdb_path: str,
    dcd_path: str | None,
    *,
    resids: list[int],
    stride: int = 1,
    ligand: str = "",
    include_ligand: bool = False,
    buried: bool = False,
) -> dict:
    """Per-residue SASA (Å²) of chosen residues, computed in the solute
    (macromolecule plus ligand, no solvent or ions). Optional ligand SASA
    and buried surface area BSA = SASA(macro) + SASA(ligand) − SASA(complex)."""
    data = load(pdb_path, dcd_path, stride)
    top = data.traj.topology
    macro = macro_atoms(top)
    lig = ligand_atoms(top, ligand)
    if macro.size == 0:
        raise ValueError("No macromolecule found for SASA.")
    solute_idx = np.concatenate([macro, lig]) if lig.size else macro
    solute = data.traj.atom_slice(np.sort(solute_idx))
    per_res = _residue_sasa(solute)
    stop = solute.topology

    series = []
    for resid in resids:
        hits = [r.index for r in stop.residues if r.resSeq == resid and (r.is_protein or r.is_nucleic)]
        if not hits:
            series.append({"resid": resid, "label": f"#{resid}", "missing": True})
            continue
        r = stop.residue(hits[0])
        values = per_res[:, hits[0]]
        series.append(
            {
                "resid": resid,
                "label": f"{r.name}{r.resSeq}",
                "values": values.tolist(),
                "stats": stats(values),
            }
        )

    out: dict = {"frames": data.frames.tolist(), "residues": series, "ligand": None, "bsa": None}
    if (include_ligand or buried) and lig.size == 0:
        raise ValueError(f"No ligand residue named '{ligand}' in this topology.")
    if include_ligand or buried:
        lig_res = [r.index for r in stop.residues if r.name == ligand]
        lig_in_complex = per_res[:, lig_res].sum(axis=1)
        if include_ligand:
            out["ligand"] = {
                "resname": ligand,
                "values": lig_in_complex.tolist(),
                "stats": stats(lig_in_complex),
            }
        if buried:
            alone_macro = _residue_sasa(data.traj.atom_slice(macro)).sum(axis=1)
            alone_lig = _residue_sasa(data.traj.atom_slice(lig)).sum(axis=1)
            complex_total = per_res.sum(axis=1)
            bsa = alone_macro + alone_lig - complex_total
            out["bsa"] = {"values": bsa.tolist(), "stats": stats(bsa)}
    return out


# ── centre-of-mass distance ────────────────────────────────────────────


def group_atoms(top: md.Topology, kind: str, value: str, ligand: str) -> np.ndarray:
    """Atoms of one group for the COM distance tool.

    `kind` is protein, nucleic, ligand, resids (`value` lists residue
    numbers) or custom (`value` is an MDTraj selection).
    """
    if kind == "protein":
        idx = top.select("protein")
    elif kind == "nucleic":
        idx = np.array([a.index for a in top.atoms if a.residue.is_nucleic], dtype=int)
    elif kind == "ligand":
        idx = ligand_atoms(top, ligand)
    elif kind == "resids":
        wanted = {int(t) for t in value.replace(",", " ").split() if t.strip().lstrip("-").isdigit()}
        idx = np.array(
            [a.index for a in top.atoms if a.residue.resSeq in wanted and a.residue.name not in _SOLVENT],
            dtype=int,
        )
    elif kind == "custom":
        idx = select(top, value)
    else:
        raise ValueError(f"Unknown selection kind '{kind}'.")
    if idx.size == 0:
        raise ValueError(f"The {kind} selection matches no atoms.")
    return idx


def _summary(top: md.Topology, atoms: np.ndarray) -> dict:
    """Atom and residue counts of a group, with the first residue labels for display."""
    seen: list[str] = []
    for a in atoms:
        r = top.atom(int(a)).residue
        label = f"{r.name}{r.resSeq}"
        if not seen or seen[-1] != label:
            seen.append(label)
    unique = list(dict.fromkeys(seen))
    return {
        "n_atoms": int(atoms.size),
        "n_residues": len(unique),
        "first": unique[:8],
        "more": max(0, len(unique) - 8),
    }


def com_distance(
    pdb_path: str,
    dcd_path: str | None,
    *,
    a_kind: str = "protein",
    a_value: str = "",
    b_kind: str = "ligand",
    b_value: str = "",
    ligand: str = "",
    stride: int = 1,
) -> dict:
    """Distance in Å between the centres of two atom groups, per frame."""
    data = load(pdb_path, dcd_path, stride)
    top = data.traj.topology
    a = group_atoms(top, a_kind, a_value, ligand)
    b = group_atoms(top, b_kind, b_value, ligand)
    # Centre of each group as the plain average of its atom positions
    # (geometric centre; mass weighting would move it by about 0.2 Å).
    ca = data.traj.xyz[:, a].mean(axis=1)
    cb = data.traj.xyz[:, b].mean(axis=1)
    dist = np.linalg.norm(ca - cb, axis=1) * NM_TO_A
    return {
        "frames": data.frames.tolist(),
        "distance": dist.tolist(),
        "stats": stats(dist),
        "a": _summary(top, a),
        "b": _summary(top, b),
    }
