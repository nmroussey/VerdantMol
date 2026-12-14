#!/usr/bin/env python3
"""VerdantMol · Ligand page: how the Analysis page's Ligand tab is computed.

Science: bond orders are read from the 3D frame-0 geometry, then RDKit gives
identifiers, physicochemical properties and drug-likeness rules.

Requirements:  pip install mdtraj rdkit  (and pkasolver for --pka)
Example:
    python ligand.py --topology nowat_noCa.pdb --ligand BEN --png ligand.png
"""

# Packages and functions: rdkit: rdDetermineBonds.DetermineBonds, Crippen.MolLogP/MolMR,
# Descriptors.MolWt, Lipinski, rdMolDescriptors.CalcTPSA, QED.qed, Contrib sascorer, FilterCatalog
# (PAINS, Brenk), Draw · pkasolver: query.calculate_microstate_pka_values (--pka)

import argparse
import json
import os
import sys

import mdtraj as md
import numpy as np
from rdkit import Chem, RDConfig
from rdkit.Chem import QED, Crippen, Descriptors, Draw, Lipinski, rdDetermineBonds
from rdkit.Chem import rdMolDescriptors as rdesc
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams

sys.path.append(os.path.join(RDConfig.RDContribDir, "SA_Score"))
import sascorer  # noqa: E402  (ships with RDKit under Contrib)


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ligand`` is a residue name, ``charge``
            an integer net charge or None (try several), ``pka`` a flag;
            ``topology``, ``trajectory``, ``png`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Ligand identifiers, properties and drug-likeness.")
    p.add_argument("--topology", required=True, help="Structure file (PDB) with hydrogens.")
    p.add_argument("--ligand", default="LIG", help="Ligand residue name (default LIG).")
    p.add_argument("--charge", type=int, help="Net charge; default tries 0, +1, -1, +2, -2.")
    p.add_argument("--trajectory", help="Optional DCD: also report ligand RMSD vs the PDB.")
    p.add_argument("--pka", action="store_true", help="Also predict pKa values with pkasolver (optional).")
    p.add_argument("--png", help="Save a 2D drawing to this PNG file.")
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


def main():
    """Describe the ligand: identifiers, properties, drug-likeness and optional extras.

    Prints SMILES, InChIKey, a property table, rule-of-five violations and
    PAINS / Brenk alerts; optionally the ligand RMSD (Å) over a trajectory and
    pkasolver pKa values. Can save a 2D drawing (PNG) and a JSON summary.

    Returns:
        None.

    Note:
        If no tried charge gives valid bond orders, the last attempt is used as is.
    """
    args = parse_args()
    t = md.load(args.topology)

    # Step 1: the ligand's atoms in frame 0, as an XYZ block (element x y z in Å).
    atoms = [a.index for a in t.topology.atoms if a.residue.name == args.ligand]
    lines = [
        f"{t.topology.atom(i).element.symbol} {x:.4f} {y:.4f} {z:.4f}"
        for i, (x, y, z) in zip(atoms, t.xyz[0, atoms] * 10, strict=True)
    ]
    block = f"{len(lines)}\n\n" + "\n".join(lines)

    # Step 2: bond orders from geometry. DetermineBonds needs the net charge,
    # so we try likely charges until RDKit finds a consistent structure.
    for charge in [args.charge] if args.charge is not None else [0, 1, -1, 2, -2]:
        mol3d = Chem.MolFromXYZBlock(block)
        try:
            rdDetermineBonds.DetermineBonds(mol3d, charge=charge)
            break
        except Exception:
            continue
    mol = Chem.MolFromSmiles(Chem.MolToSmiles(Chem.RemoveHs(mol3d)))  # clean 2D copy, H removed
    print("SMILES  ", Chem.MolToSmiles(mol), f"(net charge {charge:+d})")
    print("InChIKey", Chem.MolToInchiKey(mol))

    # Step 3: properties. ESOL estimates water solubility from
    # cLogP, MW, rotatable bonds and the aromatic share of heavy atoms.
    logp, mw, rb = Crippen.MolLogP(mol), Descriptors.MolWt(mol), Lipinski.NumRotatableBonds(mol)
    aromatic = sum(a.GetIsAromatic() for a in mol.GetAtoms()) / mol.GetNumHeavyAtoms()
    props = {
        "MW": round(mw, 2),
        "LogP": round(logp, 2),
        "TPSA": round(rdesc.CalcTPSA(mol), 1),
        "HBD": Lipinski.NumHDonors(mol),
        "HBA": Lipinski.NumHAcceptors(mol),
        "Rotatable bonds": rb,
        "Molar refractivity": round(Crippen.MolMR(mol), 2),
        "LogS (ESOL)": round(0.16 - 0.63 * logp - 0.0062 * mw + 0.066 * rb - 0.74 * aromatic, 2),
        "QED": round(QED.qed(mol), 3),  # 0-1 drug-likeness (Bickerton 2012)
        "SA score": round(sascorer.calculateScore(mol), 1),  # 1 easy … 10 hard to make (Ertl 2009)
    }
    for k, v in props.items():
        print(f"{k:20s} {v}")

    # Step 4: Lipinski's rule of five (oral drugs rarely break more than one rule)
    # and the PAINS / Brenk substructure alerts.
    ro5 = sum([mw > 500, logp > 5, props["HBD"] > 5, props["HBA"] > 10])
    print(f"Rule of five: {ro5} violation(s)")
    for name, which in (
        ("PAINS", FilterCatalogParams.FilterCatalogs.PAINS),
        ("Brenk", FilterCatalogParams.FilterCatalogs.BRENK),
    ):
        params = FilterCatalogParams()
        params.AddCatalog(which)
        hits = [e.GetDescription() for e in FilterCatalog(params).GetMatches(mol)]
        print(f"{name}: {'pass' if not hits else 'fail (' + ', '.join(hits) + ')'}")

    # Step 5 (optional): ligand heavy-atom RMSD to the PDB after a backbone fit.
    # The ligand is not refitted, so drift inside the pocket counts.
    rmsd = None
    if args.trajectory:
        traj = image_near_protein(md.load(args.trajectory, top=t)).superpose(
            t, 0, atom_indices=t.topology.select("backbone")
        )
        heavy = t.topology.select(f"resname {args.ligand} and not element H")
        rmsd = 10 * np.sqrt(((traj.xyz[:, heavy] - t.xyz[0, heavy]) ** 2).sum(-1).mean(-1))
        print(f"Ligand RMSD: min {rmsd.min():.3f}  max {rmsd.max():.3f}  mean {rmsd.mean():.3f} Å")

    # Step 6 (optional): pKa per ionisable atom with pkasolver, a graph neural
    # network trained on measured pKa values. Its helper reads sys.argv, so hide ours.
    if args.pka:
        from pkasolver.query import calculate_microstate_pka_values

        argv, sys.argv = sys.argv, sys.argv[:1]
        states = calculate_microstate_pka_values(mol)
        sys.argv = argv
        for st in states:
            atom = mol.GetAtomWithIdx(int(st.reaction_center_idx))
            print(f"pKa {st.pka:5.2f} at {atom.GetSymbol()}{atom.GetIdx()}")
        if not states:
            print("pkasolver found no ionisable site (amidines such as benzamidine get none).")

    # Step 7: save the drawing and the numbers, if asked.
    if args.png:
        Draw.MolToFile(mol, args.png, size=(400, 400))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(
                {
                    "inchikey": Chem.MolToInchiKey(mol),
                    "properties": props,
                    "ro5_violations": ro5,
                    "rmsd": None if rmsd is None else [float(v) for v in rmsd],
                },
                fh,
            )


if __name__ == "__main__":
    main()
