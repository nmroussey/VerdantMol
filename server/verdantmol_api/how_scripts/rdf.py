#!/usr/bin/env python3
"""VerdantMol · Ion–water RDF: how the Ion–Water RDF tool computes its numbers.

Science: g(r) is how much more likely a water oxygen is at distance r from an
ion than in bulk water. Its first peak is the first hydration shell.

Requirements:  pip install mdtraj numpy
Example:
    python rdf.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --ion CLA
"""

# Packages and functions: mdtraj: load, compute_distances (minimum image) · numpy: histogram, cumsum
# (coordination number)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

# Residue names used for water by common force fields and programs.
WATER_NAMES = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "TIP5P", "SPC", "SPCE", "T3P", "T4P", "H2O"}


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ion`` is a residue name and
            ``ion_atom`` an optional atom name; ``r_max`` and ``bin`` are in Å;
            ``stride`` is a frame step; ``topology``, ``trajectory``, ``csv`` and
            ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Ion–water-oxygen radial distribution function.")
    p.add_argument("--topology", required=True, help="Solvated topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--ion", required=True, help="Ion residue name, e.g. CLA, SOD, NA, CL.")
    p.add_argument("--ion-atom", default="", help="Ion atom name; empty means every atom of those residues.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--r-max", type=float, default=10.0, help="Largest distance in Å (default 10).")
    p.add_argument("--bin", type=float, default=0.05, help="Histogram bin width in Å (default 0.05).")
    p.add_argument("--csv", help="Write r, g(r), n(r) to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def first_peak_and_minimum(g):
    """Find the first hydration-shell peak of g(r) and the minimum that closes it.

    Args:
        g (np.ndarray): g(r) per distance bin, shape (bins,), unitless.

    Returns:
        tuple[int | None, int | None]: bin index of the first peak above g = 1
            and of the first minimum after it; (None, None) when there is no
            such peak, and a None minimum when the curve never turns down.

    Note:
        A 5-bin moving average hides bin noise when looking for turning points;
        the peak is then refined on the raw curve within ±3 bins.
    """
    smooth = np.convolve(g, np.ones(5) / 5.0, mode="same")
    start = int(np.argmax(g > 0))  # skip the empty bins closer than any water gets

    # A peak is a smoothed bin no lower than both neighbours and above bulk (g = 1).
    peak = next(
        (
            i
            for i in range(max(start, 1), len(g) - 1)
            if smooth[i] >= smooth[i - 1] and smooth[i] >= smooth[i + 1] and smooth[i] > 1.0
        ),
        None,
    )
    if peak is None:
        return None, None

    # The minimum is the first smoothed bin after the peak no higher than both neighbours.
    minimum = next(
        (
            i
            for i in range(peak + 1, len(g) - 1)
            if smooth[i] <= smooth[i - 1] and smooth[i] <= smooth[i + 1] and smooth[i] < smooth[peak]
        ),
        None,
    )
    lo, hi = max(0, peak - 3), min(len(g), peak + 4)
    return lo + int(np.argmax(g[lo:hi])), minimum


def main():
    """Compute the ion–water-oxygen g(r) and running coordination number n(r).

    Prints the first peak (Å, height), first minimum (Å) and the coordination
    number; optionally writes r (Å), g(r) and n(r) to CSV and JSON.

    Returns:
        None.

    Note:
        Needs a solvated system with a periodic box; r max is capped at half the
        shortest box edge.
    """
    args = parse_args()
    t = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))
    top = t.topology

    # Step 1: the ion atoms and the water oxygens.
    ions = [
        a.index
        for r in top.residues
        if r.name == args.ion
        for a in r.atoms
        if not args.ion_atom or a.name == args.ion_atom
    ]
    oxygens = np.array(
        [
            a.index
            for r in top.residues
            if r.is_water or r.name.upper() in WATER_NAMES
            for a in r.atoms
            if a.element is not None and a.element.symbol == "O"
        ]
    )
    if not ions or oxygens.size == 0:
        raise SystemExit("Need both ions and water oxygens (load a solvated system).")
    print(f"{len(ions)} ions, {oxygens.size} water oxygens, {t.n_frames} frames.")

    # Step 2: distance bins. r max must stay under half the box, or the
    # periodic copies of the same water would be counted twice.
    r_max = min(args.r_max, 0.5 * float(np.min(t.unitcell_lengths)) * 10.0)
    edges = np.arange(0.0, r_max + args.bin / 2, args.bin) / 10.0  # nm
    centres = 0.5 * (edges[1:] + edges[:-1])

    # Step 3: the ideal-gas reference: waters expected in each spherical shell
    # if they were spread evenly, N_O * shell volume / box volume.
    shell = (4.0 / 3.0) * np.pi * (edges[1:] ** 3 - edges[:-1] ** 3)
    ideal = oxygens.size * shell * float(np.mean(1.0 / t.unitcell_volumes))

    # Step 4: per ion, histogram its distances to every oxygen (minimum image),
    # average over frames, divide by the ideal count. n(r) is the running total.
    g_all, n_all = [], []
    for ion in ions:
        pairs = np.column_stack([np.full(oxygens.size, ion), oxygens])
        d = md.compute_distances(t, pairs, periodic=True)
        counts = np.histogram(d.ravel(), bins=edges)[0] / t.n_frames
        g_all.append(counts / ideal)
        n_all.append(np.cumsum(counts))
    g_all, n_all = np.array(g_all), np.array(n_all)
    g, n = g_all.mean(axis=0), n_all.mean(axis=0)

    # Step 5: summary. The coordination number (CN) is n(r) at the first
    # minimum: how many waters sit in the first hydration shell.
    peak, minimum = first_peak_and_minimum(g)
    r = centres * 10.0
    summary = {
        "first_peak_r": float(r[peak]) if peak is not None else None,
        "first_peak_g": float(g[peak]) if peak is not None else None,
        "first_min_r": float(edges[1:][minimum] * 10) if minimum is not None else None,
        "cn_mean": float(n[minimum]) if minimum is not None else None,
        "cn_std": float(np.std(n_all[:, minimum], ddof=1)) if minimum is not None and len(ions) > 1 else None,
    }
    print(
        "First peak {first_peak_r} Å (g = {first_peak_g}), first min {first_min_r} Å, CN {cn_mean}".format(
            **summary
        )
    )

    # Step 6: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["r_A", "g", "n"])
            w.writerows(zip(r, g, n, strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"r": r.tolist(), "g_mean": g.tolist(), "n_mean": n.tolist(), "summary": summary}, fh)


if __name__ == "__main__":
    main()
