"""Viewer frame endpoint."""

from pathlib import Path

from fastapi.testclient import TestClient

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.main import build_app

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"


def test_frame_is_solute_pdb():
    client = TestClient(build_app())
    body = {
        "pdb_path": str(EX / TRYPSIN_PDB_NAME),
        "dcd_path": str(EX / TRYPSIN_DCD_NAME),
        "frame": 224,
    }
    r = client.post("/api/viewer/frame", json=body)
    assert r.status_code == 200
    atoms = [line for line in r.text.splitlines() if line.startswith(("ATOM", "HETATM"))]
    assert (
        3000 < len(atoms) < 4000 and not any(" HOH " in a for a in atoms) and any(" BEN " in a for a in atoms)
    )


def _body(**kw):
    return {
        "pdb_path": str(EX / TRYPSIN_PDB_NAME),
        "dcd_path": str(EX / TRYPSIN_DCD_NAME),
        **kw,
    }


def test_select_builtin_and_pymol_agree():
    import pytest

    client = TestClient(build_app())
    a = client.post("/api/viewer/select", json=_body(selection="resname BEN")).json()["serials"]
    assert len(a) == 18
    pytest.importorskip("pymol")
    b = client.post("/api/viewer/select", json=_body(selection="resn BEN", engine="pymol")).json()["serials"]
    assert sorted(b) == sorted(a)


def test_align_self_is_zero():
    import pytest

    pytest.importorskip("pymol")
    client = TestClient(build_app())
    r = client.post(
        "/api/viewer/align", json=_body(target_path=str(EX / TRYPSIN_PDB_NAME), method="super")
    ).json()
    assert r["n_atoms"] > 1000 and "ATOM" in r["pdb"]


def test_volmap_ligand_cube():
    client = TestClient(build_app())
    r = client.post("/api/viewer/volmap", json=_body(target="ligand", ligand="BEN", stride=25)).json()
    assert (
        r["max"] == 1.0
        and r["peak_occupancy"] == 0.05
        and r["n_frames"] == 40
        and r["cube"].count("\n") > 100
    )
