#!/usr/bin/env python3
"""VerdantMol · Macromolecule page: how the Analysis page's Macromolecule tab is computed.

Science: sequence-based properties (mass, pI, charge, hydropathy) plus
structure checks on frame 0 and PROPKA pKa values at the first and last frame.

Requirements:  pip install mdtraj numpy scipy propka
Example:
    python macro.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --ligand BEN
"""

# Packages and functions: mdtraj: compute_rg, compute_dssp, compute_phi, compute_neighbors,
# compute_distances · scipy: optimize.brentq (pI) · propka: run.single

import argparse
import json
import os
import tempfile

import mdtraj as md
import numpy as np
import propka.run
from scipy.optimize import brentq

# Average residue masses (Da): the amino acid minus the water lost in each peptide bond.
MASS = {
    "A": 71.0788,
    "R": 156.1875,
    "N": 114.1038,
    "D": 115.0886,
    "C": 103.1388,
    "E": 129.1155,
    "Q": 128.1307,
    "G": 57.0519,
    "H": 137.1411,
    "I": 113.1594,
    "L": 113.1594,
    "K": 128.1741,
    "M": 131.1926,
    "F": 147.1766,
    "P": 97.1167,
    "S": 87.0782,
    "T": 101.1051,
    "W": 186.2132,
    "Y": 163.1760,
    "V": 99.1326,
}
# Kyte-Doolittle hydropathy: positive = hydrophobic. GRAVY is the sequence average.
KD = {
    "A": 1.8,
    "R": -4.5,
    "N": -3.5,
    "D": -3.5,
    "C": 2.5,
    "Q": -3.5,
    "E": -3.5,
    "G": -0.4,
    "H": -3.2,
    "I": 4.5,
    "L": 3.8,
    "K": -3.9,
    "M": 1.9,
    "F": 2.8,
    "P": -1.6,
    "S": -0.8,
    "T": -0.7,
    "W": -0.9,
    "Y": -1.3,
    "V": 4.2,
}
# Textbook pKa values (Stryer, Biochemistry) for the termini and ionisable side chains.
PKA = {"Nterm": 8.0, "Cterm": 3.1, "K": 10.0, "R": 12.5, "H": 6.0, "D": 4.1, "E": 4.1, "C": 8.3, "Y": 10.9}


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ligand`` is a residue name (may be
            empty), ``ph`` the reference pH, ``no_pka`` a flag; ``topology``,
            ``trajectory`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Macromolecule summary, structure checks and pKa values.")
    p.add_argument("--topology", required=True, help="Structure file (PDB).")
    p.add_argument("--trajectory", help="Trajectory (DCD); frame 0 is used for structure checks.")
    p.add_argument("--ligand", default="", help="Ligand residue name for the binding site (e.g. BEN).")
    p.add_argument("--ph", type=float, default=7.2, help="Reference pH for protonation states.")
    p.add_argument("--no-pka", action="store_true", help="Skip PROPKA (the slowest step).")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def net_charge(seq, ph):
    """Net charge of a protein sequence at a given pH.

    Args:
        seq (str): one-letter amino-acid sequence, already without bonded cysteines.
        ph (float): the pH.

    Returns:
        float: the net charge in elementary charges (e.g. +4.5).

    Note:
        Henderson-Hasselbalch: each group's charged fraction is 1 / (1 + 10^±(pH - pKa)).
        Bases (N-terminus, K, R, H) count +, acids (C-terminus, D, E, C, Y) count -.
    """
    pos = 1 / (1 + 10 ** (ph - PKA["Nterm"])) + sum(1 / (1 + 10 ** (ph - PKA[c])) for c in seq if c in "KRH")
    neg = 1 / (1 + 10 ** (PKA["Cterm"] - ph)) + sum(1 / (1 + 10 ** (PKA[c] - ph)) for c in seq if c in "DECY")
    return pos - neg


def propka_values(frame):
    """Predict the pKa of every ionisable residue in one frame with PROPKA 3.

    Args:
        frame (md.Trajectory): a single frame; only its protein atoms are used.

    Returns:
        dict[tuple[str, int], float]: pKa per (residue name, residue number),
            e.g. {("ASP", 102): 3.85}, rounded to 2 decimals.

    Note:
        PROPKA reports 99.99 for a cysteine locked in a disulfide; those are skipped.
    """
    # PROPKA reads a PDB file, so the protein goes through a temporary file.
    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    frame.atom_slice(frame.topology.select("protein")).save(path)
    mol = propka.run.single(path, optargs=["--quiet"], write_pka=False)
    os.unlink(path)

    # "AVR" is PROPKA's averaged conformation; keep the titratable residue types.
    keep = {"ASP", "GLU", "TYR", "CYS", "LYS", "ARG", "HIS"}
    return {
        (g.residue_type, g.atom.res_num): round(float(g.pka_value), 2)
        for g in mol.conformations["AVR"].groups
        if g.residue_type in keep and g.pka_value < 99
    }


def main():
    """Summarise the macromolecule: sequence properties, structure checks and pKa values.

    Prints disulfides, mass (kDa), pI, charge at pH 7.4, GRAVY, mean Rg (Å),
    Ramachandran outliers (%), DSSP counts, the binding site and PROPKA pKa values
    at the first and last frame. Optionally writes everything to JSON.

    Returns:
        None.
    """
    args = parse_args()
    ref = md.load(args.topology)
    traj = md.load(args.trajectory, top=ref) if args.trajectory else ref
    top, frame0 = ref.topology, traj[0]

    # Step 1: the sequence (one letter per residue) and the number of chains.
    protein = [r for r in top.residues if r.is_protein]
    seq = "".join(r.code for r in protein if r.code in MASS)
    chains = len({r.chain.index for r in protein})

    # Step 2: disulfides: cysteine SG pairs within 2.5 Å (MDTraj renames CYX to CYS).
    sg = [a.index for a in top.atoms if a.residue.name == "CYS" and a.name == "SG"]
    pairs = [(i, j) for k, i in enumerate(sg) for j in sg[k + 1 :]]
    d = md.compute_distances(frame0, pairs)[0] * 10 if pairs else []
    bonds = [(i, j) for (i, j), x in zip(pairs, d, strict=True) if x <= 2.5]
    disulfides = [f"CYX{top.atom(i).residue.resSeq}-CYX{top.atom(j).residue.resSeq}" for i, j in bonds]
    bonded = {top.atom(k).residue.index for pair in bonds for k in pair}
    print("Disulfides:", " ".join(disulfides) or "none")

    # Bonded cysteines have no free thiol, so they are left out of the charge sum.
    titratable = "".join(r.code for r in protein if r.code in MASS and r.index not in bonded)

    # Step 3: summary. One water is added back per chain (its free N- and C-terminus);
    # brentq finds the pI, the pH where the net charge crosses zero.
    out = {
        "mass_kda": round((sum(MASS[c] for c in seq) + 18.01528 * chains) / 1000, 2),
        "pI": round(brentq(lambda ph: net_charge(titratable, ph), 0, 14), 2),  # pH of zero net charge
        "charge_7_4": round(net_charge(titratable, 7.4), 2),
        "gravy": round(float(np.mean([KD[c] for c in seq])), 2),
        "rg_mean": round(float(md.compute_rg(traj.atom_slice(top.select("protein"))).mean() * 10), 2),
    }
    out["disulfides"] = disulfides

    # Ramachandran outliers: phi > 0 is the left-handed region, rare outside glycine.
    _, phi = md.compute_phi(frame0)
    out["rama_outliers_pct"] = round(float(100 * (np.degrees(phi[0]) > 0).mean()), 1)
    for k, v in out.items():
        print(f"{k:18s} {v}")

    # Step 4: secondary structure of frame 0: H helix, E strand, C loop.
    ss = md.compute_dssp(frame0, simplified=True)[0][[r.index for r in protein]]
    print("DSSP counts", {k: int((ss == k).sum()) for k in "HEC"})
    out["dssp"] = {k: int((ss == k).sum()) for k in "HEC"}

    # Step 5: binding site: residues with any atom within 4.5 Å (0.45 nm) of the ligand in frame 0.
    if args.ligand:
        near = md.compute_neighbors(frame0, 0.45, top.select(f"resname {args.ligand}"))[0]
        res = sorted(
            {top.atom(i).residue for i in near if top.atom(i).residue.name != args.ligand},
            key=lambda r: r.index,
        )
        out["binding_site"] = [f"{r.name}{r.resSeq}" for r in res if r.name not in ("HOH", "WAT")]
        print(f"Binding site ({len(out['binding_site'])}):", " ".join(out["binding_site"]))

    # Step 6: PROPKA at the first and last frame, to see how motion shifts each pKa.
    # Protonation: an acid is charged when its pKa is below the pH, a base when above.
    if not args.no_pka:
        first, last = propka_values(traj[0]), propka_values(traj[-1])
        out["pka"] = []
        for (name, num), a in sorted(first.items(), key=lambda kv: kv[0][1]):
            b = last.get((name, num), a)
            print(f"{name}{num:<5d} pKa {a:6.2f} -> {b:6.2f}")
            out["pka"].append({"resid": num, "residue": name, "pka_first": a, "pka_last": b})

    # Step 7: save.
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(out, fh)


if __name__ == "__main__":
    main()
