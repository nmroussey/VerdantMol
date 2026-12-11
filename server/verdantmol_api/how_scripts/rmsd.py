#!/usr/bin/env python3
"""VerdantMol · RMSD: how the RMSD tab computes its numbers, step by step.

Science: RMSD = sqrt(mean over atoms of |x(frame) - x(reference)|²), in Å,
after rotating each frame onto the reference so tumbling is not counted.

Requirements:  pip install mdtraj numpy rdkit
Example:
    python rmsd.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --ligand BEN --symmetry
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


def rmsd_without_fit(xyz, ref):
    """Per-frame RMSD (nm) against one reference, no further fitting.
    Code: squared distance per atom, mean over atoms, square root."""
    squared_distance = ((xyz - ref[None]) ** 2).sum(axis=2)  # per frame, per atom
    return np.sqrt(squared_distance.mean(axis=1))


def ligand_molecule(top, atoms, xyz_nm):
    """RDKit molecule for the ligand, with bond orders read from its 3D geometry.
    Science: PDBs rarely store bond orders, so DetermineBonds infers them; it
    needs the net charge, so we try 0, +1, -1, +2, -2 until one fits."""
    lines = [
        f"{top.atom(int(a)).element.symbol} {x:.4f} {y:.4f} {z:.4f}"
        for a, (x, y, z) in zip(atoms, xyz_nm * NM_TO_A, strict=True)
    ]
    block = f"{len(lines)}\n\n" + "\n".join(lines)  # the XYZ file format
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
    """Atom relabellings that leave the molecule unchanged (e.g. a ring flip).
    Code: atoms with equal canonical rank (breakTies=False) are equivalent; keep
    the molecule's self-matches that only swap equivalent atoms."""
    ranks = list(Chem.CanonicalRankAtoms(mol, breakTies=False))
    matches = mol.GetSubstructMatches(mol, uniquify=False, maxMatches=limit, useChirality=False)
    return [list(m) for m in matches if all(ranks[i] == ranks[j] for i, j in enumerate(m))]


def fitted_rmsd(xyz, ref):
    """RMSD after each frame's best rotation + translation onto ref (Kabsch).
    Code: centre both, SVD of the 3x3 covariance H = U S V^T, rotate by U V^T
    (flip the last axis if needed so it is a rotation, not a mirror)."""
    p = xyz - xyz.mean(axis=1, keepdims=True)
    q = ref - ref.mean(axis=0)
    h = np.einsum("fai,aj->fij", p, q)
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(np.einsum("fij,fjk->fik", u, vt)))
    u[:, :, -1] *= d[:, None]
    rotation = np.einsum("fij,fjk->fik", u, vt)
    moved = np.einsum("fai,fij->faj", p, rotation)
    return np.sqrt(((moved - q[None]) ** 2).sum(axis=2).mean(axis=1))


def summary(values):
    return {"mean": float(np.mean(values)), "max": float(np.max(values)), "min": float(np.min(values))}


def plot_symmetry(frames, uncorrected, corrected, chosen, path):
    """Top: ligand RMSD with and without symmetry correction.
    Bottom: which mapping (0 = identity) gave the smallest RMSD in each frame."""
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
    args = parse_args()
    stride = max(1, args.stride)

    # ── Step 1: load the structure and the trajectory ──────────────────
    pdb = md.load(args.topology)
    if args.trajectory:
        traj = md.load(args.trajectory, top=pdb.topology, stride=stride)
    else:
        traj = pdb
    top = traj.topology
    frames = np.arange(traj.n_frames) * stride  # original frame numbers
    print(f"Loaded {traj.n_frames} frames, {traj.n_atoms} atoms.")

    # ── Step 2: choose the atoms to fit on ─────────────────────────────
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

    # ── Step 3: choose the reference structure ─────────────────────────
    if args.reference == "last":
        ref = traj[-1]
    elif args.reference == "frame":
        ref = traj[args.reference_frame]
    else:
        # "PDB / frame 0": the first frame of the run, i.e. the starting structure
        ref = traj[0] if args.trajectory else pdb[0]

    # ── Step 4: superpose every frame on the reference, then measure ───
    # superpose() finds, per frame, the rotation + translation that best
    # overlays the fit atoms on the reference (Kabsch algorithm).
    aligned = traj.superpose(ref, atom_indices=fit, ref_atom_indices=fit)
    rmsd = rmsd_without_fit(aligned.xyz[:, fit], ref.xyz[0, fit]) * NM_TO_A
    results = {"frames": frames.tolist(), "rmsd": rmsd.tolist(), "stats": summary(rmsd), "ligand": None}
    s = results["stats"]
    print(f"RMSD ({label}): mean {s['mean']:.3f} Å, max {s['max']:.3f} Å, min {s['min']:.3f} Å")

    columns = {"frame": frames, "rmsd_A": rmsd}

    # ── Step 5 (optional): ligand RMSD ─────────────────────────────────
    # The ligand is NOT re-fitted: frames stay superposed on the protein,
    # so this measures how the ligand moves inside the pocket.
    lig = np.array([a.index for a in top.atoms if a.residue.name == args.ligand.strip()], dtype=int)
    if args.ligand.strip() and lig.size:
        plain = rmsd_without_fit(aligned.xyz[:, lig], ref.xyz[0, lig]) * NM_TO_A
        results["ligand"] = {"resname": args.ligand, "rmsd": plain.tolist(), "stats": summary(plain)}
        columns["ligand_rmsd_A"] = plain
        s = results["ligand"]["stats"]
        print(f"Ligand RMSD: mean {s['mean']:.3f} Å, max {s['max']:.3f} Å, min {s['min']:.3f} Å")

        # ── Step 6 (optional): symmetry correction ─────────────────────
        # Science: fit the ligand onto itself (shape change, not pocket motion),
        # then per frame keep the smallest RMSD over symmetric relabellings.
        if args.symmetry:
            ref_lig = ref.xyz[0, lig]
            mol, perception = ligand_molecule(top, lig, ref_lig)
            perms = symmetry_mappings(mol)
            print(f"Ligand: {Chem.MolToSmiles(Chem.RemoveHs(mol))} ({perception})")
            # Rows = mappings, columns = frames; argmin says which mapping won.
            all_rmsd = np.stack([fitted_rmsd(aligned.xyz[:, lig], ref_lig[p]) for p in perms])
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

    # ── Step 7: save ───────────────────────────────────────────────────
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
