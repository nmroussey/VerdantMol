#!/usr/bin/env python3
"""VerdantMol · pKa Trajectory: how the per-frame pKa heatmap is computed.

Science: PROPKA estimates each ionisable group's pKa from its surroundings
(buried charges, H-bonds, nearby charges). Running it on every frame shows
how the protein's motion shifts those pKa values.

Requirements:  pip install mdtraj propka numpy matplotlib
Example:
    python pkatraj.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --stride 5 --png pka.png
"""

# Packages and functions: mdtraj: load, Trajectory.atom_slice, Trajectory.save · propka: run.single
# (PROPKA 3 per frame)

import argparse
import csv
import json
import os
import tempfile

import mdtraj as md
import numpy as np
import propka.run

# Residue types whose side chains can gain or lose a proton.
TYPES = ("ASP", "GLU", "HIS", "LYS", "CYS", "TYR")


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``stride`` is a frame step, ``ph`` the
            reference pH (centre of the colour scale); ``topology``,
            ``trajectory``, ``csv``, ``png`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Per-residue PROPKA pKa over a trajectory.")
    p.add_argument("--topology", required=True, help="Structure file (PDB).")
    p.add_argument("--trajectory", help="Trajectory (DCD).")
    p.add_argument("--stride", type=int, default=1, help="Use every Nth frame (1-100).")
    p.add_argument("--ph", type=float, default=7.2, help="Reference pH: the colour scale's centre.")
    p.add_argument("--csv", help="Write the residue x frame table to this CSV.")
    p.add_argument("--png", help="Save the heatmap to this PNG.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def propka_frame(frame):
    """Predict the pKa of every ionisable residue in one frame with PROPKA 3.

    Args:
        frame (md.Trajectory): a single frame; only its protein atoms are used.

    Returns:
        dict[tuple[str, int], float]: pKa per (residue name, residue number),
            e.g. {("HIS", 57): 6.12}, rounded to 2 decimals.

    Note:
        PROPKA reports 99.99 for a cysteine in a disulfide, which cannot titrate;
        those are skipped.
    """
    # PROPKA reads a PDB file, so the protein goes through a temporary file.
    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    frame.atom_slice(frame.topology.select("protein")).save(path)
    mol = propka.run.single(path, optargs=["--quiet"], write_pka=False)
    os.unlink(path)

    # "AVR" is PROPKA's averaged conformation; keep the titratable residue types.
    return {
        (g.residue_type, g.atom.res_num): round(float(g.pka_value), 2)
        for g in mol.conformations["AVR"].groups
        if g.residue_type in TYPES and g.pka_value < 99
    }


def main():
    """Run PROPKA on every (strided) frame and tabulate the pKa values.

    Prints each residue's mean pKa and range; optionally writes the residue x
    frame table to CSV, a heatmap to PNG and the table to JSON (NaN as null).

    Returns:
        None.
    """
    args = parse_args()

    # Step 1: load. MDTraj loads HID/HIE/HIP as HIS, so every histidine is included.
    ref = md.load(args.topology)
    traj = md.load(args.trajectory, top=ref, stride=args.stride) if args.trajectory else ref

    # Step 2: PROPKA per frame, then one row per residue and one column per frame.
    # A residue missing from a frame's result gets NaN ("not a number") there.
    per_frame = [propka_frame(traj[i]) for i in range(traj.n_frames)]
    keys = sorted({k for f in per_frame for k in f}, key=lambda k: k[1])
    grid = np.array([[f.get(k, np.nan) for f in per_frame] for k in keys])
    names = [f"{n}{i}" for n, i in keys]
    print(f"{len(keys)} titratable residues · {traj.n_frames} frames")
    for name, row in zip(names, grid, strict=True):
        print(f"  {name:8s} mean {np.nanmean(row):6.2f}  range {np.nanmin(row):6.2f}-{np.nanmax(row):6.2f}")

    # Step 3: save the table.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["residue", *[i * args.stride for i in range(traj.n_frames)]])
            w.writerows([[n, *row] for n, row in zip(names, grid, strict=True)])

    # Step 4 (optional): the heatmap. "Agg" draws to files only, no window needed.
    if args.png:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        # Diverging map centred on the pH: red = pKa below it (acidic), blue = above (basic).
        span = np.nanmax(np.abs(grid - args.ph))
        fig, ax = plt.subplots(figsize=(10, 0.22 * len(keys) + 1.5))
        im = ax.imshow(grid, aspect="auto", cmap="RdBu", vmin=args.ph - span, vmax=args.ph + span)
        ax.set_yticks(range(len(names)), names, fontsize=7)
        ax.set_xlabel("Frame index")
        fig.colorbar(im, label="pKa")
        fig.savefig(args.png, dpi=150, bbox_inches="tight")

    # JSON has no NaN, so missing values become null.
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": names, "pka": [[None if np.isnan(v) else v for v in r] for r in grid]}, fh)


if __name__ == "__main__":
    main()
