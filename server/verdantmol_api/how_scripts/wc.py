#!/usr/bin/env python3
"""VerdantMol · Watson-Crick: how the Watson-Crick tab measures base pairs and grooves.

Science: G·C pairs share 3 hydrogen bonds and A·T/U pairs 2; distances near
2.8-3.0 Å mean the pair is intact. Groove widths come from cross-strand P–P gaps.

Requirements:  pip install mdtraj numpy
Example:
    python wc.py --topology dna.pdb --trajectory dna.dcd --auto-pairs --csv wc.csv
"""

# Packages and functions: mdtraj: load, Topology.select · numpy: linalg.svd (base-plane normals),
# linalg.norm, arccos

import argparse
import csv
import json

import mdtraj as md
import numpy as np

BASE = {
    "A": "A",
    "DA": "A",
    "RA": "A",
    "G": "G",
    "DG": "G",
    "RG": "G",
    "C": "C",
    "DC": "C",
    "RC": "C",
    "T": "T",
    "DT": "T",
    "U": "U",
    "RU": "U",
}
# Donor/acceptor atoms of each canonical pair, written (purine atom, pyrimidine atom).
HBONDS = {
    ("G", "C"): [("O6", "N4"), ("N1", "N3"), ("N2", "O2")],
    ("A", "T"): [("N6", "O4"), ("N1", "N3")],
    ("A", "U"): [("N6", "O4"), ("N1", "N3")],
}
RING = ("N1", "C2", "N3", "C4", "C5", "C6")
P_RADII = 5.8  # Å: two phosphate radii, subtracted from P–P gaps (El Hassan & Calladine 1998)


