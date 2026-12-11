"""Foundation endpoints on the bundled trypsin system."""

import time
from pathlib import Path

import mdtraj as md
import pytest
from fastapi.testclient import TestClient

from verdantmol_api.main import app

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB = str(EXAMPLES / "nowat_noCa.pdb")
DCD = str(EXAMPLES / "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd")

api = TestClient(app)


@pytest.fixture(autouse=True)
def outputs_in_tmp(tmp_path, monkeypatch):
    """Point MDConvert at a throwaway folder."""
    from verdantmol_api.endpoints import mdconvert

    monkeypatch.setattr(mdconvert, "OUTPUT_ROOT", tmp_path)
    return tmp_path


def test_places_include_trypsin_example():
    labels = {p["label"] for p in api.get("/api/files/places").json()["places"]}
    assert {"Home", "Sample data", "Trypsin example"} <= labels


def test_listing_puts_folders_first_and_shows_sample_files():
    body = api.get("/api/files/list", params={"path": str(EXAMPLES)}).json()
    names = [e["name"] for e in body["entries"]]
    assert {"nowat_noCa.pdb", "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd", "nowat_noCa.pdb"} <= set(names)
    kinds = [e["is_dir"] for e in body["entries"]]
    assert kinds == sorted(kinds, reverse=True)


def test_listing_missing_folder_is_404():
    assert api.get("/api/files/list", params={"path": "/no/such/folder"}).status_code == 404


def test_open_trypsin_reports_the_baseline_system():
    info = api.post("/api/system/open", json={"topology": PDB, "trajectory": DCD}).json()
    assert info["n_frames"] == 225
    assert info["protein_residues"] == 223
    assert info["ligands"] == [{"resname": "BEN", "count": 1}]
    assert info["ions"][0]["resname"] == "CLA" and info["ions"][0]["count"] == 8
    assert info["water_residues"] == 10632


def test_open_refuses_missing_file_with_a_reason():
    r = api.post("/api/system/open", json={"topology": "/nope/x.pdb"})
    assert r.status_code == 400
    assert "does not exist" in r.json()["detail"]


def test_open_refuses_mismatched_topology():
    nowat = str(EXAMPLES / "nowat_noCa.pdb")
    r = api.post("/api/system/open", json={"topology": nowat, "trajectory": DCD})
    assert r.status_code == 400
    assert "atoms per frame" in r.json()["detail"]


def test_ligand_list_for_picker():
    assert api.post("/api/simple/contact_ligands", json={"pdb_path": PDB}).json() == {"ligands": ["BEN"]}


def test_ion_rdf_runs_as_background_task():
    params = {"pdb_path": PDB, "dcd_path": DCD, "ion_resname": "CLA", "stride": 25}
    task = api.post("/api/tasks/ion_rdf", json=params).json()
    deadline = time.time() + 120
    while True:
        state = api.get(f"/api/tasks/{task['id']}").json()
        if state["state"] in {"succeeded", "failed"} or time.time() > deadline:
            break
        time.sleep(0.5)
    assert state["state"] == "succeeded", state.get("error")
    assert state["result"]["n_ions"] == 8


def test_unknown_task_and_tool_are_404():
    assert api.post("/api/tasks/not_a_tool", json={}).status_code == 404
    assert api.get("/api/tasks/987654").status_code == 404
    assert api.get("/api/tasks/xyz").status_code == 404


def test_mdconvert_round_trip_keeps_frames(outputs_in_tmp):
    xtc = api.post("/api/mdconvert", json={"topology": PDB, "trajectory": DCD, "format": "xtc"}).json()
    assert xtc["n_frames"] == 225 and xtc["output_name"] == "SmallTRYPSIN_converted.xtc"
    back = api.post(
        "/api/mdconvert",
        json={"topology": PDB, "trajectory": xtc["output_path"], "format": "dcd", "output_name": "rt"},
    ).json()
    assert back["n_frames"] == 225
    a = md.load(DCD, top=PDB)
    b = md.load(back["output_path"], top=PDB)
    assert abs(a.xyz - b.xyz).max() < 0.0011  # XTC keeps 0.001 nm


def test_mdconvert_stride_window_and_selection():
    strided = api.post("/api/mdconvert", json={"topology": PDB, "trajectory": DCD, "stride": 5}).json()
    assert strided["n_frames"] == 45
    window = api.post(
        "/api/mdconvert",
        json={
            "topology": PDB,
            "trajectory": DCD,
            "format": "pdb",
            "start": 10,
            "stop": 10,
            "selection": "protein",
        },
    ).json()
    assert window["n_frames"] == 1
    assert window["n_atoms"] == md.load_topology(PDB).select("protein").size
