#!/usr/bin/env python3
"""VerdantMol · Native contacts: how the Native Contacts tool computes Q(t).

Science: Q is the fraction of contacts present in a reference ("native")
structure that survive in each frame: 1 = fully native, 0 = none left.

Requirements:  pip install mdtraj numpy
Example:
    python native.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --cutoff 8
"""

# Q here is our own definition: Cα/P pairs ≥3 residues apart, native if under the cutoff in the reference.
# MDAnalysis's Contacts defines it differently. On trypsin at 8 Å: this script 0.903 (mean Q), its default
# hard_cut 0.508, radius_cut on the same group 0.946 (it also counts self, neighbour and repeated pairs).

# Packages and functions: mdtraj: load, compute_distances, Topology.select · numpy: triu_indices

import argparse
import csv
import json

import mdtraj as md
import numpy as np


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``cutoff`` is in Å, ``ref_frame`` a
            zero-based frame index (after the stride), ``stride`` a frame step;
            ``topology``, ``trajectory``, ``csv`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Fraction of native contacts Q per frame.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--cutoff", type=float, default=8.0, help="Contact cutoff in Å, 4-20 (default 8).")
    p.add_argument("--ref-frame", type=int, default=0, help="0-based reference frame (default 0).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write frame, Q to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def main():
    """Compute the fraction of native contacts Q in every frame.

    Prints the number of native contacts and the mean, minimum and maximum Q
    (0-1); optionally writes the per-frame Q to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()
    traj = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))

    # Step 1: one atom per residue: Cα for proteins, P for nucleic acids.
    atoms = traj.topology.select("protein and name CA")
    if atoms.size == 0:
        atoms = traj.topology.select("name P")

    # Step 2: candidate pairs at least 3 residues apart in sequence, so that
    # neighbours bonded along the chain (always close) do not count.
    i, j = np.triu_indices(atoms.size, k=3)
    pairs = np.column_stack([atoms[i], atoms[j]])
    distances = md.compute_distances(traj, pairs) * 10.0  # (frames, pairs) in Å

    # Step 3: native contacts are the pairs within the cutoff in the reference frame.
    native = distances[args.ref_frame] < args.cutoff
    print(f"{native.sum()} native contacts in frame {args.ref_frame}")

    # Step 4: Q per frame = share of those pairs still within the cutoff.
    q = (distances[:, native] < args.cutoff).mean(axis=1)
    print(f"Q: mean {q.mean():.3f}, min {q.min():.3f}, max {q.max():.3f}")

    # Step 5: save. Frame numbers count from the original file.
    frames = np.arange(traj.n_frames) * max(1, args.stride)
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            csv.writer(fh).writerows([["frame", "Q"], *zip(frames, q, strict=True)])
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"q": np.round(q, 4).tolist(), "n_contacts": int(native.sum())}, fh)


if __name__ == "__main__":
    main()
