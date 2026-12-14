#!/usr/bin/env python3
"""VerdantMol · Chi analysis: how the Chi tool gets side-chain angle distributions.

Science: χ1…χ5 are the side-chain torsions, counted outward from the backbone;
they cluster in rotamers near -60° (g-), 180° (t) and +60° (g+).

Requirements:  pip install mdtraj numpy
Example:
    python chi.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --resids 57 102 195 --chi 1 2
"""

# Packages and functions: mdtraj: compute_chi1 … compute_chi5 · numpy: histogram, exp (wrapped-
# Gaussian KDE)

import argparse
import json

import mdtraj as md
import numpy as np

# One MDTraj function per χ angle, looked up by its number.
CHI = {1: md.compute_chi1, 2: md.compute_chi2, 3: md.compute_chi3, 4: md.compute_chi4, 5: md.compute_chi5}
# Histogram bin width and KDE smoothing width, both in degrees.
BIN_DEG, BANDWIDTH_DEG = 10.0, 15.0


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``resids`` lists PDB residue numbers,
            ``chi`` the χ angles wanted (1-5), ``stride`` is a frame step and
            ``topology``, ``trajectory`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Side-chain χ angle histograms and KDEs.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--resids", type=int, nargs="+", required=True, help="Residue numbers from the PDB file.")
    p.add_argument(
        "--chi", type=int, nargs="+", default=[1], choices=[1, 2, 3, 4, 5], help="Which χ (default 1)."
    )
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def density(values_deg):
    """Histogram and smooth density curve of one angle over the frames.

    Args:
        values_deg (np.ndarray): the angle in each frame, degrees, shape (frames,).

    Returns:
        tuple[np.ndarray, np.ndarray]: ``hist``, 36 bins of 10° from -180 to 180,
            and ``kde``, the density on a 2° grid from -180 to 180 (181 points).
            Both are probability per degree, so each integrates to about 1.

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
    return hist, kde


def main():
    """Compute χ angle distributions for the chosen residues.

    Prints the most populated angle of each residue's χ and, with ``--json``,
    writes every frame's value plus the histogram and KDE per residue and χ.

    Returns:
        None.
    """
    args = parse_args()

    # Load protein atoms only: χ angles live on side chains, water just costs memory.
    top = md.load_topology(args.topology)
    traj = md.load(
        args.trajectory, top=args.topology, stride=max(1, args.stride), atom_indices=top.select("protein")
    )
    sub = traj.topology
    names = {r.resSeq: r.name for r in sub.residues}

    # Step 1: each χn for every residue that has it (Gly/Ala have none, Ser only χ1).
    # Code: atom 1 of each quartet is the residue's CA, which gives its number.
    tables = {}
    for n in sorted(set(args.chi)):
        quartets, angles = CHI[n](traj)
        tables[n] = {
            sub.atom(int(q[1])).residue.resSeq: np.degrees(angles[:, k].astype(float))
            for k, q in enumerate(quartets)
        }

    # Step 2: histogram + KDE per residue and χ; the tallest bin is the main rotamer.
    results = []
    for resid in args.resids:
        entry = {"resid": resid, "label": f"{names.get(resid, '?')}{resid}", "chis": []}
        for n, table in tables.items():
            if resid not in table:
                print(f"{entry['label']}: no χ{n}")
                continue
            hist, kde = density(table[resid])
            peak = -180 + BIN_DEG * (int(np.argmax(hist)) + 0.5)  # centre of the tallest bin
            print(f"{entry['label']} χ{n}: most populated around {peak:.0f}°")
            entry["chis"].append(
                {
                    "chi": n,
                    "values": np.round(table[resid], 2).tolist(),
                    "hist": hist.tolist(),
                    "kde": kde.tolist(),
                }
            )
        results.append(entry)

    # Step 3: save.
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": results}, fh)


if __name__ == "__main__":
    main()
