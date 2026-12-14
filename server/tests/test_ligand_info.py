"""Ligand page numbers checked against reference values for the trypsin example."""

from pathlib import Path

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.science.ligand_info import ligand_report

DCD = str(Path(__file__).resolve().parents[2] / "examples" / "trypsin" / TRYPSIN_DCD_NAME)
PDB = str(Path(__file__).resolve().parents[2] / "examples" / "trypsin" / TRYPSIN_PDB_NAME)


def test_trypsin_ligand_report():
    r = ligand_report(PDB, "BEN")
    assert r["inchikey"] == "PXXJHWLDUBFPOL-UHFFFAOYSA-O" and r["charge_used"] == 1
    p = r["properties"]
    expected = {
        "MW": 121.16,
        "Heavy atoms": 9,
        "Formal charge": 1,
        "LogP": -0.85,
        "TPSA": 51.6,
        "HBD": 2,
        "HBA": 0,
        "Fsp3": 0.0,
        "Rotatable bonds": 1,
        "Aromatic rings": 1,
        "Stereocentres": 0,
        "Molar refractivity": 36.66,
        "QED": 0.369,
    }
    assert {k: p[k] for k in expected} == expected
    assert r["ro5_violations"] == 0
    verdict = {f["name"]: f["pass"] for f in r["filters"]}
    assert verdict == {"Veber": True, "Ghose": False, "PAINS": True, "Brenk": False}
    assert r["filters"][3]["hits"] == ["imine_1", "imine_2"]
    assert r["svg"] and r["scaffold_svg"]


def test_ligand_script_matches_app(tmp_path):
    import json
    import subprocess
    import sys

    from verdantmol_api.endpoints.how import SCRIPTS

    out = tmp_path / "l.json"
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "ligand.py"),
            "--topology",
            PDB,
            "--trajectory",
            DCD,
            "--ligand",
            "BEN",
            "--json",
            str(out),
        ],
        check=True,
    )
    got = json.loads(out.read_text())
    want = ligand_report(PDB, "BEN")
    assert got["inchikey"] == want["inchikey"] and got["ro5_violations"] == want["ro5_violations"]
    assert all(got["properties"][k] == want["properties"][k] for k in got["properties"])
    assert round(max(got["rmsd"]), 3) == 79.505


def test_ligand_rmsd_vs_structure_matches_spec():
    from verdantmol_api.science.ligand_info import ligand_rmsd_vs_structure

    r = ligand_rmsd_vs_structure(PDB, PDB.replace(TRYPSIN_PDB_NAME, TRYPSIN_DCD_NAME), "BEN")
    assert len(r["rmsd"]) == 1000
    assert [round(r["stats"][k], 3) for k in ("min", "max", "mean")] == [
        6.162,
        79.505,
        44.69,
    ]  # the ligand is unbound in this run


def test_picker_drawing_maps_every_atom_to_topology():
    from verdantmol_api.science.ligand_info import picker_drawing
    from verdantmol_api.science.structure import ligand_atom_list

    d = picker_drawing(PDB, "BEN")
    every = [a["index"] for a in ligand_atom_list(PDB, "BEN")]
    assert d and "<svg" in d["svg"] and [a["index"] for a in d["atoms"]] == every
    assert len(every) == 18  # 9 heavy atoms and 9 hydrogens, each clickable
    assert "#000000" not in d["svg"]  # no black text on the dark background
    assert all(0 < a["x"] < d["size"] and 0 < a["y"] < d["size"] for a in d["atoms"])


def test_ligand_pka_benzamidine_has_no_site():
    import pytest

    pytest.importorskip("pkasolver")
    from verdantmol_api.science.ligand_info import ligand_pka

    r = ligand_pka(PDB, "BEN")
    assert r["sites"] == [] and "amidine" in r["note"]
