"""Stability tools against the trypsin baseline (specs/05)."""

from pathlib import Path

import pytest

from verdantmol_api.science import stability

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / "nowat_noCa.pdb"), str(EX / "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd")


@pytest.fixture(scope="module")
def rmsd_result():
    return stability.rmsd(PDB, DCD, ligand="BEN", symmetry=True)


def test_backbone_rmsd_matches_baseline(rmsd_result):
    s = rmsd_result["stats"]
    assert round(s["mean"], 3) == 0.756 and round(s["max"], 3) == 1.025 and s["min"] < 1e-3
    assert len(rmsd_result["rmsd"]) == 225


def test_symmetry_uses_canonical_ranks_and_matches_old_peak(rmsd_result):
    lig = rmsd_result["ligand"]
    sym = lig["symmetry"]
    # benzamidinium: 2 ring flips x 2 H swaps on N1 x 2 on N3; N1 and N3
    # differ once bond orders are perceived (C=[NH2+] vs C-NH2).
    assert sym["n_permutations"] == 8
    assert "net charge +1" in sym["method"]
    assert round(lig["stats"]["max"], 2) == 1.57  # in-pocket, not refitted
    assert round(sym["stats_corrected"]["max"], 2) == 0.90  # refitted, as the old app


def test_fitted_rmsd_ignores_rigid_motion():
    import numpy as np

    rng = np.random.default_rng(0)
    ref = rng.normal(size=(6, 3))
    c, s_ = np.cos(0.7), np.sin(0.7)
    moved = ref @ np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]]) + 3.0
    assert stability._fitted_rmsd(moved[None], ref)[0] < 1e-9


def test_rmsf_in_angstrom_matches_baseline():
    r = stability.rmsf(PDB, DCD)
    s = r["stats"]
    assert round(s["mean"], 2) == 0.51 and round(s["max"], 2) == 1.33 and round(s["min"], 2) == 0.28
    top = sorted(r["residues"], key=lambda x: -x["rmsf"])[:3]
    assert [t["residue"] for t in top] == ["GLY128", "SER127", "SER126"]


def test_radius_of_gyration_matches_baseline():
    r = stability.radius_of_gyration(PDB, DCD, ligand="BEN", stride=5)
    assert round(r["macro"]["stats_weighted"]["mean"], 1) == 16.3
    assert round(r["macro"]["stats_unweighted"]["mean"], 1) == 16.4
    assert round(r["ligand"]["stats_weighted"]["mean"], 1) == 2.2
    assert round(r["ligand"]["stats_unweighted"]["mean"], 1) == 2.6


def test_com_distance_matches_baseline():
    r = stability.com_distance(PDB, DCD, ligand="BEN")
    s = r["stats"]
    assert round(s["mean"], 2) == 11.13 and round(s["max"], 2) == 11.86 and round(s["min"], 2) == 10.49


def test_sasa_residues_match_baseline():
    r = stability.sasa(PDB, DCD, resids=[57, 195], ligand="BEN")
    got = {x["label"]: round(x["stats"]["mean"], 1) for x in r["residues"]}
    assert got == {"VAL57": 87.8, "SER195": 52.7}
