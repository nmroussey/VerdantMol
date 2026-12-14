#!/usr/bin/env python3
"""VerdantMol · Dihedral: how the Dihedral tool measures a 4-atom dihedral over time.

Science: the torsion of 1-2-3-4 is the angle between planes 1-2-3 and 2-3-4,
seen down the 2-3 bond; pick the atoms in bonded order.

Requirements:  pip install mdtraj numpy
Example:
    python dihedral.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --atoms 4172 4175 4176 4179
"""

# Packages and functions: mdtraj: load, compute_dihedrals, Topology.select · numpy: degrees

import argparse
import csv
import json

import mdtraj as md
import numpy as np


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``atoms`` is a list of 4 zero-based atom
            indices, or ``select`` a list of 4 MDTraj selection strings (give one
            of the two); ``stride`` is a frame step; the rest are file paths.
    """
    p = argparse.ArgumentParser(description="A 4-atom dihedral per frame.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", help="Trajectory file; omit to use the PDB alone.")
    p.add_argument("--atoms", type=int, nargs=4, help="4 atom indices (0-based, = PDB serial - 1).")
    p.add_argument("--select", nargs=4, help="4 MDTraj selections, each matching one atom.")
    p.add_argument("--radians", action="store_true", help="Report radians instead of degrees.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write frame, value to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def main():
    """Measure the chosen 4-atom dihedral in every frame.

    Prints the mean, minimum and maximum (degrees from -180 to 180, or radians
    with ``--radians``) and optionally writes a per-frame CSV and a JSON file.

    Returns:
        None.
    """
    args = parse_args()

    # Without a trajectory, the PDB's own coordinates are the only frame.
    if args.trajectory:
        traj = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))
    else:
        traj = md.load(args.topology)

    # Step 1: the atoms, picked by index or by one selection string each
    # (e.g. "resname LIG and name N1").
    atoms = args.atoms or [int(traj.topology.select(s)[0]) for s in args.select]
    print("Atoms:", ", ".join(str(traj.topology.atom(i)) for i in atoms))

    # Step 2: MDTraj returns radians for every frame; convert unless asked not to.
    values = md.compute_dihedrals(traj, np.array([atoms]))[:, 0].astype(float)
    if not args.radians:
        values = np.degrees(values)
    unit = "rad" if args.radians else "deg"
    print(f"mean {values.mean():.2f} {unit}, min {values.min():.2f}, max {values.max():.2f}")

    # Step 3: save. Frame numbers count from the original file, so stride 5 gives 0, 5, 10, ...
    frames = np.arange(traj.n_frames) * max(1, args.stride)
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            csv.writer(fh).writerows([["frame", f"dihedral_{unit}"], *zip(frames, values, strict=True)])
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"values": np.round(values, 4).tolist()}, fh)


if __name__ == "__main__":
    main()
