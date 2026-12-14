#!/usr/bin/env python3
"""VerdantMol · Contact map: how the Contact Map tool computes its numbers.

Science: two residues are "in contact" in a frame when any of their heavy
atoms are closer than the cutoff; the map shows the fraction of frames.

Requirements:  pip install mdtraj numpy
Example:
    python contacts.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --mode macro_ligand --ligand BEN
"""

# Packages and functions: mdtraj: load, compute_neighborlist · numpy: unique, zeros (frequency
# counting)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

# Common water residue names; water is never a ligand.
SOLVENT = {"HOH", "WAT", "TIP3", "TIP4", "TIP5", "SOL", "SPC", "T3P", "T4P"}


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``mode`` is "macro_macro" (residue x
            residue) or "macro_ligand" (ligand atom x residue); ``scheme`` is
            "heavy" or "representative"; ``cutoff`` is in Å; ``stride`` is a frame
            step; the rest are names or file paths.
    """
    p = argparse.ArgumentParser(description="Residue contact frequency map.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--mode", choices=["macro_macro", "macro_ligand"], default="macro_macro")
    p.add_argument(
        "--scheme",
        choices=["heavy", "representative"],
        default="heavy",
        help="heavy = closest heavy atoms; representative = Cα/P only (macro_macro).",
    )
    p.add_argument("--cutoff", type=float, default=4.5, help="Contact cutoff in Å (default 4.5).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--ligand", default="", help="Ligand residue name for macro_ligand; empty = all ligands.")
    p.add_argument("--csv", help="Write the frequency matrix to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def is_ligand(res):
    """Decide whether a residue counts as a ligand.

    Args:
        res (md.core.topology.Residue): the residue to test.

    Returns:
        bool: True for anything that is not protein, nucleic acid, water or a
            lone ion, i.e. a non-polymer residue with at least 2 heavy atoms.
    """
    if res.is_protein or res.is_nucleic or res.is_water or res.name.upper() in SOLVENT:
        return False
    # Heavy atoms are everything except hydrogen; a lone ion has just one.
    return sum(1 for a in res.atoms if a.element is not None and a.element.symbol != "H") >= 2


def atoms_of(res, scheme):
    """Pick the atoms that stand for one residue in the contact search.

    Args:
        res (md.core.topology.Residue): the residue.
        scheme (str): "heavy" for every non-hydrogen atom, or "representative"
            for one atom: CA (protein), else P, else C4' (nucleic acids).

    Returns:
        list[int]: zero-based atom indices; empty when no representative exists.
    """
    if scheme == "representative":
        for name in ("CA", "P", "C4'"):
            found = [a.index for a in res.atoms if a.name == name]
            if found:
                return found[:1]
        return []
    return [a.index for a in res.atoms if a.element is not None and a.element.symbol != "H"]


def main():
    """Count how often each residue pair (or ligand atom and residue) is in contact.

    Prints the residues touching the ligand most (macro_ligand mode) and the
    system size; optionally writes the frequency matrix (0-1) to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()
    top = md.load_topology(args.topology)
    scheme = args.scheme if args.mode == "macro_macro" else "heavy"

    # Step 1: which atoms stand for each macromolecule residue, and the ligand atoms.
    residues = [r for r in top.residues if r.is_protein or r.is_nucleic]
    res_atoms = [atoms_of(r, scheme) for r in residues]
    lig_atoms = []
    if args.mode == "macro_ligand":
        lig_atoms = [
            i
            for r in top.residues
            if is_ligand(r) and (not args.ligand or r.name == args.ligand)
            for i in atoms_of(r, "heavy")
        ]

    # Step 2: load only those atoms (much less memory with solvent), and keep
    # lookup tables from loaded-atom number to residue / ligand-atom row.
    wanted = np.array(sorted({i for idx in res_atoms for i in idx} | set(lig_atoms)))
    traj = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride), atom_indices=wanted)
    # The neighbour list misses pairs whose atoms lie outside the periodic box,
    # so wrap every atom into the box first (rectangular boxes); contacts use
    # minimum-image distances, so wrapping does not change them.
    if traj.unitcell_lengths is not None and np.allclose(traj.unitcell_angles, 90.0):
        box = traj.unitcell_lengths[:, None, :]
        traj.xyz -= np.floor(traj.xyz / box) * box
    new = {int(old): k for k, old in enumerate(wanted)}
    to_res = np.full(len(wanted), -1)  # -1 means "not one of ours"
    for ri, idx in enumerate(res_atoms):
        to_res[[new[i] for i in idx]] = ri
    to_lig = np.full(len(wanted), -1)
    to_lig[[new[i] for i in lig_atoms]] = np.arange(len(lig_atoms))

    # Step 3: per frame, a neighbour list finds every atom pair within the
    # cutoff (fast cell search); count each residue pair once per frame.
    rows = len(lig_atoms) if args.mode == "macro_ligand" else len(residues)
    counts = np.zeros((rows, len(residues)), dtype=int)
    for f in range(traj.n_frames):
        neigh = md.compute_neighborlist(traj, args.cutoff / 10.0, frame=f)

        # Code: flatten "atom -> its neighbours" into two parallel arrays (src, dst),
        # then translate both ends from atoms to matrix rows and columns.
        src = np.repeat(np.arange(len(wanted)), [len(x) for x in neigh])
        dst = np.concatenate(neigh) if len(src) else np.array([], dtype=int)
        a = to_lig[src] if args.mode == "macro_ligand" else to_res[src]
        b = to_res[dst]

        # Keep pairs where both ends are known (a residue does not contact itself),
        # and np.unique makes each pair count once per frame.
        ok = (a >= 0) & (b >= 0) & ((a != b) | (args.mode == "macro_ligand"))
        pairs = np.unique(np.stack([a[ok], b[ok]], axis=1), axis=0)
        if len(pairs):
            counts[pairs[:, 0], pairs[:, 1]] += 1

    # Step 4: counts -> fractions of frames. The residue map is made symmetric
    # and its diagonal set to 1 (a residue always touches itself).
    freq = counts / traj.n_frames
    labels = [f"{r.name}{r.resSeq}" for r in residues]
    if args.mode == "macro_macro":
        freq = np.maximum(freq, freq.T)
        np.fill_diagonal(freq, 1.0)
        row_labels = labels
    else:
        row_labels = [f"{top.atom(i).name}" for i in lig_atoms]
        touched = freq.max(axis=0)
        top10 = np.argsort(-touched)[:10]
        print("Residues touching the ligand most:", ", ".join(f"{labels[k]} {touched[k]:.0%}" for k in top10))
    print(f"{traj.n_frames} frames, {len(residues)} residues.")

    # Step 5: save the matrix, rounded to 3 decimals.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["", *labels])
            w.writerows([lab, *row] for lab, row in zip(row_labels, np.round(freq, 3).tolist(), strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(
                {"matrix": np.round(freq, 3).tolist(), "row_labels": row_labels, "col_labels": labels}, fh
            )


if __name__ == "__main__":
    main()
