"""Secondary structure over a trajectory (DSSP)."""

from __future__ import annotations

import mdtraj as md
import numpy as np


def dssp(pdb_path: str, dcd_path: str | None, *, stride: int = 1) -> dict:
    """Simplified DSSP (H helix, E sheet, C coil) per protein residue and frame.

    Returns one string per residue with one letter per kept frame, so the web
    heatmap and the CSV can be built without a frames x residues JSON array.
    """
    top = md.load_topology(pdb_path)
    protein = top.select("protein")
    if protein.size == 0:
        raise ValueError("DSSP needs a protein.")
    if dcd_path:
        traj = md.load(dcd_path, top=pdb_path, stride=max(1, stride), atom_indices=protein)
    else:
        traj = md.load(pdb_path, atom_indices=protein)
    codes = md.compute_dssp(traj, simplified=True)  # (frames, residues)
    residues = list(traj.topology.residues)
    keep = [i for i in range(len(residues)) if codes[0, i] != "NA"]
    columns = codes[:, keep].T
    counts = {c: float((columns == c).mean()) for c in ("H", "E", "C")}
    return {
        "residues": [f"{residues[i].name}{residues[i].resSeq}" for i in keep],
        "frames": (np.arange(traj.n_frames) * max(1, stride)).tolist(),
        "codes": ["".join(row) for row in columns],
        "fractions": counts,
    }


# ── backbone and side-chain dihedrals ──────────────────────────────────

CHI_FUNCS = {
    1: md.compute_chi1,
    2: md.compute_chi2,
    3: md.compute_chi3,
    4: md.compute_chi4,
    5: md.compute_chi5,
}
HIST_BIN_DEG = 10.0
KDE_BANDWIDTH_DEG = 15.0


def _load_protein(pdb_path: str, dcd_path: str | None, stride: int) -> md.Trajectory:
    """Load only the protein atoms (every stride-th frame); ValueError if there are none."""
    top = md.load_topology(pdb_path)
    protein = top.select("protein")
    if protein.size == 0:
        raise ValueError("This tool needs a protein.")
    if dcd_path:
        return md.load(dcd_path, top=pdb_path, stride=max(1, stride), atom_indices=protein)
    return md.load(pdb_path, atom_indices=protein)


def _by_resid(
    traj: md.Trajectory, indices: np.ndarray, angles: np.ndarray, pos: int
) -> dict[int, np.ndarray]:
    """resSeq -> per-frame angle in degrees; `pos` is the atom of the quartet
    that belongs to the residue (1 for phi/psi/chi: N or CA)."""
    top = traj.topology
    return {
        top.atom(int(q[pos])).residue.resSeq: np.degrees(angles[:, k].astype(float))
        for k, q in enumerate(indices)
    }


def phi_psi(pdb_path: str, dcd_path: str | None, *, resids: list[int], stride: int = 1) -> dict:
    """Backbone φ/ψ (degrees, −180..180) per frame for the chosen residues."""
    if not resids:
        raise ValueError("Pick one or more residues first.")
    traj = _load_protein(pdb_path, dcd_path, stride)
    phi = _by_resid(traj, *md.compute_phi(traj), pos=2)  # N-CA: the residue's own N is atom 1, CA atom 2
    psi = _by_resid(traj, *md.compute_psi(traj), pos=1)  # N-CA-C-N(next): CA is atom 1
    names = {r.resSeq: r.name for r in traj.topology.residues}
    rows, missing = [], []
    for resid in resids:
        if resid in phi and resid in psi:
            rows.append(
                {
                    "label": f"{names[resid]}{resid}",
                    "resid": resid,
                    "phi": np.round(phi[resid], 2).tolist(),
                    "psi": np.round(psi[resid], 2).tolist(),
                    "phi_density": circular_histogram_and_kde(phi[resid]),
                    "psi_density": circular_histogram_and_kde(psi[resid]),
                }
            )
        else:
            missing.append(resid)
    if not rows:
        raise ValueError("None of these residues has both φ and ψ (termini have only one).")
    return {
        "frames": (np.arange(traj.n_frames) * max(1, stride)).tolist(),
        "residues": rows,
        "missing": missing,
    }


def circular_histogram_and_kde(values_deg: np.ndarray) -> dict:
    """Histogram (10° bins) and a wrapped-Gaussian KDE, both as densities per
    degree over −180..180, so they share one y axis."""
    edges = np.arange(-180.0, 180.0 + HIST_BIN_DEG, HIST_BIN_DEG)
    hist, _ = np.histogram(values_deg, bins=edges, density=True)
    grid = np.arange(-180.0, 181.0, 2.0)
    diff = (grid[:, None] - values_deg[None, :] + 180.0) % 360.0 - 180.0  # shortest angle on the circle
    kde = np.exp(-0.5 * (diff / KDE_BANDWIDTH_DEG) ** 2).mean(axis=1) / (
        KDE_BANDWIDTH_DEG * np.sqrt(2 * np.pi)
    )
    return {
        "bin_centres": (0.5 * (edges[1:] + edges[:-1])).tolist(),
        "hist": np.round(hist, 6).tolist(),
        "grid": grid.tolist(),
        "kde": np.round(kde, 6).tolist(),
    }


