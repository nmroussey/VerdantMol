#!/usr/bin/env python3
"""VerdantMol · SASA: how the SASA tool computes its numbers, step by step.

Science: solvent-accessible surface area is the area a 1.4 Å water probe can
touch. Buried surface area BSA = SASA(macro) + SASA(ligand) - SASA(complex).

Requirements:  pip install mdtraj numpy
Example:
    python sasa.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd \\
        --resids 57 102 195 --ligand BEN --bsa
"""

# Packages and functions: mdtraj: load, shrake_rupley (mode='residue'), Trajectory.atom_slice

import argparse
import csv
import json

import mdtraj as md
import numpy as np

NM2_TO_A2 = 100.0  # MDTraj areas are nm²; 1 nm² = 100 Å²


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``resids`` lists PDB residue numbers,
            ``ligand`` is a residue name; ``include_ligand`` and ``bsa`` are flags;
            ``stride`` is a frame step; the rest are file paths.
    """
    p = argparse.ArgumentParser(description="Per-residue SASA, ligand SASA and buried surface area (Å²).")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--resids", type=int, nargs="*", default=[], help="Residue numbers from the PDB file.")
    p.add_argument("--ligand", default="", help="Ligand residue name (e.g. BEN).")
    p.add_argument("--include-ligand", action="store_true", help="Also report the ligand's SASA.")
    p.add_argument("--bsa", action="store_true", help="Also report the macro–ligand buried surface area.")
    p.add_argument("--csv", help="Write per-frame values to this CSV file.")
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


def residue_sasa(traj):
    """Solvent-accessible surface area of every residue in every frame.

    Args:
        traj (md.Trajectory): the atoms to treat as one body (everything else is
            ignored, as if it were solvent).

    Returns:
        np.ndarray: SASA, shape (frames, residues), in Å².

    Note:
        Shrake–Rupley puts ~960 points on each atom's sphere (radius + 1.4 Å
        probe) and counts the points not inside any neighbouring sphere.
    """
    return md.shrake_rupley(traj, mode="residue") * NM2_TO_A2


def main():
    """Compute SASA for chosen residues, the ligand, and the buried surface area.

    Prints the mean (and range) in Å² for each requested quantity; optionally
    writes the per-frame values to CSV and JSON.

    Returns:
        None.
    """
    args = parse_args()
    traj = image_near_protein(md.load(args.trajectory, top=args.topology, stride=max(1, args.stride)))
    top = traj.topology

    # Step 1: the solute = macromolecule + ligand. Water and ions are removed;
    # their absence is what "solvent-accessible" measures against.
    macro = np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic])
    lig = np.array([a.index for a in top.atoms if args.ligand and a.residue.name == args.ligand], dtype=int)
    solute = traj.atom_slice(np.sort(np.concatenate([macro, lig])))
    per_res = residue_sasa(solute)
    stop = solute.topology

    # Step 2: pick out the requested residues by their PDB number.
    results, columns = {"residues": []}, {"frame": np.arange(traj.n_frames) * max(1, args.stride)}
    for resid in args.resids:
        hits = [r.index for r in stop.residues if r.resSeq == resid and (r.is_protein or r.is_nucleic)]
        if not hits:
            print(f"No residue {resid} in this macromolecule.")
            continue
        r, values = stop.residue(hits[0]), per_res[:, hits[0]]
        results["residues"].append({"label": f"{r.name}{r.resSeq}", "values": values.tolist()})
        columns[f"{r.name}{r.resSeq}_A2"] = values
        print(
            f"{r.name}{r.resSeq}: mean {values.mean():.1f} Å², min {values.min():.1f}, max {values.max():.1f}"
        )

    # Step 3: ligand SASA inside the complex = sum over its residue(s).
    if (args.include_ligand or args.bsa) and lig.size:
        lig_cols = [r.index for r in stop.residues if r.name == args.ligand]
        lig_sasa = per_res[:, lig_cols].sum(axis=1)
        if args.include_ligand:
            results["ligand"] = lig_sasa.tolist()
            columns["ligand_A2"] = lig_sasa
            print(f"Ligand SASA: mean {lig_sasa.mean():.1f} Å²")

        # Step 4: BSA. Each partner alone exposes more area than in the complex;
        # the difference is the interface area hidden by binding.
        if args.bsa:
            macro_alone = residue_sasa(traj.atom_slice(macro)).sum(axis=1)
            lig_alone = residue_sasa(traj.atom_slice(lig)).sum(axis=1)
            bsa = macro_alone + lig_alone - per_res.sum(axis=1)
            results["bsa"] = bsa.tolist()
            columns["bsa_A2"] = bsa
            print(f"Buried surface area: mean {bsa.mean():.1f} Å²")

    # Step 5: save.
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(columns.keys())
            w.writerows(zip(*columns.values(), strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(results, fh)


if __name__ == "__main__":
    main()
