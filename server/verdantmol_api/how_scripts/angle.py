#!/usr/bin/env python3
"""VerdantMol · Angle: how the Angle tool measures a 3-atom angle over time.

Science: the angle at the middle atom of 1-2-3, between vectors 2→1 and 2→3.
The atoms do not need to be bonded.

Requirements:  pip install mdtraj numpy
Example:
    python angle.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --atoms 4172 4175 4176
"""

# Packages and functions: mdtraj: load, compute_angles, Topology.select · numpy: degrees

import argparse
import csv
import json

import mdtraj as md
import numpy as np


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``atoms`` is a list of 3 zero-based atom
            indices, or ``select`` a list of 3 MDTraj selection strings (give one
            of the two); ``stride`` is a frame step; the rest are file paths.
    """
    p = argparse.ArgumentParser(description="A 3-atom angle per frame.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", help="Trajectory file; omit to use the PDB alone.")
    p.add_argument("--atoms", type=int, nargs=3, help="3 atom indices (0-based, = PDB serial - 1).")
    p.add_argument("--select", nargs=3, help="3 MDTraj selections, each matching one atom.")
    p.add_argument("--radians", action="store_true", help="Report radians instead of degrees.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write frame, value to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def main():
    """Measure the chosen 3-atom angle in every frame.

    Prints the mean, minimum and maximum (degrees, or radians with ``--radians``)
    and optionally writes a per-frame CSV and a JSON file with ``{"values"}``.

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
    values = md.compute_angles(traj, np.array([atoms]))[:, 0].astype(float)
    if not args.radians:
        values = np.degrees(values)
    unit = "rad" if args.radians else "deg"
    print(f"mean {values.mean():.2f} {unit}, min {values.min():.2f}, max {values.max():.2f}")

    # Step 3: save. Frame numbers count from the original file, so stride 5 gives 0, 5, 10, ...
    frames = np.arange(traj.n_frames) * max(1, args.stride)
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            csv.writer(fh).writerows([["frame", f"angle_{unit}"], *zip(frames, values, strict=True)])
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"values": np.round(values, 4).tolist()}, fh)


if __name__ == "__main__":
    main()
