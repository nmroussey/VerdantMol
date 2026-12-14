#!/usr/bin/env python3
"""VerdantMol · Ramachandran: how the Ramachandran tool computes its numbers.

Science: each residue's backbone φ/ψ angles are scored against a smooth map
of where real proteins sit; high-density regions are "favoured", the rim "allowed".

Requirements:  pip install mdtraj numpy
Example:
    python rama.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --csv rama.csv
"""

# Packages and functions: mdtraj: compute_phi, compute_psi · numpy: meshgrid (allowed-region map)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

# Science: Gly (no side chain), Pro (ring locks φ) and the residue before a
# Pro each have their own map. Each map is a sum of Gaussian basins:
# (φ centre, ψ centre, φ width, ψ width, weight), all in degrees.
BASINS = {
    "general": [
        (-63, -43, 14, 14, 1.0),
        (-90, -15, 30, 28, 0.45),
        (-120, 130, 28, 25, 0.9),
        (-70, 145, 16, 22, 0.7),
        (-150, 165, 25, 18, 0.45),
        (-80, 75, 18, 20, 0.12),
        (62, 40, 12, 16, 0.3),
        (60, -140, 15, 18, 0.03),
    ],
    "glycine": [
        (-63, -43, 16, 16, 0.6),
        (63, 43, 16, 16, 0.6),
        (-85, 0, 25, 25, 0.35),
        (85, 0, 25, 25, 0.35),
        (-80, 175, 25, 25, 0.8),
        (80, -175, 25, 25, 0.8),
        (-150, 170, 25, 20, 0.4),
        (150, -170, 25, 20, 0.4),
    ],
    "proline": [(-65, -33, 13, 17, 1.0), (-65, 145, 13, 22, 1.0), (-80, 70, 10, 15, 0.12)],
    "preproline": [
        (-120, 140, 26, 24, 1.0),
        (-70, 145, 15, 20, 0.8),
        (-60, -40, 12, 15, 0.55),
        (-140, 75, 18, 18, 0.15),
        (60, 45, 12, 12, 0.08),
    ],
}
FAVOURED, ALLOWED = 0.15, 0.02  # fractions of the map's peak density
GRID_DEG = 2  # grid spacing in degrees, used to find each map's peak


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``selection`` is an MDTraj selection;
            ``first`` and ``last`` are 1-based inclusive frame numbers (None = ends
            of the run); ``stride`` is a frame step; ``topology``, ``trajectory``,
            ``csv`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(
        description="Ramachandran φ/ψ per residue and frame, with favoured/allowed scores."
    )
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--selection", default="protein", help="MDTraj selection of residues (default protein).")
    p.add_argument("--first", type=int, default=None, help="First frame, 1-based (default 1).")
    p.add_argument("--last", type=int, default=None, help="Last frame, 1-based inclusive (default last).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame in the window.")
    p.add_argument("--csv", help="Write residue, class, %% favoured, %% allowed to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def wrap(d):
    """Fold an angle difference into -180..180 degrees.

    Args:
        d (float | np.ndarray): angle difference(s) in degrees.

    Returns:
        float | np.ndarray: the same difference the short way round, so -179°
            and 179° come out 2° apart.
    """
    return (d + 180.0) % 360.0 - 180.0


def density(cls, phi, psi):
    """Map density at given (φ, ψ) points for one residue class.

    Args:
        cls (str): "general", "glycine", "proline" or "preproline".
        phi (float | np.ndarray): φ angle(s) in degrees.
        psi (float | np.ndarray): ψ angle(s) in degrees, same shape as ``phi``
            (or broadcastable to it).

    Returns:
        np.ndarray: the summed Gaussian basins at each point; unnormalised, so
            divide by ``peak_density(cls)`` for a 0-1 score.
    """
    out = np.zeros(np.broadcast(phi, psi).shape)
    # Each basin is a 2D Gaussian: weight * exp(-½ (Δφ/σφ)² - ½ (Δψ/σψ)²).
    for p0, s0, sp, ss, w in BASINS[cls]:
        out += w * np.exp(-0.5 * ((wrap(phi - p0) / sp) ** 2 + (wrap(psi - s0) / ss) ** 2))
    return out


def peak_density(cls):
    """Highest density of a class's map, found on a 2° grid.

    Args:
        cls (str): "general", "glycine", "proline" or "preproline".

    Returns:
        float: the peak value; scores are divided by it so the peak becomes 1.
    """
    centres = np.arange(-180 + GRID_DEG / 2, 180, GRID_DEG)
    phi, psi = np.meshgrid(centres, centres)
    return float(density(cls, phi, psi).max())


def main():
    """Score every chosen residue's φ/ψ in every frame against its Ramachandran map.

    Prints the overall % favoured and % allowed; optionally writes per-residue
    results (class, % favoured, % allowed) to CSV and JSON.

    Returns:
        None.

    Note:
        End residues lack φ or ψ and are skipped.
    """
    args = parse_args()
    top = md.load_topology(args.topology)
    chosen = set(top.select(args.selection).tolist())

    # Step 1: load only backbone N, CA, C: all that φ and ψ need.
    # Then cut the frame window; --first/--last are 1-based, Python slices 0-based.
    bb = np.array([a.index for a in top.atoms if a.residue.is_protein and a.name in ("N", "CA", "C")])
    traj = md.load(args.trajectory, top=args.topology, atom_indices=bb)
    lo, hi = max(1, args.first or 1) - 1, min(traj.n_frames, args.last or traj.n_frames)
    traj = traj[lo : hi : max(1, args.stride)]

    # Step 2: φ = C(i-1)-N-CA-C and ψ = N-CA-C-N(i+1). End residues lack one of
    # them and are skipped. Code: map each angle to the residue of its CA atom.
    phi_idx, phi = md.compute_phi(traj)
    psi_idx, psi = md.compute_psi(traj)
    sub = traj.topology
    phi_of = {sub.atom(int(q[1])).residue.index: k for k, q in enumerate(phi_idx)}
    psi_of = {sub.atom(int(q[1])).residue.index: k for k, q in enumerate(psi_idx)}

    # Step 3: classify each residue, then score every frame against its map.
    # Code: bb[ca.index] turns a loaded-atom number back into the original atom index.
    rows, residues = [], list(sub.residues)
    for i, res in enumerate(residues):
        ca = next((a for a in res.atoms if a.name == "CA"), None)
        if (
            res.index not in phi_of
            or res.index not in psi_of
            or ca is None
            or int(bb[ca.index]) not in chosen
        ):
            continue

        # Gly and Pro have their own maps; so does a residue followed by Pro in the same chain.
        nxt = residues[i + 1] if i + 1 < len(residues) else None
        if res.name in ("GLY", "PRO"):
            cls = {"GLY": "glycine", "PRO": "proline"}[res.name]
        elif nxt is not None and nxt.name == "PRO" and nxt.chain.index == res.chain.index:
            cls = "preproline"
        else:
            cls = "general"

        # Score 0-1 per frame; above FAVOURED counts as favoured, above ALLOWED as allowed.
        f, s = np.degrees(phi[:, phi_of[res.index]]), np.degrees(psi[:, psi_of[res.index]])
        score = density(cls, f, s) / peak_density(cls)
        orig = top.atom(int(bb[ca.index])).residue
        rows.append(
            {
                "label": f"{orig.name}{orig.resSeq}",
                "class": cls,
                "pct_favoured": round(100 * float((score >= FAVOURED).mean()), 1),
                "pct_allowed": round(100 * float((score >= ALLOWED).mean()), 1),
            }
        )

    # Step 4: overall percentages (every residue-frame point counts once).
    fav = sum(r["pct_favoured"] for r in rows) / len(rows)
    alw = sum(r["pct_allowed"] for r in rows) / len(rows)
    print(f"{len(rows)} residues, {traj.n_frames} frames: {fav:.1f}% favoured, {alw:.1f}% allowed")

    # Step 5: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": rows, "pct_favoured": round(fav, 1), "pct_allowed": round(alw, 1)}, fh)


if __name__ == "__main__":
    main()