def parse_args():
    p = argparse.ArgumentParser(description="Base-pair H-bonds, C1'–C1', base-plane angle and groove widths.")
    p.add_argument("--topology", required=True, help="Topology file (PDB) of a DNA/RNA system.")
    p.add_argument("--trajectory", help="Trajectory file; omit to use the PDB alone.")
    p.add_argument(
        "--pairs", nargs="*", default=[], help="Pairs as I:J residue indices (0-based), e.g. 0:23 1:22."
    )
    p.add_argument("--auto-pairs", action="store_true", help="Detect Watson-Crick pairs in the first frame.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--csv", help="Write per-frame values to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def base(res):
    return BASE.get(res.name.upper())


def atom(res, name):
    return next((a.index for a in res.atoms if a.name == name), None)


def plane_normal(xyz):
    """Per-frame unit normal of a ring (frames, atoms, 3).
    Code: the singular vector with the smallest singular value is the
    direction in which the centred ring atoms spread least."""
    centred = xyz - xyz.mean(axis=1, keepdims=True)
    return np.linalg.svd(centred)[2][:, -1, :]


def main():
    args = parse_args()
    t = (
        md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))
        if args.trajectory
        else md.load(args.topology)
    )
    top, xyz = t.topology, t.xyz * 10.0  # Å

    # Step 1: the pairs. Auto mode pairs complementary bases whose N1(purine)
    # and N3(pyrimidine) are under 3.3 Å apart in the first frame.
    pairs = [tuple(int(x) for x in p.split(":")) for p in args.pairs]
    if args.auto_pairs:
        res = [r for r in top.residues if base(r)]
        for a in (r for r in res if base(r) in "AG"):
            for b in (r for r in res if base(r) in "CTU"):
                i, j = atom(a, "N1"), atom(b, "N3")
                if (
                    (base(a), base(b)) in HBONDS
                    and i is not None
                    and j is not None
                    and np.linalg.norm(xyz[0, i] - xyz[0, j]) < 3.3
                ):
                    pairs.append(tuple(sorted((a.index, b.index))))
    pairs = sorted(pairs)  # in strand order, so neighbours in the list are stacked
    print(f"{len(pairs)} base pairs, {t.n_frames} frames")

    # Step 2: per pair, H-bond distances, C1'–C1' distance and base-plane angle.
    results, columns, p1, p2, centres, minor_dirs = [], {}, [], [], [], []
    for i, j in pairs:
        ra, rb = top.residue(i), top.residue(j)
        if base(ra) not in "AG":  # order as (purine, pyrimidine)
            ra, rb = rb, ra
        label = f"{ra.name}{ra.resSeq}-{rb.name}{rb.resSeq}"
        entry = {"label": label, "hbonds": {}}
        for x, y in HBONDS.get((base(ra), base(rb)), []):
            d = np.linalg.norm(xyz[:, atom(ra, x)] - xyz[:, atom(rb, y)], axis=1)
            entry["hbonds"][f"{x}-{y}"] = d.tolist()
            columns[f"{label} {x}-{y}"] = d
        ca, cb = atom(ra, "C1'"), atom(rb, "C1'")
        ring_a = [k for k in (atom(ra, n) for n in RING) if k is not None]
        ring_b = [k for k in (atom(rb, n) for n in RING) if k is not None]
        # Science: ~10.5 Å C1'–C1' and near-coplanar bases mark a well-formed pair;
        # the plane angle combines propeller twist and buckle.
        c1 = np.linalg.norm(xyz[:, ca] - xyz[:, cb], axis=1)
        cos = np.abs((plane_normal(xyz[:, ring_a]) * plane_normal(xyz[:, ring_b])).sum(axis=1)).clip(0, 1)
        angle = np.degrees(np.arccos(cos))
        entry.update({"c1_c1": c1.tolist(), "plane_angle": angle.tolist()})
        columns[f"{label} C1'-C1'"], columns[f"{label} plane_angle"] = c1, angle
        print(f"{label}: " + ", ".join(f"{k} {np.mean(v):.2f} Å" for k, v in entry["hbonds"].items()))
        results.append(entry)
        # Remember P atoms and the minor-groove side for step 3: the two C1'
        # atoms lean towards the minor groove relative to the base centre.
        p1.append(atom(top.residue(i), "P"))
        p2.append(atom(top.residue(j), "P"))
        centre = xyz[:, ring_a + ring_b].mean(axis=1)
        centres.append(centre)
        minor_dirs.append(0.5 * (xyz[:, ca] + xyz[:, cb]) - centre)

    # Step 3: grooves (El Hassan & Calladine). Cross-strand P–P gaps three to four
    # pairs apart: one direction spans the minor groove, the other the major.
    def family(offsets):
        widths, side = [], []
        for k in range(len(pairs)):
            best, mid = None, None
            for o in offsets:
                b = k + o
                if 0 <= b < len(pairs) and p1[k] is not None and p2[b] is not None:
                    d = np.linalg.norm(xyz[:, p1[k]] - xyz[:, p2[b]], axis=1)
                    if best is None or d.mean() < best.mean():
                        best, mid = d, 0.5 * (xyz[:, p1[k]] + xyz[:, p2[b]])
            widths.append(best)
            if best is not None:  # > 0 when the gap is on the side the C1' atoms lean to
                side.append(((mid - centres[k]) * minor_dirs[k]).sum(axis=1).mean())
        return widths, np.mean(side) if side else 0.0

    grooves = []
    if len(pairs) >= 5:
        (fwd, s_fwd), (back, s_back) = family((3, 4)), family((-3, -4))
        minor, major = (fwd, back) if s_fwd > s_back else (back, fwd)
        for k in range(len(pairs)):
            g = {"pair": k}
            for name, w in (("minor", minor[k]), ("major", major[k])):
                g[name] = None if w is None else (w - P_RADII).tolist()
            grooves.append(g)
            shown = ", ".join(f"{n} {np.mean(g[n]):.1f} Å" for n in ("minor", "major") if g[n])
            print(f"pair {k + 1}: {shown or 'too close to an end'}")

    if args.csv and columns:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", *columns.keys()])
            w.writerows(zip(np.arange(t.n_frames) * max(1, args.stride), *columns.values(), strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"pairs": results, "grooves": grooves}, fh)


if __name__ == "__main__":
    main()
