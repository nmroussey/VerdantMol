#!/usr/bin/env python3
"""VerdantMol · Radius of gyration: how the Rg tool computes its numbers.

Science: Rg = sqrt(sum m_i |x_i - x_c|² / sum m_i), how spread out a group is.
Masses give the mass-weighted Rg; all m_i = 1 gives the unweighted one.

Requirements:  pip install mdtraj numpy
Example:
    python rg.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --ligand BEN
"""

# Packages and functions: mdtraj: load, compute_rg, Trajectory.atom_slice · numpy: mass-weighted
# sums

import argparse
import csv
import json

import mdtraj as md
import numpy as np

NM_TO_A = 10.0  # MDTraj works in nanometres; we report ångström


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ligand`` is a residue name (may be
            empty), ``stride`` a frame step; ``topology``, ``trajectory``,
            ``csv`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Radius of gyration of the macromolecule and ligand.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--ligand", default="", help="Ligand residue name (e.g. BEN); optional.")
    p.add_argument("--csv", help="Write per-frame values to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def radius_of_gyration(traj, atoms):
    """Radius of gyration of one atom group in every frame.

    Args:
        traj (md.Trajectory): the trajectory, coordinates in nm.
        atoms (np.ndarray): zero-based indices of the group's atoms.

    Returns:
        tuple[np.ndarray, np.ndarray]: mass-weighted and unweighted Rg, each of
            shape (frames,), in Å.
    """
    part = traj.atom_slice(atoms)  # keep just this group's atoms
    masses = np.array([a.element.mass for a in part.topology.atoms])
    weighted = md.compute_rg(part, masses=masses) * NM_TO_A
    unweighted = md.compute_rg(part) * NM_TO_A  # every mass = 1
    return weighted, unweighted


def main():
    """Compute the radius of gyration of the macromolecule (and ligand) per frame.

    Prints each group's mean Rg in Å (mass-weighted and unweighted); optionally
    writes the per-frame values to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()
    stride = max(1, args.stride)

    # Step 1: load. Frame numbers count from the original file.
    traj = md.load(args.trajectory, top=args.topology, stride=stride)
    top = traj.topology
    frames = np.arange(traj.n_frames) * stride

    # Step 2: the groups. Macromolecule = every protein or nucleic-acid atom (no
    # water, ions or ligand). Ligand = every atom of residues named --ligand.
    groups = {
        "macro": np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic]),
        "ligand": np.array([a.index for a in top.atoms if args.ligand and a.residue.name == args.ligand]),
    }

    # Step 3: Rg per frame for each group; an empty group (no ligand) is skipped.
    results, columns = {"frames": frames.tolist()}, {"frame": frames}
    for name, atoms in groups.items():
        if atoms.size == 0:
            results[name] = None
            continue
        weighted, unweighted = radius_of_gyration(traj, atoms)
        results[name] = {"weighted": weighted.tolist(), "unweighted": unweighted.tolist()}
        columns[f"{name}_rg_weighted_A"] = weighted
        columns[f"{name}_rg_unweighted_A"] = unweighted
        print(
            f"{name}: mean Rg {weighted.mean():.2f} Å (mass-weighted), {unweighted.mean():.2f} Å (unweighted)"
        )

    # Step 4: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(columns.keys())
            w.writerows(zip(*columns.values(), strict=True))
        print(f"Wrote {args.csv}")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(results, fh)


if __name__ == "__main__":
    main()
