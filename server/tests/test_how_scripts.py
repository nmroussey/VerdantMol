"""Each downloadable "How was this data generated?" script must reproduce
the app's own numbers on the trypsin example."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from verdantmol_api.endpoints.how import SCRIPTS, available
from verdantmol_api.main import build_app
from verdantmol_api.science import stability

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / "nowat_noCa.pdb"), str(EX / "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd")


def run_script(tool: str, tmp_path: Path, *args: str) -> dict:
    out = tmp_path / f"{tool}.json"
    cmd = [sys.executable, str(SCRIPTS / f"{tool}.py"), "--topology", PDB, "--trajectory", DCD, *args]
    subprocess.run([*cmd, "--json", str(out)], check=True, capture_output=True)
    return json.loads(out.read_text())


def close(a, b, tol=1e-4):
    return all(abs(x - y) < tol for x, y in zip(a, b, strict=True))


def test_download_endpoint_serves_every_script():
    client = TestClient(build_app())
    tools = client.get("/api/how").json()["tools"]
    assert "rmsd" in tools
    r = client.get("/api/how/rmsd")
    assert r.status_code == 200 and "argparse" in r.text
    assert client.get("/api/how/../main").status_code == 404


@pytest.mark.parametrize("tool", available())
def test_script_has_help(tool, tmp_path):
    # Run each script under its download name, as a user would (prolif.py would shadow the package).
    script = tmp_path / f"verdantmol_{tool}.py"
    script.write_text((SCRIPTS / f"{tool}.py").read_text())
    r = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "--topology" in r.stdout


def test_rmsd_script_matches_app(tmp_path):
    got = run_script("rmsd", tmp_path, "--ligand", "BEN", "--symmetry")
    want = stability.rmsd(PDB, DCD, ligand="BEN", symmetry=True)
    assert close(got["rmsd"], want["rmsd"])
    assert close(got["ligand"]["rmsd"], want["ligand"]["rmsd"])
    sym = got["ligand"]["symmetry"]
    assert sym["n_permutations"] == want["ligand"]["symmetry"]["n_permutations"]
    assert close(sym["rmsd_corrected"], want["ligand"]["symmetry"]["rmsd_corrected"])
    assert sym["chosen_mapping"] == want["ligand"]["symmetry"]["chosen_mapping"]
    assert sym["chosen_mapping"][0] == 0  # frame 0 vs itself: identity wins


def test_rmsf_script_matches_app(tmp_path):
    got = run_script("rmsf", tmp_path)
    want = stability.rmsf(PDB, DCD)
    assert close([r["rmsf"] for r in got["residues"]], [r["rmsf"] for r in want["residues"]])


def test_rg_script_matches_app(tmp_path):
    got = run_script("rg", tmp_path, "--ligand", "BEN")
    want = stability.radius_of_gyration(PDB, DCD, ligand="BEN")
    for part in ("macro", "ligand"):
        assert close(got[part]["weighted"], want[part]["weighted"])
        assert close(got[part]["unweighted"], want[part]["unweighted"])


@pytest.mark.parametrize("tool", available())
def test_script_comments_are_short(tool):
    """Teaching comments stay short: at most 3 lines per comment or docstring."""
    import ast

    text = (SCRIPTS / f"{tool}.py").read_text()
    tree = ast.parse(text)
    head = ast.get_docstring(tree) or ""
    assert len(head.strip().splitlines()) <= 10, "module header too long"
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and (doc := ast.get_docstring(node)):
            assert len(doc.strip().splitlines()) <= 3, f"{node.name} docstring too long"
    run = 0
    for line in text.splitlines():
        run = run + 1 if line.strip().startswith("#") and not line.startswith("#!") else 0
        assert run <= 3, f"comment block too long near: {line.strip()}"


def test_sasa_script_matches_app(tmp_path):
    got = run_script(
        "sasa", tmp_path, "--resids", "57", "195", "--ligand", "BEN", "--include-ligand", "--bsa"
    )
    want = stability.sasa(PDB, DCD, resids=[57, 195], ligand="BEN", include_ligand=True, buried=True)
    for g, w in zip(got["residues"], want["residues"], strict=True):
        assert close(g["values"], w["values"], 1e-3)
    assert close(got["ligand"], want["ligand"]["values"], 1e-3)
    assert close(got["bsa"], want["bsa"]["values"], 1e-3)


def test_com_script_matches_app(tmp_path):
    got = run_script("com", tmp_path, "--ligand", "BEN")
    want = stability.com_distance(PDB, DCD, ligand="BEN")
    assert close(got["distance"], want["distance"])


def test_rdf_script_matches_app(tmp_path):
    from verdantmol_api.science.ion_rdf import ion_water_rdf

    got = run_script("rdf", tmp_path, "--ion", "CLA")
    want = ion_water_rdf(PDB, DCD, "CLA")
    assert close(got["g_mean"], want["g_mean"], 1e-3)
    for key in ("first_peak_r", "first_min_r", "cn_mean"):
        assert abs(got["summary"][key] - want["summary"][key]) < 1e-3


def test_contacts_script_matches_app(tmp_path):
    import numpy as np

    from verdantmol_api.science.contact_frequency import contact_frequency

    got = run_script("contacts", tmp_path)
    want = contact_frequency(PDB, DCD)
    assert np.allclose(got["matrix"], want["matrix"])
    got = run_script("contacts", tmp_path, "--mode", "macro_ligand", "--ligand", "BEN")
    want = contact_frequency(PDB, DCD, mode="macro_ligand", ligand="BEN")
    m = np.array(got["matrix"])
    assert np.allclose(m[:, m.max(axis=0) > 0], want["matrix"])


def test_rama_script_matches_app(tmp_path):
    from verdantmol_api.science.ramachandran import ramachandran

    got = run_script("rama", tmp_path)
    want = ramachandran(PDB, DCD)
    assert [r["pct_favoured"] for r in got["residues"]] == [r["pct_favoured"] for r in want["residues"]]
    assert got["pct_favoured"] == want["summary"]["all"]["pct_favoured"]
    assert got["pct_allowed"] == want["summary"]["all"]["pct_allowed"]


def test_dssp_script_matches_app(tmp_path):
    from verdantmol_api.science.structure import dssp

    got = run_script("dssp", tmp_path)
    want = dssp(PDB, DCD)
    assert len(want["residues"]) == 223 and len(want["frames"]) == 225
    assert got["residues"] == want["residues"] and got["codes"] == want["codes"]


def test_phipsi_script_matches_app(tmp_path):
    from verdantmol_api.science.structure import phi_psi

    got = run_script("phipsi", tmp_path, "--resids", "57", "195")
    want = phi_psi(PDB, DCD, resids=[57, 195])
    for g, w in zip(got["residues"], want["residues"], strict=True):
        assert (
            g["label"] == w["label"] and close(g["phi"], w["phi"], 1e-3) and close(g["psi"], w["psi"], 1e-3)
        )
        assert close(g["phi_density"]["kde"], w["phi_density"]["kde"], 1e-5)


def test_chi_script_matches_app(tmp_path):
    from verdantmol_api.science.structure import chi_angles

    got = run_script("chi", tmp_path, "--resids", "57", "195", "--chi", "1", "2")
    want = chi_angles(PDB, DCD, resids=[57, 195], which=[1, 2])
    for g, w in zip(got["residues"], want["residues"], strict=True):
        assert [c["chi"] for c in g["chis"]] == [c["chi"] for c in w["chis"]]
        for gc, wc in zip(g["chis"], w["chis"], strict=True):
            assert close(gc["values"], wc["values"], 1e-3) and close(gc["hist"], wc["hist"], 1e-5)


def test_cluster_script_matches_app(tmp_path):
    from verdantmol_api.science.clustering import cluster

    got = run_script("cluster", tmp_path)
    want = cluster(PDB, DCD)
    assert got["pc_variance"] == want["pc_variance"] == [15.8, 6.3]
    assert [c["population"] for c in got["clusters"]] == [c["population"] for c in want["clusters"]]
    assert [c["representative"] for c in got["clusters"]] == [c["representative"] for c in want["clusters"]]


def test_native_contacts_match_spec_and_script(tmp_path):
    from verdantmol_api.science.structure import native_contacts

    want = native_contacts(PDB, DCD)
    s = want["stats"]
    assert want["n_contacts"] == 703 and want["atom_kind"] == "Cα"
    assert (round(s["mean"], 3), round(s["min"], 3), round(s["max"], 3)) == (0.93, 0.9, 1.0)
    got = run_script("native", tmp_path)
    assert got["n_contacts"] == 703 and got["q"] == want["q"]


@pytest.mark.parametrize(
    "kind,atoms", [("angle", [4172, 4175, 4176]), ("dihedral", [4172, 4175, 4176, 4179])]
)
def test_geometry_scripts_match_app(tmp_path, kind, atoms):
    from verdantmol_api.science.structure import geometry_series

    want = geometry_series(PDB, DCD, kind=kind, atoms=atoms)
    got = run_script(kind, tmp_path, "--atoms", *map(str, atoms))
    assert close(got["values"], want["values"], 1e-3)
    by_sel = geometry_series(PDB, DCD, kind=kind, selections=[f"index {a}" for a in atoms])
    assert by_sel["values"] == want["values"]


def test_valence_matches_spec_and_script(tmp_path):
    import json
    import subprocess
    import sys

    from verdantmol_api.science.valence import valence_check

    want = valence_check(PDB, ligand_selection="resname BEN", macro_selection="protein or nucleic")
    assert want["ligand"]["n_atoms"] == 18 and want["macro"]["n_atoms"] == 3221
    assert want["ligand"]["problems"] == [] and want["macro"]["problems"] == []
    out = tmp_path / "v.json"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "valence.py"), "--topology", PDB, "--json", str(out)], check=True
    )
    got = json.loads(out.read_text())
    assert got["ligand"]["n_atoms"] == 18 and got["macro"]["problems"] == []


def test_volmap_script_matches_app(tmp_path):
    from verdantmol_api.endpoints.viewer import VolBody, volmap

    app = volmap(VolBody(pdb_path=PDB, dcd_path=DCD, target="ligand", stride=25))
    got = run_script(
        "volmap", tmp_path, "--target", "ligand", "--stride", "25", "--cube", str(tmp_path / "v.cube")
    )
    assert got["peak_occupancy"] == app["peak_occupancy"] and got["n_frames"] == app["n_frames"]
    assert (tmp_path / "v.cube").read_text() == app["cube"]


def test_align_script_matches_app(tmp_path):
    import pytest

    pytest.importorskip("pymol")
    from verdantmol_api.endpoints.viewer import AlignBody, align

    app = align(AlignBody(pdb_path=PDB, dcd_path=DCD, target_path=PDB))
    got = run_script("align", tmp_path, "--target", PDB, "--out", str(tmp_path / "a.pdb"))
    assert got["rmsd"] == app["rmsd"] and got["n_atoms"] == app["n_atoms"]
