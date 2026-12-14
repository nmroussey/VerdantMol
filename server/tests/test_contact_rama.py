"""Contact frequency map and Ramachandran analyses on the trypsin sample."""

from pathlib import Path

import pytest

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.science.contact_frequency import contact_frequency
from verdantmol_api.science.ramachandran import ramachandran

TRYPSIN = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB = str(TRYPSIN / TRYPSIN_PDB_NAME)
DCD = str(TRYPSIN / TRYPSIN_DCD_NAME)

pytestmark = pytest.mark.skipif(not Path(DCD).exists(), reason="trypsin sample missing")


def test_contact_map_macro_macro_is_symmetric_with_full_diagonal():
    r = contact_frequency(PDB, DCD, mode="macro_macro", stride=20)
    m = r["matrix"]
    assert len(m) == len(m[0]) == r["n_residues"] == 223
    assert all(m[i][i] == 1.0 for i in range(len(m)))
    assert all(m[i][j] == m[j][i] for i in range(0, 223, 17) for j in range(0, 223, 13))


def test_contact_map_macro_ligand_finds_s1_pocket():
    r = contact_frequency(PDB, DCD, mode="macro_ligand", stride=20)
    assert r["ligands"] == ["BEN"]
    assert len(r["row_labels"]) == 9  # benzamidine heavy atoms
    # The ligand is unbound in this run: only brief visits, ASP53 and ASN54 most often.
    top = r["top_contacts"]
    assert {top[0]["a"], top[1]["a"]} == {"ASP53", "ASN54"} and top[0]["frequency"] < 0.1


def test_ramachandran_window_and_classes():
    r = ramachandran(PDB, DCD, first=10, last=40, stride=3)
    assert r["frame_numbers"][0] == 10 and r["frame_numbers"][-1] <= 40
    assert len(r["phi"]) == r["n_frames"] == len(r["frame_numbers"])
    classes = {x["class"] for x in r["residues"]}
    assert classes == {"general", "glycine", "proline", "preproline"}
    assert r["summary"]["all"]["pct_allowed"] > 90


def test_ramachandran_selection():
    r = ramachandran(PDB, DCD, selection="resid 0 to 50", stride=50)
    assert 45 <= len(r["residues"]) <= 51


def test_contact_map_macro_ligand_matches_brute_force_distances():
    """Regression: MDTraj's neighbour list missed ligand contacts in frames whose
    coordinates sit outside the periodic box (trypsin frames 697-702 and 749)."""
    import mdtraj as md
    import numpy as np

    r = contact_frequency(PDB, DCD, mode="macro_ligand", ligand="BEN")
    t = md.load(DCD, top=PDB)
    top = t.topology
    lig = [a.index for a in top.atoms if a.residue.name == "BEN" and a.element.symbol != "H"]
    res = [x for x in top.residues if x.is_protein]
    want = np.zeros((len(lig), len(res)))
    for k, x in enumerate(res):
        heavy = [a.index for a in x.atoms if a.element.symbol != "H"]
        pairs = np.array([(i, j) for i in lig for j in heavy])
        d = md.compute_distances(t, pairs).reshape(t.n_frames, len(lig), len(heavy))
        want[:, k] = (d.min(axis=2) < 0.45).mean(axis=0)
    labels = [f"{x.name}{x.resSeq}" for x in res]
    touched = [labels.index(c) for c in r["col_labels"]]
    assert sorted(touched) == list(np.where(want.max(axis=0) > 0)[0])
    assert np.allclose(r["matrix"], np.round(want[:, touched], 3))
