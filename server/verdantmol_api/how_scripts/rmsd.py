#!/usr/bin/env python3
"""VerdantMol · RMSD: how the RMSD tool computes its numbers, step by step.

Science: RMSD = sqrt(mean over atoms of |x(frame) - x(reference)|²), in Å,
after rotating each frame onto the reference so tumbling is not counted.

Requirements:  pip install mdtraj numpy rdkit
Example:
    python rmsd.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --ligand BEN --symmetry
"""

# Packages and functions: mdtraj: load, Trajectory.superpose (Kabsch fit), Topology.select · numpy:
# linalg.svd, einsum · rdkit: Chem.MolFromXYZBlock, rdDetermineBonds.DetermineBonds,
# Chem.CanonicalRankAtoms, Mol.GetSubstructMatches

import argparse
import csv
import json

import mdtraj as md
import numpy as np
from rdkit import Chem
from rdkit.Chem import rdDetermineBonds

NM_TO_A = 10.0  # MDTraj stores coordinates in nanometres; we report ångström


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``selection`` is an MDTraj selection
            (empty = backbone); ``reference`` is "pdb", "last" or "frame" with
            ``reference_frame`` a zero-based index; ``ligand`` is a residue name;
            ``symmetry`` a flag; ``stride`` a frame step; the rest are file paths.
    """
    p = argparse.ArgumentParser(description="Backbone and ligand RMSD over a trajectory.")
    p.add_argument("--topology", required=True, help="Topology file (PDB) with atom names and residues.")
    p.add_argument("--trajectory", help="Trajectory file (DCD, XTC, ...). Omit to use the PDB alone.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument(
        "--selection",
        default="",
        help="Atoms to fit and measure, in MDTraj selection syntax (e.g. 'protein and name CA'). "
        "Empty means the backbone.",
    )
    p.add_argument(
        "--reference",
        choices=["pdb", "last", "frame"],
        default="pdb",
        help="pdb = first frame (the starting structure), last = last frame, frame = --reference-frame.",
    )
    p.add_argument(
        "--reference-frame", type=int, default=0, help="0-based frame index for --reference frame."
    )
    p.add_argument("--ligand", default="", help="Ligand residue name (e.g. BEN) for a ligand RMSD.")
    p.add_argument("--symmetry", action="store_true", help="Correct the ligand RMSD for symmetric atoms.")
    p.add_argument("--png", help="With --symmetry: save the corrected/uncorrected and mapping chart here.")
    p.add_argument("--csv", help="Write per-frame values to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def image_near_protein(traj):
    """Bring every non-polymer residue back next to the protein, frame by frame.

    In a periodic box a molecule that leaves one side re-enters on the other.
    Each residue that is not protein or nucleic acid is shifted, whole, by whole
    box lengths to its copy (periodic image) nearest the macromolecule's centre.

    Args:
        traj (md.Trajectory): the loaded trajectory, coordinates in nm. It is
            changed in place.

    Returns:
        md.Trajectory: the same object, re-imaged. Returned untouched when the
            file stores no box (``unitcell_lengths`` is None).
    """
    if traj.unitcell_lengths is None:
        return traj
    top = traj.topology

    # The macromolecule's centre in every frame, shape (frames, 3), in nm.
    macro = np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic])
    centre = traj.xyz[:, macro].mean(axis=1)
    box = traj.unitcell_lengths

    # round(offset / box) counts how many whole boxes away a residue sits;
    # subtracting that many box lengths brings it to the nearest copy.
    for res in top.residues:
        if res.is_protein or res.is_nucleic:
            continue
        idx = [a.index for a in res.atoms]
        shift = box * np.round((traj.xyz[:, idx].mean(axis=1) - centre) / box)
        traj.xyz[:, idx] -= shift[:, None, :]
    return traj


def rmsd_without_fit(xyz, ref):
    """RMSD of every frame against one reference, with no further fitting.

    Args:
        xyz (np.ndarray): coordinates, shape (frames, atoms, 3), in nm.
        ref (np.ndarray): reference coordinates for the same atoms in the same
            order, shape (atoms, 3), in nm.

    Returns:
        np.ndarray: RMSD per frame, shape (frames,), in nm.
    """
    # Squared distance per atom, mean over atoms, square root.
    squared_distance = ((xyz - ref[None]) ** 2).sum(axis=2)  # per frame, per atom
    return np.sqrt(squared_distance.mean(axis=1))


def ligand_molecule(top, atoms, xyz_nm):
    """Build an RDKit molecule for the ligand, with bond orders read from its 3D shape.

    Args:
        top (md.Topology): the system's topology (for element symbols).
        atoms (np.ndarray): zero-based indices of the ligand atoms.
        xyz_nm (np.ndarray): their coordinates in one frame, shape (atoms, 3), nm.

    Returns:
        tuple[Chem.Mol, str]: the molecule (atom order = ``atoms`` order) and a
            note on how its bonds were found.

    Note:
        PDBs rarely store bond orders, so DetermineBonds infers them; it needs the
        net charge, so we try 0, +1, -1, +2, -2. If none fits, only single bonds.
    """
    # The XYZ file format: atom count, a blank comment line, then "element x y z" in Å.
    lines = [
        f"{top.atom(int(a)).element.symbol} {x:.4f} {y:.4f} {z:.4f}"
        for a, (x, y, z) in zip(atoms, xyz_nm * NM_TO_A, strict=True)
    ]
    block = f"{len(lines)}\n\n" + "\n".join(lines)
    for charge in (0, 1, -1, 2, -2):
        mol = Chem.MolFromXYZBlock(block)
        try:
            rdDetermineBonds.DetermineBonds(mol, charge=charge)
        except Exception:
            continue  # no valid bond ordering with this charge
        return mol, f"bond orders perceived, net charge {charge:+d}"
    mol = Chem.MolFromXYZBlock(block)
    rdDetermineBonds.DetermineConnectivity(mol)  # fallback: single bonds only
    return mol, "connectivity only"


def symmetry_mappings(mol, limit=5000):
    """List the atom relabellings that leave the molecule unchanged (e.g. a ring flip).

    Args:
        mol (Chem.Mol): the ligand, with bonds.
        limit (int): the most self-matches RDKit may return; guards against
            very symmetric molecules taking forever.

    Returns:
        list[list[int]]: each mapping as a list where entry i is the atom that
            atom i may be swapped with; the identity [0, 1, 2, ...] is included.
    """
    # Atoms with equal canonical rank (breakTies=False) are chemically equivalent;
    # keep only the self-matches that swap equivalent atoms.
    ranks = list(Chem.CanonicalRankAtoms(mol, breakTies=False))
    matches = mol.GetSubstructMatches(mol, uniquify=False, maxMatches=limit, useChirality=False)
    return [list(m) for m in matches if all(ranks[i] == ranks[j] for i, j in enumerate(m))]


def ligand_near_reference(xyz, box, lig, fit, ref):
    """Move the ligand, whole, to its periodic image nearest the spot it held in the reference.

    Args:
        xyz (np.ndarray): all coordinates, shape (frames, atoms, 3), in nm.
        box (np.ndarray | None): box edge lengths per frame, shape (frames, 3), nm.
        lig (np.ndarray): zero-based ligand atom indices.
        fit (np.ndarray): zero-based indices of the fit atoms (e.g. backbone).
        ref (np.ndarray): reference coordinates of all atoms, shape (atoms, 3), nm.

    Returns:
        np.ndarray: a shifted copy of ``xyz`` (the input is not changed); ``xyz``
            itself when there is no box or no ligand.

    Note:
        Shifts are whole box vectors, so the physics is unchanged; it only stops a
        free ligand from appearing on the far side of the box.
    """
    if box is None or lig.size == 0:
        return xyz

    # Per frame, a Kabsch fit of the fit atoms onto the reference: SVD of the
    # covariance H = U S V^T gives the best rotation U V^T.
    p_centre = xyz[:, fit].mean(axis=1)
    q_centre = ref[fit].mean(axis=0)
    h = np.einsum("fai,aj->fij", xyz[:, fit] - p_centre[:, None], ref[fit] - q_centre)
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(np.einsum("fij,fjk->fik", u, vt)))
    u[:, :, -1] *= d[:, None]  # a rotation, not a mirror
    rotation = np.einsum("fij,fjk->fik", u, vt)

    # Carry the reference ligand centre into each frame; round(offset / box) picks the image.
    target = p_centre + np.einsum("j,fij->fi", ref[lig].mean(axis=0) - q_centre, rotation)
    shift = box * np.round((xyz[:, lig].mean(axis=1) - target) / box)
    out = xyz.copy()
    out[:, lig] -= shift[:, None, :]
    return out


def summary(values):
    """Mean, maximum and minimum of a series.

    Args:
        values (np.ndarray): the per-frame values (here RMSD in Å).

    Returns:
        dict[str, float]: ``{"mean", "max", "min"}`` as plain Python floats.
    """
    return {"mean": float(np.mean(values)), "max": float(np.max(values)), "min": float(np.min(values))}


def plot_symmetry(frames, uncorrected, corrected, chosen, path):
    """Save a two-panel chart of the symmetry correction.

    Args:
        frames (list[int]): frame numbers for the x axis.
        uncorrected (list[float]): ligand RMSD per frame without correction, Å.
        corrected (np.ndarray): ligand RMSD per frame after correction, Å.
        chosen (np.ndarray): index of the winning mapping per frame (0 = identity).
        path (str): where to save the PNG.

    Returns:
        None. The top panel shows both RMSD curves, the bottom panel which
            mapping gave the smallest RMSD in each frame.
    """
    # "Agg" draws to files only, so no window is needed.
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (a, b) = plt.subplots(2, 1, figsize=(8, 5), sharex=True, height_ratios=[2, 1])
    a.plot(frames, uncorrected, color="#E0A030", label="Uncorrected")
    a.plot(frames, corrected, color="#228B22", label="Corrected")
    a.set_ylabel("Ligand RMSD (Å)")
    a.legend()

    b.step(frames, chosen, where="mid", color="#6236F1")
    b.set_ylabel("Mapping")
    b.set_xlabel("Frame")
    fig.savefig(path, dpi=150, bbox_inches="tight")


def main():
    """Compute the RMSD of the fit atoms (and optionally the ligand) in every frame.

    Prints mean / max / min RMSD in Å for the fit atoms, the ligand and, with
    ``--symmetry``, the symmetry-corrected ligand RMSD and which mapping won.
    Optionally writes per-frame values to CSV and JSON and a chart to PNG.

    Returns:
        None.
    """
    args = parse_args()
    stride = max(1, args.stride)

    # Step 1: load the structure and the trajectory.
    pdb = md.load(args.topology)
    if args.trajectory:
        traj = image_near_protein(md.load(args.trajectory, top=pdb.topology, stride=stride))
    else:
        traj = pdb
    top = traj.topology
    frames = np.arange(traj.n_frames) * stride  # original frame numbers
    print(f"Loaded {traj.n_frames} frames, {traj.n_atoms} atoms.")

    # Step 2: choose the atoms to fit on.
    if args.selection.strip():
        fit = top.select(args.selection)
        label = args.selection
    else:
        fit = top.select("backbone")  # protein N, CA, C, O
        if fit.size == 0:  # a nucleic acid: use its sugar-phosphate backbone
            fit = top.select(
                'name P or name "O5\'" or name "C5\'" or name "C4\'" or name "C3\'" or name "O3\'"'
            )
        label = "backbone"
    if fit.size == 0:
        raise SystemExit("No atoms to fit on: give --selection.")
    print(f"Fitting on {fit.size} atoms ({label}).")

    # Step 3: choose the reference structure.
    if args.reference == "last":
        ref = traj[-1]
    elif args.reference == "frame":
        ref = traj[args.reference_frame]
    else:
        # "PDB / frame 0": the first frame of the run, i.e. the starting structure
        ref = traj[0] if args.trajectory else pdb[0]

    # Step 4: superpose every frame on the reference, then measure.
    # A free ligand is first moved to its periodic image nearest its reference spot.
    # superpose() then overlays the fit atoms on the reference (Kabsch algorithm).
    lig = np.array([a.index for a in top.atoms if a.residue.name == args.ligand.strip()], dtype=int)
    traj.xyz = ligand_near_reference(traj.xyz, traj.unitcell_lengths, lig, fit, ref.xyz[0])
    aligned = traj.superpose(ref, atom_indices=fit, ref_atom_indices=fit)
    rmsd = rmsd_without_fit(aligned.xyz[:, fit], ref.xyz[0, fit]) * NM_TO_A
    results = {"frames": frames.tolist(), "rmsd": rmsd.tolist(), "stats": summary(rmsd), "ligand": None}
    s = results["stats"]
    print(f"RMSD ({label}): mean {s['mean']:.3f} Å, max {s['max']:.3f} Å, min {s['min']:.3f} Å")

    columns = {"frame": frames, "rmsd_A": rmsd}

    # Step 5 (optional): ligand RMSD. The ligand is NOT re-fitted: frames stay
    # superposed on the protein, so this measures how the ligand moves in the pocket.
    if args.ligand.strip() and lig.size:
        plain = rmsd_without_fit(aligned.xyz[:, lig], ref.xyz[0, lig]) * NM_TO_A
        results["ligand"] = {"resname": args.ligand, "rmsd": plain.tolist(), "stats": summary(plain)}
        columns["ligand_rmsd_A"] = plain
        s = results["ligand"]["stats"]
        print(f"Ligand RMSD: mean {s['mean']:.3f} Å, max {s['max']:.3f} Å, min {s['min']:.3f} Å")

        # Step 6 (optional): symmetry correction. Same superposed frames as above (no
        # ligand refit); per frame keep the smallest RMSD over symmetric relabellings.
        if args.symmetry:
            ref_lig = ref.xyz[0, lig]
            mol, perception = ligand_molecule(top, lig, ref_lig)
            perms = symmetry_mappings(mol)
            print(f"Ligand: {Chem.MolToSmiles(Chem.RemoveHs(mol))} ({perception})")

            # Rows = mappings, columns = frames; argmin says which mapping won.
            all_rmsd = np.stack([rmsd_without_fit(aligned.xyz[:, lig], ref_lig[p]) for p in perms])
            chosen = all_rmsd.argmin(axis=0)
            best = all_rmsd.min(axis=0) * NM_TO_A
            results["ligand"]["symmetry"] = {
                "n_permutations": len(perms),
                "rmsd_corrected": best.tolist(),
                "chosen_mapping": chosen.tolist(),
                "stats_corrected": summary(best),
            }
            columns["ligand_rmsd_corrected_A"] = best
            columns["symmetry_mapping"] = chosen

            s = results["ligand"]["symmetry"]["stats_corrected"]
            print(f"{len(perms)} symmetric relabellings found (including the identity).")
            print(f"Corrected ligand RMSD: mean {s['mean']:.3f} Å, max {s['max']:.3f} Å")
            used = np.bincount(chosen, minlength=len(perms))
            print("Frames won by each mapping:", ", ".join(f"{i}: {n}" for i, n in enumerate(used) if n))
            if args.png:
                plot_symmetry(results["frames"], results["ligand"]["rmsd"], best, chosen, args.png)
    elif args.ligand.strip():
        print(f"No residue named {args.ligand} found; skipping ligand RMSD.")

    # Step 7: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(columns.keys())
            w.writerows(zip(*columns.values(), strict=True))
        print(f"Wrote {args.csv}")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(results, fh)


if __name__ == "__main__":
    main()
