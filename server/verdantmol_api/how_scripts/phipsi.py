#!/usr/bin/env python3
"""VerdantMol · Phi/Psi: how the Phi/Psi tool gets backbone angles per residue.

Science: φ (C₋₁-N-CA-C) and ψ (N-CA-C-N₊₁) are the two backbone torsions that
set a residue's local shape; helix and strand sit in distinct (φ, ψ) regions.

Requirements:  pip install mdtraj numpy
Example:
    python phipsi.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --resids 57 102 195
"""

# Packages and functions: mdtraj: compute_phi, compute_psi · numpy: histogram, exp (wrapped-Gaussian
# KDE)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

# Histogram bin width and KDE smoothing width, both in degrees.
BIN_DEG, BANDWIDTH_DEG = 10.0, 15.0


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``resids`` lists PDB residue numbers,
            ``stride`` is a frame step; ``topology``, ``trajectory``, ``csv`` and
            ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Backbone φ/ψ per frame for chosen residues.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--resids", type=int, nargs="+", required=True, help="Residue numbers from the PDB file.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write frame, residue, phi, psi rows to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def density(values_deg):
    """Histogram and smooth density curve of one angle over the frames.

    Args:
        values_deg (np.ndarray): the angle in each frame, degrees, shape (frames,).

    Returns:
        dict: ``{"hist": [...], "kde": [...]}``. ``hist`` has 36 bins of 10° from
            -180 to 180; ``kde`` is a 15° Gaussian KDE on a 2° grid (181 points).
            Both are probability per degree.

    Note:
        Angles wrap, so -179° and 179° are 2° apart; the KDE measures differences
        the short way round the circle.
    """
    edges = np.arange(-180.0, 180.0 + BIN_DEG, BIN_DEG)
    hist, _ = np.histogram(values_deg, bins=edges, density=True)

    # The KDE averages one Gaussian per frame, centred on that frame's angle.
    # Code: (diff + 180) % 360 - 180 folds every difference into -180..180.
    grid = np.arange(-180.0, 181.0, 2.0)
    diff = (grid[:, None] - values_deg[None, :] + 180.0) % 360.0 - 180.0
    kde = np.exp(-0.5 * (diff / BANDWIDTH_DEG) ** 2).mean(axis=1) / (BANDWIDTH_DEG * np.sqrt(2 * np.pi))
    return {"hist": hist.tolist(), "kde": kde.tolist()}


def main():
    """Report backbone φ and ψ of the chosen residues in every frame.

    Prints each residue's mean φ and ψ (degrees); optionally writes one CSV row
    per frame and residue, and a JSON file with values and densities.

    Returns:
        None.
    """
    args = parse_args()

    # Load protein atoms only: φ and ψ need just the backbone.
    top = md.load_topology(args.topology)
    traj = md.load(
        args.trajectory, top=args.topology, stride=max(1, args.stride), atom_indices=top.select("protein")
    )

    # Step 1: every φ and ψ in the protein. Code: compute_phi returns the atom
    # quartets and a (frames, angles) array in radians.
    phi_atoms, phi = md.compute_phi(traj)
    psi_atoms, psi = md.compute_psi(traj)

    # Step 2: label each angle by the residue it belongs to (its CA atom:
    # position 2 in a φ quartet, position 1 in a ψ quartet).
    sub = traj.topology
    phi_by = {
        sub.atom(int(q[2])).residue.resSeq: np.degrees(phi[:, k].astype(float))
        for k, q in enumerate(phi_atoms)
    }
    psi_by = {
        sub.atom(int(q[1])).residue.resSeq: np.degrees(psi[:, k].astype(float))
        for k, q in enumerate(psi_atoms)
    }
    names = {r.resSeq: r.name for r in sub.residues}

    # Step 3: report the chosen residues (termini have only one of the two).
    results, rows = [], []
    for resid in args.resids:
        if resid not in phi_by or resid not in psi_by:
            print(f"Residue {resid}: no φ/ψ pair, skipped.")
            continue
        f, s = phi_by[resid], psi_by[resid]
        label = f"{names[resid]}{resid}"
        print(f"{label}: mean φ {f.mean():.1f}°, mean ψ {s.mean():.1f}°")
        results.append(
            {
                "label": label,
                "phi": np.round(f, 2).tolist(),
                "psi": np.round(s, 2).tolist(),
                "phi_density": density(f),
                "psi_density": density(s),
            }
        )
        rows += [[i * max(1, args.stride), label, a, b] for i, (a, b) in enumerate(zip(f, s, strict=True))]

    # Step 4: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            csv.writer(fh).writerows([["frame", "residue", "phi_deg", "psi_deg"], *rows])
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": results}, fh)


if __name__ == "__main__":
    main()
