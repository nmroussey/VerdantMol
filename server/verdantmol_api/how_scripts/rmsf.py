#!/usr/bin/env python3
"""VerdantMol · RMSF: how the RMSF tool computes its numbers, step by step.

Science: RMSF_i = sqrt(mean over frames of |x_i(t) - <x_i>|²), how much each
residue's Cα (or P) wiggles around its average position, in Å.

Requirements:  pip install mdtraj numpy
Example:
    python rmsf.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --csv rmsf.csv
"""

# Packages and functions: mdtraj: load, Trajectory.superpose, Topology.select · numpy: mean, sqrt

import argparse
import csv
import json

import mdtraj as md
import numpy as np

NM_TO_A = 10.0  # MDTraj works in nanometres; we report ångström


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``stride`` is a frame step;
            ``topology``, ``trajectory``, ``csv`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Per-residue RMSF (Å) of Cα or P atoms.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write residue, resid, RMSF to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def main():
    """Compute each residue's RMSF from its Cα (protein) or P (nucleic acid) atom.

    Prints the mean, maximum and minimum RMSF in Å and the five most flexible
    residues; optionally writes per-residue values to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()

    # Step 1: load.
    traj = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))
    top = traj.topology
    print(f"Read {traj.n_frames} frames.")

    # Step 2: one atom per residue.
    atoms = top.select("protein and name CA")
    kind = "CA"
    if atoms.size == 0:  # no protein: try a nucleic acid's phosphorus atoms
        atoms, kind = top.select("name P"), "P"
    if atoms.size == 0:
        raise SystemExit("No Cα or P atoms: RMSF needs a protein or nucleic acid.")
    print(f"Using {atoms.size} {kind} atoms.")

    # Step 3: superpose every frame on the first, on those atoms, so only
    # internal motion is left (not the whole molecule tumbling).
    aligned = traj.superpose(traj, 0, atom_indices=atoms)
    xyz = aligned.xyz[:, atoms]  # (frames, atoms, 3)

    # Step 4: fluctuation around the average position.
    mean_position = xyz.mean(axis=0)  # (atoms, 3)
    squared = ((xyz - mean_position) ** 2).sum(axis=2)  # (frames, atoms)
    rmsf = np.sqrt(squared.mean(axis=0)) * NM_TO_A  # (atoms,) in Å

    # Step 5: report, labelling each value with its residue.
    rows = []
    for a, value in zip(atoms, rmsf, strict=True):
        r = top.atom(int(a)).residue
        rows.append({"residue": f"{r.name}{r.resSeq}", "resid": int(r.resSeq), "rmsf": float(value)})
    print(f"RMSF: mean {rmsf.mean():.2f} Å, max {rmsf.max():.2f} Å, min {rmsf.min():.2f} Å")
    print("Most flexible:", ", ".join(r["residue"] for r in sorted(rows, key=lambda r: -r["rmsf"])[:5]))

    # Step 6: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["residue", "resid", "rmsf_A"])
            w.writerows([r["residue"], r["resid"], r["rmsf"]] for r in rows)
        print(f"Wrote {args.csv}")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"atom_kind": kind, "residues": rows}, fh)


if __name__ == "__main__":
    main()
