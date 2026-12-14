"""RMSD to Center for Compare clusters."""

from pathlib import Path

import mdtraj as md

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.science.clustering import rmsd_to_center

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)


def test_rmsd_to_center_is_fitted_ca_rmsd_to_own_centre():
    v = rmsd_to_center(PDB, DCD, [0, 1, 10, 20], [0, 0, 20, 20])
    assert v[0] < 0.01 and v[3] < 0.01  # a centre is ~0 Å from itself (float32 rounding)
    traj = md.load(DCD, top=PDB)
    ca = traj.topology.select("protein and name CA")
    assert abs(v[2] - float(md.rmsd(traj[10], traj, 20, atom_indices=ca)[0] * 10)) < 1e-3
