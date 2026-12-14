"""Ion detection and ion–water RDF on the trypsin sample (8 CLA ions)."""

from pathlib import Path

import mdtraj as md
import pytest

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.science.ion_rdf import find_ions, find_waters, ion_water_rdf

TRYPSIN = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB = str(TRYPSIN / TRYPSIN_PDB_NAME)
DCD = str(TRYPSIN / TRYPSIN_DCD_NAME)

pytestmark = pytest.mark.skipif(not Path(DCD).exists(), reason="trypsin sample missing")


def _top(residues: list[tuple[str, list[tuple[str, str | None]]]]) -> md.Topology:
    """Build a topology from (resname, [(atom name, element symbol or None)])."""
    top = md.Topology()
    chain = top.add_chain()
    for resname, atoms in residues:
        res = top.add_residue(resname, chain)
        for name, sym in atoms:
            el = md.element.Element.getBySymbol(sym) if sym else md.element.virtual
            top.add_atom(name, el, res)
    return top


def _single_atom_top(names: list[str]) -> md.Topology:
    return _top([(n, [(n, None)]) for n in names])


def test_trypsin_example_has_no_ions():
    assert find_ions(md.load_topology(PDB))["ions"] == []


def test_find_ions_box_reports_cla(ion_box):
    ions = find_ions(md.load_topology(ion_box[0]))["ions"]
    assert [(i["resname"], i["count"], i["label"]) for i in ions] == [("CLA", 8, "Cl⁻")]


def test_find_waters_box(ion_box):
    waters = find_waters(md.load_topology(ion_box[0]))
    assert waters[0]["resname"] == "HOH" and waters[0]["oxygen"] == "O"
    assert waters[0]["count"] == 8**3 - 8


def test_find_ions_covers_force_field_spellings_and_unknown_single_atoms():
    names = ["SOD", "Na+", "na", "POT", "K", "CAL", "MG2", "Zn2+", "CL-", "IOD", "SOD1", "XYZ"]
    found = {i["resname"]: i for i in find_ions(_single_atom_top(names))["ions"]}
    assert set(found) == set(names)
    assert found["SOD"]["label"] == "Na⁺"
    assert found["na"]["label"] == "Na⁺"
    assert found["MG2"]["label"] == "Mg²⁺"
    assert found["Zn2+"]["label"] == "Zn²⁺"
    assert found["CAL"]["label"] == "Ca²⁺"
    assert found["IOD"]["label"] == "I⁻"
    assert found["XYZ"]["source"] == "single atom"


def test_find_ions_merged_ion_residue_and_ligand_chlorine():
    """Ions merged into one residue are found per atom; a ligand Cl is not an ion."""
    top = _top(
        [
            ("ION", [("NA", "Na"), ("NA", "Na"), ("CL", "Cl")]),
            ("BEN", [("C1", "C"), ("CL1", "Cl")]),
            ("ALA", [("N", "N"), ("CA", "C"), ("C", "C"), ("O", "O")]),
        ]
    )
    found = find_ions(top)
    assert {(i["resname"], i["atom"], i["count"]) for i in found["ions"]} == {
        ("ION", "NA", 2),
        ("ION", "CL", 1),
    }
    assert [o["resname"] for o in found["others"]] == ["BEN"]


def test_cla_water_rdf_first_shell(ion_box):
    r = ion_water_rdf(*ion_box, "CLA")
    assert r["n_ions"] == 8 and len(r["ions"]) == 8
    assert len(r["g_mean"]) == len(r["g_std"]) == len(r["r"])
    s = r["summary"]
    # On a 3.1 Å cubic lattice the first shell is the 6 nearest neighbours at 3.1 Å
    # (fewer when a neighbour site is another ion).
    assert 2.9 <= s["first_peak_r"] <= 3.3
    assert 4.5 <= s["cn_mean"] <= 6.5


def test_rdf_unknown_ion_raises():
    with pytest.raises(ValueError):
        ion_water_rdf(PDB, None, "NOPE")


def test_rdf_labels_unique_when_resseq_repeats(tmp_path, ion_box):
    """Ions sharing one residue number still get distinct labels."""
    lines = []
    for line in Path(ion_box[0]).read_text().splitlines(keepends=True):
        if line.startswith(("ATOM", "HETATM")) and line[17:21].strip() == "CLA":
            line = line[:17] + "ION " + line[21] + "9999" + line[26:]
        lines.append(line)
    pdb = tmp_path / "merged.pdb"
    pdb.write_text("".join(lines))
    assert find_ions(md.load_topology(str(pdb)))["ions"][0]["count"] == 8
    r = ion_water_rdf(str(pdb), None, "ION")
    labels = [i["label"] for i in r["ions"]]
    assert len(labels) == len(set(labels)) == 8