def chi_angles(
    pdb_path: str, dcd_path: str | None, *, resids: list[int], which: list[int], stride: int = 1
) -> dict:
    """Side-chain χ1–χ5 distributions for the chosen residues."""
    if not resids:
        raise ValueError("Pick one or more residues first.")
    which = sorted({w for w in which if w in CHI_FUNCS}) or [1]
    traj = _load_protein(pdb_path, dcd_path, stride)
    tables = {n: _by_resid(traj, *CHI_FUNCS[n](traj), pos=1) for n in which}
    names = {r.resSeq: r.name for r in traj.topology.residues}
    rows = []
    for resid in resids:
        if resid not in names:
            rows.append({"resid": resid, "label": f"#{resid}", "chis": [], "notes": ["Not in this protein."]})
            continue
        chis, notes = [], []
        for n in which:
            if resid in tables[n]:
                values = tables[n][resid]
                chis.append(
                    {"chi": n, "values": np.round(values, 2).tolist(), **circular_histogram_and_kde(values)}
                )
            else:
                notes.append(f"{names[resid]} has no χ{n}.")
        rows.append({"resid": resid, "label": f"{names[resid]}{resid}", "chis": chis, "notes": notes})
    return {"n_frames": traj.n_frames, "residues": rows}


# ── native contacts ────────────────────────────────────────────────────


def native_contacts(
    pdb_path: str, dcd_path: str | None, *, cutoff_ang: float = 8.0, ref_frame: int = 0, stride: int = 1
) -> dict:
    """Q(t): the fraction of the reference frame's contacts still within the
    cutoff. Contacts are Cα–Cα (protein) or P–P (nucleic) pairs at least three
    residues apart in sequence."""
    if not 4.0 <= cutoff_ang <= 20.0:
        raise ValueError("Cutoff must be between 4 and 20 Å.")
    top = md.load_topology(pdb_path)
    atoms, kind = top.select("protein and name CA"), "Cα"
    if atoms.size == 0:
        atoms, kind = top.select("name P"), "P"
    if atoms.size < 4:
        raise ValueError("Native contacts need a protein (Cα) or nucleic acid (P).")
    traj = md.load(dcd_path, top=pdb_path, stride=max(1, stride)) if dcd_path else md.load(pdb_path)
    if not 0 <= ref_frame < traj.n_frames:
        raise ValueError(f"Reference frame must be between 0 and {traj.n_frames - 1}.")
    i, j = np.triu_indices(atoms.size, k=3)  # sequence separation >= 3
    pairs = np.column_stack([atoms[i], atoms[j]])
    d = md.compute_distances(traj, pairs) * 10.0
    native = d[ref_frame] < cutoff_ang
    if not native.any():
        raise ValueError("No contacts within the cutoff in the reference frame.")
    q = (d[:, native] < cutoff_ang).mean(axis=1)
    return {
        "frames": (np.arange(traj.n_frames) * max(1, stride)).tolist(),
        "q": np.round(q, 4).tolist(),
        "stats": {"mean": float(q.mean()), "min": float(q.min()), "max": float(q.max())},
        "n_contacts": int(native.sum()),
        "atom_kind": kind,
    }


# ── user-defined angle and dihedral ────────────────────────────────────


def ligand_atom_list(pdb_path: str, ligand: str) -> list[dict]:
    """Atoms of the ligand for the picker chips (label like N1#4173 = name#serial)."""
    top = md.load_topology(pdb_path)
    return [
        {"index": a.index, "label": f"{a.name}#{a.serial or a.index + 1}", "element": a.element.symbol}
        for a in top.atoms
        if a.residue.name == ligand
    ]


def resolve_atoms(top: md.Topology, atoms: list[int] | None, selections: list[str] | None) -> list[int]:
    """Atom indices from picked indices, or from one selection string per atom
    (each must match exactly one atom)."""
    if atoms:
        return [int(a) for a in atoms]
    out = []
    for k, text in enumerate(selections or [], start=1):
        try:
            hit = top.select(text)
        except Exception as e:  # MDTraj raises several types for bad syntax
            raise ValueError(f"Atom {k}: selection not understood ({e}).") from e
        if hit.size != 1:
            raise ValueError(f"Atom {k}: '{text}' matches {hit.size} atoms; it must match exactly one.")
        out.append(int(hit[0]))
    return out


def geometry_series(
    pdb_path: str,
    dcd_path: str | None,
    *,
    kind: str,
    atoms: list[int] | None = None,
    selections: list[str] | None = None,
    degrees: bool = True,
    stride: int = 1,
) -> dict:
    """A 3-atom angle or a 4-atom dihedral over the trajectory."""
    need = 3 if kind == "angle" else 4
    traj = md.load(dcd_path, top=pdb_path, stride=max(1, stride)) if dcd_path else md.load(pdb_path)
    idx = resolve_atoms(traj.topology, atoms, selections)
    if len(idx) != need:
        raise ValueError(f"A {kind} needs exactly {need} atoms.")
    group = np.array([idx])
    values = md.compute_angles(traj, group) if kind == "angle" else md.compute_dihedrals(traj, group)
    values = values[:, 0].astype(float)
    if degrees:
        values = np.degrees(values)
    names = [f"{traj.topology.atom(i).residue}:{traj.topology.atom(i).name}" for i in idx]
    return {
        "frames": (np.arange(traj.n_frames) * max(1, stride)).tolist(),
        "values": np.round(values, 4).tolist(),
        "stats": {"mean": float(values.mean()), "min": float(values.min()), "max": float(values.max())},
        "atoms": names,
        "unit": "°" if degrees else "rad",
    }
