"""Watson-Crick base-pair and groove geometry for DNA/RNA trajectories.

Pairs are given as two residue indices (topology order). Hydrogen-bond
distances use the canonical donor/acceptor atoms of each pair type; groove
widths use the closest cross-strand phosphorus pairs on each side of a base
pair, minus 5.8 Å for the phosphate radii (El Hassan & Calladine, 1998).
"""

from __future__ import annotations

import mdtraj as md
import numpy as np

NM_TO_A = 10.0
P_RADII_A = 5.8
_BASE = {  # residue name -> one-letter base
    **{n: "A" for n in ("A", "DA", "ADE", "RA", "A5", "A3", "DA5", "DA3")},
    **{n: "G" for n in ("G", "DG", "GUA", "RG", "G5", "G3", "DG5", "DG3")},
    **{n: "C" for n in ("C", "DC", "CYT", "RC", "C5", "C3", "DC5", "DC3")},
    **{n: "T" for n in ("T", "DT", "THY", "DT5", "DT3")},
    **{n: "U" for n in ("U", "RU", "URA", "U5", "U3")},
}
# Canonical Watson-Crick hydrogen bonds: (atom on purine, atom on pyrimidine, label)
HBONDS = {
    ("G", "C"): [("O6", "N4", "O6–N4"), ("N1", "N3", "N1–N3"), ("N2", "O2", "N2–O2")],
    ("A", "T"): [("N6", "O4", "N6–O4"), ("N1", "N3", "N1–N3")],
    ("A", "U"): [("N6", "O4", "N6–O4"), ("N1", "N3", "N1–N3")],
}
RING = ("N1", "C2", "N3", "C4", "C5", "C6")
PURINES = {"A", "G"}


def base_of(res: md.core.topology.Residue) -> str | None:
    return _BASE.get(res.name.upper().strip())


def nucleotides(top: md.Topology) -> list[dict]:
    return [
        {"index": r.index, "label": f"{chr(65 + r.chain.index % 26)}:{r.name}{r.resSeq}", "base": base_of(r)}
        for r in top.residues
        if base_of(r)
    ]


def _atom(res: md.core.topology.Residue, name: str) -> int | None:
    return next((a.index for a in res.atoms if a.name == name), None)


def suggest_pairs(pdb_path: str) -> list[list[int]]:
    """Watson-Crick pairs in the first frame: complementary bases whose
    N1(purine)–N3(pyrimidine) distance is under 3.3 Å."""
    t = md.load(pdb_path)
    top = t.topology
    res = [r for r in top.residues if base_of(r)]
    pur = [r for r in res if base_of(r) in PURINES]
    pyr = [r for r in res if base_of(r) not in PURINES]
    pairs = []
    for a in pur:
        for b in pyr:
            if (base_of(a), base_of(b)) not in HBONDS:
                continue
            i, j = _atom(a, "N1"), _atom(b, "N3")
            if i is not None and j is not None and np.linalg.norm(t.xyz[0, i] - t.xyz[0, j]) * NM_TO_A < 3.3:
                pairs.append(sorted([a.index, b.index]))
    return sorted(pairs)


def _normal(xyz: np.ndarray) -> np.ndarray:
    """Unit normal of a base plane per frame: the smallest singular vector of
    the centred ring atoms. xyz: (frames, atoms, 3) -> (frames, 3)."""
    centred = xyz - xyz.mean(axis=1, keepdims=True)
    return np.linalg.svd(centred)[2][:, -1, :]


