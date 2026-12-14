"""Stability tools against the trypsin baseline (specs/05)."""

from pathlib import Path

import pytest

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.science import stability

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)


@pytest.fixture(scope="module")
def rmsd_result():
    return stability.rmsd(PDB, DCD, ligand="BEN", symmetry=True)


def test_backbone_rmsd_matches_baseline(rmsd_result):
    s = rmsd_result["stats"]
    assert round(s["mean"], 3) == 1.124 and round(s["max"], 3) == 1.731 and s["min"] < 1e-3
    assert len(rmsd_result["rmsd"]) == 1000


def test_symmetry_uses_canonical_ranks_and_matches_old_peak(rmsd_result):
    lig = rmsd_result["ligand"]
    sym = lig["symmetry"]
    # benzamidinium: 2 ring flips x 2 H swaps on N1 x 2 on N3; N1 and N3
    # differ once bond orders are perceived (C=[NH2+] vs C-NH2).
    assert sym["n_permutations"] == 8
    assert "net charge +1" in sym["method"]
    # Unbound ligand: nearest periodic image to its start, in the backbone frame.
    assert round(lig["stats"]["max"], 2) == 64.37
    # Corrected is the same measurement minimised over the mappings (no ligand refit),
    # so it can never exceed the uncorrected value and stays on the same scale.
    assert round(sym["stats_corrected"]["max"], 2) == 64.36
    import numpy as np

    plain, corrected = np.array(lig["rmsd"]), np.array(sym["rmsd_corrected"])
    assert (corrected <= plain + 1e-6).all() and (plain - corrected).max() < 0.5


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
    assert round(s["mean"], 2) == 0.74 and round(s["max"], 2) == 2.95 and round(s["min"], 2) == 0.34
    top = sorted(r["residues"], key=lambda x: -x["rmsf"])[:3]
    assert [t["residue"] for t in top] == ["SER98", "SER127", "GLY128"]


def test_radius_of_gyration_matches_baseline():
    r = stability.radius_of_gyration(PDB, DCD, ligand="BEN", stride=5)
    assert round(r["macro"]["stats_weighted"]["mean"], 1) == 16.4
    assert round(r["macro"]["stats_unweighted"]["mean"], 1) == 16.5
    assert round(r["ligand"]["stats_weighted"]["mean"], 1) == 2.1
    assert round(r["ligand"]["stats_unweighted"]["mean"], 1) == 2.6


def test_com_distance_matches_baseline():
    r = stability.com_distance(PDB, DCD, ligand="BEN")
    s = r["stats"]
    assert round(s["mean"], 2) == 35.21 and round(s["max"], 2) == 58.62 and round(s["min"], 2) == 15.4


def test_sasa_residues_match_baseline():
    r = stability.sasa(PDB, DCD, resids=[57, 195], ligand="BEN")
    got = {x["label"]: round(x["stats"]["mean"], 1) for x in r["residues"]}
    assert got == {"VAL57": 89.2, "SER195": 64.5}


def _benzene_escaping_box(tmp_path):
    """A rotating, drifting 'protein' and a benzene that walks 16 Å out of its
    pocket in the protein's frame, wrapped into a 40 Å box the way MD engines
    write it (each molecule's centre put back in the box)."""
    import mdtraj as md
    import numpy as np

    rng = np.random.default_rng(1)
    top = md.Topology()
    chain = top.add_chain()
    for _ in range(12):
        res = top.add_residue("ALA", chain)
        for name, el in (("N", "N"), ("CA", "C"), ("C", "C"), ("O", "O")):
            top.add_atom(name, md.element.get_by_symbol(el), res)
    lig_res = top.add_residue("LIG", top.add_chain())
    for i in range(6):
        top.add_atom(f"C{i + 1}", md.element.carbon, lig_res)
    for i in range(6):
        top.add_atom(f"H{i + 1}", md.element.hydrogen, lig_res)

    protein = rng.normal(scale=0.5, size=(48, 3))  # nm, around the origin
    ang = np.arange(6) * np.pi / 3
    ring = np.stack([np.cos(ang), np.sin(ang), np.zeros(6)], axis=1)
    benzene = np.concatenate([0.139 * ring, 0.248 * ring])
    pocket = np.array([1.0, 0.0, 0.0])  # 10 Å from the protein centre
    box, n = 4.0, 60
    xyz = np.zeros((n, 60, 3), dtype=np.float32)
    for f in range(n):
        t = f / (n - 1)
        a, b = 1.3 * t, 0.7 * t  # the whole system tumbles and drifts
        rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
        rot, centre = rz @ rx, np.array([2.0, 2.0, 2.0]) + np.array([1.5, -0.7, 0.4]) * t
        lig = benzene + pocket + np.array([1.6 * t, 0.0, 0.0])  # 16 Å out along +x
        frame = np.concatenate([protein, lig]) @ rot.T + centre
        for part in (slice(0, 48), slice(48, 60)):  # wrap each molecule whole
            frame[part] -= box * np.floor(frame[part].mean(axis=0) / box)
        xyz[f] = frame
    traj = md.Trajectory(
        xyz, top, unitcell_lengths=np.full((n, 3), box), unitcell_angles=np.full((n, 3), 90.0)
    )
    pdb, dcd = tmp_path / "toy.pdb", tmp_path / "toy.dcd"
    traj[0].save_pdb(str(pdb))
    traj.save_dcd(str(dcd))
    return str(pdb), str(dcd), np.linspace(0, 16.0, n)


def test_unbound_ligand_rmsd_is_continuous_across_the_box(tmp_path):
    import numpy as np

    pdb, dcd, expected = _benzene_escaping_box(tmp_path)
    r = stability.rmsd(pdb, dcd, selection="name CA", ligand="LIG", symmetry=True)
    plain = np.array(r["ligand"]["rmsd"])
    corrected = np.array(r["ligand"]["symmetry"]["rmsd_corrected"])
    # The ligand passes half a box from the protein centre (20 Å) yet the RMSD
    # follows its real 0 -> 16 Å walk, with no jump across the box.
    assert np.allclose(plain, expected, atol=0.05)
    assert np.abs(np.diff(plain)).max() < 0.5
    # Rigid translation: the symmetric relabellings cannot do better than identity.
    assert np.allclose(corrected, plain, atol=1e-3)
    assert r["ligand"]["symmetry"]["n_permutations"] > 1
