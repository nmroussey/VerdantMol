#!/usr/bin/env python3
"""VerdantMol · COM distance: how the COM Distance tab computes its numbers.

Science: the distance between the centres of two atom groups, per frame, in Å.
Each centre is the plain average of the group's atom positions (geometric centre).

Requirements:  pip install mdtraj numpy
Example:
    python com.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --a protein --b ligand --ligand BEN
"""

# Packages and functions: mdtraj: load, Topology.select · numpy: mean (centre), linalg.norm (distance)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

NM_TO_A = 10.0
SOLVENT = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "SPC", "T3P", "H2O"}


def parse_args():
    kinds = ["protein", "nucleic", "ligand", "resids", "custom"]
    p = argparse.ArgumentParser(description="Centre-to-centre distance between two atom groups.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--a", choices=kinds, default="protein", help="Kind of group A.")
    p.add_argument("--a-value", default="", help="Residue numbers or selection text for group A.")
    p.add_argument("--b", choices=kinds, default="ligand", help="Kind of group B.")
    p.add_argument("--b-value", default="", help="Residue numbers or selection text for group B.")
    p.add_argument("--ligand", default="", help="Ligand residue name, for kind 'ligand'.")
    p.add_argument("--csv", help="Write per-frame distances to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def group(top, kind, value, ligand):
    """Atom indices of one group.
    Code: 'resids' is a list of PDB residue numbers (water excluded); 'custom'
    is any MDTraj selection string such as 'resname HIS and name NE2'."""
    if kind == "protein":
        return top.select("protein")
    if kind == "nucleic":
        return np.array([a.index for a in top.atoms if a.residue.is_nucleic])
    if kind == "ligand":
        return np.array([a.index for a in top.atoms if a.residue.name == ligand])
    if kind == "resids":
        wanted = {int(t) for t in value.replace(",", " ").split()}
        return np.array(
            [a.index for a in top.atoms if a.residue.resSeq in wanted and a.residue.name not in SOLVENT]
        )
    return top.select(value)


def main():
    args = parse_args()
    stride = max(1, args.stride)
    traj = md.load(args.trajectory, top=args.topology, stride=stride)
    a = group(traj.topology, args.a, args.a_value, args.ligand)
    b = group(traj.topology, args.b, args.b_value, args.ligand)
    if a.size == 0 or b.size == 0:
        raise SystemExit("One of the groups matches no atoms.")
    print(f"Group A: {a.size} atoms, group B: {b.size} atoms.")

    # Code: xyz is (frames, atoms, 3); averaging over axis 1 gives each
    # frame's centre, and the norm of the difference is the distance.
    centre_a = traj.xyz[:, a].mean(axis=1)
    centre_b = traj.xyz[:, b].mean(axis=1)
    distance = np.linalg.norm(centre_a - centre_b, axis=1) * NM_TO_A
    print(f"Distance: mean {distance.mean():.2f} Å, max {distance.max():.2f} Å, min {distance.min():.2f} Å")

    frames = np.arange(traj.n_frames) * stride
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "distance_A"])
            w.writerows(zip(frames, distance, strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"frames": frames.tolist(), "distance": distance.tolist()}, fh)


if __name__ == "__main__":
    main()
