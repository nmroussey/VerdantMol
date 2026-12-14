#!/usr/bin/env python3
"""VerdantMol · DSSP: how the DSSP tool assigns secondary structure.

Science: DSSP finds backbone N-H···O=C hydrogen bonds from their electrostatic
energy; their repeating patterns mark helices (H), strands (E) or coil (C).

Requirements:  pip install mdtraj numpy
Example:
    python dssp.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --csv dssp.csv
"""

# Packages and functions: mdtraj: load, compute_dssp (simplified=True)

import argparse
import csv
import json

import mdtraj as md
import numpy as np


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``stride`` is a frame step;
            ``topology``, ``trajectory``, ``csv`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Per-residue secondary structure (H/E/C) for every frame.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write a residue x frame table of H/E/C letters.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def main():
    """Assign H / E / C to every protein residue in every frame.

    Prints the share of helix, sheet and coil over all residue-frames and
    optionally writes the residue x frame letter table to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()
    stride = max(1, args.stride)

    # Step 1: load only protein atoms; DSSP uses just the backbone (and H).
    protein = md.load_topology(args.topology).select("protein")
    traj = md.load(args.trajectory, top=args.topology, stride=stride, atom_indices=protein)

    # Step 2: run DSSP. simplified=True folds DSSP's 8 classes into 3:
    # H (α, 3-10, π helix), E (strand, bridge), C (turn, bend, loop).
    codes = md.compute_dssp(traj, simplified=True)  # (frames, residues) of letters

    # Step 3: drop residues DSSP cannot assign ("NA", e.g. caps) and turn the
    # table so each row is one residue through time.
    residues = list(traj.topology.residues)
    keep = [i for i in range(len(residues)) if codes[0, i] != "NA"]
    table = codes[:, keep].T
    labels = [f"{residues[i].name}{residues[i].resSeq}" for i in keep]
    for c, name in (("H", "helix"), ("E", "sheet"), ("C", "coil")):
        print(f"{name}: {100 * (table == c).mean():.1f}% of residue-frames")
    print(f"{len(labels)} residues · {traj.n_frames} frames")

    # Step 4: save. JSON stores each residue's history as one string, e.g. "HHHCC".
    frames = np.arange(traj.n_frames) * stride
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["residue", *frames])
            w.writerows([lab, *row] for lab, row in zip(labels, table.tolist(), strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": labels, "codes": ["".join(r) for r in table]}, fh)


if __name__ == "__main__":
    main()
