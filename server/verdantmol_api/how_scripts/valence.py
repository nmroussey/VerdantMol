#!/usr/bin/env python3
"""VerdantMol · Valence check: how the Valence Check tool finds impossible bonding.

Science: each element makes a limited number of bonds (C 4, N 4 as ammonium,
O 2, H 1). An atom over its limit means extra hydrogens or a wrong bond.

Requirements:  pip install mdtraj rdkit
Example:
    python valence.py --topology nowat_noCa.pdb --ligand "resname BEN" --macro "protein or nucleic"
"""

# Packages and functions: mdtraj: load, Trajectory.atom_slice · rdkit: Chem.MolFromPDBBlock
# (proximityBonding), Bond.GetBondTypeAsDouble

import argparse
import json
import os
import tempfile

import mdtraj as md
from rdkit import Chem

# Highest total bond order per element (S 6 for sulfonyl, P 5 for phosphate).
ALLOWED = {"H": 1, "C": 4, "N": 4, "O": 2, "S": 6, "P": 5, "F": 1, "Cl": 1, "Br": 1, "I": 1, "B": 4, "Se": 6}


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ligand`` and ``macro`` are MDTraj
            selection strings; ``topology`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="Find atoms whose bonds exceed their element's valence.")
    p.add_argument("--topology", required=True, help="Structure file (PDB) with hydrogens.")
    p.add_argument("--ligand", default="resname LIG", help="MDTraj selection of the ligand.")
    p.add_argument("--macro", default="protein or nucleic", help="MDTraj selection of the macromolecule.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def to_rdkit(traj, selection):
    """Turn the selected atoms into an RDKit molecule, with bonds guessed from distances.

    Args:
        traj (md.Trajectory): the structure (its first frame is used).
        selection (str): an MDTraj selection, e.g. "resname BEN".

    Returns:
        Chem.Mol: the unsanitised molecule, hydrogens kept, with PDB residue info.

    Note:
        proximityBonding joins atoms closer than their covalent radii allow;
        sanitize=False keeps RDKit from refusing (or fixing) a bad structure.
    """
    # Write a temporary PDB and keep only its atom lines (no CONECT records).
    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    traj.atom_slice(traj.topology.select(selection)).save(path)
    with open(path) as fh:
        block = "".join(line for line in fh if line.startswith(("ATOM", "HETATM")))
    os.unlink(path)
    return Chem.MolFromPDBBlock(block, sanitize=False, removeHs=False, proximityBonding=True)


def main():
    """Check the ligand and the macromolecule for atoms with too many bonds.

    Prints each part's atom count and every over-bonded atom (residue, atom
    name, valence, allowed); optionally writes the results to JSON.

    Returns:
        None.
    """
    args = parse_args()
    traj = md.load(args.topology)
    results = {}
    for key, selection in (("ligand", args.ligand), ("macro", args.macro)):
        mol = to_rdkit(traj, selection)

        # Explicit valence = sum of bond orders (single 1, double 2, aromatic 1.5).
        # Elements missing from ALLOWED (e.g. metals) are not checked.
        bad = []
        for a in mol.GetAtoms():
            valence = sum(b.GetBondTypeAsDouble() for b in a.GetBonds())
            limit = ALLOWED.get(a.GetSymbol())
            if limit is not None and valence > limit:
                info = a.GetPDBResidueInfo()
                bad.append(
                    {
                        "residue": f"{info.GetResidueName().strip()}{info.GetResidueNumber()}",
                        "atom": info.GetName().strip(),
                        "valence": valence,
                        "allowed": limit,
                    }
                )

        print(f"{key} ({selection}): {mol.GetNumAtoms()} atoms, {len(bad)} valence problems")
        for b in bad:
            print(f"  {b['residue']} {b['atom']}: valence {b['valence']} > {b['allowed']}")
        results[key] = {"n_atoms": mol.GetNumAtoms(), "problems": bad}

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(results, fh)


if __name__ == "__main__":
    main()
