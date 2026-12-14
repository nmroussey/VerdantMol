#!/usr/bin/env python3
"""VerdantMol · COM distance: how the COM Distance tool computes its numbers.

Science: the distance between the centres of two atom groups, per frame, in Å.
Each centre is the plain average of the group's atom positions (geometric centre).

Requirements:  pip install mdtraj numpy
Example:
    python com.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --a protein --b ligand --ligand BEN
"""

# Packages and functions: mdtraj: load, Topology.select · numpy: mean (centre), linalg.norm (distance)

import argparse
import csv
import json

import mdtraj as md
import numpy as np

NM_TO_A = 10.0  # MDTraj works in nanometres; we report ångström
# Common water residue names, left out of 'resids' groups.
SOLVENT = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "SPC", "T3P", "H2O"}


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``a`` and ``b`` are group kinds
            ("protein", "nucleic", "ligand", "resids" or "custom"); ``a_value`` and
            ``b_value`` hold residue numbers or selection text for them;
            ``stride`` is a frame step; the rest are names or file paths.
    """
    kinds = ["protein", "nucleic", "ligand", "resids", "custom"]
    p = argparse.ArgumentParser(description="Centre-to-centre distance between two atom groups.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--a", choices=kinds, default="protein", help="Kind of group A.")
    p.add_argument("--a-value", default="", help="Residue numbers or selection text for group A.")
    p.add_argument("--b", choices=kinds, default="ligand", help="Kind of group B.")
    p.add_argument("--b-value", default="", help="Residue numbers or selection text for group B.")
    p.add_argument("--ligand", default="", help="Ligand residue name, for kind 'ligand'.")
    p.add_argument("--csv", help="Write per-frame distances to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def image_near_protein(traj):
    """Bring every non-polymer residue back next to the protein, frame by frame.

    In a periodic box a molecule that leaves one side re-enters on the other.
    Each residue that is not protein or nucleic acid is shifted, whole, by whole
    box lengths to its copy (periodic image) nearest the macromolecule's centre.

    Args:
        traj (md.Trajectory): the loaded trajectory, coordinates in nm. It is
            changed in place.

    Returns:
        md.Trajectory: the same object, re-imaged. Returned untouched when the
            file stores no box (``unitcell_lengths`` is None).
    """
    if traj.unitcell_lengths is None:
        return traj
    top = traj.topology

    # The macromolecule's centre in every frame, shape (frames, 3), in nm.
    macro = np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic])
    centre = traj.xyz[:, macro].mean(axis=1)
    box = traj.unitcell_lengths

    # round(offset / box) counts how many whole boxes away a residue sits;
    # subtracting that many box lengths brings it to the nearest copy.
    for res in top.residues:
        if res.is_protein or res.is_nucleic:
            continue
        idx = [a.index for a in res.atoms]
        shift = box * np.round((traj.xyz[:, idx].mean(axis=1) - centre) / box)
        traj.xyz[:, idx] -= shift[:, None, :]
    return traj


def group(top, kind, value, ligand):
    """Find the atoms of one group.

    Args:
        top (md.Topology): the system's topology.
        kind (str): "protein", "nucleic", "ligand", "resids" or "custom".
        value (str): for "resids", PDB residue numbers separated by spaces or
            commas; for "custom", an MDTraj selection such as
            "resname HIS and name NE2". Ignored for the other kinds.
        ligand (str): the ligand's residue name, used when ``kind`` is "ligand".

    Returns:
        np.ndarray: zero-based atom indices; empty when nothing matches.

    Note:
        Water residues are skipped for "resids", since solvent shares numbers.
    """
    if kind == "protein":
        return top.select("protein")
    if kind == "nucleic":
        return np.array([a.index for a in top.atoms if a.residue.is_nucleic])
    if kind == "ligand":
        return np.array([a.index for a in top.atoms if a.residue.name == ligand])
    if kind == "resids":
        wanted = {int(t) for t in value.replace(",", " ").split()}
        return np.array(
            [a.index for a in top.atoms if a.residue.resSeq in wanted and a.residue.name not in SOLVENT]
        )
    return top.select(value)


def main():
    """Measure the distance between the centres of groups A and B in every frame.

    Prints the mean, maximum and minimum distance in Å and optionally writes the
    per-frame values to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()

    # Step 1: load, re-image a wandering ligand, and find both groups.
    stride = max(1, args.stride)
    traj = image_near_protein(md.load(args.trajectory, top=args.topology, stride=stride))
    a = group(traj.topology, args.a, args.a_value, args.ligand)
    b = group(traj.topology, args.b, args.b_value, args.ligand)
    if a.size == 0 or b.size == 0:
        raise SystemExit("One of the groups matches no atoms.")
    print(f"Group A: {a.size} atoms, group B: {b.size} atoms.")

    # Step 2: xyz is (frames, atoms, 3); averaging over axis 1 gives each
    # frame's centre, and the norm of the difference is the distance.
    centre_a = traj.xyz[:, a].mean(axis=1)
    centre_b = traj.xyz[:, b].mean(axis=1)
    distance = np.linalg.norm(centre_a - centre_b, axis=1) * NM_TO_A
    print(f"Distance: mean {distance.mean():.2f} Å, max {distance.max():.2f} Å, min {distance.min():.2f} Å")

    # Step 3: save. Frame numbers count from the original file.
    frames = np.arange(traj.n_frames) * stride
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "distance_A"])
            w.writerows(zip(frames, distance, strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"frames": frames.tolist(), "distance": distance.tolist()}, fh)


if __name__ == "__main__":
    main()
