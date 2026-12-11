"""Contact frequency map and Ramachandran analyses on the trypsin sample."""

from pathlib import Path

import pytest

from verdantmol_api.science.contact_frequency import contact_frequency
from verdantmol_api.science.ramachandran import ramachandran

TRYPSIN = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB = str(TRYPSIN / "nowat_noCa.pdb")
DCD = str(TRYPSIN / "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd")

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
    touching = {t["a"] for t in r["top_contacts"] if t["frequency"] > 0.9}
    assert {"ASP171", "SER172"} <= touching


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
