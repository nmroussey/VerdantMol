#!/usr/bin/env python3
"""VerdantMol · Chi analysis: how the Chi tab gets side-chain angle distributions.

Science: χ1…χ5 are the side-chain torsions, counted outward from the backbone;
they cluster in rotamers near -60° (g-), 180° (t) and +60° (g+).

Requirements:  pip install mdtraj numpy
Example:
    python chi.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --resids 57 102 195 --chi 1 2
"""

# Packages and functions: mdtraj: compute_chi1 … compute_chi5 · numpy: histogram, exp (wrapped-
# Gaussian KDE)

import argparse
import json

import mdtraj as md
import numpy as np

CHI = {1: md.compute_chi1, 2: md.compute_chi2, 3: md.compute_chi3, 4: md.compute_chi4, 5: md.compute_chi5}
BIN_DEG, BANDWIDTH_DEG = 10.0, 15.0


def parse_args():
    p = argparse.ArgumentParser(description="Side-chain χ angle histograms and KDEs.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--resids", type=int, nargs="+", required=True, help="PDB residue numbers (resSeq).")
    p.add_argument(
        "--chi", type=int, nargs="+", default=[1], choices=[1, 2, 3, 4, 5], help="Which χ (default 1)."
    )
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def density(values_deg):
    """10° histogram and a wrapped Gaussian KDE (15° bandwidth), per degree.
    Code: the KDE averages one Gaussian per frame, centred on that frame's angle."""
    edges = np.arange(-180.0, 180.0 + BIN_DEG, BIN_DEG)
    hist, _ = np.histogram(values_deg, bins=edges, density=True)
    grid = np.arange(-180.0, 181.0, 2.0)
    diff = (grid[:, None] - values_deg[None, :] + 180.0) % 360.0 - 180.0
    kde = np.exp(-0.5 * (diff / BANDWIDTH_DEG) ** 2).mean(axis=1) / (BANDWIDTH_DEG * np.sqrt(2 * np.pi))
    return hist, kde


def main():
    args = parse_args()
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
            peak = -180 + BIN_DEG * (int(np.argmax(hist)) + 0.5)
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

    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"residues": results}, fh)


if __name__ == "__main__":
    main()