def watson_crick(pdb_path: str, dcd_path: str | None, *, pairs: list[list[int]], stride: int = 1) -> dict:
    if not pairs:
        raise ValueError("Add at least one base pair.")
    traj = md.load(dcd_path, top=pdb_path, stride=max(1, stride)) if dcd_path else md.load(pdb_path)
    top = traj.topology
    xyz = traj.xyz.astype(float) * NM_TO_A
    out_pairs, p1, p2, centres, minor_dirs = [], [], [], [], []
    for i, j in pairs:
        ra, rb = top.residue(i), top.residue(j)
        ba, bb = base_of(ra), base_of(rb)
        if not ba or not bb:
            raise ValueError(f"Residue {i} or {j} is not a nucleotide.")
        if ba not in PURINES:  # order as (purine, pyrimidine)
            ra, rb, ba, bb = rb, ra, bb, ba
        label = f"{ra.name}{ra.resSeq}–{rb.name}{rb.resSeq}"
        hb = []
        for an, bn, name in HBONDS.get((ba, bb), []):
            x, y = _atom(ra, an), _atom(rb, bn)
            if x is not None and y is not None:
                d = np.linalg.norm(xyz[:, x] - xyz[:, y], axis=1)
                hb.append({"name": name, "values": np.round(d, 3).tolist(), "mean": float(d.mean())})
        c1a, c1b = _atom(ra, "C1'"), _atom(rb, "C1'")
        ring_a = [k for k in (_atom(ra, n) for n in RING) if k is not None]
        ring_b = [k for k in (_atom(rb, n) for n in RING) if k is not None]
        geometry = {}
        if c1a is not None and c1b is not None:
            geometry["c1_c1"] = np.round(np.linalg.norm(xyz[:, c1a] - xyz[:, c1b], axis=1), 3).tolist()
        if len(ring_a) >= 3 and len(ring_b) >= 3:
            cos = np.abs((_normal(xyz[:, ring_a]) * _normal(xyz[:, ring_b])).sum(axis=1)).clip(0, 1)
            geometry["plane_angle"] = np.round(np.degrees(np.arccos(cos)), 2).tolist()
        out_pairs.append(
            {"label": label, "canonical": (ba, bb) in HBONDS, "hbonds": hb, "geometry": geometry}
        )
        # For grooves: phosphorus atoms in the user's order, and which side is minor.
        p1.append(_atom(top.residue(i), "P"))
        p2.append(_atom(top.residue(j), "P"))
        ring_centre = xyz[:, ring_a + ring_b].mean(axis=1)
        if c1a is not None and c1b is not None:
            sugar_mid = 0.5 * (xyz[:, c1a] + xyz[:, c1b])
            minor_dirs.append(sugar_mid - ring_centre)  # C1' atoms lean towards the minor groove
        else:
            minor_dirs.append(None)
        centres.append(ring_centre)

    grooves = _grooves(xyz, p1, p2, centres, minor_dirs)
    return {
        "frames": (np.arange(traj.n_frames) * max(1, stride)).tolist(),
        "pairs": out_pairs,
        "grooves": grooves,
    }


def _groove_family(xyz, p1, p2, centres, minor_dirs, offsets):
    """Per pair k: the smaller of |P1[k] - P2[k+o]| over the offsets, and the
    mean 'minor-side' score of the chosen P–P midpoints (positive = minor)."""
    n, widths, score = len(p1), [], []
    for k in range(n):
        best, best_mid = None, None
        for o in offsets:
            b = k + o
            if not 0 <= b < n or p1[k] is None or p2[b] is None:
                continue
            d = np.linalg.norm(xyz[:, p1[k]] - xyz[:, p2[b]], axis=1)
            if best is None or d.mean() < best.mean():
                best, best_mid = d, 0.5 * (xyz[:, p1[k]] + xyz[:, p2[b]])
        widths.append(best)
        if best is not None and minor_dirs[k] is not None:
            score.append(float(((best_mid - centres[k]) * minor_dirs[k]).sum(axis=1).mean()))
    return widths, (np.mean(score) if score else 0.0)


def _grooves(xyz, p1, p2, centres, minor_dirs) -> list[dict]:
    """Groove widths per pair (pairs listed along the duplex), after El Hassan
    & Calladine: cross-strand P–P distances three to four pairs apart, minus
    5.8 Å. One direction crosses the minor groove and the other the major; the
    side the C1' atoms lean towards tells which is the minor groove."""
    if len(p1) < 5:
        return []
    fwd, s_fwd = _groove_family(xyz, p1, p2, centres, minor_dirs, (3, 4))
    back, s_back = _groove_family(xyz, p1, p2, centres, minor_dirs, (-3, -4))
    minor, major = (fwd, back) if s_fwd > s_back else (back, fwd)
    return [
        {
            "pair": k,
            "minor": None if minor[k] is None else np.round(minor[k] - P_RADII_A, 3).tolist(),
            "major": None if major[k] is None else np.round(major[k] - P_RADII_A, 3).tolist(),
        }
        for k in range(len(p1))
    ]
