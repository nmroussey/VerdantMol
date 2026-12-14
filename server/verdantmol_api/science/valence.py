"""Valence check: atoms bonded more times than their element allows."""

from __future__ import annotations

import os
import tempfile

import mdtraj as md
from rdkit import Chem

# Highest total bond order allowed per element (N 4 covers ammonium, S 6 sulfonyl, P 5 phosphate).
ALLOWED = {"H": 1, "C": 4, "N": 4, "O": 2, "S": 6, "P": 5, "F": 1, "Cl": 1, "Br": 1, "I": 1, "B": 4, "Se": 6}


def _rdkit_mol(traj: md.Trajectory, selection: str) -> Chem.Mol:
    """RDKit molecule for the atoms of a selection in the first frame.

    The atoms go through a PDB block so RDKit can assign bonds from residue
    templates and distances. Raises ValueError for a bad or empty selection.
    """
    try:
        idx = traj.topology.select(selection)
    except Exception as e:  # MDTraj raises several types for bad syntax
        raise ValueError(f"Selection not understood: '{selection}' ({e})") from e
    if idx.size == 0:
        raise ValueError(f"The selection '{selection}' matches no atoms.")
    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    try:
        traj.atom_slice(idx).save(path)
        with open(path) as fh:
            block = "".join(line for line in fh if line.startswith(("ATOM", "HETATM")))
    finally:
        os.unlink(path)
    # Bonds come from RDKit's residue templates and inter-atomic distances.
    mol = Chem.MolFromPDBBlock(block, sanitize=False, removeHs=False, proximityBonding=True)
    if mol is None:
        raise ValueError(f"RDKit could not read the atoms of '{selection}'.")
    return mol


def problems(mol: Chem.Mol) -> list[dict]:
    """Atoms whose summed bond orders exceed what their element allows."""
    out = []
    for a in mol.GetAtoms():
        valence = sum(b.GetBondTypeAsDouble() for b in a.GetBonds())
        limit = ALLOWED.get(a.GetSymbol())
        if limit is not None and valence > limit:
            info = a.GetPDBResidueInfo()
            out.append(
                {
                    "residue": f"{info.GetResidueName().strip()}{info.GetResidueNumber()}",
                    "atom": info.GetName().strip(),
                    "element": a.GetSymbol(),
                    "valence": valence,
                    "allowed": limit,
                }
            )
    return out


def valence_check(pdb_path: str, *, ligand_selection: str, macro_selection: str) -> dict:
    """Check the ligand and macromolecule selections of the first frame.

    An empty selection is skipped (None). Each checked group reports its
    atom count and the over-bonded atoms.
    """
    traj = md.load(pdb_path)
    out = {}
    for key, sel in (("ligand", ligand_selection), ("macro", macro_selection)):
        if not sel.strip():
            out[key] = None
            continue
        mol = _rdkit_mol(traj, sel)
        out[key] = {"selection": sel, "n_atoms": mol.GetNumAtoms(), "problems": problems(mol)}
    return out
